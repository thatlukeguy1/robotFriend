"""
Focus mode: for a set time, Riley keeps an eye out for your phone and tells you to put it down.

LESSON: being sure before nagging
=================================
The object finder (objects.py) checks the camera about every 1.5 seconds. One sighting could be a
mistake (a dark remote, a wallet), so she only speaks up when she's seen a phone in 2 of the last 3
looks, about 3 seconds of you holding it. After a nudge she waits 45 seconds before nudging again, so
a quick reply to a message doesn't turn into a lecture. Everything happens on the Pi: no picture
leaves it, and nothing is kept.
"""
import random

LOOKS = 3            # how many recent looks count...
NEEDED = 2           # ...and how many of them must have seen a phone
QUIET_AFTER = 45.0   # seconds between nudges
NUDGES = ["Phone down. You've still got focus time left.", "Eyes off the phone, please.",
          "Is that phone more important than what you're doing?", "Back to it. Phone away.",
          "I can see that phone. Focus!"]


class FocusSession:
    def __init__(self, minutes, now, rng=None):
        self.ends = now + minutes * 60
        self.minutes = minutes
        self.looks = []
        self.nudges = 0
        self.last_nudge = -1e9
        self.rng = rng or random.Random()

    def left(self, now):
        return max(0, int(self.ends - now))

    def look(self, now, phone_seen):
        """One look from the camera. Returns "done", a nudge to say, or None."""
        if now >= self.ends:
            return "done"
        self.looks = (self.looks + [bool(phone_seen)])[-LOOKS:]
        if sum(self.looks) >= NEEDED and now - self.last_nudge >= QUIET_AFTER:
            self.last_nudge, self.looks = now, []
            self.nudges += 1
            return self.rng.choice(NUDGES)
        return None

    def summary(self):
        if self.nudges == 0:
            return f"Focus time's up: {self.minutes} minutes, and you didn't touch your phone once. Well done!"
        times = "once" if self.nudges == 1 else f"{self.nudges} times"
        return f"Focus time's up. I caught you on your phone {times}."
