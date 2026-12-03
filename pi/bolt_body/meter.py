"""
What Riley hears, for the sound meter on the Studio's Live tab.

LESSON: a meter that doesn't get in the way
===========================================
Every piece of sound the microphone hands over (80 ms at a time) passes through MeterMic on its way
to whatever was listening: the wake word, the recorder, the interrupt check. MeterMic just notes how
LOUD it was and what kind of sound it probably was, then hands the sound on unchanged. Only those
numbers are kept, for the last 8 seconds; never the sound itself, and nothing at all leaves the Pi
unless the Live tab is open.

The kinds, coloured on the meter:
  * "voice": louder than talking needs to be (the same line she uses to decide you're speaking)
  * "sound": anything quieter (the room, a fan, a door)
  * "her":   while she's speaking herself (what the echo cancelling takes out)
"""
import time
from collections import deque

from .audio import loudness

KEEP_SECONDS = 8.0


def boost(frame, gain):
    """LESSON: turning the mic up in software. Every sample is multiplied by the gain, and anything that
    would go past the loudest a 16-bit number can hold is held there ("clipping") rather than wrapping
    round into a loud crackle. It makes quiet voices louder, and the room's hiss louder too."""
    import numpy as np
    samples = np.frombuffer(frame, dtype="<i2").astype(np.float32) * gain
    return np.clip(samples, -32768, 32767).astype("<i2").tobytes()


class MeterMic:
    def __init__(self, mic, body, clock=time.monotonic):
        self._mic, self._body, self._clock = mic, body, clock
        self.gain = 1.0                                              # Studio: mic volume (1 = as it comes)
        self.levels = deque(maxlen=int(KEEP_SECONDS / 0.08) + 5)     # (time, loudness, kind)

    def read(self):
        frame = self._mic.read()
        if self.gain != 1.0:
            frame = boost(frame, self.gain)
        try:
            level = loudness(frame)
            body = self._body
            if getattr(body, "playing", False):
                kind = "her"
            elif level >= body.speech_level():
                kind = "voice"
            else:
                kind = "sound"
            self.levels.append((self._clock(), int(level), kind))
        except Exception:                      # the meter must never get in the way of listening
            pass
        return frame

    def __getattr__(self, name):               # everything else (flush, count, position...) is the real mic's
        return getattr(self._mic, name)

    def recent(self, seconds=KEEP_SECONDS):
        """[[loudness, kind], ...] for the last few seconds, oldest first."""
        since = self._clock() - seconds
        return [[lvl, kind] for t, lvl, kind in list(self.levels) if t >= since]
