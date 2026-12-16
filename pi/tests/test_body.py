"""
Tests for Bolt's body, using pretend parts: no Pi, microphone or network needed.
Run from the pi/ folder:  python -m pytest
"""

import io
import struct
import wave

from bolt_body.audio import FRAME, beep, chime, loudness, record_until_quiet
from bolt_body.main import Body

QUIET = b"\0\0" * FRAME
LOUD = struct.pack(f"<{FRAME}h", *([3000, -3000] * (FRAME // 2)))


class PretendMic:
    def __init__(self, frames):
        self.frames, self.flushed = list(frames), 0
    def read(self):
        if not self.frames:
            raise EOFError
        return self.frames.pop(0)
    def flush(self):
        self.flushed += 1


class PretendSpeaker:
    def __init__(self):
        self.played = []
    def play(self, wav):
        self.played.append(wav)


class PretendWake:
    """Hears the wake word on the frames we choose."""
    def __init__(self, on_frames=()):
        self.on, self.n, self.last_score, self.resets = set(on_frames), 0, 0.0, 0
    def heard(self, frame):
        self.n += 1
        return self.n in self.on
    def reset(self):
        self.resets += 1


class PretendBrain:
    def __init__(self):
        self.sent, self.spoken = [], []
    def voice_stream(self, wav):
        self.sent.append(wav)
        yield ("heard", "hello")
        yield ("say", "Hi there!", b"REPLY-AUDIO")
        yield ("done", {"listening": 0.1})
    def speak(self, text):
        self.spoken.append(text)
        return b"REMINDER-AUDIO"
    def notifications(self, after):
        return {"boot": "b1", "items": []}
    def photo_wanted(self):
        return None
    def camera_wanted(self):                      # like BrainLink: built on photo_wanted in these fakes
        rid = self.photo_wanted()
        return (rid, "photo") if rid else (None, None)


def seconds(n):
    return int(n * 16000 / FRAME)


# ----------------------------------------------------------- audio helpers

def test_loudness():
    assert loudness(QUIET) == 0 and loudness(LOUD) == 3000


def test_beep_is_a_wav():
    with wave.open(io.BytesIO(beep()), "rb") as w:
        assert w.getframerate() == 16000 and w.getnframes() > 0


def test_records_until_you_stop_talking():
    mic = PretendMic([QUIET] * 5 + [LOUD] * seconds(2) + [QUIET] * seconds(3))
    wav = record_until_quiet(mic)
    with wave.open(io.BytesIO(wav), "rb") as w:
        assert 2.5 < w.getnframes() / 16000 < 3.5   # the talking + about 1 s of quiet
    assert len(mic.frames) > 0                       # it stopped before the end


def test_gives_up_if_you_say_nothing():
    assert record_until_quiet(PretendMic([QUIET] * seconds(10))) is None


# --------------------------------------------------------------- the body

def test_wake_word_starts_a_conversation():
    mic = PretendMic([QUIET] * 3 + [LOUD] * seconds(1) + [QUIET] * seconds(2))
    brain, speaker, wake = PretendBrain(), PretendSpeaker(), PretendWake(on_frames=[2])
    try:
        Body(brain, mic, speaker, wake).run()
    except EOFError:
        pass
    assert len(brain.sent) == 1                     # it sent the recording to the brain
    assert speaker.played[-1] == b"REPLY-AUDIO"      # and said the reply
    assert mic.flushed == 2 and wake.resets >= 1     # ignored its own beep, then its own voice


def test_reminders_are_announced():
    brain, speaker = PretendBrain(), PretendSpeaker()
    body = Body(brain, PretendMic([QUIET] * 3), speaker, PretendWake())
    body.announcements.append("Hey! Reminder: stretch")
    try:
        body.run()
    except EOFError:
        pass
    assert brain.spoken == ["Hey! Reminder: stretch"]
    assert speaker.played[-1] == b"REMINDER-AUDIO"


def test_button_starts_a_conversation():
    brain = PretendBrain()
    body = Body(brain, PretendMic([QUIET] * 2 + [LOUD] * seconds(1) + [QUIET] * seconds(2)), PretendSpeaker(), PretendWake())
    body.button_pressed.set()
    try:
        body.run()
    except EOFError:
        pass
    assert len(brain.sent) == 1


def test_brain_trouble_plays_falling_notes():
    class BrokenBrain(PretendBrain):
        def voice_stream(self, wav):
            yield ("error", "Can't reach Bolt's brain")
    speaker = PretendSpeaker()
    body = Body(BrokenBrain(), PretendMic([LOUD] * seconds(1) + [QUIET] * seconds(2)), speaker, PretendWake())
    body.converse()
    assert speaker.played[-1] == chime((440, 330))


def test_brain_link_sends_the_key():
    import json, threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from bolt_body.brain_link import BrainLink
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.headers.get("Authorization"))
            ok = self.headers.get("Authorization") == "Bearer secret-key"
            body = json.dumps({"notifications": []} if ok else {"error": "Please log in."}).encode()
            self.send_response(200 if ok else 401); self.send_header("content-length", str(len(body))); self.end_headers()
            self.wfile.write(body)
        def log_message(self, *a): pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    assert BrainLink(url, "secret-key").key_works()
    assert not BrainLink(url, "wrong").key_works()
    assert seen[0] == "Bearer secret-key"
    server.shutdown()


def test_each_sentence_is_played_as_it_arrives():
    played = []

    class TwoSentences(PretendBrain):
        def voice_stream(self, wav):
            yield ("heard", "turn on the lamp")
            yield ("say", "Sure thing!", b"ONE")
            played.append("--- brain still sending ---")  # the first sentence was already played by now
            yield ("say", "It's on now.", b"TWO")
            yield ("done", {})

    class Recording(PretendSpeaker):
        def play(self, wav):
            played.append(wav)

    body = Body(TwoSentences(), PretendMic([LOUD] * seconds(1) + [QUIET] * seconds(2)), Recording(), PretendWake())
    body.converse()
    assert played.index(b"ONE") < played.index("--- brain still sending ---") < played.index(b"TWO")


def test_voice_stream_reads_the_brains_lines():
    import base64, json, threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from bolt_body.brain_link import BrainLink

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["content-length"]))
            lines = [{"type": "heard", "text": "hi"},
                     {"type": "say", "text": "Hello!", "audio": base64.b64encode(b"WAV").decode()},
                     {"type": "done", "reply": "Hello!", "timings": {"listening": 1.2}}]
            body = "".join(json.dumps(l) + "\n" for l in lines).encode()
            self.send_response(200); self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("content-length", str(len(body))); self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    events = list(BrainLink(f"http://127.0.0.1:{server.server_port}").voice_stream(b"RIFF"))
    server.shutdown()
    assert events == [("heard", "hi"), ("say", "Hello!", b"WAV"), ("done", {"listening": 1.2})]


