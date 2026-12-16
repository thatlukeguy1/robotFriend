"""The head following her face, with a pretend servo board and a pretend face (no Pi needed)."""
from types import SimpleNamespace as Obj

from bolt_body import head as H
from bolt_body.servos import LIMITS


class FakeNeck:
    def __init__(self):
        self.puts, self.released = [], []
        self.channel = {"pan": 0, "tilt": 1}
        self.board = Obj(release=lambda ch: self.released.append(ch))

    def put(self, name, degrees):
        self.puts.append((name, max(-LIMITS[name], min(LIMITS[name], degrees))))

    def release(self):
        self.released += [0, 1]

    def last(self, name):
        return [d for n, d in self.puts if n == name][-1]


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def setup(**face):
    neck, clock = FakeNeck(), Clock()
    f = Obj(state="idle", dozing=False, mouth=0.0, glance={"x": 0.0})
    f.__dict__.update(face)
    return H.HeadMover(neck, f, clock=clock), neck, f, clock


def run(mover, clock, seconds):
    for _ in range(int(seconds * H.RATE)):
        clock.t += 1 / H.RATE
        mover.step()


def test_dozing_off_sinks_slowly_forward():
    mover, neck, face, clock = setup()
    run(mover, clock, 0.5)
    face.dozing = True
    run(mover, clock, 1.0)
    assert -9 < mover.angle["tilt"] < -2                       # on its way down, not there yet
    run(mover, clock, 4.0)
    assert abs(mover.angle["tilt"] - H.POSES["sleeping"][1]) < 1.5


def test_it_never_moves_faster_than_the_limit():
    mover, neck, face, clock = setup()
    run(mover, clock, 0.2)
    face.state = "thinking"
    before = dict(mover.angle)
    clock.t += 1 / H.RATE
    mover.step()
    assert abs(mover.angle["pan"] - before["pan"]) <= H.SPEED["pan"] / H.RATE + 1e-9


def test_happy_bobs_twice_then_settles():
    mover, neck, face, clock = setup()
    run(mover, clock, 0.5)
    face.state = "happy"
    tilts = []
    for _ in range(int(1.5 * H.RATE)):
        clock.t += 1 / H.RATE
        mover.step()
        tilts.append(mover.angle["tilt"])
    peaks = sum(1 for a, b, c in zip(tilts, tilts[1:], tilts[2:]) if b > a and b >= c)
    assert peaks >= 2
    run(mover, clock, 2)
    assert abs(mover.angle["tilt"] - H.POSES["happy"][1]) < 0.5


def test_the_head_follows_the_eyes_part_way_and_a_moment_later():
    mover, neck, face, clock = setup()
    run(mover, clock, 0.5)
    face.glance = {"x": 1.0}
    run(mover, clock, 0.2)
    assert abs(mover.angle["pan"]) < 1                         # not yet: the eyes lead
    run(mover, clock, 2.0)
    assert abs(mover.angle["pan"] - H.GLANCE_DEGREES * H.FOLLOW_EYES) < 1


def test_speaking_bobs_with_her_voice():
    mover, neck, face, clock = setup(state="speaking")
    run(mover, clock, 2)
    quiet = mover.angle["tilt"]
    face.mouth = 1.0
    run(mover, clock, 1)
    assert mover.angle["tilt"] > quiet + 2


def test_a_still_head_stops_sending_and_lets_pan_go():
    mover, neck, face, clock = setup()
    run(mover, clock, 1)
    count = len(neck.puts)
    run(mover, clock, H.RELEASE_PAN_AFTER + 1)
    assert len(neck.puts) == count                              # nothing sent while still
    assert 0 in neck.released and 1 not in neck.released         # pan let go, tilt still holding


def test_every_mood_stays_inside_the_neck():
    for mood in H.POSES:
        mover, neck, face, clock = setup(state=mood, dozing=mood == "sleeping", mouth=1.0, glance={"x": 1.0})
        mover.size = 1.5
        run(mover, clock, 3)
        for name, deg in neck.puts:
            assert abs(deg) <= LIMITS[name]


