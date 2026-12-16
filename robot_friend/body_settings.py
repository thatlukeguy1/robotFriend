"""
LESSON: Settings for the body, kept by the brain
================================================
Riley's body (the Pi) does the speaking and listening, but you change things in
the Studio, which the BRAIN (the mini PC) serves. So the brain keeps the body's
settings, and the body asks for them every 30 seconds and applies any change
straight away: no SSH, no restart.

Every setting has limits, checked HERE (not just in the web page), so a typo or
a stray request can't set the volume to a million or make Riley wait forever.
"""

import json
import math
import threading
from pathlib import Path

# name: (label, lowest, highest, step, default)
NUMBERS = {
    "volume": ("Speaker volume (%)", 0, 100, 5, 100),
    "sleep_after_minutes": ("Minutes with nobody talking before she dozes off", 1, 120, 1, 10),
    "screen_off_minutes": ("Minutes with nobody talking before the screen turns off (0 = never)", 0, 240, 1, 0),
    "wake_threshold": ("How sure she must be she heard her name (lower = wakes more easily)", 0.2, 0.9, 0.05, 0.5),
    "wake_frames": ("How many checks in a row must hear her name (higher = fewer false wake-ups)", 1, 4, 1, 1),
    "interrupt_threshold": ("How sure she must be she heard her name WHILE SHE'S TALKING (lower = easier to "
                            "interrupt; too low and her own voice can stop her)", 0.4, 0.95, 0.05, 0.9),
    "listen_seconds": ("Seconds she waits for you to start talking after \"Yes?\"", 2, 10, 0.5, 4),
    "follow_up_seconds": ("Seconds she listens for your answer after asking a question (0 = don't)", 0, 10, 0.5, 5),
    "picture_seconds": ("Seconds a camera picture from Home Assistant stays on her screen", 5, 120, 5, 20),
    "touch_min_ms": ("Touch screen: ignore touches shorter than this, in milliseconds (higher = fewer accidental taps)",
                     20, 500, 10, 40),
    "touch_hold_seconds": ("Touch screen: seconds to hold it to turn her off", 2, 10, 1, 5),
    "motion_sensitivity": ("Camera: how small a movement wakes her screen (higher = notices smaller movements)",
                           1, 10, 1, 5),
    "quiet_from": ("Quiet hours start at (hour, 24-hour clock)", 0, 23, 1, 23),
    "quiet_until": ("Quiet hours end at (hour, 24-hour clock)", 0, 23, 1, 7),
    "head_size": ("Head movement: how big every move is (%)", 25, 150, 5, 100),
    "mic_gain": ("Microphone volume (%): boosts or quietens everything she hears", 50, 400, 25, 100),
    "speech_sensitivity": ("How quiet talking can be and still count (higher = hears quieter voices)", 1, 10, 1, 5),
    "camera_zoom": ("Camera zoom (1 = the whole view)", 1, 3, 0.25, 1),
    "night_brightness": ("Screen brightness at night (%)", 5, 100, 5, 25),
    "phone_sensitivity": ("Focus mode: how easily she spots a phone (higher = spots more, but more mistakes)", 1, 10, 1, 7),
    "camera_brightness": ("Camera brightness (0 = automatic)", -5, 5, 1, 0),
    "move_sit_minutes": ("Move reminder: minutes sitting before she tells you to get up", 1, 180, 1, 45),
    "move_break_minutes": ("Move reminder: minutes away that count as a break", 0.5, 30, 0.5, 2),
    "move_snooze_minutes": ("Move reminder: minutes \"later\" waits", 1, 60, 1, 10),
    "move_repeat_minutes": ("Move reminder: minutes before she asks again if you don't answer", 1, 60, 1, 10),
}
# name: (label, {value: what the Studio shows}, default). Pick-one-of settings.
CHOICES = {
    "christmas_hat": ("Christmas hat and snow 🎅 (on her screen and the chat page)",
                      {"auto": "Automatic: 25 November to 6 January", "on": "On", "off": "Off"}, "auto"),
    "greetings": ("Greetings", {"both": "When people get home and when she sees them", "home": "Only when people get home",
                                "desk": "Only when she sees someone she knows", "off": "Off"}, "both"),
    "recognise_faces": ("Recognise faces", {"on": "On", "off": "Off"}, "on"),
    "quiet_hours": ("Quiet hours: Home Assistant messages and welcome-homes go to the chat page silently",
                    {"on": "On", "off": "Off"}, "on"),
    "morning_brief": ("Morning brief when she first sees you", {"on": "On (5am to noon, once a day)", "off": "Off"}, "on"),
    "echo_cancel": ("Echo cancelling: take her own voice out of what the mic hears while she talks",
                    {"on": "On", "off": "Off"}, "on"),
    "camera_wakes": ("Camera: turn her screen on when she sees someone (checked on the Pi; no pictures leave it)",
                     {"on": "On", "off": "Off"}, "on"),
    "night_dim": ("Dim her screen at night (during quiet hours' times)", {"on": "On", "off": "Off"}, "on"),
    "sleep_screen": ("Her sleep screen", {"both": "Clock and weather", "clock": "Clock only", "off": "Nothing (just her face)"}, "both"),
    "clock_format": ("Clock", {"24": "24-hour (14:05)", "12": "12-hour (2:05)"}, "24"),
    "camera_focus": ("Camera focus", {"auto": "Automatic (follows what's in front)", "near": "Fixed: close, at the desk",
                                      "far": "Fixed: across the room"}, "auto"),
    "head_moves": ("Head movement: her neck moves with her moods", {"on": "On", "off": "Off (head stays still, facing forward)"}, "on"),
    "head_idle": ("Head movement while idle: glancing about when nobody's talking to her",
                  {"on": "On", "off": "Off (still until you talk to her)"}, "on"),
    "head_sleep": ("Head droops forward when she dozes", {"on": "On", "off": "Off"}, "on"),
    "head_follow": ("Turn to face you while she listens (camera on the Pi; no pictures leave it)",
                    {"on": "On", "off": "Off"}, "on"),
    "head_listen": ("Little nods while she listens", {"on": "On", "off": "Off"}, "on"),
    "head_think": ("Looks up and away while she thinks", {"on": "On", "off": "Off"}, "on"),
    "head_talk": ("Bobs on her louder words while she talks", {"on": "On", "off": "Off"}, "on"),
    "head_moods": ("Head poses for her moods (happy, sad, surprised, confused, sarcastic...)", {"on": "On", "off": "Off"}, "on"),
    "head_gestures": ("Shaking her head \"no\" and nodding \"yes\"", {"on": "On", "off": "Off"}, "on"),
    "head_lookaround": ("A look around when she announces something", {"on": "On", "off": "Off"}, "on"),
    "move_reminder": ("Move reminder: she tells you to get up after sitting a while", {"on": "On", "off": "Off"}, "on"),
    "move_quiet": ("Move reminder: silent during quiet hours' times", {"on": "On", "off": "Off (reminds you at any hour)"}, "on"),
}
OLD_VALUES = {True: "on", False: "off"}   # it used to be a tick box: saved settings from then still work
REPLIES = ("replies", "What she says when she hears her name (one per line; empty = a soft chime)",
           ["Yes?", "Mm-hm?", "I'm listening.", "What's up?", "Hi!"])
