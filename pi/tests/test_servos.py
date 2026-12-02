"""The neck's servos, with a pretend servo board (no Pi needed)."""
from bolt_body import servos
from bolt_body.servos import Board, Neck


class FakeBus:
    def __init__(self):
        self.regs = {}
        self.log = []

    def write_byte_data(self, address, register, value):
        self.regs[register] = value
        self.log.append((register, value))

    def read_byte_data(self, address, register):
        return self.regs.get(register, 0)


def pulse_steps(bus, channel):
    base = servos.LED0_ON_L + 4 * channel
    return bus.regs[base + 2] | (bus.regs[base + 3] << 8)


def test_the_board_is_set_to_50_pulses_a_second():
    bus = FakeBus()
    Board(bus)
    assert (servos.PRESCALE, 121) in bus.log                         # 25 MHz / (4096 x 50) - 1
    assert bus.log[0] == (servos.MODE1, servos.SLEEP)                  # asleep while the rate is set


def test_the_middle_is_a_1500_microsecond_pulse():
    bus = FakeBus()
    neck = Neck(Board(bus), sleep=lambda s: None)
    neck.centre()
    assert pulse_steps(bus, 0) == 307 and pulse_steps(bus, 1) == 307  # 1.5 ms of 20 ms, in 4096 steps


def test_it_never_goes_past_what_the_printed_neck_allows():
    bus = FakeBus()
    neck = Neck(Board(bus), sleep=lambda s: None)
    neck.put("tilt", 0)
    neck.move("tilt", 75)
    assert neck.angle["tilt"] == servos.LIMITS["tilt"]
    neck.put("pan", -500)
    assert neck.angle["pan"] == -servos.LIMITS["pan"]


def test_moves_ease_in_and_out():
    bus = FakeBus()
    neck = Neck(Board(bus), sleep=lambda s: None)
    neck.put("pan", 0)
    seen = []
    neck.put = lambda name, deg, _put=neck.put: (seen.append(deg), _put(name, deg))
    neck.move("pan", 60, speed=60)
    steps = [b - a for a, b in zip([0] + seen, seen)]
    middle = steps[len(steps) // 2]
    assert seen[-1] == 60
    assert steps[0] < middle / 4 and steps[-1] < middle / 4               # slow at both ends
    assert max(steps) <= 60 * 0.02 * 1.5 + 1e-9                            # never faster than the speed allows


def test_a_reversed_servo_turns_the_other_way(monkeypatch):
    monkeypatch.setenv("SERVO_TILT_REVERSE", "1")
    bus = FakeBus()
    neck = Neck(Board(bus), sleep=lambda s: None)
    neck.put("tilt", 10)
    assert neck.microseconds("tilt", 10) < servos.CENTRE_US


def test_letting_go_stops_the_pulses():
    bus = FakeBus()
    neck = Neck(Board(bus), sleep=lambda s: None)
    neck.centre()
    neck.release()
    base = servos.LED0_ON_L + 4 * 0
    assert bus.regs[base + 3] == servos.FULL_OFF
