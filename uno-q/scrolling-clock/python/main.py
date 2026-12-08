# Scrolling LED clock - the Python (Linux) side.
# Its only job: answer "what time is it?" when the sketch asks.

from datetime import datetime          # Python's built-in date and time tools
from zoneinfo import ZoneInfo          # knows the UK's GMT/BST switch for us
from arduino.app_utils import *        # gives us Bridge and App

UK = ZoneInfo("Europe/London")         # the time zone we want


def get_time() -> str:
    """Return the current UK time as text, like '14:05'."""
    now = datetime.now(UK)             # ask Linux for the time, in UK time
    text = now.strftime("%H:%M")       # %H = hour (00-23), %M = minute
    print(f"Sketch asked for the time, sent {text}")   # shows in the console
    return text


# Put get_time on the Bridge under the name "get_time",
# so the sketch can call it by that name.
Bridge.provide("get_time", get_time)

# Start the app and keep it running until you press Stop.
App.run()
