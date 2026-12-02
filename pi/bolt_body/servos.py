"""
Riley's neck: two MG90S servos on a PCA9685 servo board.

    python -m bolt_body.servos centre          both servos to the middle, and hold (for fitting the horns)
    python -m bolt_body.servos sweep pan       slowly to each end and back, one servo at a time
    python -m bolt_body.servos sweep tilt
    python -m bolt_body.servos set pan 30      turn to 30 degrees (- = the other way), then let go

Stop Riley first (sudo systemctl stop bolt-body) so nothing else is using the board.

LESSON: how a hobby servo knows where to go
===========================================
A servo listens for a pulse every 20 ms (50 times a second). The pulse's LENGTH is the position:
about 1.5 ms is the middle, shorter turns one way, longer the other. An MG90S covers about 180
degrees between 0.5 ms and 2.5 ms, so each degree is about 11 microseconds of pulse.

The PCA9685 makes those pulses for 16 servos at once, so the Pi doesn't have to: the Pi tells it
"on channel 0, a 1.5 ms pulse" once over I2C (two wires: SDA and SCL), and it keeps sending it.
It splits each 20 ms into 4096 steps, so a 1.5 ms pulse is 1.5 / 20 x 4096 = 307 steps.

LESSON: limits, and moving gently
=================================
The printed neck can turn about 90 degrees each way and nod about 20 degrees each way before
something would hit (docs/print/audit.py checked exactly those). LIMITS keeps every command inside
them, whatever asks. And a servo told to jump draws a big gulp of current all at once, so moves
here ease in and out, a few degrees at a time: kinder to the power supply, and it looks alive.
"""
import os
import sys
import time

ADDRESS = 0x40               # the PCA9685's usual I2C address (i2cdetect showed 40)
FREQUENCY = 50               # pulses a second
CENTRE_US = 1500             # the middle
US_PER_DEGREE = 2000 / 180   # 500 to 2500 microseconds = 180 degrees
LIMITS = {"pan": 90.0, "tilt": 20.0}          # degrees each way: what the printed neck allows
SPEED = 60.0                 # degrees a second, for gentle moves

# registers on the PCA9685 chip
MODE1, PRESCALE, LED0_ON_L = 0x00, 0xFE, 0x06
SLEEP, AUTO_INCREMENT, RESTART = 0x10, 0x20, 0x80
FULL_OFF = 0x10              # bit 4 of a channel's OFF_H register: no pulses at all (the servo goes limp)


class Board:
    """The PCA9685, over I2C. bus can be anything with write_byte_data / read_byte_data (tests use a fake)."""

    def __init__(self, bus=None, address=ADDRESS, frequency=FREQUENCY):
        if bus is None:
            from smbus2 import SMBus
            bus = SMBus(int(os.environ.get("I2C_BUS", "1")))
        self.bus, self.address = bus, address
        prescale = round(25_000_000 / (4096 * frequency)) - 1           # its clock is 25 MHz
        self.bus.write_byte_data(address, MODE1, SLEEP)                 # the rate can only change while asleep
        self.bus.write_byte_data(address, PRESCALE, prescale)
        self.bus.write_byte_data(address, MODE1, AUTO_INCREMENT)        # wake up
        time.sleep(0.005)                                               # its clock needs 0.5 ms to settle
        self.bus.write_byte_data(address, MODE1, AUTO_INCREMENT | RESTART)
        self.period_us = 1_000_000 / frequency

    def pulse(self, channel, microseconds):
        """Send this channel a pulse this long, 50 times a second, until told otherwise."""
        steps = max(0, min(4095, round(microseconds / self.period_us * 4096)))
        base = LED0_ON_L + 4 * channel
        for offset, value in enumerate((0, 0, steps & 0xFF, steps >> 8)):   # on at step 0, off at `steps`
            self.bus.write_byte_data(self.address, base + offset, value)

    def release(self, channel):
        """No more pulses: the servo stops pushing and can be turned by hand."""
        base = LED0_ON_L + 4 * channel
        self.bus.write_byte_data(self.address, base + 2, 0)
        self.bus.write_byte_data(self.address, base + 3, FULL_OFF)


