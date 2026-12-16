"""
Bolt's body: the program that runs on the Raspberry Pi.

LESSON: A STATE MACHINE
=======================
At any moment Bolt is in exactly one STATE:

   SLEEPING ──"Hey Bolt" (or button)──► LISTENING ──you stop talking──► THINKING
      ▲                                                                    │
      └──────────────────────────── SPEAKING ◄──── reply arrives ─────────┘

Each state knows what to do and which state comes next. This is how most
robots, games and gadgets are organised. Later, Bolt's eyes will show the
state: sleepy, wide open, thinking, talking.

Settings come from environment variables (see pi/bolt.env.example):
  BRAIN_URL        e.g. http://192.168.4.58:8770
  BOLT_KEY         the brain's key for the Pi (see LEARN.md)
  BOLT_CA          path to bolt-ca.crt, so the Pi can check it's really Bolt (HTTPS)
  WAKE_MODEL       hey_jarvis, or a path to hey_riley.onnx
  WAKE_THRESHOLD   0.5
  BUTTON_PIN       optional GPIO pin number for a push-to-talk button
  MIC_DEVICE / SPEAKER_DEVICE   optional sound card names

Run on the Pi:            python -m bolt_body.main
Test on any computer:     python -m bolt_body.main --mic-file test.wav --speaker-folder out/
"""

import argparse
import os
import random
import signal
import subprocess
import threading
import time

from .audio import FileMicrophone, FileSpeaker, Microphone, Speaker, chime, loudness, record_until_quiet
from .brain_link import BrainLink
from .head import FOLLOW_HOLD   # keep facing you this long after the last sighting


NEAR_MISS_FRAMES = 6      # quiet frames (about half a second) that end a near miss
BEEP_ECHO_SECONDS = 0.15  # how long the beep can still be ringing after it "finishes"


# What the face shows for each thing Bolt does (waiting for the wake word looks "idle":
# awake and glancing about; the face dozes off by itself after a while).
# What Bolt says when it hears its name (recorded once at start-up, in Bolt's own voice).
# Change them with ACK_PHRASES in bolt.env, separated by | . Empty = a soft chime instead.
ACK_PHRASES = "Yes?|Mm-hm?|I'm listening.|What's up?|Hi!"
SLEEPY_ACK_PHRASES = "Hmm? Oh... yes?|Mm... I'm awake. What's up?|Oh! Sorry, I was dozing. Yes?|Hmm? ...I'm listening."

# LESSON: how loud counts as "you've started talking"? It depends on the mic and
# the room, so Bolt keeps measuring the BACKGROUND while it waits for the wake word,
# and speech has to be clearly louder than that: SPEECH_OVER_BACKGROUND times louder,
# but never quieter than QUIETEST_SPEECH (or it would react to every rustle).
SPEECH_OVER_BACKGROUND = 3.0
INTERRUPT_SURE = 0.9     # while talking, the wake word must be THIS sure to interrupt...
INTERRUPT_IN_A_ROW = 2   # ...and heard this many checks in a row (her own voice reaches the mic too)
MAX_FOLLOW_UPS = 5        # questions in a row she'll wait for answers to, before needing her name again
QUIETEST_SPEECH = 120
PHONE_SURE = 0.3           # focus mode: how sure the object finder must be that it's a phone (sensitivity 7)
MOVE_TAP_SECONDS = 120     # a tap (or the button) this soon after a move reminder means "I moved"
MOVE_ANSWER_SECONDS = 6    # how long she waits for "I moved" / "later" after a move reminder
MOVE_LOOK_EVERY = 2.0      # seconds between checks that you're still sitting there


def phone_sure(sensitivity):
    """Studio "phone sensitivity" 1..10 -> how sure the object finder must be: 7 = 30%, 5% a step."""
    return round(max(0.15, min(0.6, 0.65 - 0.05 * sensitivity)), 2)

MOVED_REPLIES = ["Nice one! I'll start counting again.", "Good job. Your legs thank you.", "Well done! Back to it, then."]

FACE_FOR = {"sleeping": "idle", "listening": "listening", "thinking": "thinking", "speaking": "speaking"}


def show(state, detail=""):
    """Print what Bolt is doing (the face is moved by Body.mood, below)."""
    faces = {"sleeping": "(-_-) zzz", "listening": "(O_O) !", "thinking": "(o_o) ...", "speaking": "(^_^) ♪"}
    print(f"{faces.get(state, state):12} {state.upper():10} {detail}", flush=True)


