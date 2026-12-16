"""The move reminder: its decisions (move.py, pretend times) and how Riley acts on them (main.py)."""
import random

import pytest

from bolt_body import move
from bolt_body.main import Body
from bolt_body.move import MoveReminder, answer_kind, quiet_now
from test_body import LOUD, QUIET, PretendBrain, PretendMic, PretendSpeaker, PretendWake, seconds

MIN = 60


def sitting(m, start, end, every=2):
    """Pretend the camera saw you every 2 s from start to end. Returns the decisions made."""
    actions = []
    t = start
    while t <= end:
        m.saw_you(t)
        actions.append((t, m.update(t)))
        t += every
    return [(t, a) for t, a in actions if a]


# ------------------------------------------------------------- the decisions (move.py)

def test_she_reminds_you_after_45_minutes_not_before():
    m = MoveReminder()
    actions = sitting(m, 0, 45 * MIN)
    assert actions == [(45 * MIN, "remind")]


def test_a_missed_picture_or_two_is_not_you_leaving():
    m = MoveReminder()
    m.saw_you(0)
    for t in (2, 6, 12, 18):                     # 18 s without a face: blinks, looking down...
        assert m.update(t) is None
    assert m.update(20) == "search"              # 20 s: where did you go? look round first


def test_she_looks_round_twice_before_deciding_you_left():
    m = MoveReminder()
    sitting(m, 0, 10 * MIN)
    gone = 10 * MIN
    assert m.update(gone + 20) == "search"       # 1st look: you might have just shifted your chair
    m.looking(gone + 20)
    assert m.update(gone + 21, searching=True) is None
    assert m.update(gone + 60) is None           # looked, nobody: counting the time away
    assert m.update(gone + 2 * MIN) == "search"  # before resetting, one more look
    m.looking(gone + 2 * MIN)
    assert m.update(gone + 2 * MIN + 15) == "left"
    assert m.sitting_since is None and m.minutes_sitting(gone + 3 * MIN) == 0
    assert m.saw_you(gone + 5 * MIN) == "arrived"     # back: counting from now


def test_if_the_last_look_finds_you_the_count_carries_on():
    m = MoveReminder()
    sitting(m, 0, 30 * MIN)
    m.looking(30 * MIN + 20)
    m.looking(30 * MIN + 2 * MIN)
    m.saw_you(30 * MIN + 2 * MIN + 5)                 # there you are, round the side
    assert m.update(30 * MIN + 2 * MIN + 6) is None
    assert m.sitting_since == 0 and m.minutes_sitting(33 * MIN) == 33


def test_she_looks_before_reminding_an_empty_chair():
    m = MoveReminder()
    sitting(m, 0, 45 * MIN - 10)                      # last seen 10 s before it's due
    assert m.update(45 * MIN) == "search"             # can't see you now: look first
    m.looking(45 * MIN)
    assert m.update(45 * MIN + 15) is None            # nobody found: no nagging the empty room
    m.saw_you(45 * MIN + 30)                          # back within 2 minutes: you didn't take a break...
    assert m.update(45 * MIN + 30) == "remind"        # ...so the reminder still stands


def test_without_a_head_she_still_works():
    m = MoveReminder()
    sitting(m, 0, 5 * MIN)
    assert m.update(5 * MIN + 30, can_search=False) is None
    assert m.update(7 * MIN + 1, can_search=False) == "left"


def test_no_answer_means_asking_again_later():
    m = MoveReminder()
    sitting(m, 0, 45 * MIN)
    m.nudged(45 * MIN)
    assert m.waiting_for_answer(45 * MIN + 10)
    assert sitting(m, 45 * MIN + 2, 55 * MIN) == [(55 * MIN, "remind")]   # 10 minutes later
    m.nudged(55 * MIN)
    assert m.nudges == 2


def test_later_snoozes_and_i_moved_starts_again():
    m = MoveReminder()
    sitting(m, 0, 45 * MIN)
    m.nudged(45 * MIN)
    assert m.snooze(45 * MIN, 15) == 15
    assert sitting(m, 45 * MIN + 2, 60 * MIN) == [(60 * MIN, "remind")]
    m.nudged(60 * MIN)
    m.moved(60 * MIN + 5)
    assert m.minutes_sitting(60 * MIN + 5) == 0 and m.nudges == 0
    assert sitting(m, 60 * MIN + 6, 104 * MIN) == []      # a full 45 minutes before the next one


def test_reminders_wait_while_she_is_busy():
    m = MoveReminder()
    sitting(m, 0, 45 * MIN - 2)
    m.saw_you(45 * MIN)
    assert m.update(45 * MIN, may_remind=False) is None   # talking, quiet hours, focus mode
    assert m.update(45 * MIN + 2) == "remind"


@pytest.mark.parametrize("said, kind", [
    ("I moved", ("moved", None)), ("I've stretched.", ("moved", None)), ("Done!", ("moved", None)),
    ("I'm back", ("moved", None)), ("later", ("later", None)), ("Not now, I'm busy", ("later", None)),
    ("give me 5 minutes", ("later", 5)), ("Ten more minutes please", ("later", 10)),
    ("Okay", ("okay", None)), ("Yeah, fine", ("okay", None)),
    ("What's the weather like tomorrow in London then?", None), ("", None), ("Tell me a joke", None)])
