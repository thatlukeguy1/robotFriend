"""
Riley's head moving with her moods: the neck's two servos follow her face.

LESSON: one source of truth
===========================
The face (animate.py) already knows everything that matters: her mood, whether she's dozing,
where her eyes are glancing, and how loud her voice is right now. So the head doesn't get told
anything separately: it WATCHES the face, 25 times a second, and works out a pose from it. Every
mood the face can show gets a head movement without touching any of the code that sets moods.

LESSON: the eyes lead, the head follows
=======================================
When she glances, her eyes move first and the head follows a moment later, only part of the way.
That's how real heads move, and it saves the servos a lot of work: lots of little eye movements,
a few small head movements.

LESSON: being gentle with servos
================================
* Every move is eased (fast in the middle, slow at the ends) and speed-limited, so a mood change
  never yanks the head across, and the current never spikes.
* Commands only go to the board when the angle changes by more than a fraction of a degree, so a
  head that's still sends nothing.
* Pan (turning) is let go once she's been still for a few seconds: the bearing holds the head, so
  the servo stops buzzing and warming up. Tilt keeps holding, or the head would droop.
* Everything passes through servos.Neck, which keeps every angle inside what the printed neck
  allows. No mood, setting or bug can drive the head into the yoke.

LESSON: looking round for you
=============================
The camera only sees about 66 degrees, so if you call her from the side she can't see you. Once
you've spoken and no face is in view, she sweeps her head slowly one way, then the other, then back
to the middle (a sine wave: slow at the ends, so the camera gets a good look there). The moment
the camera finds a face, the sweep stops and the normal following takes over. After a couple of
sweeps with nobody found she gives up, goes back to the middle, and the pan servo goes limp as
usual. She won't start again for a while, so she doesn't spend a whole conversation searching.
She never sweeps while she's listening to you: servos whirr, and the mic would hear that instead
of your words (main.py's follow_speaker stops the sweep whenever she listens).

Angles are degrees from the middle. tilt + = face up. pan + = whichever way SERVO_PAN_REVERSE
makes it (see LEARN.md: set it so + turns her to HER left).
"""
import math
import os
import threading
import time

