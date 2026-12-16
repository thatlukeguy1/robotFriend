"""
The move reminder: Riley notices how long you've been sitting, and tells you to get up.

LESSON: a timer that watches you
================================
It works like the Uno R3 desk reminder (same numbers), but with Riley's camera instead of a distance
sensor:

  * When she first sees you, she starts counting ("sitting since ...").
  * Every couple of seconds she looks for you. Each time she sees you, she notes the time.
  * Away for MOVE_BREAK_MINUTES (2)? That was a break: the count starts again when you're back.
  * Sitting for MOVE_SIT_MINUTES (45)? She tells you to get up, and listens for your answer:
    "I moved" starts the count again, "later" snoozes her, and a tap (or the button) means "I moved".
  * No answer? She asks again every MOVE_REPEAT_MINUTES (10) while you're still sitting.

LESSON: one missed picture isn't "you've gone"
==============================================
Face finding misses now and then: you blink, look down, turn to the side. So she never counts a
single miss. She only wonders where you are after MOVE_LOST_SECONDS (20) with no face at all, and
even then she doesn't GUESS: she looks round for you first (the head's search, head.py). Only if the
look round finds nobody does the time count as away. And before she decides you've actually left
(which would reset the count) she looks round ONCE MORE. The same goes for the reminder itself:
if she can't see you when it's due, she looks before she speaks, so she doesn't nag an empty room.

This file only DECIDES. main.py does the looking, the head turning and the talking. That keeps the
decisions easy to test: pretend times go in, decisions come out (tests/test_move.py).

Settings (pi/bolt.env):
  MOVE_REMINDER=on          off = no move reminders
  MOVE_SIT_MINUTES=45       sitting this long -> a reminder
  MOVE_BREAK_MINUTES=2      away this long -> it counts as a break (the count starts again)
  MOVE_SNOOZE_MINUTES=10    "later" waits this long (or say a number: "give me 5 minutes")
  MOVE_REPEAT_MINUTES=10    no answer: ask again after this long
  MOVE_LOST_SECONDS=20      no face for this long -> look round for you
  MOVE_PERSON=              empty = anyone sitting there counts; a taught face's name = only them
  MOVE_QUIET_FROM=23        no reminders from this hour...
  MOVE_QUIET_UNTIL=7        ...until this hour (the same hours = never quiet)
Once you've saved the Studio's Body tab, its "Move reminder" settings win over these (like the rest).
"""
import os
import random
import re

SIT_MINUTES = 45
BREAK_MINUTES = 2
SNOOZE_MINUTES = 10
REPEAT_MINUTES = 10
LOST_SECONDS = 20
FRESH_SECONDS = 8          # seen this recently = "I can see you now": the reminder can go straight out
OKAY_MINUTES = 5           # "okay": she checks back this soon, in case you didn't go
ANSWER_MINUTES = 5         # how long after a reminder "I moved" / "later" still counts as an answer
QUIET_FROM, QUIET_UNTIL = 23, 7

FIRST = ["You've been sitting for {m} minutes. Time to get up and stretch your legs?",
         "That's {m} minutes in that chair. How about a little walk?",
         "{m} minutes sitting down! Stand up and move about for a bit?"]
AGAIN = ["Still sitting! It's been {m} minutes now. Up you get?",
         "{m} minutes. Come on, a quick stretch. Your back will thank you.",
         "I'm not letting this go. {m} minutes! Time to move?"]

WORD_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "fifteen": 15,
                "twenty": 20, "thirty": 30, "half an hour": 30, "an hour": 60}
MOVED = re.compile(r"\b(i('ve| have)? (moved|stretched|walked|stood up|been for a walk)|i did it|did it|done it"
                   r"|just did|i('m| am) back|already (did|moved|have)|done)\b")
LATER = re.compile(r"\b(later|not now|in a (bit|minute|while)|snooze|busy|minutes?|hang on|after this|no)\b")
OKAY = re.compile(r"\b(ok|okay|sure|fine|alright|all right|will do|going|yes|yeah|on my way|fair enough)\b")


def answer_kind(text, max_words=8):
    """What you said back: ("moved", None), ("later", minutes or None), ("okay", None), or None if
    it doesn't sound like an answer (a long sentence is a real question for the brain instead)."""
    said = re.sub(r"[^a-z0-9' ]", " ", (text or "").lower()).strip()
    if not said or len(said.split()) > max_words:
        return None
    if MOVED.search(said):
        return ("moved", None)
    if LATER.search(said):
        digits = re.search(r"\b(\d{1,3})\b", said)
        minutes = int(digits.group(1)) if digits else next(
            (n for w, n in WORD_NUMBERS.items() if re.search(rf"\b{w}\b", said)), None)
        return ("later", minutes if minutes and 1 <= minutes <= 120 else None)
    if OKAY.search(said):
        return ("okay", None)
    return None


def quiet_now(hour, start=QUIET_FROM, end=QUIET_UNTIL):
    """Is this hour inside the quiet hours? (23 to 7 crosses midnight; the same two = never.)"""
    if start == end:
        return False
    return start <= hour < end if start < end else hour >= start or hour < end