SLEEPY_REPLIES = ("sleepy_replies", "What she says when you wake her from a doze (one per line; empty = her usual replies)",
                  ["Hmm? Oh... yes?", "Mm... I'm awake. What's up?", "Oh! Sorry, I was dozing. Yes?",
                   "Hmm? ...I'm listening."])
MAX_REPLIES, MAX_REPLY_LENGTH = 10, 40

# How the Studio lays them out: groups with headers, and for each setting a short name
# (in bold, easy to scan) and one line of explanation underneath.
GROUPS = [
    ("Voice", ["volume"]),
    ("Hearing her name", ["wake_threshold", "wake_frames", "interrupt_threshold", "echo_cancel"]),
    ("Microphone", ["mic_gain", "speech_sensitivity"]),
    ("Listening to you", ["listen_seconds", "follow_up_seconds"]),
    ("Screen", ["sleep_after_minutes", "screen_off_minutes", "picture_seconds", "sleep_screen", "clock_format",
                "night_dim", "night_brightness"]),
    ("Touch screen", ["touch_min_ms", "touch_hold_seconds"]),
    ("Camera", ["camera_wakes", "motion_sensitivity", "camera_zoom", "camera_brightness", "camera_focus"]),
    ("People", ["greetings", "morning_brief", "recognise_faces"]),
    ("Quiet hours", ["quiet_hours", "quiet_from", "quiet_until"]),
    ("Focus mode", ["phone_sensitivity"]),
    ("Move reminder", ["move_reminder", "move_sit_minutes", "move_break_minutes", "move_snooze_minutes",
                       "move_repeat_minutes", "move_quiet"]),
    ("Extras", ["christmas_hat"]),
    # the Studio's MOVEMENT tab (her head): a third item says which tab a group goes on
    ("Overall", ["head_moves", "head_size"], "movement"),
    ("While nobody's talking to her", ["head_idle", "head_sleep"], "movement"),
    ("In a conversation", ["head_follow", "head_listen", "head_think", "head_talk"], "movement"),
    ("Moods and gestures", ["head_moods", "head_gestures", "head_lookaround"], "movement"),
]
NAMES = {
    "volume": ("Speaker volume", "How loud she talks, in %."),
    "wake_threshold": ("Name sensitivity", "How sure she must be she heard \"Hey Riley\". Lower = wakes more easily, "
                                           "but more false wake-ups."),
    "wake_frames": ("Checks in a row", "How many checks in a row must hear her name. Higher = fewer false wake-ups "
                                       "(from the TV, say)."),
    "interrupt_threshold": ("Interrupting her", "The same, WHILE she's talking. Lower = easier to stop her; too low "
                                                "and her own voice can stop her."),
    "listen_seconds": ("Wait for you to start", "Seconds she waits for you to start talking after \"Yes?\"."),
    "follow_up_seconds": ("Wait for your answer", "Seconds she listens after asking you a question (0 = she doesn't)."),
    "sleep_after_minutes": ("Doze off after", "Minutes with nobody TALKING to her before her sleepy face (being seen by the camera doesn't count)."),
    "screen_off_minutes": ("Screen off after", "Minutes with nobody talking to her OR seen by the camera before the screen turns off (0 = never)."),
    "picture_seconds": ("Camera pictures", "Seconds a picture from Home Assistant stays on her screen."),
    "touch_min_ms": ("Ignore brushes", "Touches shorter than this (milliseconds) don't count. Higher = fewer "
                                       "accidental taps."),
    "touch_hold_seconds": ("Hold to turn off", "Seconds to hold the screen to turn her off."),
    "camera_wakes": ("Screen on when she sees you", "Turns the screen on; she stays asleep until you talk or tap. Checked on the Pi: no pictures leave it."),
    "mic_gain": ("Mic volume", "Boosts (or quietens) everything the mic hears, before anything else listens. Raise it if "
                 "she struggles to hear you from across the room; too high and the room's noise gets loud too. "
                 "The Live tab's meter shows the difference."),
    "speech_sensitivity": ("Hears quieter voices", "How far above the room's background your voice must be to count as "
                           "talking (the dashed line on the Live tab's meter). Higher = notices quieter voices, but "
                           "also more noises. 5 = as she came."),
    "phone_sensitivity": ("Phone sensitivity", "How sure she must be it's a phone before it counts (she still needs "
                          "to see it in 2 of 3 looks). Higher = catches phones held low or tilted, but a remote or "
                          "a wallet may fool her. 7 = 30% sure; each step is 5% either way. Also on the Live tab."),
    "night_dim": ("Dim at night", "From the hour quiet hours start until they end, her screen fades down to the night "
                  "brightness; talking to her brings it up a little (to twice that). Uses quiet hours' From and Until, "
                  "even if quiet hours themselves are off."),
    "night_brightness": ("Night brightness", "How bright her screen is at night, in %. 25 is a soft glow."),
    "sleep_screen": ("Sleep screen", "While she dozes: the time above her closed eyes, and the weather (from Home "
                     "Assistant) below them."),
    "clock_format": ("Clock", "24-hour or 12-hour."),
    "camera_zoom": ("Zoom", "Zooms into the middle of her view (1 = all of it). Turning to face you allows for it."),
    "camera_brightness": ("Brightness", "Lighter or darker than her automatic setting (0 = automatic). For a dim room "
                          "or a bright window behind you."),
    "camera_focus": ("Focus", "Automatic follows whatever's in front. Fixed stops it hunting: close for someone at the "
                     "desk, far for across the room."),
    "head_moves": ("Head movement", "Everything below at once. Off = her head stays facing forward and still "
                   "(handy if the power dips: the Pi's log or Home Assistant shows them)."),
    "head_size": ("Size", "Every move bigger or smaller, in %. 100 = as designed."),
    "head_idle": ("Idle glancing", "When nobody's talking to her, her head follows her eyes' glances a little. Off = "
                  "it stays still (and the pan servo rests) until you talk to her."),
    "head_sleep": ("Sleepy droop", "Her head sinks slowly forward as she dozes off, and lifts when she wakes."),
    "head_listen": ("Listening nods", "Small slow nods while you talk, and a little lift when she hears her name."),
    "head_think": ("Thinking look", "She looks up and away while she works out an answer."),
    "head_talk": ("Talking bobs", "Small nods on her louder words while she speaks."),
    "head_moods": ("Mood poses", "A head pose for each mood: a double bob for happy, a drop for sad, a jump for "
                   "surprised, a look down and aside for confused, a turn away for unimpressed."),
    "head_gestures": ("Shake and nod", "A head shake when the answer's no or she can't do something, a nod for a "
                      "definite yes. Claude decides when."),
    "head_lookaround": ("Announcement look-around", "A lift and a look one way, then the other, while the chime plays "
                        "for a reminder, a timer or a Home Assistant message."),
    "head_follow": ("Turn to face you", "While she's listening or thinking, she turns towards the nearest face. Only "
                    "where faces are is worked out, on the Pi; no pictures leave it."),
    "motion_sensitivity": ("Movement sensitivity", "How small a movement turns her screen on. Higher = notices smaller ones."),
    "christmas_hat": ("Christmas hat and snow 🎅", "On her screen and the chat page. Automatic = 25 November to 6 January."),
    "greetings": ("Greetings", "Welcome people home (from their phones, via Home Assistant) and say hello when "
                               "she sees someone she knows. At most once every 3 hours each."),
    "echo_cancel": ("Echo cancelling", "While she talks, her own voice is subtracted from what the mic hears, "
                    "so \"Hey Riley\" gets through. The Pi's log says how much quieter it made her."),
    "morning_brief": ("Morning brief", "The first time she recognises you between 5am and noon, she gives you "
                      "the morning briefing instead of a hello. Once a day; asking her for it first counts."),
    "quiet_hours": ("Quiet hours", "Overnight, messages from Home Assistant (and welcome-homes) appear on the chat "
                    "page with a 🌙 instead of being said out loud or lighting her screen. Reminders and timers "
                    "you set still speak, and so does anything for someone at her desk."),
    "quiet_from": ("From", "The hour quiet hours start (23 = 11pm)."),
    "quiet_until": ("Until", "The hour they end (7 = 7am)."),
    "move_reminder": ("Move reminder", "She counts how long you've been sitting in front of her camera and tells you to "
                      "get up. Answer \"I moved\" (or tap her), \"later\", or \"give me 5 minutes\". If she can't see "
                      "you, she looks round before deciding anything. Minutes sitting is on the Live tab."),
    "move_sit_minutes": ("Sitting time", "Minutes sitting before the reminder."),
    "move_break_minutes": ("Break", "Away this long (and not found when she looks round) counts as a break: "
                           "the count starts again when you're back."),
    "move_snooze_minutes": ("Snooze", "How long \"later\" waits. \"Give me 5 minutes\" waits 5."),
    "move_repeat_minutes": ("Ask again", "No answer? She asks again after this long, while you're still sitting."),
    "move_quiet": ("Quiet at night", "No move reminders between quiet hours' From and Until, even if quiet hours "
                   "themselves are off."),
    "recognise_faces": ("Recognise faces", "Faces taught at the Pi (python -m bolt_body.faces enroll NAME). Only "
                                           "names leave the Pi: no pictures, no face data."),
}

