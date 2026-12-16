"""
LESSON: the Studio's LIVE tab, and why the brain sits in the middle
===================================================================
The Studio runs in your browser, which talks to the BRAIN (the mini PC). Riley's body (the Pi)
also talks to the brain, but the brain never calls the Pi: the Pi does all the asking. So the
live tab works like a pigeonhole on each side:

  * STATUS: every few seconds the Pi hands in a note of how she is (awake or dozing, her mood,
    Wi-Fi, temperature, power, where her head is). The page reads the newest note.
  * COMMANDS: when you tap a face or drag her head, the page leaves a note for the Pi. The Pi checks
    twice a second and acts on whatever's waiting.

Every command is checked HERE, before it's queued: the kinds allowed, the lengths, the angles. A web
page can't be trusted to keep to the rules, and neither can anything pretending to be one.
"""
import re
import threading
import time
from collections import deque

FACE_NAME = re.compile(r"^[a-z][a-z_]{0,29}$")
MAX_SAY = 300
ONLINE_FOR = 15.0          # a status note older than this: she's offline (or the Pi's stopped)
STATUS_KEYS = {"state": str, "mood": str, "wifi": (int, float), "temperature": (int, float), "power": str,
               "power_dips": int, "pan": (int, float), "tilt": (int, float), "head": str, "camera": bool, "cpu": (int, float),
               "talking_level": int, "focus_left": int, "focus_nudges": int,
               "sitting": int}
WATCHED_FOR = 5.0          # the Live tab asked for the status this recently: someone's watching
MAX_LEVELS = 120


class CommandError(ValueError):
    """A command that isn't allowed. The message says why."""


def check(command):
    """A tidy, safe copy of a command from the Studio, or CommandError."""
    if not isinstance(command, dict):
        raise CommandError("A command must be a JSON object.")
    kind = command.get("kind")
    if kind == "face":
        name = str(command.get("name", ""))
        if not FACE_NAME.match(name):
            raise CommandError("That isn't one of her faces.")
        seconds = command.get("seconds", 5)
        if not isinstance(seconds, (int, float)) or not 1 <= seconds <= 30:
            raise CommandError("Show a face for 1 to 30 seconds.")
        return {"kind": "face", "name": name, "seconds": float(seconds)}
    if kind == "say":
        text = str(command.get("text", "")).strip()
        if not text:
            raise CommandError("Type something for her to say.")
        if len(text) > MAX_SAY:
            raise CommandError(f"Keep it under {MAX_SAY} characters.")
        mood = command.get("mood")
        out = {"kind": "say", "text": text}
        if mood and FACE_NAME.match(str(mood)):
            out["mood"] = str(mood)
        gesture = command.get("gesture")
        if gesture in ("shake", "nod"):
            out["gesture"] = gesture
        return out
    if kind == "head":
        try:
            pan, tilt = float(command.get("pan", 0)), float(command.get("tilt", 0))
        except (TypeError, ValueError):
            raise CommandError("Pan and tilt must be numbers.")
        return {"kind": "head", "pan": max(-90.0, min(90.0, pan)), "tilt": max(-20.0, min(20.0, tilt))}
    if kind == "camera":
        try:
            zoom, brightness = float(command.get("zoom", 1)), int(command.get("brightness", 0))
        except (TypeError, ValueError):
            raise CommandError("Zoom and brightness must be numbers.")
        focus = command.get("focus", "auto")
        if focus not in ("auto", "near", "far"):
            raise CommandError("Focus is auto, near or far.")
        return {"kind": "camera", "zoom": max(1.0, min(3.0, zoom)), "brightness": max(-5, min(5, brightness)), "focus": focus}
    if kind == "phone":
        level = command.get("sensitivity", 7)
        if not isinstance(level, (int, float)) or not 1 <= level <= 10:
            raise CommandError("Phone sensitivity is 1 to 10.")
        return {"kind": "phone", "sensitivity": int(level)}
    if kind == "focus":
        minutes = command.get("minutes", 25)
        if not isinstance(minutes, (int, float)) or not 1 <= minutes <= 180:
            raise CommandError("Focus for 1 to 180 minutes.")
        return {"kind": "focus", "minutes": int(minutes)}
    if kind in ("centre", "follow", "sleep", "wake", "focus_stop", "dance"):
        return {"kind": kind}
    raise CommandError("She doesn't know that command.")


class LiveDesk:
    def __init__(self, clock=time.monotonic, keep=20):
        self.clock = clock
        self._status, self._when = {}, None
        self._levels, self._watched = [], None
        self._commands = deque(maxlen=keep)    # a backlog can't grow forever if the Pi's away
        self._lock = threading.Lock()

    # the Pi's side
    def report(self, status):
        """The Pi's note. A short one (just the sound levels) keeps the rest of the last full note.
        Returns True if someone's watching the Live tab (so the Pi sends levels more often)."""
        levels = (status or {}).get("levels")
        if isinstance(levels, list):
            clean = [[int(l), k] for l, k in (x for x in levels[-MAX_LEVELS:] if isinstance(x, list) and len(x) == 2)
                     if isinstance(l, (int, float)) and k in ("voice", "sound", "her")]
            with self._lock:
                self._levels, self._when = clean, self.clock()
        if set(status or {}) <= {"levels"}:
            return self.watched()
        tidy = {}
        for k, kinds in STATUS_KEYS.items():
            v = (status or {}).get(k)
            if isinstance(v, kinds) and not (isinstance(v, bool) and kinds is not bool):
                tidy[k] = v[:40] if isinstance(v, str) else v
        with self._lock:
            self._status, self._when = tidy, self.clock()
        return self.watched()

    def watched(self):
        return self._watched is not None and self.clock() - self._watched < WATCHED_FOR

    def take(self):
        with self._lock:
            out = list(self._commands)
            self._commands.clear()
        return out

    # the page's side
    def status(self):
        with self._lock:
            self._watched = self.clock()                 # the Live tab is open: ask the Pi for the meter
            age = None if self._when is None else self.clock() - self._when
            return {"online": age is not None and age < ONLINE_FOR,
                    "seconds_ago": None if age is None else round(age, 1), **self._status, "levels": self._levels}

    def push(self, command):
        tidy = check(command)
        with self._lock:
            if tidy["kind"] in ("head", "camera", "phone"):   # dragging a slider: only the newest one matters
                self._commands = deque((c for c in self._commands if c["kind"] != tidy["kind"]), maxlen=self._commands.maxlen)
            self._commands.append(tidy)
        return tidy