# mood: (pan, tilt, nod size, nod period in seconds). The neck can turn and nod, not lean sideways,
# so "puzzled" and "thinking" use a turn plus a nod instead of a sideways tilt.
POSES = {
    "idle":        (0, 0, 0.0, 0),
    "listening":   (0, 4, 4.0, 2.6),     # looks up a little, tiny slow nods: "I'm following"
    "thinking":    (14, 8, 0.0, 0),      # up and away: the "hmm" look
    "speaking":    (0, 2, 0.0, 0),       # plus bobs from her voice (see target())
    "happy":       (0, 5, 0.0, 0),
    "confused":    (-10, -4, 0.0, 0),    # a puzzled look down and aside
    "sad":         (0, -10, 0.0, 0),
    "surprised":   (0, 9, 0.0, 0),
    "sarcastic":   (8, 3, 0.0, 0),
    "unimpressed": (-6, -3, 0.0, 0),
    "annoyed":     (-10, -2, 0.0, 0),
    "eyeroll":     (0, 6, 0.0, 0),
    "sleeping":    (0, -18, 0.0, 0),     # the head sinks forward
}
# one-off movements when a mood starts: [(seconds, extra tilt)], played on top of the pose
GESTURES = {
    "happy": [(0.0, 0), (0.15, 5), (0.3, 0), (0.45, 5), (0.6, 0)],        # a quick double bob
    "surprised": [(0.0, 0), (0.12, 5), (0.5, 0)],                         # a little jump back
    "listening": [(0.0, 0), (0.2, 5), (0.6, 0)],                          # "yes?" lift
}
# a gesture Claude asks for ([shake] / [nod]): which servo, how far each way, swings, seconds for the lot
MOTIONS = {"shake": ("pan", 12.0, 2, 1.3), "nod": ("tilt", 6.0, 2, 1.0)}
# longer gestures as keyframes: (seconds, extra pan, extra tilt), eased between
KEYFRAMES = {
    # a reminder or message: "excuse me!" A lift, a look one way then the other, then back to you
    "lookaround": [(0.0, 0, 0), (0.4, 0, 7), (1.1, -20, 7), (1.9, 20, 7), (2.6, 0, 4), (3.0, 0, 0)],
    # the Studio's Dance button: a sway to each side on the beat, bobbing, then a big finish
    "dance": [(0.0, 0, 0), (0.4, 18, 6), (0.8, 18, -2), (1.2, -18, 6), (1.6, -18, -2), (2.0, 18, 6), (2.4, 18, -2),
              (2.8, -18, 6), (3.2, -18, -2), (3.6, 0, 8), (3.9, 0, -4), (4.2, 0, 8), (4.5, 0, -4),
              (5.1, 30, 4), (5.9, -30, 4), (6.6, 0, 10), (7.2, 0, 0)],
}
FOLLOW_EYES = 0.4        # how much of an eye glance the head follows...
FOLLOW_LAG = 0.35        # ...this many seconds later
GLANCE_DEGREES = 30      # an eye glance all the way to the side = this many degrees of head turn
VOICE_BOB = 4.0          # degrees of nod at her loudest
SPEED = {"pan": 70.0, "tilt": 45.0}          # degrees a second, at most
SLEEP_SPEED = 6.0        # sinking off to sleep: about 3 s for the whole way down
DEADBAND = 0.4           # don't bother the board with changes smaller than this
RELEASE_PAN_AFTER = 3.0  # seconds still before pan goes limp
RATE = 25                # updates a second
FOLLOW_HOLD = 8.0        # after losing sight of you, keep facing where you were this long
FOLLOW_STEADY = 3.0      # ignore changes smaller than this (degrees): no hunting from side to side
# Looking round for you (see search()): how far each way, how fast, how many tries, and how long
# to wait before trying again after giving up. bolt.env can change them (HEAD_SEARCH_...).
SEARCH_RANGE = 60.0      # degrees each way. With a 66 degree camera that sees about 93 degrees each side
SEARCH_SPEED = 30.0      # degrees a second (roughly): slow enough for the camera to spot a face
SEARCH_PASSES = 2        # left-right-back sweeps before she gives up
SEARCH_REST = 30.0       # after giving up, don't start again for this long


def _env_number(name, default, low, high):
    try:
        return max(low, min(high, float(os.environ.get(name, default))))
    except ValueError:
        return default