def test_unknown_wake_word_explains_itself(monkeypatch):
    """A wake word model that doesn't exist gives a plain-English message, not a traceback."""
    import sys, types
    import pytest
    from bolt_body import wake

    def no_such_model(**kwargs):
        raise ValueError("Could not find pretrained model for model name 'hey_bolt'")

    fake_model = types.ModuleType("openwakeword.model"); fake_model.Model = no_such_model
    fake_utils = types.ModuleType("openwakeword.utils"); fake_utils.download_models = lambda **k: None
    monkeypatch.setitem(sys.modules, "openwakeword", types.ModuleType("openwakeword"))
    monkeypatch.setitem(sys.modules, "openwakeword.model", fake_model)
    monkeypatch.setitem(sys.modules, "openwakeword.utils", fake_utils)
    with pytest.raises(SystemExit, match="hey_jarvis"):
        wake.WakeWord("hey_bolt")


def test_bolt_does_not_record_its_own_beep():
    """What the mic heard during the beep is thrown away before recording starts."""
    class BufferingMic(PretendMic):
        def __init__(self, during_beep, afterwards):
            super().__init__(afterwards)
            self.queued = list(during_beep)    # piled up while the beep played
        def read(self):
            return self.queued.pop(0) if self.queued else super().read()
        def flush(self):
            self.queued = []
            super().flush()

    brain = PretendBrain()
    speech = [LOUD] * seconds(1)
    mic = BufferingMic(during_beep=[LOUD] * 3,                       # the beep, heard by the mic
                       afterwards=[QUIET] * seconds(1.5) + speech + [QUIET] * seconds(2))
    Body(brain, mic, PretendSpeaker(), PretendWake()).converse()
    with wave.open(io.BytesIO(brain.sent[0]), "rb") as w:
        recorded = w.readframes(w.getnframes())
    assert recorded.count(LOUD) == len(speech)  # all of you, none of the beep