def test_what_counts_as_an_answer(said, kind):
    assert answer_kind(said) == kind


def test_quiet_hours_cross_midnight():
    assert quiet_now(23) and quiet_now(2) and not quiet_now(7) and not quiet_now(14)
    assert quiet_now(13, 12, 14) and not quiet_now(14, 12, 14)
    assert not quiet_now(5, 0, 0)                          # the same hour twice = never quiet


def test_settings_from_bolt_env(monkeypatch):
    monkeypatch.setenv("MOVE_SIT_MINUTES", "2")
    monkeypatch.setenv("MOVE_BREAK_MINUTES", "1")
    monkeypatch.setenv("MOVE_PERSON", "Luke")
    m = move.from_env()
    assert m.sit == 120 and m.brk == 60 and m.person == "Luke" and m.lost == 20
    monkeypatch.setenv("MOVE_SIT_MINUTES", "lots")         # a typo keeps the default
    assert move.from_env().sit == 45 * 60
    monkeypatch.setenv("MOVE_REMINDER", "off")
    assert move.from_env().enabled is False                # made, but off: the Studio can switch it on


def test_the_studio_changes_it_straight_away(capsys):
    from robot_friend_settings_stub import settings      # the settings as the brain sends them
    body = watching_body([(140, 100, 40, 40)])
    body.move.saw_you(0)
    s = {**settings(), "move_sit_minutes": 30, "move_break_minutes": 5, "move_snooze_minutes": 15,
         "quiet_from": 22, "quiet_until": 6}
    body.apply_settings({"custom": True, "current": s})
    m = body.move
    assert (m.sit, m.brk, m.snooze_minutes, m.quiet, m.enabled) == (30 * MIN, 5 * MIN, 15, (22, 6), True)
    assert "move: settings" in capsys.readouterr().out
    body.apply_settings({"custom": True, "current": {**s, "move_quiet": "off"}})
    assert m.quiet == (0, 0)                               # reminds at any hour
    body.apply_settings({"custom": True, "current": {**s, "move_reminder": "off"}})
    assert not m.enabled and m.sitting_since is None       # off: forgets who was sitting
    body.watch_sitting(10)
    assert m.sitting_since is None and body.live_status(type("R", (), {"now": lambda self: {}})()).get("sitting") is None


# ------------------------------------------------------------- Riley acting on them (main.py)

class Head:
    """A pretend head that notes what it's asked to do."""
    def __init__(self, will_search=True):
        self.angle, self.searching, self.person, self.calls = {"pan": 0.0, "tilt": 0.0}, None, None, []
        self.will_search, self.enabled, self.switches = will_search, True, {}

    def search(self):
        self.calls.append("search")
        if self.will_search:
            self.searching = 1.0
        return self.will_search

    def stop_search(self):
        self.calls.append("stop")
        self.searching = None

    def look_at(self, pan):
        self.calls.append(("look", round(pan)))
        self.searching, self.person = None, (pan, self.clock())

    def clock(self):
        return 0.0

    def gesture(self, name):
        self.calls.append(("gesture", name))


class Face:
    def __init__(self):
        self.state, self.woken, self.props = "idle", 0, []
    def set_state(self, name): self.state = name
    def someone_here(self): self.woken += 1
    def someone_seen(self): pass
    def show_prop(self, emoji, text="", seconds=12): self.props.append((emoji, text))
    def say(self, audio): pass


def watching_body(found, mic=None, brain=None):
    """A body whose camera sees the face boxes in `found` (a list we can change)."""
    import numpy as np
    from types import SimpleNamespace as Obj
    body = Body(brain or PretendBrain(), mic or PretendMic([QUIET] * 3), PretendSpeaker(), PretendWake())
    body.head, body.face = Head(), Face()
    body.camera = Obj(frame=lambda: np.zeros((480, 640, 3), np.uint8))
    body.faces = Obj(boxes=lambda picture: list(found))
    body.move = MoveReminder(rng=random.Random(1), quiet=(0, 0))
    return body


def test_she_counts_while_she_sees_you_and_looks_round_when_she_cant(capsys):
    found = [(140, 100, 40, 40)]
    body = watching_body(found)
    body.watch_sitting(0)
    assert body.move.sitting_since == 0 and "you sat down" in capsys.readouterr().out
    found.clear()                                          # you lean out of view
    for t in range(2, 20, 2):
        body.watch_sitting(t)
    assert body.head.calls == []                           # a few missed pictures: no fuss
    body.watch_sitting(20)
    assert body.head.calls == ["search"] and body.face.woken == 1      # eyes open, head turning
    assert "looking round" in capsys.readouterr().out
    body.follow_speaker()                                  # not in a conversation...
    assert "stop" not in body.head.calls                   # ...but this look round isn't stopped
    found.append((10, 100, 40, 40))                        # there you are, on her left
    body.watch_sitting(20.5)
    assert body.head.calls[-1][0] == "look" and body.head.calls[-1][1] > 20
    assert body.move_hunting is None and body.move.last_seen == 20.5
    looks = len(body.head.calls)
    body.watch_sitting(22.5)
    assert len(body.head.calls) == looks + 1 and body.head.calls[-1][0] == "look"   # she keeps facing you
    body.head.person = None                                # never went looking: she doesn't follow you about
    body.watch_sitting(24.5)
    assert len(body.head.calls) == looks + 1


