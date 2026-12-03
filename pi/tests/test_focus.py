"""Focus mode's decisions (no camera needed)."""
import random

from bolt_body.focus import QUIET_AFTER, FocusSession


def test_one_glimpse_isnt_enough_but_holding_it_is():
    s = FocusSession(25, now=0, rng=random.Random(1))
    assert s.look(1.5, True) is None                       # one sighting: could be a mistake
    assert s.look(3.0, False) is None
    assert s.look(4.5, True)                                # 2 of the last 3: a nudge
    assert s.nudges == 1


def test_she_waits_before_nagging_again():
    s = FocusSession(25, now=0)
    s.look(1, True); s.look(2, True)
    assert s.nudges == 1
    for t in range(3, 3 + int(QUIET_AFTER) - 5, 2):
        s.look(t, True)
    assert s.nudges == 1                                    # still quiet
    s.look(60, True); s.look(61, True)
    assert s.nudges == 2


def test_the_end_and_the_summary():
    s = FocusSession(1, now=0)
    assert s.look(61, False) == "done"
    assert "didn't touch your phone" in s.summary() and s.left(70) == 0


def test_phone_sensitivity_sets_how_sure_she_must_be():
    from bolt_body.main import phone_sure
    assert phone_sure(7) == 0.3 and phone_sure(10) == 0.15 and phone_sure(1) == 0.6