def test_near_misses_are_reported_once(capsys):
    """A try that scores 0.3-0.4 against a 0.5 threshold prints ONE 'nearly woke' line, with the best score."""
    class ScoringWake(PretendWake):
        def __init__(self, scores):
            super().__init__()
            self.scores, self.threshold = list(scores), 0.5
        def heard(self, frame):
            self.last_score = self.scores.pop(0) if self.scores else 0.0
            return self.last_score >= self.threshold

    scores = [0.0, 0.3, 0.42, 0.35, 0.1] + [0.0] * 10 + [0.1, 0.2]   # one near miss, then quiet noise
    body = Body(PretendBrain(), PretendMic([QUIET] * len(scores)), PretendSpeaker(), ScoringWake(scores))
    try:
        body.run()
    except EOFError:
        pass
    lines = [l for l in capsys.readouterr().out.splitlines() if "nearly woke" in l]
    assert lines == ["   (nearly woke: score 0.42, needs 0.50)"]


def test_wake_word_gets_a_spoken_reply_not_the_same_twice():
    class TalkingBrain(PretendBrain):
        def speak(self, text):
            self.spoken.append(text)
            return f"AUDIO:{text}".encode()
    brain, speaker = TalkingBrain(), PretendSpeaker()
    body = Body(brain, PretendMic([QUIET] * 2), speaker, PretendWake())
    assert body.load_acks(["Yes?", "Mm-hm?", ""]) == 2
    assert brain.spoken == ["Yes?", "Mm-hm?"]                  # recorded once, at start-up
    replies = []
    for _ in range(6):
        speaker.played.clear()
        body.acknowledge()
        replies.append(speaker.played[0])
    assert all(a != b for a, b in zip(replies, replies[1:]))   # never the same one twice running


def test_no_replies_means_a_soft_chime():
    speaker = PretendSpeaker()
    body = Body(PretendBrain(), PretendMic([]), speaker, PretendWake())
    body.acknowledge()
    assert speaker.played == [chime()]


def test_chime_fades_in_with_no_click():
    with wave.open(io.BytesIO(chime()), "rb") as w:
        first = struct.unpack("<20h", w.readframes(20))
    assert max(abs(x) for x in first) < 1000                   # starts quietly, not at full volume