class HeadMover:
    def __init__(self, neck, face, size=1.0, clock=time.monotonic):
        self.neck, self.face, self.size, self.clock = neck, face, size, clock
        self.angle = {"pan": 0.0, "tilt": 0.0}          # where we've told the servos to be
        self.sent = {"pan": None, "tilt": None}
        self.mood, self.mood_since = None, clock()
        self.eye_history = []                            # [(time, eye x)] for following a moment later
        self.still_since = clock()
        self.pan_released = False
        self.enabled = True
        self.idle_moves = True                           # Studio: glancing about while idle
        # Studio's Movement tab: each kind of movement on or off
        self.switches = {k: True for k in ("sleep", "listen", "think", "talk", "moods", "gestures", "lookaround")}
        self.motion = None                               # (name, started) of a shake or nod in progress
        self.manual = None                               # (pan, tilt, until) from the Studio's sliders
        self.rest_until = 0.0                            # after a power dip: hold still until then (power.py)
        self.person = None                               # (pan towards them, when last seen)
        self.searching = None                            # when a sweep for you started (see search())
        self.gave_up_at = -1e9                           # when the last sweep found nobody
        self.search_range = _env_number("HEAD_SEARCH_RANGE", SEARCH_RANGE, 10, 90)
        self.search_speed = _env_number("HEAD_SEARCH_SPEED", SEARCH_SPEED, 5, 60)
        self.search_passes = _env_number("HEAD_SEARCH_PASSES", SEARCH_PASSES, 1, 5)
        self._stop = threading.Event()
        self._thread = None

    def gesture(self, name):
        """Shake "no" or nod "yes" (from a [shake] / [nod] in her reply), on top of her pose."""
        allowed = (True if name == "dance" else          # asked for by name in the Studio: always
                   self.switches["lookaround"] if name == "lookaround" else self.switches["gestures"])
        if (name in MOTIONS or name in KEYFRAMES) and allowed:
            self.motion = (name, self.clock())

    def hold(self, pan, tilt, seconds=20.0):
        """Point her head here (the Studio's sliders), then go back to her moods after a while."""
        self.manual = (float(pan), float(tilt), self.clock() + seconds)

    def look_at(self, pan):
        """The camera found someone at this pan angle (degrees, the same as the neck's): face them.
        Small changes are ignored, and bigger ones only go half way each time, so her head settles
        on you instead of chasing every little movement (or its own, as the camera turns with it)."""
        from .servos import LIMITS
        pan = max(-LIMITS["pan"], min(LIMITS["pan"], pan))
        now = self.clock()
        if self.person and now - self.person[1] < FOLLOW_HOLD:
            old = self.person[0]
            if abs(pan - old) < FOLLOW_STEADY:
                self.person = (old, now)
                return
            pan = old + (pan - old) * 0.5
        self.person = (pan, now)
        self.searching = None                            # found you: stop looking round

    def search(self):
        """The camera can't see anyone: start sweeping left and right to find you. Does nothing if
        she's already sweeping, still facing where she last saw you, or gave up a moment ago."""
        now = self.clock()
        if self.searching is not None or self.current_mood() == "sleeping":
            return False
        if self.person and now - self.person[1] < FOLLOW_HOLD:
            return False
        if now - self.gave_up_at < SEARCH_REST:
            return False
        self.searching = now
        return True

    def stop_search(self):
        """The conversation's over: stop looking (without counting it as giving up)."""
        self.searching = None

    def sweep(self, t):
        """How far round the sweep is at time t: 0, out to one side, across to the other, back to
        0, once per pass. None once the passes are done (and she's given up)."""
        once = 4 * self.search_range / self.search_speed     # seconds for one there-and-back
        since = t - self.searching
        if since >= once * self.search_passes:
            self.searching, self.gave_up_at = None, t
            return None
        return self.search_range * math.sin(since / once * 2 * math.pi)

    # ------------------------------------------------ what the head should be doing
    def current_mood(self):
        f = self.face
        return "sleeping" if getattr(f, "dozing", False) else getattr(f, "state", "idle")

    def eyes_x(self, t):
        """Where the eyes were looking FOLLOW_LAG seconds ago (-1 left .. 1 right)."""
        g = getattr(self.face, "glance", None) or {}
        self.eye_history.append((t, float(g.get("x", 0.0))))
        while len(self.eye_history) > 2 and self.eye_history[1][0] <= t - FOLLOW_LAG:
            self.eye_history.pop(0)
        return self.eye_history[0][1]

    def target(self, t):
        if self.manual and t < self.manual[2]:            # the Studio's sliders win, for a while
            return {"pan": self.manual[0], "tilt": self.manual[1]}
        self.manual = None
        mood = self.current_mood()
        if mood != self.mood:
            self.mood, self.mood_since = mood, t
        switch = {"sleeping": "sleep", "listening": "listen", "thinking": "think", "speaking": "talk",
                  "idle": None}.get(mood, "moods")
        posing = switch is None or self.switches.get(switch, True)
        pan, tilt, nod, period = POSES.get(mood, POSES["idle"]) if posing else POSES["idle"]
        since = t - self.mood_since
        if nod and period:
            tilt += nod * math.sin(since / period * 2 * math.pi)
        if mood == "speaking" and posing:             # bobs on the louder words
            tilt += VOICE_BOB * float(getattr(self.face, "mouth", 0.0) or 0.0)
        steps = GESTURES.get(mood) if posing else None
        if steps and since < steps[-1][0]:
            for (t0, a), (t1, b) in zip(steps, steps[1:]):
                if t0 <= since < t1:
                    k = (since - t0) / (t1 - t0)
                    tilt += a + (b - a) * (k * k * (3 - 2 * k))
                    break
        if mood != "sleeping" and (self.idle_moves or mood != "idle" or self.searching is not None):
            pan += self.eyes_x(t) * GLANCE_DEGREES * FOLLOW_EYES
            if self.person and t - self.person[1] < FOLLOW_HOLD:
                pan += self.person[0]                     # facing whoever she's talking to
            elif self.searching is not None:
                pan += self.sweep(t) or 0.0               # looking round for you
        if mood == "sleeping":
            self.searching = None
        pose = {"pan": pan, "tilt": tilt}
        if self.motion:
            name, started = self.motion
            since = t - started
            if name in KEYFRAMES:
                frames = KEYFRAMES[name]
                if since >= frames[-1][0]:
                    self.motion = None
                for (t0, p0, a0), (t1, p1, a1) in zip(frames, frames[1:]):
                    if t0 <= since < t1:
                        k = (since - t0) / (t1 - t0)
                        k = k * k * (3 - 2 * k)
                        pose["pan"] += p0 + (p1 - p0) * k
                        pose["tilt"] += a0 + (a1 - a0) * k
                        break
            else:
                axis, size, swings, seconds = MOTIONS[name]
                k = since / seconds
                if k >= 1:
                    self.motion = None
                else:   # swings that start and end gently (a sine, faded in and out)
                    pose[axis] += size * math.sin(k * swings * 2 * math.pi) * math.sin(k * math.pi)
        return {k: v * self.size for k, v in pose.items()}

    # ------------------------------------------------ moving there, gently
    def step(self, dt=1 / RATE):
        t = self.clock()
        resting = t < self.rest_until
        goal = self.target(t) if self.enabled and not resting else dict(self.angle if resting else {"pan": 0.0, "tilt": 0.0})
        sleeping = self.mood == "sleeping"
        quick = self.motion is not None                 # a shake or nod: follow it closely
        moved = False
        for name in ("pan", "tilt"):
            now = self.angle[name]
            gap = goal[name] - now
            limit = (SLEEP_SPEED if sleeping and name == "tilt" else SPEED[name]) * dt
            # ease: a fraction of the way each step (slow at the end), never faster than the limit
            change = max(-limit, min(limit, gap * (1 - math.exp(-dt * (25 if quick else 6)))))
            if abs(gap) < 0.05:
                change = gap
            self.angle[name] = now + change
            if self.sent[name] is None or abs(self.angle[name] - self.sent[name]) >= DEADBAND:
                self.neck.put(name, self.angle[name])
                self.sent[name] = self.angle[name]
                moved = True
                if name == "pan":
                    self.pan_released = False
        if moved:
            self.still_since = t
        elif not self.pan_released and t - self.still_since > RELEASE_PAN_AFTER:
            self.neck.board.release(self.neck.channel["pan"])
            self.pan_released = True        # sent stays put: the next REAL move (past the deadband) wakes it
        return moved

    # ------------------------------------------------ running in the background
    def start(self):
        self._thread = threading.Thread(target=self._run, name="head", daemon=True)
        self._thread.start()
        return self

    def _run(self):
        last_error = None
        while not self._stop.is_set():
            try:
                self.step()
            except Exception as e:                 # a servo glitch must never stop her listening
                if str(e) != last_error:
                    print(f"   ! head: {e}", flush=True)
                    last_error = str(e)
                time.sleep(1)
            self._stop.wait(1 / RATE)

    def park(self):
        """Riley's stopping: head back to the middle, slowly, then let both servos go."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        self.enabled = False
        try:
            for _ in range(int(RATE * 2)):
                if not self.step():
                    break
                time.sleep(1 / RATE)
            self.neck.release()
        except Exception as e:
            print(f"   ! head: {e}", flush=True)


class NoHead:
    def start(self): return self
    def park(self): pass


def make_head(face):
    """The moving head, if HEAD_MOVES is on and the servo board answers; otherwise NoHead."""
    if os.environ.get("HEAD_MOVES", "on").lower() in ("off", "0", "no"):
        return NoHead()
    try:
        from .servos import Neck
        neck = Neck()
    except Exception as e:
        print(f"   (no head movement: {e}. Set HEAD_MOVES=off in bolt.env to hide this.)", flush=True)
        return NoHead()
    size = max(0.0, min(1.5, float(os.environ.get("HEAD_MOVE_SIZE", "1"))))
    print(f"   (head moves with her moods, size {size:g})", flush=True)
    return HeadMover(neck, face, size).start()