class Neck:
    """Pan and tilt, in degrees from the middle, kept inside LIMITS and moved gently."""

    def __init__(self, board=None, sleep=time.sleep):
        self.board = board or Board()
        self.sleep = sleep
        self.channel = {"pan": int(os.environ.get("SERVO_PAN_CHANNEL", "0")),
                        "tilt": int(os.environ.get("SERVO_TILT_CHANNEL", "1"))}
        # If a servo turns the wrong way, flip it here rather than rewiring (SERVO_TILT_REVERSE=1)
        self.sign = {name: -1 if os.environ.get(f"SERVO_{name.upper()}_REVERSE", "0") in ("1", "yes", "true") else 1
                     for name in ("pan", "tilt")}
        self.trim = {name: float(os.environ.get(f"SERVO_{name.upper()}_TRIM", "0")) for name in ("pan", "tilt")}
        self.angle = {"pan": None, "tilt": None}       # unknown until we first send it somewhere

    def clamp(self, name, degrees):
        limit = LIMITS[name]
        return max(-limit, min(limit, float(degrees)))

    def microseconds(self, name, degrees):
        return CENTRE_US + self.sign[name] * (self.clamp(name, degrees) + self.trim[name]) * US_PER_DEGREE

    def put(self, name, degrees):
        """Straight there (only for small steps, or the very first command)."""
        degrees = self.clamp(name, degrees)
        self.board.pulse(self.channel[name], self.microseconds(name, degrees))
        self.angle[name] = degrees

    def move(self, name, degrees, speed=SPEED, step=0.02):
        """Ease from where it is to `degrees`: slow at the start and the end, never faster than `speed`."""
        target = self.clamp(name, degrees)
        start = self.angle[name]
        if start is None:                             # where is it now? We don't know: go straight there, once
            self.put(name, target)
            return
        distance = target - start
        n = max(1, round(abs(distance) / speed / step * 1.5))   # 1.5: an eased move's top speed is 1.5x its average
        for i in range(1, n + 1):
            f = i / n
            eased = f * f * (3 - 2 * f)                          # "smoothstep": 0 -> 1, flat at both ends
            self.put(name, start + distance * eased)
            self.sleep(step)

    def centre(self):
        """Both to the middle, one at a time (one gulp of current at a time)."""
        for name in ("pan", "tilt"):
            self.put(name, 0.0)
            self.sleep(0.4)

    def release(self):
        for name in ("pan", "tilt"):
            self.board.release(self.channel[name])


def _main(args):
    neck = Neck()
    try:
        if args[:1] == ["centre"] or args[:1] == ["center"]:
            neck.centre()
            print("Both servos are in the middle and holding. Fit the horns now (see the assembly booklet).")
            input("Press Enter when you're done, to let them go limp... ")
        elif args[:1] == ["sweep"] and len(args) == 2 and args[1] in LIMITS:
            name, limit = args[1], LIMITS[args[1]]
            print(f"Sweeping {name}: middle, then {limit:g} degrees each way, slowly. Ctrl+C stops it.")
            neck.put(name, 0.0)
            neck.sleep(0.5)
            for target in (limit, -limit, 0.0):
                print(f"   -> {target:+g} degrees")
                neck.move(name, target, speed=30)
                neck.sleep(0.5)
        elif args[:1] == ["set"] and len(args) == 3 and args[1] in LIMITS:
            name, degrees = args[1], float(args[2])
            neck.put(name, 0.0) if neck.angle[name] is None else None
            neck.move(name, degrees, speed=30)
            print(f"{name} at {neck.angle[name]:+g} degrees" + ("" if neck.angle[name] == degrees else
                                                                  f" (as far as the neck allows: {LIMITS[name]:g})"))
            neck.sleep(1.0)
        else:
            print(__doc__.split("LESSON")[0].strip())
            return 1
    except KeyboardInterrupt:
        print()
    finally:
        neck.release()
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