def test_quiet_mic_still_counts_as_talking_in_a_quiet_room():
    """A soft voice (level 300) in a quiet room (level 40) is heard, though it's under the old fixed 400."""
    soft = struct.pack(f"<{FRAME}h", *([300, -300] * (FRAME // 2)))
    hum = struct.pack(f"<{FRAME}h", *([40, -40] * (FRAME // 2)))
    body = Body(PretendBrain(), PretendMic([]), PretendSpeaker(), PretendWake())
    for _ in range(300):                                   # 24 seconds of a quiet room
        body.hear_background(hum)
    assert 35 < body.background < 50 and 120 <= body.speech_level() < 150
    body.mic = PretendMic([soft] * seconds(1) + [hum] * seconds(2))
    body.converse()
    assert len(body.brain.sent) == 1


def test_talking_does_not_teach_it_the_room_is_noisy():
    body = Body(PretendBrain(), PretendMic([]), PretendSpeaker(), PretendWake())
    body.background = 50.0
    for _ in range(50):
        body.hear_background(LOUD)                          # someone chatting nearby
    assert body.background == 50.0


def test_hearing_nothing_says_how_close_it_came(capsys):
    body = Body(PretendBrain(), PretendMic([QUIET] * seconds(10)), PretendSpeaker(), PretendWake())
    body.converse()
    assert "loudest sound 0, talking needs 300, background 100" in capsys.readouterr().out


def test_studio_body_settings_are_applied_live():
    class TalkingBrain(PretendBrain):
        def speak(self, text):
            self.spoken.append(text)
            return f"AUDIO:{text}".encode()
    speaker, wake = PretendSpeaker(), PretendWake()
    speaker.volume, wake.threshold, wake.frames_needed = 1.0, 0.5, 1
    brain = TalkingBrain()
    body = Body(brain, PretendMic([]), speaker, wake)
    settings = {"volume": 40, "sleep_after_minutes": 3, "screen_off_minutes": 5, "wake_threshold": 0.35, "wake_frames": 2, "listen_seconds": 6,
                "replies": ["Hiya!"]}
    assert body.apply_settings({"custom": False, "current": settings}) is False   # not saved in the Studio yet
    assert speaker.volume == 1.0
    assert body.apply_settings({"custom": True, "current": settings}) is True
    assert (speaker.volume, wake.threshold, wake.frames_needed, body.listen_seconds, body.face.sleep_after) == (0.4, 0.35, 2, 6, 180)
    assert brain.spoken == ["Hiya!"] and body.acks == [b"AUDIO:Hiya!"]
    body.apply_settings({"custom": True, "current": settings})
    assert brain.spoken == ["Hiya!"]                                   # same replies: not recorded again


def test_listen_seconds_sets_how_long_it_waits():
    body = Body(PretendBrain(), PretendMic([QUIET] * seconds(20)), PretendSpeaker(), PretendWake())
    body.listen_seconds = 2
    body.converse()
    assert len(body.mic.frames) >= seconds(20) - seconds(2) - 2       # gave up after about 2 seconds


def test_speaker_volume_scales_the_sound(monkeypatch):
    import sys, types
    played = {}
    fake = types.ModuleType("sounddevice")
    fake.play = lambda samples, samplerate, device: played.setdefault("samples", samples)
    fake.wait = lambda: None
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    from bolt_body.audio import Speaker, to_wav
    speaker = Speaker()
    speaker.volume = 0.5
    speaker.play(to_wav([struct.pack("<2h", 10000, -10000)]))
    assert list(played["samples"]) == [5000, -5000]


def test_wake_word_can_require_several_checks_in_a_row():
    from bolt_body.wake import WakeWord
    wake = WakeWord.__new__(WakeWord)              # no model needed: we feed it scores directly
    wake.threshold, wake.frames_needed, wake.in_a_row, wake.last_score = 0.5, 2, 0, 0.0
    tv_spike = [wake.judge(s) for s in (0.1, 0.8, 0.2, 0.1)]
    assert not any(tv_spike)                       # one high check on its own: ignored
    real = [wake.judge(s) for s in (0.3, 0.7, 0.9, 0.6)]
    assert real == [False, False, True, True]      # two in a row: awake


class QuestionBrain(PretendBrain):
    """Asks a question the first time, then just answers."""
    def voice_stream(self, wav):
        self.sent.append(wav)
        yield ("heard", "hello")
        if len(self.sent) == 1:
            yield ("say", "Do you fancy a cup of tea?", b"QUESTION-AUDIO")
        else:
            yield ("say", "Lovely, I'll remind you.", b"REPLY-AUDIO")
        yield ("done", {})


def test_she_listens_for_your_answer_after_asking_a_question():
    talk = [LOUD] * seconds(1) + [QUIET] * seconds(1.5)
    brain = QuestionBrain()
    body = Body(brain, PretendMic(talk + talk + [QUIET] * seconds(10)), PretendSpeaker(), PretendWake())
    body.converse()
    assert len(brain.sent) == 2                 # your answer went to the brain, with no wake word


def test_nobody_answers_and_she_goes_back_to_waiting():
    talk = [LOUD] * seconds(1) + [QUIET] * seconds(1.5)
    brain = QuestionBrain()
    body = Body(brain, PretendMic(talk + [QUIET] * seconds(10)), PretendSpeaker(), PretendWake())
    body.converse()
    assert len(brain.sent) == 1


def test_follow_ups_can_be_switched_off():
    talk = [LOUD] * seconds(1) + [QUIET] * seconds(1.5)
    brain = QuestionBrain()
    body = Body(brain, PretendMic(talk + talk + [QUIET] * seconds(10)), PretendSpeaker(), PretendWake())
    body.follow_up_seconds = 0
    body.converse()
    assert len(brain.sent) == 1


class TalkingSpeaker(PretendSpeaker):
    """Plays for a number of mic frames, and can be cut off."""
    def __init__(self, frames_long=10):
        super().__init__()
        self.frames_long, self.left, self.stopped = frames_long, 0, 0
    def start(self, wav):
        self.played.append(wav)
        self.left = self.frames_long
    def busy(self):
        self.left -= 1
        return self.left >= 0
    def stop(self):
        self.stopped += 1
        self.left = 0


class ScoreWake(PretendWake):
    """Scores each frame from a list, so we can say WHEN 'Hey Riley' happens."""
    def __init__(self, scores):
        super().__init__()
        self.scores, self.threshold, self.frames_needed, self.in_a_row = list(scores), 0.5, 1, 0
    def heard(self, frame):
        self.last_score = self.scores.pop(0) if self.scores else 0.0
        self.in_a_row = self.in_a_row + 1 if self.last_score >= self.threshold else 0
        return self.in_a_row >= self.frames_needed


def test_hey_riley_while_she_talks_stops_her_and_she_listens():
    talk = [LOUD] * seconds(1) + [QUIET] * seconds(1.5)
    speaker = TalkingSpeaker(frames_long=10)
    wake = ScoreWake([0.1, 0.95, 0.97])               # you say "Hey Riley" during her reply
    brain = PretendBrain()
    body = Body(brain, PretendMic(talk + [QUIET] * 10 + talk + [QUIET] * seconds(10)), speaker, wake)
    body.converse()
    assert speaker.stopped == 1                       # she stopped talking...
    assert len(brain.sent) == 2                       # ...and listened to what you said next


def test_her_own_voice_does_not_interrupt_her():
    """A single loud-ish spike while she talks (her own voice) isn't enough: it must be very sure, twice."""
    speaker = TalkingSpeaker(frames_long=6)
    body = Body(PretendBrain(), PretendMic([QUIET] * 20), speaker, ScoreWake([0.7, 0.95, 0.1, 0.8]))
    assert body.play(b"AUDIO") is True and speaker.stopped == 0
    assert body.wake.threshold == 0.5 and body.wake.frames_needed == 1   # normal settings put back


def test_christmas_hat_slides_on_when_switched_on():
    from bolt_body.animate import FaceAnimator
    from bolt_body.face import load_config
    class Screen:
        width, height = 320, 240
        def show(self, img): self.last = img
    t = [0.0]
    face = FaceAnimator(Screen(), load_config(), clock=lambda: t[0])
    body = Body(PretendBrain(), PretendMic([]), PretendSpeaker(), PretendWake())
    body.face = face
    from robot_friend_settings_stub import settings
    body.apply_settings({"custom": True, "current": settings(christmas_hat="on")})
    assert face.hat_on and face.hat == 0.0
    plain = face.frame()
    for _ in range(30):
        t[0] += 0.1
        img = face.frame()
    assert face.hat > 0.95
    red = lambda im: sum(1 for x in range(160, 320, 3) for y in range(0, 120, 3)
                         if (lambda r, g, b: r > 150 and g < 90 and b < 100)(*im.getpixel((x, y))))
    assert red(plain) == 0 and red(img) > 100          # a red hat, top right
    body.apply_settings({"custom": True, "current": settings(christmas_hat="off")})
    for _ in range(40):
        t[0] += 0.1
        face.frame()
    assert face.hat < 0.05                             # and slides off again


def test_automatic_hat_follows_the_calendar():
    from datetime import date
    from bolt_body.animate import FaceAnimator
    from bolt_body.face import load_config
    class Screen:
        width, height = 320, 240
        def show(self, img): pass
    face = FaceAnimator(Screen(), load_config(), clock=lambda: 0.0)
    face.hat_mode = "auto"
    for day, wanted in ((date(2026, 11, 24), False), (date(2026, 11, 25), True), (date(2027, 1, 6), True),
                        (date(2027, 1, 7), False), (date(2027, 6, 1), False)):
        face.today = lambda day=day: day
        assert face.hat_on is wanted, day
    face.hat_mode = True                                    # a setting saved before it was a choice
    assert face.hat_on


def test_woken_from_a_doze_she_answers_sleepily():
    from bolt_body.main import Body
    played = []
    b = Body(PretendBrain(), PretendMic([]), PretendSpeaker(), PretendWake())
    b.play = played.append
    b.acks, b.sleepy_acks = [b"YES"], [b"HMM-YES"]
    b.acknowledge(sleepy=True)
    b.acknowledge()
    assert played == [b"HMM-YES", b"YES"]
    b.sleepy_acks = []                                      # none recorded: her usual ones
    b.acknowledge(sleepy=True)
    assert played[-1] == b"YES"


def test_just_woke_reads_her_face():
    from bolt_body.main import Body
    b = Body(PretendBrain(), PretendMic([]), PretendSpeaker(), PretendWake())
    assert b.just_woke() is False                           # no screen: never sleepy
    class Face:
        dozing, woke_at = True, None
        clock = staticmethod(lambda: 100.0)
    b.face = Face()
    assert b.just_woke() is True                            # still showing her sleepy face
    b.face.dozing, b.face.woke_at = False, 99.5             # a tap woke her half a second ago
    assert b.just_woke() is True
    b.face.woke_at = 50.0
    assert b.just_woke() is False


def test_sleepy_replies_come_from_the_studio():
    from bolt_body.main import Body
    from robot_friend_settings_stub import settings
    b = Body(PretendBrain(), PretendMic([]), PretendSpeaker(), PretendWake())
    b.apply_settings({"custom": True, "current": settings(sleepy_replies=["Huh? Yes?"])})
    assert b.sleepy_phrases == ["Huh? Yes?"] and b.sleepy_acks == [b"REMINDER-AUDIO"]


def test_an_announcement_can_hold_up_a_prop():
    from bolt_body.main import Body
    props = []
    b = Body(PretendBrain(), PretendMic([]), PretendSpeaker(), PretendWake())
    b.face.show_prop = lambda emoji, text="", seconds=0: props.append((emoji, text))
    b.announce({"text": "Good morning! Cloudy, 5 degrees.", "show": ["☁️", "5°"]})
    b.announce("No prop with this one.")
    assert props == [("☁️", "5°")]


def test_quiet_announcements_are_not_said():
    from bolt_body.main import Body
    b = Body(PretendBrain(), PretendMic([]), PretendSpeaker(), PretendWake())
    place = {"boot": "b1", "seen": 0}
    b.brain.notifications = lambda after: {"boot": "b1", "timers": [], "items": [
        {"id": 1, "text": "Motion spotted", "quiet": True}, {"id": 2, "text": "Timer done"}]}
    b.check_reminders(place)
    assert b.announcements == ["Timer done"] and place["seen"] == 2


def test_the_bearing_to_a_face():
    from bolt_body.main import bearing
    middle = [150, 100, 20, 20]                                 # centred in a 320-wide picture
    assert bearing(middle, 320, 10) == 10                         # straight ahead: stay where she is
    left = [0, 100, 20, 20]                                       # near the picture's left edge
    assert bearing(left, 320, 0) > 25                             # her left is + : turn that way
    assert bearing(left, 320, 0, flip=True) < -25                 # a mirrored camera: the other way


def test_the_studio_can_make_her_say_something_and_point_her_head():
    from types import SimpleNamespace as Obj
    brain, speaker = PretendBrain(), PretendSpeaker()
    body = Body(brain, PretendMic([QUIET] * 3), speaker, PretendWake())
    held = []
    body.head = Obj(enabled=True, angle={"pan": 0.0, "tilt": 0.0}, hold=lambda p, t, seconds=20: held.append((p, t)),
                    gesture=lambda g: held.append(g))
    body.do_command({"kind": "say", "text": "Hello from the Studio", "gesture": "nod"})
    assert speaker.played and "nod" in held
    body.do_command({"kind": "head", "pan": 30, "tilt": -5})
    body.do_command({"kind": "centre"})
    assert (30, -5) in held and (0, 0) in held
    body.talking = True                                          # mid-conversation: the Studio waits
    played = len(speaker.played)
    body.do_command({"kind": "say", "text": "Not now"})
    assert len(speaker.played) == played


def test_the_meter_notes_loudness_and_passes_the_sound_on():
    brain = PretendBrain()
    mic = PretendMic([QUIET, LOUD, LOUD])
    body = Body(brain, mic, PretendSpeaker(), PretendWake())
    assert body.mic.read() == QUIET and body.mic.read() == LOUD   # the sound itself, unchanged
    body.playing = True
    body.mic.read()
    kinds = [k for _, k in body.mic.recent()]
    assert kinds == ["sound", "voice", "her"]


def test_mic_volume_and_speech_sensitivity():
    import struct
    from bolt_body.meter import boost
    loud = boost(struct.pack("<2h", 20000, -100), 2.0)
    assert struct.unpack("<2h", loud) == (32767, -200)             # doubled, and held at the top, not wrapped
    body = Body(PretendBrain(), PretendMic([QUIET]), PretendSpeaker(), PretendWake())
    usual = body.speech_level()
    body.speech_sensitivity = 9
    assert body.speech_level() < usual / 1.9                       # hears much quieter voices
    body.speech_sensitivity = 1
    assert body.speech_level() > usual * 1.9


def test_the_studio_can_send_her_to_sleep():
    from types import SimpleNamespace as Obj
    t = [1000.0]
    states = []
    face = Obj(clock=lambda: t[0], sleep_after=600, awake_since=t[0], set_state=states.append,
               someone_here=lambda: setattr(face, "awake_since", t[0]))
    body = Body(PretendBrain(), PretendMic([QUIET]), PretendSpeaker(), PretendWake(), face=face)
    body.do_command({"kind": "sleep"})
    assert t[0] - face.awake_since > face.sleep_after             # dozing now
    body.do_command({"kind": "wake"})
    assert face.awake_since == t[0] and states[-1] == "idle"


def test_the_dance_tune_is_a_short_wav_in_time_with_the_dance():
    import io, wave
    from bolt_body.music import BEAT, LENGTH_BEATS, dance_tune, freq
    from bolt_body.head import KEYFRAMES
    assert round(freq("A4")) == 440 and round(freq("C5")) == 523
    with wave.open(io.BytesIO(dance_tune()), "rb") as w:
        seconds = w.getnframes() / w.getframerate()
    assert abs(seconds - BEAT * LENGTH_BEATS) < 0.05
    assert abs(KEYFRAMES["dance"][-1][0] - seconds) < 0.3          # the head finishes with the tune


class SweepHead:
    """A pretend head that notes what follow_speaker asks of it."""
    def __init__(self):
        self.angle, self.searching, self.calls = {"pan": 0.0, "tilt": 0.0}, None, []

    def search(self):
        self.calls.append("search")
        self.searching = 1.0
        return True

    def stop_search(self):
        self.calls.append("stop")
        self.searching = None

    def look_at(self, pan):
        self.calls.append(("look", round(pan)))
        self.searching = None


def follow_body(found):
    import numpy as np
    from types import SimpleNamespace as Obj
    body = Body(PretendBrain(), PretendMic([QUIET] * 3), PretendSpeaker(), PretendWake())
    body.head = SweepHead()
    body.camera = Obj(frame=lambda: np.zeros((480, 640, 3), np.uint8))
    body.faces = Obj(boxes=lambda picture: list(found))
    body.face = Obj(state="listening")
    body.talking = True
    return body


def test_no_face_while_she_thinks_starts_a_look_round_but_never_while_she_listens():
    body = follow_body([])
    for _ in range(5):
        body.follow_speaker()
    assert body.head.calls == []                                 # listening: the mic needs quiet
    body.face.state = "thinking"
    body.follow_speaker()
    assert body.head.calls == ["search"]                         # after two empty pictures in a row
    body.face.state = "speaking"                                 # she's answering: keeps looking...
    body.faces.boxes = lambda picture: [(0, 100, 40, 40)]        # ...and finds you on the left
    body.follow_speaker()
    assert body.head.calls[-1][0] == "look" and body.head.calls[-1][1] > 20


def test_one_missed_picture_doesnt_start_a_look_round():
    body = follow_body([(140, 100, 40, 40)])
    body.face.state = "thinking"
    body.follow_speaker()
    body.faces.boxes = lambda picture: []                        # a blink
    body.follow_speaker()
    assert "search" not in body.head.calls


def test_the_look_round_stops_when_she_listens_or_the_conversation_ends_and_can_be_switched_off():
    body = follow_body([])
    body.face.state = "thinking"
    body.follow_speaker(); body.follow_speaker()
    body.face.state = "listening"                                # she asked you something: quiet
    body.follow_speaker()
    assert body.head.calls == ["search", "stop"]
    body.face.state = "speaking"
    body.follow_speaker()
    body.talking = False
    body.follow_speaker()
    assert body.head.calls == ["search", "stop", "search", "stop"]
    body = follow_body([])
    body.face.state = "thinking"
    body.search_for_you = False                                  # HEAD_SEARCH=off
    for _ in range(3):
        body.follow_speaker()
    assert body.head.calls == []


def test_she_keeps_facing_you_while_she_answers():
    body = follow_body([(0, 100, 40, 40)])                       # you, on her left
    body.face.state = "speaking"                                 # a long answer: still following
    body.follow_speaker()
    assert body.head.calls and body.head.calls[-1][0] == "look"
    body.talking = False                                         # conversation over: no following
    body.head.calls.clear()
    body.follow_speaker()
    assert body.head.calls == []