DEFAULTS = ({name: spec[4] for name, spec in NUMBERS.items()} | {name: spec[2] for name, spec in CHOICES.items()}
            | {REPLIES[0]: list(REPLIES[2]), SLEEPY_REPLIES[0]: list(SLEEPY_REPLIES[2])})


class SettingsError(ValueError):
    """A setting is wrong. The message says which and why."""


def describe():
    """Everything the Studio needs to draw the form: labels, limits and defaults."""
    numbers = [{"key": k, "label": label, "min": low, "max": high, "step": step, "default": default}
               for k, (label, low, high, step, default) in NUMBERS.items()]
    choices = [{"key": k, "label": label, "options": [{"value": v, "label": text} for v, text in options.items()],
                "default": default} for k, (label, options, default) in CHOICES.items()]
    fields = {f["key"]: {**f, "kind": "number"} for f in numbers} | {f["key"]: {**f, "kind": "choice"} for f in choices}
    groups = [{"title": g[0], "tab": g[2] if len(g) > 2 else "body",
               "fields": [{**fields[k], "name": NAMES[k][0], "hint": NAMES[k][1]} for k in g[1]]}
              for g in GROUPS]
    lists = [{"key": key, "label": label, "default": default, "max": MAX_REPLIES, "maxLength": MAX_REPLY_LENGTH}
             for key, label, default in (REPLIES, SLEEPY_REPLIES)]
    return {"groups": groups, "numbers": numbers, "choices": choices, "replies": lists[0], "lists": lists}