class MoveReminder:
    def __init__(self, sit_minutes=SIT_MINUTES, break_minutes=BREAK_MINUTES, snooze_minutes=SNOOZE_MINUTES,
                 repeat_minutes=REPEAT_MINUTES, lost_seconds=LOST_SECONDS, person="", quiet=(QUIET_FROM, QUIET_UNTIL),
                 rng=None):
        self.sit, self.brk = sit_minutes * 60, break_minutes * 60
        self.snooze_minutes, self.repeat = snooze_minutes, repeat_minutes * 60
        self.lost = lost_seconds
        self.fresh = min(FRESH_SECONDS, lost_seconds)
        self.person, self.quiet = person, quiet
        self.enabled = True
        self.rng = rng or random.Random()
        self.sitting_since = None      # when you sat down (None = nobody's sitting there)
        self.last_seen = None          # when she last saw you
        self.looked_at = None          # when she last started looking round for you
        self.nudged_at = None          # when she last reminded you (None = not yet, this sitting)
        self.nudges = 0
        self.snoozed_until = 0.0
        self.answered = True           # has the last reminder been answered?

    # ------------------------------------------------ what main.py tells it
    def saw_you(self, now):
        """The camera found you (or you're talking to her)."""
        self.last_seen = now
        if self.sitting_since is None:
            self.sitting_since = now
            return "arrived"
        return None

    def looking(self, now):
        """She's started looking round for you."""
        self.looked_at = now

    def nudged(self, now):
        self.nudged_at, self.answered = now, False
        self.nudges += 1

    def moved(self, now):
        """'I moved' (or a tap): the count starts again from now."""
        self.sitting_since = now if self.sitting_since is not None else None
        self.nudged_at, self.nudges, self.snoozed_until, self.answered = None, 0, 0.0, True

    def snooze(self, now, minutes=None):
        minutes = minutes or self.snooze_minutes
        self.snoozed_until, self.answered = now + minutes * 60, True
        return minutes

    # ------------------------------------------------ what it tells main.py
    def update(self, now, searching=False, can_search=True, may_remind=True):
        """One check. Returns "search" (look round for me), "remind" (tell them to move), "left"
        (they've been gone long enough: that was a break), or None (nothing to do)."""
        if searching or self.sitting_since is None:
            return None
        gone = now - self.last_seen
        looked = self.looked_at is not None and self.looked_at > self.last_seen
        if gone >= self.brk:
            # Before deciding you've left, she looks round once more (unless she can't).
            if can_search and not (looked and self.looked_at >= self.last_seen + self.brk):
                return "search"
            self.sitting_since, self.nudged_at, self.nudges, self.snoozed_until = None, None, 0, 0.0
            self.answered = True
            return "left"
        if gone >= self.lost and can_search and not looked:
            return "search"                                  # 20 s with no face: where did you go?
        if not (may_remind and self.due(now)):
            return None
        if gone < self.fresh:
            return "remind"
        if can_search and not looked:
            return "search"                                  # it's time, but where are you? look first
        return None                                          # looked, nobody there: wait

    def due(self, now):
        if now - self.sitting_since < self.sit or now < self.snoozed_until:
            return False
        return self.nudged_at is None or now - self.nudged_at >= self.repeat or (
            self.answered and self.snoozed_until and now >= self.snoozed_until)

    def waiting_for_answer(self, now, window=ANSWER_MINUTES * 60):
        return not self.answered and self.nudged_at is not None and now - self.nudged_at < window

    def minutes_sitting(self, now):
        return 0 if self.sitting_since is None else int((now - self.sitting_since) // 60)

    def set(self, enabled=None, sit_minutes=None, break_minutes=None, snooze_minutes=None, repeat_minutes=None,
            quiet=None):
        """New settings from the Studio, straight away. Switching off forgets who was sitting.
        Returns True if anything changed."""
        before = (self.enabled, self.sit, self.brk, self.snooze_minutes, self.repeat, self.quiet)
        if enabled is not None and enabled != self.enabled:
            self.enabled = enabled
            self.sitting_since, self.nudged_at, self.nudges, self.snoozed_until, self.answered = None, None, 0, 0.0, True
        if sit_minutes:
            self.sit = sit_minutes * 60
        if break_minutes:
            self.brk = break_minutes * 60
        if snooze_minutes:
            self.snooze_minutes = snooze_minutes
        if repeat_minutes:
            self.repeat = repeat_minutes * 60
        if quiet is not None:
            self.quiet = tuple(quiet)
        return before != (self.enabled, self.sit, self.brk, self.snooze_minutes, self.repeat, self.quiet)

    def is_quiet(self, hour):
        return quiet_now(hour, *self.quiet)

    def nudge_text(self, now):
        lines = FIRST if self.nudges == 0 else AGAIN
        return self.rng.choice(lines).format(m=self.minutes_sitting(now))


def _number(name, default, low, high):
    try:
        return max(low, min(high, float(os.environ.get(name, default))))
    except ValueError:
        return default


def from_env():
    """The reminder with bolt.env's settings (MOVE_REMINDER=off: made, but switched off, so the Studio
    can switch it on)."""
    m = MoveReminder(
        sit_minutes=_number("MOVE_SIT_MINUTES", SIT_MINUTES, 1, 240),
        break_minutes=_number("MOVE_BREAK_MINUTES", BREAK_MINUTES, 0.5, 30),
        snooze_minutes=_number("MOVE_SNOOZE_MINUTES", SNOOZE_MINUTES, 1, 120),
        repeat_minutes=_number("MOVE_REPEAT_MINUTES", REPEAT_MINUTES, 1, 120),
        lost_seconds=_number("MOVE_LOST_SECONDS", LOST_SECONDS, 6, 120),
        person=os.environ.get("MOVE_PERSON", "").strip(),
        quiet=(int(_number("MOVE_QUIET_FROM", QUIET_FROM, 0, 23)), int(_number("MOVE_QUIET_UNTIL", QUIET_UNTIL, 0, 23))))
    m.enabled = os.environ.get("MOVE_REMINDER", "on").lower() not in ("off", "0", "no", "false")
    return m