class Body:
    def __init__(self, brain, mic, speaker, wake, button_pin=None, face=None):
        from .animate import NoFace
        from .meter import MeterMic
        self.brain, self.speaker, self.wake = brain, speaker, wake
        self.mic = MeterMic(mic, self)    # notes how loud each bit of sound is, for the Live tab's meter
        self.playing = False              # is she speaking right now? (the meter marks it red)
        self.face = face or NoFace()
        self.announcements = []          # reminders waiting to be said out loud
        self.acks = []                   # "Yes?" and friends, as ready-made audio (see load_acks)
        self.background = 100.0          # how loud the room is when nobody's talking (kept up to date)
        self.listen_seconds = 4.0        # how long to wait for you to start talking (Studio: Body tab)
        self.follow_up_seconds = 5.0     # how long to wait for your answer when she asks a question
        self.ack_phrases = None          # the replies the acks were recorded from
        self.sleepy_acks = []            # "Hmm? Oh... yes?" and friends: for waking her from a doze
        self.sleepy_phrases = None
        self.last_ack = None
        self.button_pressed = threading.Event()
        self.touched = threading.Event()   # a tap on the screen (see touch.py)
        self.touch = None                  # the touch panel, if there is one
        self.camera = None                 # the camera, if there is one (see camera.py)
        self.camera_wakes = True           # Studio: wake up on movement
        self.faces = None                  # face recognition, if faces have been taught (see faces.py)
        self.face_people = {}              # who it knows
        self.recognise = True              # Studio: recognise faces
        self.last_face_check = -1e9
        self.reported = {}                 # name -> when we last told the brain we saw them
        self.things = None                 # the object finder for the 📷 view (see objects.py), made when first needed
        self.things_broken = False
        self.talking = False               # in a conversation: the 📷 view skips its boxes meanwhile
        self.head = None                   # the moving head (head.py), if the servo board answers
        self.follow = os.environ.get("HEAD_FOLLOW", "on").lower() not in ("off", "0", "no")
        self.camera_hfov = float(os.environ.get("CAMERA_HFOV", "66"))   # Camera Module 3: 66; the Wide: 102
        self.follow_flip = os.environ.get("HEAD_FOLLOW_REVERSE", "0") in ("1", "yes", "true")
        self.missed_faces = 0              # pictures in a row with no face (see follow_speaker)
        self.search_for_you = os.environ.get("HEAD_SEARCH", "on").lower() not in ("off", "0", "no")
        self.focus = None                  # a focus session in progress (focus.py)
        self.phone_sure = PHONE_SURE       # Studio: phone sensitivity
        self.things_lock = threading.Lock()  # the object finder: the 📷 view and focus mode take turns
        self.follow_until = 0.0            # the Studio's "Follow my face": follow even when not talking, until then
        from .echo import EchoCanceller
        self.echo = EchoCanceller()        # takes her own voice out of the mic while she talks (echo.py)
        self.echo_on = True                # Studio: echo cancelling
        from .camera import MotionWatch
        self.motion = MotionWatch()
        self.turning_off = False
        self.interrupt_sure = INTERRUPT_SURE   # Studio: how sure "Hey Riley" must be while she talks
        self.picture_seconds = 20              # Studio: how long a camera picture stays on the screen
        self.move = None                       # the move reminder (move.py), if MOVE_REMINDER is on
        self.move_due = False                  # time to tell you to move (the main loop does the talking)
        self.move_hunting = None               # when she started looking round for you, for the reminder
        self.move_search_wanted = None         # when the reminder first asked for a look round
        self.last_sitter_check = -1e9
        self.interrupted_by = None             # "tap" or "wake": what stopped her talking last time
        if button_pin:
            from gpiozero import Button  # only on a real Pi
            self.button = Button(int(button_pin))
            self.button.when_pressed = self.button_pressed.set

    def status(self):
        """What she's up to, in a word or two, for Home Assistant (see ha_sensors.py)."""
        face = self.face
        if self.turning_off:
            return "turning off"
        if self.talking:
            return "talking"
        if not getattr(face, "screen_on", True):
            return "screen off"
        clock = getattr(face, "clock", None)
        if clock and getattr(face, "state", "") == "idle" and clock() - face.awake_since > face.sleep_after:
            return "dozing"
        return "awake"

    # ------------------------------------------------- the touch screen

    def on_touch(self, event):
        """Called by the touch panel (in its own thread) for each gesture."""
        kind = event[0]
        if kind in ("down", "tap", "off"):
            print(f"   (touch: {kind})", flush=True)
        if kind == "down":
            self.face.someone_here()                  # wake the screen straight away
        elif kind == "tap":
            self.touched.set()                       # the main loop (or play) acts on it
        elif kind == "hold":
            self.face.power_hold = event[1]          # the ring fills up
        elif kind == "cancel":
            self.face.power_hold = 0.0
            print("   (turning off cancelled)", flush=True)
        elif kind == "off":
            self.power_off()

    def power_off(self, run=subprocess.run):
        """LESSON: why "turn off" isn't just pulling the plug. The Pi keeps files half-written
        in memory and saves them now and then. Pull the plug at the wrong moment and the SD
        card can be damaged (that's what broke the .pyc files that time!). Shutting down
        properly saves everything first. When the Pi's green light stops flashing, it's safe
        to switch the power off."""
        self.turning_off = True
        print("   (turning off: the screen was held down)", flush=True)
        if hasattr(self.speaker, "stop"):
            self.speaker.stop()
        self.face.power_hold = 1.0
        goodnight = self.brain.speak("Turning off. Goodnight!")
        if goodnight:
            self.speaker.play(goodnight)
        self.face.set_state("sleeping")
        done = run(["sudo", "-n", "/usr/bin/systemctl", "poweroff"], capture_output=True, text=True)
        if done.returncode != 0:
            self.turning_off = False
            self.face.power_hold = 0.0
            print(f"   ! couldn't turn off: {(done.stderr or '').strip()} (run pi/install.sh again to allow it)", flush=True)

    # ------------------------------------------------- the camera

    def watch_camera(self, every=0.5, clock=time.monotonic, sleep=time.sleep, rounds=None):
        """Runs in a background thread: hands in photos the brain asks for, and notices
        movement (on the Pi only) to wake her face and screen."""
        n = 0
        while rounds is None or n < rounds:
            n += 1
            try:
                request_id, kind = self.brain.camera_wanted()
                if request_id and kind == "view":
                    self.send_view(request_id)
                elif request_id:
                    before = getattr(self.face, "state", None)
                    self.face.set_state("listening")          # she's looking at you...
                    print("   (taking a photo: the brain asked to look)", flush=True)
                    try:
                        self.brain.send_photo(request_id, self.camera.photo())
                    finally:
                        if before:                            # ...then back to what she was doing
                            self.face.set_state(before)
                if self.camera_wakes:
                    if self.motion.update(self.camera.small(), clock()):
                        print("   (saw someone: screen on)", flush=True)
                        self.face.someone_seen()
                else:
                    self.motion.last = None
                self.look_for_faces(clock())
                self.follow_speaker()
                self.watch_sitting(clock())
            except Exception as e:  # the camera must never stop Riley listening
                print(f"   ! camera: {e}", flush=True)
                sleep(5)
            sleep(every)

    def send_view(self, request_id):
        """LESSON: someone's watching on the 📷 page. Take a picture, find the faces (named if she
        knows them) and the everyday things in it, and send the picture with the boxes. Her
        screen shows 📷 for as long as anyone is watching: no secret watching."""
        import cv2
        self.face.show_prop("📷", "", seconds=3)
        picture = self.camera.frame()
        boxes = []
        if self.talking:          # LESSON: finding things is hard work for the Pi. While she's
            ok, jpeg = cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, 70])   # talking, just
            if ok:                                        # the picture, so listening comes first
                self.brain.send_view(request_id, jpeg.tobytes(), [], paused=True)
            return
        try:
            if self.faces is None:                          # nobody taught yet: still find faces
                self.faces = False                          # (False = tried and failed: don't retry)
                from .faces import Recogniser
                self.faces = Recogniser()
            if self.faces:
                boxes += self.faces.label_all(picture, self.face_people if self.recognise else {})
        except Exception as e:
            print(f"   ! view faces: {e}", flush=True)
        if not self.things_broken:
            try:
                if self.things is None:
                    from .objects import ObjectFinder
                    self.things = ObjectFinder()
                with self.things_lock:
                    boxes += [dict(t, kind="thing") for t in self.things.find(picture)]
            except Exception as e:                          # say so once, then just show faces
                self.things_broken = True
                print(f"   ! view objects: {e}", flush=True)
        ok, jpeg = cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ok:
            self.brain.send_view(request_id, jpeg.tobytes(), boxes)

    def look_for_faces(self, now):
        """LESSON: only look when it's worth it. Recognising a face takes the Pi a fraction of
        a second, so it only happens when something moved in the last 30 seconds, and at
        most every 2 seconds. Each person is reported to the brain at most once a minute."""
        if not (self.faces and self.face_people and self.recognise):
            return
        if now - self.motion.moved_at > 30 or now - self.last_face_check < 2:
            return
        self.last_face_check = now
        for name in self.faces.who(self.camera.frame(), self.face_people):
            self.face.someone_seen()
            if now - self.reported.get(name, -1e9) > 60:
                self.reported[name] = now
                print(f"   (recognised {name})", flush=True)
                self.brain.presence(name)

    def follow_speaker(self):
        """LESSON: turning to face you. Only during a conversation: listening, thinking AND answering
        (never while idle: no following people round the room), twice a second, she finds the
        biggest face in a small picture and turns her head towards it. The camera turns WITH her
        head, so a face at the picture's edge means "turn this much MORE": its angle is where the
        head is now, plus how far off-centre the face is. Pictures never leave the Pi.
        No face while she's thinking or answering? She looks round for you (head.py's search())."""
        head = self.head
        asked = time.monotonic() < self.follow_until      # the Studio's "Follow my face" button
        if not (head and self.camera and (asked or self.follow)):
            return
        state = getattr(self.face, "state", "")
        hunting = getattr(self, "move_hunting", None) is not None and not self.talking   # the move reminder's look round
        if getattr(head, "searching", None) is not None and not hunting and (not self.talking or state == "listening"):
            head.stop_search()          # conversation over, or she's recording you: keep the head quiet
        may_search = self.talking and state not in ("listening", "sleeping")
        if not asked and not self.talking:              # (all through a conversation, answering too)
            return
        if self.faces is None:                          # nobody taught yet: still find faces
            self.faces = False
            from .faces import Recogniser
            self.faces = Recogniser()
        if not self.faces:
            return
        import cv2
        pan_now = head.angle["pan"]                     # where she's facing as the picture is taken
        picture = cv2.resize(self.camera.frame(), (320, 240))
        boxes = self.faces.boxes(picture)
        if boxes:
            biggest = max(boxes, key=lambda b: b[2] * b[3])
            zoom = (getattr(self, "camera_view", None) or (1,))[0]   # zoomed in = a narrower view
            found = bearing(biggest, 320, pan_now, self.camera_hfov / zoom, self.follow_flip)
            if getattr(head, "searching", None) is not None:
                print(f"   (found a face at {found:+.0f} degrees: facing it)", flush=True)
            elif time.monotonic() - getattr(self, "said_face_at", -1e9) > 2:   # for checking it turns the RIGHT way
                self.said_face_at = time.monotonic()
                print(f"   (face seen: head at {pan_now:+.0f}, turning to {found:+.0f})", flush=True)
            head.look_at(found)
            self.missed_faces = 0
            return
        # LESSON: one missed picture isn't "nobody's there" (a blink, a blur, turning away), so she
        # only looks round after two in a row. And never while she's LISTENING: the servos whirr,
        # the mic hears it, and your words get lost in the noise. She looks while she thinks and answers.
        self.missed_faces = getattr(self, "missed_faces", 0) + 1
        if (may_search and self.missed_faces >= 2 and self.search_for_you and hasattr(head, "search")
                and head.search()):
            print("   (can't see anyone: looking round)", flush=True)

    # ---------------------------------------------- the move reminder (the decisions are in move.py)

    def minutes_sitting(self):
        """For Home Assistant's "Minutes sitting" sensor (0 while it's switched off)."""
        return self.move.minutes_sitting(time.monotonic()) if self.move else None

    def can_hunt(self):
        """Can her head look round for you? (It needs the servos, HEAD_SEARCH=on and her moves on.)"""
        head = self.head
        return bool(head and hasattr(head, "search") and getattr(head, "enabled", True) and self.search_for_you)

    def sitter_boxes(self):
        """Where the person she's timing is in a picture: ([face boxes], picture width). Anyone's face,
        or with MOVE_PERSON set, only theirs (recognising is slower, so only then)."""
        if self.faces is None:                          # nobody taught yet: still find faces
            self.faces = False
            from .faces import Recogniser
            self.faces = Recogniser()
        if not self.faces:
            return [], 320
        person = self.move.person
        if person and person in self.face_people:
            from .faces import best_match
            picture = self.camera.frame()
            found = [box for box, d in self.faces.find_all(picture) if best_match(d, self.face_people)[0] == person]
            return found, picture.shape[1]
        import cv2
        return self.faces.boxes(cv2.resize(self.camera.frame(), (320, 240))), 320

    def watch_sitting(self, now):
        """LESSON: the move reminder's eyes. Called by the camera's thread twice a second; every 2 s
        (every half second while she's looking round) it checks you're still there, tells move.py,
        and does what move.py decides: look round, or (via the main loop) remind you to move."""
        m, head = self.move, self.head
        if not m or not m.enabled or self.turning_off:
            if self.move_hunting is not None and getattr(head, "searching", None) is not None:
                head.stop_search()                      # switched off mid-look
            self.move_hunting, self.move_due = None, False
            return
        if self.move_hunting is not None:               # is her look round over?
            longest = (getattr(head, "search_passes", 2) * 4 * getattr(head, "search_range", 60)
                       / getattr(head, "search_speed", 30) + 5)
            if getattr(head, "searching", None) is None or now - self.move_hunting > longest:
                if getattr(head, "searching", None) is not None:
                    head.stop_search()
                if m.last_seen is None or m.last_seen < self.move_hunting:
                    print("   (move: looked round: can't see you)", flush=True)
                self.move_hunting = None
        every = 0.5 if self.move_hunting is not None else MOVE_LOOK_EVERY
        if now - self.last_sitter_check < every:
            return
        self.last_sitter_check = now
        if self.talking:
            seen = True                                 # someone's talking to her: they're here
        else:
            boxes, width = self.sitter_boxes()
            seen = bool(boxes)
            person = getattr(head, "person", None) if head else None
            facing = person and getattr(head, "clock", time.monotonic)() - person[1] < FOLLOW_HOLD
            if boxes and head and (self.move_hunting is not None or facing):
                # LESSON: found you by looking round? Keep facing you while you sit there, or she'd turn
                # back to the middle, lose you, and look round all over again.
                biggest = max(boxes, key=lambda b: b[2] * b[3])
                zoom = (getattr(self, "camera_view", None) or (1,))[0]
                found = bearing(biggest, width, head.angle["pan"], self.camera_hfov / zoom, self.follow_flip)
                if self.move_hunting is not None:
                    print(f"   (move: found you at {found:+.0f} degrees)", flush=True)
                    self.move_hunting = None
                head.look_at(found)
        if seen:
            if m.saw_you(now) == "arrived":
                print("   (move: you sat down: counting from now)", flush=True)
            minutes = m.minutes_sitting(now)
            if minutes and minutes % 5 == 0 and minutes != getattr(self, "_move_said", None):
                self._move_said = minutes
                print(f"   (move: sitting {minutes} min)", flush=True)
        quiet = m.is_quiet(time.localtime().tm_hour)
        busy = self.talking or quiet or self.focus is not None or self.move_due
        action = m.update(now, searching=self.move_hunting is not None,
                          can_search=self.can_hunt() and not self.talking and not quiet, may_remind=not busy)
        if action == "search":
            self.hunt(now)
            return
        self.move_search_wanted = None
        if action == "left":
            print(f"   (move: away {m.brk / 60:g} min: that counts as a break, the count starts again)", flush=True)
        elif action == "remind":
            self.move_due = True

    def hunt(self, now):
        """The reminder wants to know where you are. Wake her eyes (a dozing head won't move) and look
        round. If the head won't start yet (it rests 30 s after a look), try again for up to 45 s."""
        if self.move_search_wanted is None:
            self.move_search_wanted = now
        self.face.someone_here()
        if self.head.search():
            self.move_hunting, self.move_search_wanted = now, None
            self.move.looking(now)
            print(f"   (move: can't see you for {now - self.move.last_seen:.0f} s: looking round)", flush=True)
        elif now - self.move_search_wanted > 45:
            self.move_search_wanted = None
            self.move.looking(now)                      # couldn't look: carry on as if she had
            print("   (move: couldn't look round: carrying on without)", flush=True)

    def tapped(self):
        """A tap on the screen or a press of the button (used up by asking)."""
        hit = self.touched.is_set() or self.button_pressed.is_set()
        if hit:
            self.touched.clear()
            self.button_pressed.clear()
        return hit

    def nudge_to_move(self):
        """LESSON: the reminder itself. Like an announcement, but then she waits a few seconds for your
        answer: "I moved", "later" (or "give me 5 minutes"), "okay", or a tap. Anything else goes to
        the brain as a normal chat."""
        m, now = self.move, time.monotonic()
        if not m or not m.enabled or self.talking:
            return
        text, minutes = m.nudge_text(now), m.minutes_sitting(now)
        m.nudged(now)
        print(f"   (move: {minutes} min sitting: reminding you, nudge {m.nudges})", flush=True)
        self.talking = True
        try:
            self.face.someone_here()
            audio = self.brain.speak(text)
            if not audio:
                print("   ! move: couldn't get her voice from the brain", flush=True)
                return
            self.face.show_prop("🚶", f"{minutes}m", seconds=12)
            self.mood("speaking", f"(saying) {text}")
            self.face.set_state("surprised" if m.nudges == 1 else "unimpressed")
            if self.head:
                self.head.gesture("nod")
            self.speaker.play(chime((659, 784, 988)))      # a different little tune from a reminder's
            self.button_pressed.clear()
            if not self.play(audio):
                if self.interrupted_by == "tap":
                    self.move_answer("moved", how="a tap")
                else:                                      # "Hey Riley" over her: a normal chat
                    self.wake.reset()
                    self._converse()
                return
            if self._converse(greet=False, wait=MOVE_ANSWER_SECONDS, stop=self.tapped) == "stopped":
                self.move_answer("moved", how="a tap or the button")
        finally:
            self.talking = False
            self.after_speaking()

    def move_heard(self, text):
        """Something you said (one_turn calls this): an answer to a move reminder? Then she deals with
        it here, and the brain isn't asked. Only short answers, soon after a reminder, count."""
        m = self.move
        if not m or not m.enabled or not m.waiting_for_answer(time.monotonic()):
            return False
        from .move import answer_kind
        kind = answer_kind(text)
        if not kind:
            return False
        self.move_answer(*kind, how=f'you said "{text.strip()}"')
        return True

    def move_answer(self, kind, minutes=None, how=""):
        from .move import OKAY_MINUTES
        m, now = self.move, time.monotonic()
        if kind == "moved":
            m.moved(now)
            reply, face = random.choice(MOVED_REPLIES), "happy"
            print(f"   (move: {how}: you moved, counting from 0 again)", flush=True)
        elif kind == "later":
            n = m.snooze(now, minutes)
            reply, face = f"Okay. I'll remind you again in {n:g} minute{'' if n == 1 else 's'}.", "unimpressed"
            print(f"   (move: {how}: snoozed {n:g} min)", flush=True)
        else:
            m.snooze(now, OKAY_MINUTES)
            reply, face = "Great, off you go!", "happy"
            print(f"   (move: {how}: okay, checking again in {OKAY_MINUTES} min)", flush=True)
        audio = self.brain.speak(reply)
        if audio:
            self.mood("speaking", f"(saying) {reply}")
            self.face.set_state(face)
            if self.head and kind == "moved":
                self.head.gesture("nod")
            self.play(audio)

    # ---------------------------------------------- the Studio's LIVE tab (see robot_friend/live.py)

    def live_status(self, readings):
        """A short note of how she is, for the live tab."""
        r = readings.now()
        head = self.head
        status = {"state": self.status(), "mood": getattr(self.face, "state", ""), "camera": bool(self.camera),
                  "head": "off" if not head or not head.enabled else "on"}
        for k in ("wifi", "temperature", "power", "power_dips", "cpu"):
            if r.get(k) is not None:
                status[k] = r[k]
        if head:
            status["pan"], status["tilt"] = round(head.angle["pan"], 1), round(head.angle["tilt"], 1)
        status["talking_level"] = int(self.speech_level())
        if self.focus:
            status["focus_left"], status["focus_nudges"] = self.focus.left(time.monotonic()), self.focus.nudges
        if self.move and self.move.enabled:
            status["sitting"] = self.move.minutes_sitting(time.monotonic())
        return status

    def do_command(self, c):
        """One thing the Studio asked for (already checked by the brain)."""
        kind = c.get("kind")
        print(f"   (studio: {kind} {c.get('name') or c.get('text') or ''})", flush=True)
        if kind == "face":
            if self.talking:
                return
            before = getattr(self.face, "state", "idle")
            self.face.set_state(c["name"])
            def back(name=c["name"], prev=before):
                if getattr(self.face, "state", None) == name:
                    self.face.set_state(prev if prev not in ("listening", "thinking", "speaking") else "idle")
            threading.Timer(c.get("seconds", 5), back).start()
        elif kind == "say":
            if self.talking:
                return                                   # never talk over a conversation
            audio = self.brain.speak(c["text"])
            if not audio:
                return
            self.mood("speaking", f"(saying, from the Studio) {c['text']}")
            if c.get("mood") and c["mood"] != "speaking":
                self.face.set_state(c["mood"])
            if c.get("gesture") and self.head:
                self.head.gesture(c["gesture"])
            if not self.play(audio):
                return
            self.after_speaking()
            self.face.set_state("idle")
        elif kind == "head" and self.head:
            self.head.hold(c["pan"], c["tilt"])
        elif kind == "centre" and self.head:
            self.head.hold(0, 0, seconds=5)
        elif kind == "follow":
            self.follow_until = time.monotonic() + 30
        elif kind == "dance" and not self.talking:
            from .music import dance_tune
            if not hasattr(self, "_tune"):
                self._tune = dance_tune()               # made once, then kept
            self.face.set_state("happy")
            if self.head:
                self.head.gesture("dance")              # the head and the tune start together, on the same beat
            self.play(self._tune)
            self.after_speaking()
            if getattr(self.face, "state", "") == "happy":
                self.face.set_state("idle")
        elif kind == "sleep":
            if not self.talking and hasattr(self.face, "clock"):   # her sleepy face, as if nobody had talked for ages
                self.face.set_state("idle")
                self.face.awake_since = self.face.clock() - self.face.sleep_after - 1
        elif kind == "wake":
            self.face.someone_here()
            self.face.set_state("idle")
        elif kind == "focus":
            self.start_focus(c["minutes"])
        elif kind == "phone":
            self.phone_sure = phone_sure(c["sensitivity"])   # straight away (the Studio saves it too)
        elif kind == "focus_stop":
            if self.focus:
                self.focus = None
                self.say_now("Focus mode off.")
        elif kind == "camera" and self.camera and hasattr(self.camera, "set_view"):
            view = (c["zoom"], c["brightness"], c["focus"])     # straight away (the Studio saves it too)
            self.camera.set_view(*view)
            self.camera_view = view

    def say_now(self, text, face=None, gesture=None):
        """Say something out of the blue (not in a conversation), with a face and a head gesture."""
        if self.talking:
            return False
        audio = self.brain.speak(text)
        if not audio:
            return False
        self.mood("speaking", f"(saying) {text}")
        if face:
            self.face.set_state(face)
        if gesture and self.head:
            self.head.gesture(gesture)
        self.play(audio)
        self.after_speaking()
        self.face.set_state("idle")
        return True

    def start_focus(self, minutes):
        """LESSON: focus mode (read focus.py). A background thread looks for your phone every 1.5 s
        until the time's up, and nudges you when it's sure."""
        from .focus import FocusSession
        if not self.camera:
            return self.say_now("I can't do focus mode without my camera.")
        session = self.focus = FocusSession(minutes, time.monotonic())
        self.face.show_prop("🎯", f"{minutes}m", seconds=6)
        self.say_now(f"Focus time: {minutes} minutes. I'll keep an eye on your phone.", gesture="nod")
        threading.Thread(target=self._focus_loop, args=(session,), daemon=True).start()

    def _focus_loop(self, session, every=1.5):
        while self.focus is session:
            try:
                seen = False
                if not self.talking:
                    if self.things is None:
                        from .objects import ObjectFinder
                        self.things = ObjectFinder()
                    with self.things_lock:                # phones score low (small, tilted): 2 of 3 looks keeps it honest
                        phones = [t["score"] for t in self.things.find(self.camera.frame(), sure=self.phone_sure)
                                  if t["label"] == "phone"]
                    seen = bool(phones)
                    if phones and time.monotonic() - getattr(self, "_phone_logged", 0) > 5:
                        self._phone_logged = time.monotonic()
                        print(f"   (focus: phone {max(phones):.0%} sure)", flush=True)
                result = session.look(time.monotonic(), seen)
                if result == "done":
                    self.focus = None
                    self.say_now(session.summary(), face="happy" if session.nudges == 0 else "unimpressed")
                    return
                if result:
                    print(f"   (focus: phone spotted, nudge {session.nudges})", flush=True)
                    self.say_now(result, face="unimpressed", gesture="shake")
            except Exception as e:                       # never let it stop her listening
                print(f"   ! focus: {e}", flush=True)
                time.sleep(5)
            time.sleep(every)

    def watch_studio(self, every=0.5, status_every=3.0):
        """Runs in a background thread: tells the brain how she is, and does what the Studio asks."""
        from .ha_sensors import Readings
        readings = Readings(self.status)
        last_status, last_full, watched = 0.0, 0.0, False
        while True:
            try:
                now = time.monotonic()
                # Every 3 s normally; every half second, with the sound meter, while someone has the
                # Live tab open (the brain says so in its answer).
                if now - last_status > (every if watched else status_every):
                    last_status = now
                    if now - last_full > status_every:
                        last_full, status = now, self.live_status(readings)
                    else:
                        status = {}
                    if watched:
                        status["levels"] = self.mic.recent()
                    watched = self.brain.post_status(status) == "watched"
                for c in self.brain.commands():
                    self.do_command(c)
            except Exception as e:                       # the Studio must never stop her listening
                print(f"   ! studio: {e}", flush=True)
                time.sleep(5)
            time.sleep(every)

    def load_acks(self, phrases, sleepy=False):
        """Ask the brain to say each reply once, and keep the audio ready for later."""
        acks = [audio for audio in (self.brain.speak(p) for p in phrases if p.strip()) if audio]
        if sleepy:
            self.sleepy_phrases, self.sleepy_acks = list(phrases), acks
        else:
            self.ack_phrases, self.acks = list(phrases), acks
        return len(acks)

    def just_woke(self):
        """Was she dozing a moment ago? (Her face knows: see "groggy" in animate.py.)"""
        face = self.face
        clock = getattr(face, "clock", None)
        if clock is None:
            return False
        if getattr(face, "dozing", False):
            return True
        woke = getattr(face, "woke_at", None)
        return woke is not None and clock() - woke < 1.5

    def apply_settings(self, data):
        """Use the settings saved in the Studio's Body tab. Until you've saved some there,
        bolt.env's values are kept, so nothing changes by surprise."""
        if not data or not data.get("custom"):
            return False
        s = data["current"]
        if hasattr(self.speaker, "volume"):
            self.speaker.volume = s["volume"] / 100
        self.face.sleep_after = s["sleep_after_minutes"] * 60
        self.face.screen_off_after = s.get("screen_off_minutes", 0) * 60
        self.wake.threshold = s["wake_threshold"]
        self.wake.frames_needed = int(s.get("wake_frames", 1))
        self.listen_seconds = s["listen_seconds"]
        self.follow_up_seconds = s.get("follow_up_seconds", 5)
        self.interrupt_sure = s.get("interrupt_threshold", INTERRUPT_SURE)
        self.picture_seconds = s.get("picture_seconds", 20)
        if self.touch:                                         # the touch screen's timings
            self.touch.gestures.debounce = s.get("touch_min_ms", 40) / 1000
            self.touch.gestures.hold_off = float(s.get("touch_hold_seconds", 5))
        self.camera_wakes = s.get("camera_wakes", "on") == "on"
        self.recognise = s.get("recognise_faces", "on") == "on"
        self.echo_on = s.get("echo_cancel", "on") == "on"
        self.follow = s.get("head_follow", "on") == "on"
        if self.head:                                          # the moving head (head.py)
            self.head.enabled = s.get("head_moves", "on") == "on"
            self.head.idle_moves = s.get("head_idle", "on") == "on"
            self.head.size = max(0.25, min(1.5, s.get("head_size", 100) / 100))
            for k in self.head.switches:
                self.head.switches[k] = s.get("head_" + k, "on") == "on"
        self.motion.sensitivity = s.get("motion_sensitivity", 5)
        self.mic.gain = s.get("mic_gain", 100) / 100
        self.speech_sensitivity = s.get("speech_sensitivity", 5)
        self.phone_sure = phone_sure(s.get("phone_sensitivity", 7))
        view = (s.get("camera_zoom", 1), s.get("camera_brightness", 0), s.get("camera_focus", "auto"))
        if self.camera and hasattr(self.camera, "set_view") and view != getattr(self, "camera_view", None):
            try:
                self.camera.set_view(*view)
                self.camera_view = view
            except Exception as e:                     # an odd camera must never stop her settings
                print(f"   ! camera settings: {e}", flush=True)
        self.face.hat_mode = s.get("christmas_hat", "off")
        self.face.sleep_screen = s.get("sleep_screen", "both")
        self.face.night = ((s.get("quiet_from", 23), s.get("quiet_until", 7), s.get("night_brightness", 25) / 100)
                           if s.get("night_dim", "on") == "on" else None)
        quiet = (s.get("quiet_from", 23), s.get("quiet_until", 7)) if s.get("move_quiet", "on") == "on" else (0, 0)
        if self.move and self.move.set(                        # the move reminder (move.py)
                enabled=s.get("move_reminder", "on") == "on", sit_minutes=s.get("move_sit_minutes", 45),
                break_minutes=s.get("move_break_minutes", 2), snooze_minutes=s.get("move_snooze_minutes", 10),
                repeat_minutes=s.get("move_repeat_minutes", 10), quiet=quiet):
            m = self.move
            print(f"   (move: settings: {'on' if m.enabled else 'off'}, {m.sit / 60:g} min sitting, {m.brk / 60:g} min "
                  f"break, snooze {m.snooze_minutes:g}, ask again {m.repeat / 60:g}, quiet {m.quiet})", flush=True)
        self.face.clock_hours = s.get("clock_format", "24")   # 🎅 on, off or auto (the face checks the date)
        if s["replies"] != self.ack_phrases:
            print(f"   ({self.load_acks(s['replies'])} wake-word replies ready)", flush=True)
        if s.get("sleepy_replies") is not None and s["sleepy_replies"] != self.sleepy_phrases:
            print(f"   ({self.load_acks(s['sleepy_replies'], sleepy=True)} sleepy replies ready)", flush=True)
        return True

    def check_settings(self, last):
        """One check of the Studio: the Body tab's settings and the Face tab's design.
        Returns the settings seen, for next time."""
        data = self.brain.body_settings()
        if data and data != last:
            if self.apply_settings(data):
                s = data["current"]
                print(f"   (settings: volume {s['volume']}%, sleep after {s['sleep_after_minutes']} min, "
                      f"wake {s['wake_threshold']} x{s.get('wake_frames', 1)}, listen {s['listen_seconds']} s, "
                      f"screen off after {s.get('screen_off_minutes', 0) or 'never'})", flush=True)
            last = data
        # A face design saved in the Studio reaches the screen without a restart (and if the
        # brain wasn't reachable when the Pi started, the saved design arrives now).
        if hasattr(self.face, "config") and hasattr(self.brain, "face_design"):
            design = self.brain.face_design()
            if design and design != self.face.config and "expressions" in design:
                self.face.config = design
                print("   (new face design from the Studio)", flush=True)
        return last

    def watch_settings(self, every=30):
        """Runs in a background thread: checks the Studio every 30 seconds."""
        last = None
        while True:
            try:
                last = self.check_settings(last)
            except Exception as e:  # one bad update must never stop later ones arriving
                print(f"   ! settings: {e}", flush=True)
            time.sleep(every)

    def acknowledge(self, sleepy=False):
        """Answer the wake word: a spoken reply (never the same one twice running), or a soft chime.
        Woken from a doze, a sleepy one ("Hmm? Oh... yes?"), if there are any."""
        acks = self.sleepy_acks if sleepy and self.sleepy_acks else self.acks
        choices = [a for a in acks if a is not self.last_ack] or acks
        if choices:
            self.last_ack = random.choice(choices)
            self.play(self.last_ack)
        else:
            self.speaker.play(chime())

    def speech_level(self):
        """How loud a frame must be to count as someone talking, in this room."""
        # Studio: "hears quieter voices" 1..10 (5 = as she came): each step either way is a fifth louder or quieter
        factor = 2 ** ((5 - getattr(self, "speech_sensitivity", 5)) / 4)
        return max(QUIETEST_SPEECH * factor, self.background * SPEECH_OVER_BACKGROUND * factor)

    def hear_background(self, frame):
        """While waiting: slowly learn how loud the room is. Loud moments (talking, a
        door banging) are ignored, so they don't make Bolt think the room is noisy."""
        level = loudness(frame)
        if level < self.background * 2:
            self.background += (level - self.background) * 0.02

    def mood(self, state, detail=""):
        """Print what Bolt is doing, and show it on the face."""
        show(state, detail)
        self.face.set_state(FACE_FOR.get(state, state))

    def play(self, audio):
        """Play audio, with the mouth moving along to it. Returns False if someone
        said the wake word to interrupt (the sound stops straight away)."""
        self.playing = True
        try:
            return self._play(audio)
        finally:
            self.playing = False

    def _play(self, audio):
        self.face.say(audio)
        if not hasattr(self.speaker, "start"):         # e.g. saving to files when testing
            self.speaker.play(audio)
            return True
        # LESSON: listening while talking. Instead of just waiting for the sound to end,
        # keep feeding the microphone to the wake word, and stop if it hears its name.
        self.speaker.start(audio)
        self.touched.clear()
        best = 0.0                                      # the closest anyone came to "Hey Riley"
        cancelling = self.echo_on and hasattr(self.mic, "count") and getattr(self.speaker, "last", None)
        if cancelling:
            self.echo.begin(*self.speaker.last, self.mic.count)
        try:
            while self.speaker.busy():
                frame = self.mic.read()
                if cancelling:
                    try:
                        frame = self.echo.clean(frame, self.mic.position)
                    except Exception as e:              # never let it stop her listening
                        print(f"   ! echo cancelling: {e}", flush=True)
                        cancelling = False
                heard = self.interrupt_heard(frame)
                best = max(best, getattr(self.wake, "last_score", 0.0))
                if heard or self.touched.is_set():      # "Hey Riley" or a tap
                    self.interrupted_by = "wake" if heard else "tap"
                    self.touched.clear()
                    self.speaker.stop()
                    self.face.say(b"")                  # close the mouth
                    print(f"   (interrupted: {'by a tap' if not heard else f'Hey Riley scored {best:.2f}'})", flush=True)
                    return False
            return True
        finally:
            # LESSON: measure before you tune. If you tried to interrupt and she carried on,
            # this line says how close you got, so you know where to set the Studio slider.
            if best >= 0.3:
                print(f"   (while talking: best 'Hey Riley' score {best:.2f}, needs {self.interrupt_sure:.2f}"
                      f" {INTERRUPT_IN_A_ROW} checks in a row)", flush=True)
            if cancelling:
                quieter = self.echo.report()
                if quieter is not None:
                    print(f"   (echo cancelling: her voice {quieter:.0f} dB quieter at the mic)", flush=True)
                self.echo.started_at = None

    def interrupt_heard(self, frame):
        """The wake word, but stricter: her own voice is coming out of the speaker."""
        wake = self.wake
        normal = (wake.threshold, getattr(wake, "frames_needed", 1))
        wake.threshold = self.interrupt_sure
        wake.frames_needed = max(normal[1], INTERRUPT_IN_A_ROW)
        try:
            return wake.heard(frame)
        finally:
            wake.threshold, wake.frames_needed = normal

    # ---------------------------------------------- one conversation turn

    def converse(self):
        """One chat: listen, think, answer. If the answer ends with a question, keep
        listening for the reply (no need to say the wake word again)."""
        sleepy = self.just_woke()            # look before her face changes to "listening"
        self.talking = True
        try:
            self._converse(sleepy)
        finally:
            self.talking = False

    def _converse(self, sleepy=False, greet=True, wait=None, stop=None):
        """greet=False: she's just asked you something herself (a move reminder), so no "Yes?":
        a soft chime and she listens. stop: see one_turn. Returns how the last turn ended."""
        if greet:
            self.mood("listening", "(go ahead, I'm listening)" + (" (sleepily)" if sleepy else ""))
            self.acknowledge(sleepy)
        else:
            self.mood("listening", "(waiting for your answer)")
            self.speaker.play(chime((660,), ms=90, volume=0.06))
        wait = wait or self.listen_seconds
        outcome = None
        for _ in range(MAX_FOLLOW_UPS + 1):
            outcome = self.one_turn(wait, stop=stop)
            stop = None                                # only the first answer can be a tap
            if outcome == "interrupted":               # "Hey Riley!" while she was talking
                self.wake.reset()
                self.mood("listening", "(go ahead, I'm listening)")
                self.acknowledge()
                wait = self.listen_seconds
                continue
            if outcome != "question" or self.follow_up_seconds <= 0:
                break
            # LESSON: she asked you something, so she listens for the answer. Her face
            # says "listening" and a very soft chime says "your turn".
            self.mood("listening", "(waiting for your answer)")
            self.speaker.play(chime((660,), ms=90, volume=0.06))
            wait = self.follow_up_seconds
        self.after_speaking()
        return outcome

    def one_turn(self, wait_seconds, stop=None):
        """Record you, send it to the brain, speak the reply.
        Returns "question" (she asked you something), "done", "nothing", "interrupted", or "stopped"
        (stop() said True before you started talking: a tap or the button)."""
        # LESSON: the mic kept listening while Bolt said "Yes?" (or asked its question), so
        # its queue is full of Bolt's OWN VOICE. If we recorded that, Bolt would think you'd
        # started talking. So: wait a moment for the echo to die away, then throw it all out.
        time.sleep(BEEP_ECHO_SECONDS)
        self.mic.flush()
        needs = self.speech_level()
        stats = {}
        recording = record_until_quiet(self.mic, min_level=needs, stats=stats, wait_seconds=wait_seconds, stop=stop)
        if recording is None and stats.get("stopped"):
            return "stopped"
        if recording is None:
            self.mood("sleeping", f"(didn't hear anything: loudest sound {stats.get('loudest', 0):.0f}, "
                                  f"talking needs {needs:.0f}, background {self.background:.0f})")
            return "nothing"

        self.mood("thinking")
        # Talk while thinking: each sentence is played as soon as it arrives.
        spoke, last = False, ""
        reply_face = "speaking"                         # her face while she answers (see stage.py)
        stream = self.brain.voice_stream(recording)
        for event in stream:
            if event[0] == "heard":
                print(f"   you said: {event[1]}")
                if self.move_heard(event[1]):           # "I moved" / "later", to a move reminder
                    stream.close()                      # the brain needn't answer: she has
                    return "done"
            elif event[0] == "mood":
                reply_face = event[1] or "speaking"
                if spoke:                               # a change of mood part-way through
                    self.face.set_state(reply_face)
            elif event[0] == "gesture":
                print(f"   head:     {event[1]}")
                if getattr(self, "head", None):
                    self.head.gesture(event[1])           # a "no" shake or a "yes" nod (head.py)
            elif event[0] == "show":
                print(f"   showing:  {event[1]} {event[2]}")
                self.face.show_prop(event[1], event[2])
            elif event[0] == "say":
                print(f"   Bolt:     {event[1]}")
                last = event[1]
                if event[2]:
                    if not spoke:
                        self.mood("speaking")
                        if reply_face != "speaking":
                            self.face.set_state(reply_face)
                    spoke = True
                    if not self.play(event[2]):
                        stream.close()                  # stop listening to the rest of the reply
                        return "interrupted"
            elif event[0] == "error":
                print(f"   ! {event[1]}")
            elif event[0] == "done" and event[1]:
                print("   took: " + " · ".join(f"{k} {v}s" for k, v in event[1].items()))
        if not spoke:
            self.mood("confused")
            self.speaker.play(chime((440, 330)))  # falling notes = something went wrong
            return "nothing"
        return "question" if last.rstrip().rstrip('"\')').endswith("?") else "done"

    def announce(self, item):
        """Say a reminder or Home Assistant message (item: the text, or {"text", "picture"})."""
        text = item["text"] if isinstance(item, dict) else item
        # LESSON: an announcement doesn't mean anyone's in the room (a "motion spotted" at 3am!),
        # so afterwards her screen's countdown carries on from where it was, instead of starting
        # again. (A picture keeps the screen on while it shows.)
        quiet_since = getattr(self.face, "awake_since", None)
        if isinstance(item, dict) and item.get("picture"):
            data = self.brain.picture(item["picture"])
            if data:
                try:
                    self.face.show_picture(data, self.picture_seconds)
                    print("   (showing a picture from Home Assistant)", flush=True)
                except Exception as e:   # a broken picture must never stop her saying the message
                    print(f"   ! picture: {e}", flush=True)
        show = item.get("show") if isinstance(item, dict) else None
        if isinstance(show, list) and len(show) == 2:
            self.face.show_prop(str(show[0])[:16], str(show[1])[:8])    # e.g. the weather in a morning brief
        self.mood("speaking", f"(saying) {text}")
        if getattr(self, "head", None):
            self.head.gesture("lookaround")             # "excuse me!": a lift and a look about (head.py)
        self.speaker.play(chime((523, 659, 784)))  # a little rising tune: a reminder
        audio = self.brain.speak(text)
        if audio and not self.play(audio):
            self.converse()                             # interrupted: listen instead (someone IS here)
            return
        self.after_speaking()
        if quiet_since is not None:
            self.face.awake_since = quiet_since

    def after_speaking(self):
        # The mic heard Bolt's own voice while it talked. Throw that away, or
        # Bolt might wake itself up!
        self.mic.flush()
        self.wake.reset()
        self.touched.clear()      # a tap while she was busy doesn't start another chat
        self.mood("sleeping")

    # ------------------------------------------------- the reminder checker

    def check_reminders(self, place):
        """One check for new reminders and announcements. `place` remembers where we got to:
        {"boot": the brain's boot code, "seen": the newest number we've had}."""
        answer = self.brain.notifications(place.get("seen") or 0)
        if answer is None:
            return                                      # couldn't ask: try again next time
        self.face.set_timers(answer.get("timers", []))   # the line round her screen
        self.face.weather = answer.get("weather")         # for her sleep screen
        if place.get("boot") is None:
            # The first answer: skip anything from before Riley's body started.
            place["boot"] = answer["boot"]
            place["seen"] = max((n["id"] for n in answer["items"]), default=0)
            return
        if answer["boot"] != place["boot"]:
            # The brain restarted, so its numbers began again at 1. Everything it has now
            # happened since the restart, so it's all new to us.
            place["boot"], place["seen"] = answer["boot"], 0
            answer = self.brain.notifications(0)
            if answer is None:
                return
        for n in answer["items"]:
            if n["id"] > place["seen"]:
                place["seen"] = n["id"]
                if n.get("quiet"):                          # quiet hours: it's on the chat page, not said
                    print(f"   (quiet hours, not said: {n['text']})", flush=True)
                    continue
                extras = {k: n[k] for k in ("picture", "show") if n.get(k)}
                self.announcements.append({"text": n["text"], **extras} if extras else n["text"])

    def watch_for_reminders(self, every=3):
        """Runs in a background THREAD: asks the brain for new reminders."""
        place = {}
        while True:
            try:
                self.check_reminders(place)
            except Exception as e:  # a hiccup must never stop reminders for good
                print(f"   ! reminders: {e}", flush=True)
            time.sleep(every)

    # ------------------------------------------------------- the main loop

    def run(self):
        self.mood("sleeping", "(say the wake word, or press the button)")
        best, best_until = 0.0, 0
        while True:
            frame = self.mic.read()
            self.hear_background(frame)
            if self.announcements:
                self.announce(self.announcements.pop(0))
            elif self.move_due:
                self.move_due = False
                self.nudge_to_move()
            elif self.wake.heard(frame):
                print(f"   (wake word score {self.wake.last_score:.2f}, {getattr(self.wake, 'in_a_row', 1)} in a row)", flush=True)
                self.wake.reset()
                best = 0.0
                self.converse()
            elif self.button_pressed.is_set() or self.touched.is_set():
                self.button_pressed.clear()
                self.touched.clear()
                if self.turning_off:
                    pass
                elif self.move and self.move.enabled and self.move.waiting_for_answer(time.monotonic(), window=MOVE_TAP_SECONDS):
                    self.talking = True                 # a tap just after a move reminder = "I moved"
                    try:
                        self.move_answer("moved", how="a tap")
                    finally:
                        self.talking = False
                    self.after_speaking()
                else:
                    print("   (woken by a touch or the button)", flush=True)
                    self.converse()
            else:
                # LESSON: tuning the threshold. A "near miss" is a score at least
                # half the threshold that didn't make it. Seeing them tells you
                # whether to LOWER the threshold (your real tries score 0.3-0.4) or
                # leave it (only random noises get near). We print the best score
                # of each near miss once it's over, so one word gives one line.
                threshold = getattr(self.wake, "threshold", 1.0)
                score = self.wake.last_score
                if score >= threshold / 2:
                    best, best_until = max(best, score), NEAR_MISS_FRAMES
                elif best:
                    best_until -= 1
                    if best_until <= 0:
                        print(f"   (nearly woke: score {best:.2f}, needs {threshold:.2f})", flush=True)
                        best = 0.0