def validate(data):
    if not isinstance(data, dict):
        raise SettingsError("Settings must be a JSON object.")
    tidy = {}
    for k, (label, low, high, _step, default) in NUMBERS.items():
        value = data.get(k, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise SettingsError(f"{label} must be a number.")
        if not low <= value <= high:
            raise SettingsError(f"{label} must be between {low} and {high}.")
        tidy[k] = value
    for k, (label, options, default) in CHOICES.items():
        value = data.get(k, default)
        value = OLD_VALUES.get(value, value) if isinstance(value, bool) else value
        if value not in options:
            raise SettingsError(f"{label} must be one of: {', '.join(options)}.")
        tidy[k] = value
    for key, _label, default in (REPLIES, SLEEPY_REPLIES):
        replies = data.get(key, default)
        if not isinstance(replies, list) or not all(isinstance(r, str) for r in replies):
            raise SettingsError("The replies must be a list of short phrases.")
        replies = [r.strip() for r in replies if r.strip()]
        if len(replies) > MAX_REPLIES:
            raise SettingsError(f"Up to {MAX_REPLIES} replies, please.")
        if any(len(r) > MAX_REPLY_LENGTH for r in replies):
            raise SettingsError(f"Keep each reply under {MAX_REPLY_LENGTH} characters: it's what she says before listening.")
        tidy[key] = replies
    return tidy


class BodySettingsStore:
    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def is_custom(self):
        return self.path.exists()

    def current(self):
        if self.path.exists():
            try:
                return validate({**DEFAULTS, **json.loads(self.path.read_text())})
            except (ValueError, SettingsError):
                pass  # a damaged file: fall back to the defaults rather than break the body
        return dict(DEFAULTS)

    def save(self, data):
        tidy = validate(data)
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(tidy, indent=2, ensure_ascii=False) + "\n")
            temp.replace(self.path)
        return tidy

    def reset(self):
        with self._lock:
            if self.path.exists():
                self.path.unlink()


def christmas_time(day):
    """LESSON: dates that wrap round the new year. The season starts on 25 November and ends
    on 6 January (Twelfth Night, when the decorations traditionally come down). It isn't one
    range from start to end, because January comes BEFORE November in the year: it's
    "on or after 25 Nov" OR "on or before 6 Jan". The Pi (pi/bolt_body/animate.py) and the
    browser (web/face.js) use the same rule."""
    return (day.month, day.day) >= (11, 25) or (day.month, day.day) <= (1, 6)


def hat_wanted(mode, day):
    return mode == "on" or (mode == "auto" and christmas_time(day))


def in_quiet_hours(settings, now):
    """Is `now` (a datetime) inside quiet hours? LESSON: hours that wrap past midnight. 23 to 7
    means "23 or later, OR before 7": one test can't do it, because 23 > 7."""
    if (settings or {}).get("quiet_hours", "on") != "on":
        return False
    start, end = int(settings.get("quiet_from", 23)), int(settings.get("quiet_until", 7))
    if start == end:
        return False
    return start <= now.hour < end if start < end else (now.hour >= start or now.hour < end)