def test_a_look_round_that_finds_nobody_is_noticed(capsys):
    body = watching_body([])
    body.move.saw_you(0)
    body.watch_sitting(20)
    assert body.move_hunting == 20
    body.head.searching = None                             # the sweep ended: nobody
    body.watch_sitting(30)
    assert body.move_hunting is None and "can't see you" in capsys.readouterr().out


def test_if_the_head_cant_look_she_carries_on_after_a_while():
    body = watching_body([])
    body.head.will_search = False                          # resting after its last look
    body.move.saw_you(0)
    body.watch_sitting(20)
    assert body.move.looked_at is None
    body.watch_sitting(70)
    assert body.move.looked_at == 70                       # gave up waiting for the head


def test_time_to_move_is_handed_to_the_main_loop():
    body = watching_body([(140, 100, 40, 40)])
    body.move.saw_you(0)
    body.watch_sitting(45 * MIN)
    assert body.move_due


def test_no_reminders_in_quiet_hours():
    body = watching_body([(140, 100, 40, 40)])
    body.move.quiet = (0, 24)                              # quiet all day (0 <= hour < 24)
    body.move.saw_you(0)
    body.watch_sitting(45 * MIN)
    assert not body.move_due


class AnswerBrain(PretendBrain):
    """The brain hears `said`. It would answer, but she shouldn't let it."""
    def __init__(self, said):
        super().__init__()
        self.said, self.closed = said, False
    def voice_stream(self, wav):
        self.sent.append(wav)
        try:
            yield ("heard", self.said)
            yield ("say", "BRAIN'S OWN ANSWER", b"BRAIN-AUDIO")
        finally:
            self.closed = True


def nudged_body(said, frames):
    brain = AnswerBrain(said)
    body = watching_body([(140, 100, 40, 40)], mic=PretendMic(frames), brain=brain)
    body.move.saw_you(0)
    body.move_due = True
    return body, brain


def test_the_reminder_then_i_moved_starts_the_count_again(capsys):
    body, brain = nudged_body("I moved", [QUIET] * 3 + [LOUD] * seconds(1) + [QUIET] * seconds(2))
    body.move.sitting_since = -45 * MIN
    body.nudge_to_move()
    assert "sitting for" in brain.spoken[0] or "minutes" in brain.spoken[0]
    assert brain.spoken[-1] in __import__("bolt_body.main", fromlist=["x"]).MOVED_REPLIES
    assert brain.closed and b"BRAIN-AUDIO" not in body.speaker.played      # she answered, not the brain
    assert body.move.nudges == 0 and body.move.answered
    assert body.face.props[0][0] == "🚶" and not body.talking
    assert "you moved" in capsys.readouterr().out


def test_later_snoozes_her():
    body, brain = nudged_body("give me 5 minutes", [QUIET] * 3 + [LOUD] * seconds(1) + [QUIET] * seconds(2))
    body.move.sitting_since = -45 * MIN
    body.nudge_to_move()
    assert "5 minutes" in brain.spoken[-1]
    assert body.move.snoozed_until > 4 * MIN


def test_a_tap_while_she_listens_means_i_moved():
    body, brain = nudged_body("never asked", [QUIET] * seconds(8))
    body.touched.set()                     # cleared before she speaks: this one doesn't count...
    body.speaker.play = lambda audio: (body.speaker.played.append(audio), body.button_pressed.set())  # ...but the button does
    body.nudge_to_move()
    assert brain.sent == [] and body.move.answered and body.move.nudges == 0


def test_no_answer_and_she_goes_quiet_until_next_time():
    body, brain = nudged_body("never asked", [QUIET] * seconds(8))
    body.nudge_to_move()
    assert brain.sent == [] and not body.move.answered and body.move.nudges == 1


def test_a_long_sentence_after_a_reminder_is_a_normal_chat():
    long = "Can you tell me what the weather will be like this weekend in Leeds"
    body, brain = nudged_body(long, [QUIET] * 3 + [LOUD] * seconds(1) + [QUIET] * seconds(2))
    body.nudge_to_move()
    assert b"BRAIN-AUDIO" in body.speaker.played and not body.move.answered


def test_a_tap_soon_after_the_reminder_counts_as_i_moved():
    body = watching_body([(140, 100, 40, 40)], mic=PretendMic([QUIET] * 3))
    import time
    body.move.saw_you(time.monotonic())
    body.move.nudged(time.monotonic())
    body.touched.set()
    with pytest.raises(EOFError):
        body.run()
    assert body.move.answered and body.move.nudges == 0