def bearing(box, width, pan_now, hfov=66.0, flip=False):
    """The pan angle (degrees) that would face the middle of this face box. Her pan + is HER left,
    which is the LEFT of the camera's picture (it sees what she sees), so a face left of the middle
    means turn more to + . flip=True for a camera that's mounted mirrored."""
    off_centre = (box[0] + box[2] / 2) / width - 0.5        # -0.5 (left edge) .. 0.5 (right edge)
    turn = -off_centre * hfov
    return pan_now + (-turn if flip else turn)


def main():
    parser = argparse.ArgumentParser(description="Bolt's body")
    parser.add_argument("--mic-file", help="test with a WAV file instead of a microphone")
    parser.add_argument("--speaker-folder", help="save Bolt's speech to this folder instead of playing it")
    args = parser.parse_args()

    brain = BrainLink(os.environ.get("BRAIN_URL", "https://localhost:8770"), os.environ.get("BOLT_KEY", ""),
                      os.environ.get("BOLT_CA", ""))
    if not brain.is_awake():
        print(f"! Can't reach Bolt's brain at {brain.url}. Check BRAIN_URL (it should start https://),"
              " BOLT_CA, and that the mini PC is on.")
    elif not brain.key_works():
        print("! The brain refused our key. Put the key from `docker exec bolt python -m robot_friend.security show-key`"
              " into BOLT_KEY in bolt.env.")

    from .wake import WakeWord
    wake = WakeWord(os.environ.get("WAKE_MODEL", "hey_jarvis"), float(os.environ.get("WAKE_THRESHOLD", "0.5")))
    mic = FileMicrophone(args.mic_file) if args.mic_file else Microphone(os.environ.get("MIC_DEVICE") or None)
    speaker = FileSpeaker(args.speaker_folder) if args.speaker_folder else Speaker(os.environ.get("SPEAKER_DEVICE") or None)

    from .animate import make_face
    face = make_face(brain.url, os.environ.get("BOLT_CA") or None)   # the animated face, if a screen is connected
    body = Body(brain, mic, speaker, wake, button_pin=os.environ.get("BUTTON_PIN") or None, face=face)
    from .head import make_head
    head = make_head(face) if face.__class__.__name__ != "NoFace" else None   # the head watches the face
    body.head = head
    from .touch import make_touch
    body.touch = make_touch(body.on_touch)                           # the touch screen, if TOUCH_IRQ_PIN is set
    from .camera import make_camera
    body.camera = make_camera()                                       # the camera, if one is connected
    try:
        import cv2
        cv2.setNumThreads(2)       # OpenCV may use 2 of the Pi's 4 cores: the others stay free for listening
    except ImportError:
        pass
    if body.camera:
        from .faces import FaceBook, make_recogniser
        body.face_people = FaceBook().people                           # faces taught with `faces enroll`
        body.faces = make_recogniser()
        if body.faces:
            print(f"   (recognises {len(body.face_people)} face(s): {', '.join(body.face_people)})", flush=True)
        print("   (camera ready: looks when asked, wakes when it sees someone)", flush=True)
        from .move import from_env as move_reminder
        body.move = m = move_reminder()
        if m:
            print(f"   (move: reminder {'on' if m.enabled else 'off'}: {m.sit / 60:g} min sitting -> a nudge, {m.brk / 60:g} min away = a break,"
                  f" watching {m.person or 'anyone'}, quiet {m.quiet[0]}:00-{m.quiet[1]}:00)", flush=True)
        threading.Thread(target=body.watch_camera, daemon=True).start()
    if body.touch:
        print("   (touch screen ready: tap to talk, hold to turn off)", flush=True)
    threading.Thread(target=body.watch_for_reminders, daemon=True).start()
    # Record the wake-word replies in the background, so Bolt starts listening straight away
    phrases = os.environ.get("ACK_PHRASES", ACK_PHRASES).split("|")
    body.ack_phrases = phrases
    sleepy = os.environ.get("SLEEPY_ACK_PHRASES", SLEEPY_ACK_PHRASES).split("|")
    body.ack_phrases, body.sleepy_phrases = phrases, sleepy
    def record_replies():
        print(f"   ({body.load_acks(phrases)} wake-word replies ready)", flush=True)
        print(f"   ({body.load_acks(sleepy, sleepy=True)} sleepy replies ready)", flush=True)
    threading.Thread(target=record_replies, daemon=True).start()
    threading.Thread(target=body.watch_settings, daemon=True).start()
    threading.Thread(target=body.watch_studio, daemon=True).start()     # the Studio's live tab   # the Studio's Body tab
    from .ha_sensors import start as start_sensors
    sensors = start_sensors(body.status, minutes_sitting=body.minutes_sitting if body.move else None)
    from .power import start as watch_power
    if watch_power(face, head, sensors):
        print("   (watching the power: a dip shows ⚡ and goes in the log)", flush=True)
    if sensors:                                    # MQTT_HOST in bolt.env
        print("   (reporting to Home Assistant over MQTT every 30 s)", flush=True)
    # LESSON: "sudo systemctl stop bolt-body" (or shutting down) sends a SIGTERM signal: "please
    # finish". Normally Python just stops dead. Turning it into SystemExit means the `finally`
    # below runs first, and switches the screen off.
    signal.signal(signal.SIGTERM, lambda signum, frame: (_ for _ in ()).throw(SystemExit(0)))
    try:
        body.run()
    except (EOFError, KeyboardInterrupt):
        print("Bye!")
    finally:
        print("   (stopping: head to the middle, screen off)", flush=True)
        if head:
            head.park()
        body.face.blank()


if __name__ == "__main__":
    main()