def test_parking_goes_back_to_the_middle_and_lets_go():
    mover, neck, face, clock = setup(state="thinking")
    run(mover, clock, 3)
    mover.park()
    assert abs(neck.last("pan")) < 20 and set(neck.released) >= {0, 1}


def test_a_shake_turns_both_ways_then_settles():
    mover, neck, face, clock = setup()
    run(mover, clock, 1)
    mover.gesture("shake")
    pans = []
    for _ in range(int(1.5 * H.RATE)):
        clock.t += 1 / H.RATE
        mover.step()
        pans.append(mover.angle["pan"])
    assert max(pans) > 5 and min(pans) < -5                     # clearly both ways
    run(mover, clock, 1.5)
    assert abs(mover.angle["pan"]) < 0.5 and mover.motion is None


def test_a_nod_uses_the_tilt_and_unknown_gestures_are_ignored():
    mover, neck, face, clock = setup()
    run(mover, clock, 1)
    mover.gesture("wiggle")
    assert mover.motion is None
    mover.gesture("nod")
    tilts = []
    for _ in range(int(1.0 * H.RATE)):
        clock.t += 1 / H.RATE
        mover.step()
        tilts.append(mover.angle["tilt"])
    assert max(tilts) > 2 and abs(mover.angle["pan"]) < 0.5


def test_a_reminder_looks_one_way_then_the_other_then_back():
    mover, neck, face, clock = setup()
    run(mover, clock, 1)
    mover.gesture("lookaround")
    pans, tilts = [], []
    for _ in range(int(3.2 * H.RATE)):
        clock.t += 1 / H.RATE
        mover.step()
        pans.append(mover.angle["pan"])
        tilts.append(mover.angle["tilt"])
    left, right = pans.index(min(pans)), pans.index(max(pans))
    assert min(pans) < -12 and max(pans) > 12 and left < right     # one way, then the other
    assert max(tilts) > 4                                          # with a lift
    run(mover, clock, 1.5)
    assert abs(mover.angle["pan"]) < 0.5 and abs(mover.angle["tilt"]) < 0.5


def test_she_faces_whoever_the_camera_found_then_comes_back():
    mover, neck, face, clock = setup(state="listening")
    run(mover, clock, 1)
    mover.look_at(25)
    run(mover, clock, 2)
    assert abs(mover.angle["pan"] - 25) < 2
    run(mover, clock, H.FOLLOW_HOLD + 3)                         # lost sight of you: back to the middle
    assert abs(mover.angle["pan"]) < 2


def test_small_movements_dont_make_her_hunt():
    mover, neck, face, clock = setup()
    mover.look_at(20)
    mover.look_at(21.5)                                           # a little shuffle: ignored
    assert mover.person[0] == 20
    mover.look_at(40)                                             # a real move: half way each time
    assert mover.person[0] == 30
    mover.look_at(500)                                            # never past the neck's limit
    assert mover.person[0] <= LIMITS["pan"]


def test_asleep_she_doesnt_follow():
    mover, neck, face, clock = setup(dozing=True)
    mover.look_at(30)
    run(mover, clock, 2)
    assert abs(mover.angle["pan"]) < 1


def test_with_idle_movement_off_she_stays_still_until_spoken_to():
    mover, neck, face, clock = setup()
    mover.idle_moves = False
    face.glance = {"x": 1.0}
    run(mover, clock, 2)
    assert abs(mover.angle["pan"]) < 0.5                         # eyes glance, head stays put
    face.state = "listening"
    run(mover, clock, 2)
    assert mover.angle["pan"] > 5                                # talking to her: moving again


def test_each_kind_of_movement_can_be_switched_off():
    mover, neck, face, clock = setup(dozing=True)
    mover.switches["sleep"] = False
    run(mover, clock, 5)
    assert abs(mover.angle["tilt"]) < 0.5                        # no droop
    mover, neck, face, clock = setup(state="thinking")
    mover.switches["think"] = False
    run(mover, clock, 3)
    assert abs(mover.angle["pan"]) < 0.5 and abs(mover.angle["tilt"]) < 0.5
    mover, neck, face, clock = setup(state="happy")
    mover.switches["moods"] = False
    run(mover, clock, 3)
    assert abs(mover.angle["tilt"]) < 0.5
    mover.switches["gestures"] = False
    mover.gesture("shake")
    assert mover.motion is None
    mover.gesture("lookaround")                                  # a separate switch: still on
    assert mover.motion is not None


