"""
Noticing when Riley's power dips, and saying so.

LESSON: catching a dip that lasts a fraction of a second
========================================================
`vcgencmd get_throttled` (see ha_sensors.py) has two kinds of bit: "too low RIGHT NOW" (bit 0) and
"was too low at some point since start-up" (bit 16, which stays on). Checking once a second catches
anything longer than a second through bit 0. A shorter dip between two checks still shows up the
FIRST time as bit 16 switching on; after that, only the longer ones can be caught.

When a dip is caught, Riley:
  * writes it in the log, with the time (journalctl -u bolt-body shows it),
  * shows ⚡ on her screen for a few seconds,
  * holds her head still for a minute (the servos are the biggest sudden load), and
  * tells Home Assistant straight away: its "Power dips" sensor counts them, so an automation can
    send your phone a notification.

Low power is what damaged files on her SD card before, so a dip is worth knowing about every time.
"""
import threading
import time
from datetime import datetime

from .ha_sensors import read_throttled

UNDER_NOW, UNDER_SINCE = 1 << 0, 1 << 16
HEAD_REST = 60.0           # seconds the head stays still after a dip


class PowerWatch:
    def __init__(self, on_dip, read=read_throttled, clock=time.monotonic):
        self.on_dip, self.read, self.clock = on_dip, read, clock
        self.dips = 0
        self.last = None
        self.low = False

    def check(self):
        """One look. Returns True if a new dip started."""
        bits = self.read()
        if bits is None:
            return False
        new = False
        if bits & UNDER_NOW and not self.low:
            new = True                                      # it's low now, and wasn't last time
        elif self.last is not None and bits & UNDER_SINCE and not self.last & UNDER_SINCE:
            new = True                                      # a short one, between two checks
        self.low = bool(bits & UNDER_NOW)
        self.last = bits
        if new:
            self.dips += 1
            self.on_dip(self.dips)
        return new

    def run(self, every=1.0):
        while True:
            try:
                self.check()
            except Exception as e:                          # never let this stop her listening
                print(f"   ! power watch: {e}", flush=True)
                time.sleep(10)
            time.sleep(every)


def start(face=None, head=None, sensors=None):
    """Watch the power in the background. Returns the watcher (its .dips is the count)."""
    def dip(count):
        print(f"   ⚡ POWER DIP at {datetime.now():%H:%M:%S} (number {count} since she started): "
              "the supply went below the Pi's limit. Check the wiring (LEARN.md).", flush=True)
        if face is not None:
            try:
                face.show_prop("⚡", "low", seconds=6)
            except Exception:
                pass
        if hasattr(head, "rest_until"):
            head.rest_until = head.clock() + HEAD_REST
        if sensors is not None:
            try:
                sensors.publish()                           # Home Assistant hears now, not in 30 s
            except Exception:
                pass

    watch = PowerWatch(dip)
    if sensors is not None:
        sensors.readings.dips = lambda: watch.dips      # the "Power dips" sensor reads this
    if watch.read() is None:
        return None                                         # not a Pi (no vcgencmd): nothing to watch
    watch.check()                                           # the starting point (an earlier dip isn't new)
    watch.dips = 0
    threading.Thread(target=watch.run, name="power", daemon=True).start()
    return watch
