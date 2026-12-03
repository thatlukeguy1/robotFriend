"""
Riley's dance tune: a little original chiptune, made from maths on the Pi (no music file).

LESSON: making music from numbers
=================================
A note is a wave wiggling so many times a second: A is 440, and every note up the keyboard is
2^(1/12) times higher. A SQUARE wave (flipping between up and down) is the buzzy sound of old games;
a TRIANGLE wave is softer, good for the bass; a burst of random NOISE that dies away fast is a drum.
Each note fades in for a few milliseconds and away at the end, or it clicks. Add the parts together,
keep it from getting too loud, and that's the tune.

It runs at 150 beats a minute, so one beat is 0.4 s: exactly the beat of the dance (head.py's
KEYFRAMES["dance"]), so her head sways in time.
"""
import math
import random

import numpy as np

from .audio import RATE, to_wav

BEAT = 0.4                       # seconds: 150 beats a minute, the dance's beat
NOTE = {n: i for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}


def freq(name):
    """'C5' -> 523.25. Note number from A4 (440 Hz), 12 to an octave."""
    pitch, octave = name[:-1], int(name[-1])
    return 440.0 * 2 ** ((NOTE[pitch] + 12 * (octave + 1) - 69) / 12)


def tone(f, seconds, shape="square", volume=0.2):
    t = np.arange(int(RATE * seconds)) / RATE
    phase = (t * f) % 1.0
    wave = np.where(phase < 0.5, 1.0, -1.0) if shape == "square" else 4 * np.abs(phase - 0.5) - 1
    n = len(t)
    env = np.minimum(1.0, np.arange(n) / (RATE * 0.005)) * np.minimum(1.0, (n - np.arange(n)) / (RATE * 0.03))
    return volume * wave * env


def drum(seconds=0.12, volume=0.25, rng=None):
    rng = rng or random.Random(7)
    n = int(RATE * seconds)
    noise = np.array([rng.uniform(-1, 1) for _ in range(n)])
    return volume * noise * np.exp(-np.arange(n) / (RATE * 0.03))


# The tune: (beats from the start, note, length in beats). Original, written for Riley.
MELODY = [(0, "E5", .5), (.5, "G5", .5), (1, "A5", .5), (1.5, "G5", .5), (2, "E5", .5), (2.5, "D5", .5), (3, "C5", 1),
          (4, "E5", .5), (4.5, "G5", .5), (5, "A5", .5), (5.5, "C6", .5), (6, "B5", .5), (6.5, "A5", .5), (7, "G5", 1),
          (8, "A5", .5), (8.5, "A5", .5), (9, "G5", .5), (9.5, "E5", .5), (10, "G5", .5), (10.5, "E5", .5), (11, "D5", 1),
          (12, "C5", .5), (12.5, "E5", .5), (13, "G5", .5), (13.5, "C6", .5), (14, "B5", .5), (14.5, "G5", .5),
          (15, "C6", 1.5)]
BASS = [(b, n, 1) for b, n in [(0, "C3"), (1, "C3"), (2, "A2"), (3, "A2"), (4, "F2"), (5, "F2"), (6, "G2"), (7, "G2"),
                               (8, "F2"), (9, "F2"), (10, "G2"), (11, "G2"), (12, "C3"), (13, "A2"), (14, "G2"), (15, "C3")]]
LENGTH_BEATS = 18


def dance_tune(volume=1.0):
    """The tune as WAV bytes, about 7 seconds."""
    total = np.zeros(int(RATE * BEAT * LENGTH_BEATS))

    def add(start_beats, sound):
        i = int(RATE * BEAT * start_beats)
        total[i:i + len(sound)] += sound[:len(total) - i]

    for b, n, length in MELODY:
        add(b, tone(freq(n), BEAT * length * 0.9, "square", 0.12))
    for b, n, length in BASS:
        add(b, tone(freq(n), BEAT * length * 0.95, "triangle", 0.22))
    for beat in range(16):                                  # a drum on every beat, a lighter one in between
        add(beat, drum(volume=0.22))
        add(beat + 0.5, drum(0.06, 0.08))
    peak = np.max(np.abs(total)) or 1.0
    samples = np.clip(total / peak * 0.6 * volume, -1, 1)   # never louder than 60% of full: no harshness
    return to_wav([(samples * 32767).astype("<i2").tobytes()])