def test_after_a_power_dip_the_head_holds_still():
    mover, neck, face, clock = setup()
    run(mover, clock, 1)
    mover.rest_until = clock.t + 5
    face.state = "thinking"
    run(mover, clock, 3)
    assert abs(mover.angle["pan"]) < 0.5                         # resting: no move to "thinking"
    run(mover, clock, 5)
    assert mover.angle["pan"] > 5                                # rest over: moving again


def test_the_studio_sliders_win_for_a_while():
    mover, neck, face, clock = setup(state="thinking")
    mover.hold(-30, 10, seconds=4)
    run(mover, clock, 3)
    assert abs(mover.angle["pan"] + 30) < 2 and abs(mover.angle["tilt"] - 10) < 2
    run(mover, clock, 4)
    assert mover.angle["pan"] > 5                                # back to her thinking pose


def test_she_dances_both_ways_then_settles_even_with_gestures_off():
    mover, neck, face, clock = setup()
    mover.switches["gestures"] = False
    run(mover, clock, 1)
    mover.gesture("dance")
    pans = []
    for _ in range(int(7.5 * H.RATE)):
        clock.t += 1 / H.RATE
        mover.step()
        pans.append(mover.angle["pan"])
    assert max(pans) > 15 and min(pans) < -15
    run(mover, clock, 2)
    assert abs(mover.angle["pan"]) < 0.5 and mover.motion is None


def sweep_pans(mover, clock, seconds):
    pans = []
    for _ in range(int(seconds * H.RATE)):
        clock.t += 1 / H.RATE
        mover.step()
        pans.append(mover.angle["pan"])
    return pans


def test_with_nobody_in_view_she_looks_both_ways_then_gives_up_and_goes_limp():
    mover, neck, face, clock = setup(state="listening")
    run(mover, clock, 1)
    assert mover.search()
    once = 4 * mover.search_range / mover.search_speed           # seconds for one sweep
    pans = sweep_pans(mover, clock, once * mover.search_passes + 0.5)
    assert max(pans) > 40 and min(pans) < -40                    # a good look each way
    assert all(abs(p) <= LIMITS["pan"] for p in pans)
    assert mover.searching is None                               # given up...
    run(mover, clock, 3)
    assert abs(mover.angle["pan"]) < 1                           # ...and back to the middle
    face.state = "idle"                                          # conversation over (listening nods keep it busy)
    run(mover, clock, H.RELEASE_PAN_AFTER + 2)
    assert neck.channel["pan"] in neck.released                  # then the pan servo rests as usual
    assert not mover.search()                                    # and no new sweep straight away
    clock.t += H.SEARCH_REST
    assert mover.search()                                        # but later, yes


def test_finding_you_stops_the_sweep_and_she_faces_you():
    mover, neck, face, clock = setup(state="listening")
    mover.search()
    run(mover, clock, 1.5)
    assert mover.angle["pan"] > 10                               # on her way round
    mover.look_at(-35)                                           # the camera spotted you
    assert mover.searching is None
    run(mover, clock, 2)
    assert abs(mover.angle["pan"] + 35) < 2


def test_no_sweep_while_she_can_still_see_you_or_is_asleep():
    mover, neck, face, clock = setup(state="listening")
    mover.look_at(20)
    assert not mover.search()                                    # still facing where you were
    mover, neck, face, clock = setup(dozing=True)
    assert not mover.search()
    mover, neck, face, clock = setup(state="listening")
    mover.search()
    face.dozing = True                                           # dozed off mid-sweep: stop
    run(mover, clock, 0.2)
    assert mover.searching is None


def test_the_sweep_can_be_tuned_from_bolt_env(monkeypatch):
    monkeypatch.setenv("HEAD_SEARCH_RANGE", "500")
    monkeypatch.setenv("HEAD_SEARCH_SPEED", "nonsense")
    mover, neck, face, clock = setup()
    assert mover.search_range == 90                              # never past the neck's limit
    assert mover.search_speed == H.SEARCH_SPEED                  # a typo falls back to the default
