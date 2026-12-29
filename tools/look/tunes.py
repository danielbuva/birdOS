#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The background tunes of our looks (docs/FRONTENDS.md, A look's tune). Every
note was written here for birdOS: nothing is recorded, transcribed or borrowed.

A tune is bars of eight steps (half beats), one string a bar, for each of three
parts. A step is a note ("E5", "F#3"), "-" to let the last one ring, or "." to
damp it. "tap" bars hold "t" (tick), "k" (thump), "b" (brush) or "-".

tools/look/sounds.py writes a look's tune beside its sounds; the player is
tools/system/bird-look-tune.h.    tunes.py LOOK OUT.wav   hears one (needs cc)"""
import struct
import sys

VOICES = ("none", "bell", "glass", "pluck", "flute", "chip", "organ", "mallet", "pad", "deep", "reed")
STEPS = 128
NAMES = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)
TAPS = {"-": 0, "t": 1, "k": 2, "b": 3}


def note(word):
    if word in "-.":
        return 0 if word == "-" else 1
    pitch, rest = NAMES[word[0]], word[1:]
    if rest[0] in "#b":
        pitch, rest = pitch + (1 if rest[0] == "#" else -1), rest[1:]
    number = 12 * (int(rest) + 1) + pitch
    assert 24 <= number <= 108, word
    return number


def line(bars):
    out = []
    for bar in bars:
        words = bar.split()
        assert len(words) == 8, f"not eight steps: {bar!r}"
        out += words
    return out


def tune(beats, lead, second, bass, tap=None):
    """(instrument, bars) for each part. A short part goes round within the loop."""
    parts = [(voice, line(bars)) for voice, bars in (lead, second, bass)]
    taps = line(tap) if tap else ["-"] * 8
    steps = max(len(words) for _, words in parts)
    assert steps <= STEPS and all(steps % len(words) == 0 for _, words in parts) and steps % len(taps) == 0

    def whole(values):
        return bytes(values * (steps // len(values))).ljust(STEPS, b"\0")
    out = struct.pack("<4sBB3B3x", b"TUN1", beats, steps, *(VOICES.index(voice) for voice, _ in parts))
    for _, words in parts:
        out += whole([note(w) for w in words])
    return out + whole([TAPS[w] for w in taps])


def birdcube():
    """A glass cube turning in the dark: slow, D dorian, wide intervals."""
    return tune(72,
        ("glass", ["A5 - - - E5 - - -", "- - D5 - - - - -", "F5 - - - C5 - - -", "- - B4 - - - - -",
                   "A5 - - - C6 - - -", "B5 - - - G5 - - -", "E5 - - - D5 - A4 -", "- - - - - - - -"]),
        ("bell", ["- - F4 - - - A4 -", "- - - - E4 - - -", "- - A4 - - - G4 -", "- - - - D4 - - -",
                  "- - E4 - - - A4 -", "- - D4 - - - B4 -", "- - G4 - - - F4 -", "- - E4 - - - - -"]),
        ("deep", ["D2 - - - - - - -", "- - - - A2 - - -", "F2 - - - - - - -", "- - - - G2 - - -",
                  "A2 - - - - - - -", "G2 - - - - - - -", "C2 - - - G2 - - -", "D2 - - - - - . -"]))


def wheelbird():
    """A walk with a player in the pocket: light plucked pop in F."""
    return tune(108,
        ("pluck", ["A4 - C5 - F5 - E5 C5", "D5 - - C5 - - A4 -", "Bb4 - D5 - G5 - F5 D5", "E5 - - D5 - C5 - -",
                   "A4 - C5 - F5 - G5 A5", "G5 - - F5 - - D5 -", "Bb4 - C5 D5 - F5 - E5", "F5 - - - - - . -"]),
        ("organ", ["C4 . - C4 . - C4 .", "D4 . - D4 . - D4 .", "D4 . - D4 . - D4 .", "E4 . - E4 . - E4 .",
                   "C4 . - C4 . - C4 .", "D4 . - D4 . - D4 .", "D4 . - D4 . - E4 .", "C4 . - C4 . - - ."]),
        ("deep", ["F2 - - F2 C3 - F2 -", "D2 - - D2 A2 - D2 -", "G2 - - G2 D3 - G2 -", "C2 - - C2 G2 - C3 -",
                  "F2 - - F2 C3 - F2 -", "D2 - - D2 A2 - D2 -", "Bb1 - - Bb1 C2 - C3 -", "F2 - - C2 F2 - . -"]),
        ["k - t - k t t -"])


def bladebird():
    """Air and light: long notes over soft chords, E major."""
    return tune(92,
        ("bell", ["- - B4 - E5 - F#5 -", "G#5 - - - - - - -", "- - A4 - C#5 - E5 -", "F#5 - - - D#5 - - -",
                  "- - B4 - E5 - G#5 -", "B5 - - - A5 - - -", "- - G#5 - F#5 - C#5 -", "E5 - - - - - - -"]),
        ("pad", ["G#3 - - - - - - -", "B3 - - - - - - -", "A3 - - - - - - -", "B3 - - - - - - -",
                 "G#3 - - - - - - -", "C#4 - - - - - - -", "A3 - - - F#3 - - -", "G#3 - - - - - . -"]),
        ("deep", ["E2 - - - - - E2 -", "G#2 - - - - - - -", "A2 - - - - - A2 -", "B2 - - - - - - -",
                  "E2 - - - - - E2 -", "C#2 - - - - - - -", "A2 - - - B1 - - -", "E2 - - - - - - ."]),
        ["- - b - - - b -"])


def egret():
    """A grid: the same four-note cell moved step by step, and much silence."""
    return tune(84,
        ("mallet", ["C5 - G4 - D5 - - -", "- - - - - - - -", "D5 - A4 - E5 - - -", "- - - - - - - -",
                    "E5 - B4 - G5 - - -", "- - - - - - - -", "D5 - A4 - E5 - - -", "- - G4 - - - - -"]),
        ("mallet", ["- - - - - - - -", "- - E4 - G4 - - -", "- - - - - - - -", "- - F4 - A4 - - -",
                    "- - - - - - - -", "- - G4 - B4 - - -", "- - - - - - - -", "- - - - C4 - - -"]),
        ("deep", ["C3 - - - - - . -", "- - - - - - - -", "D3 - - - - - . -", "- - - - - - - -",
                  "E3 - - - - - . -", "- - - - - - - -", "F3 - - - - - . -", "G2 - - - - - . -"]))


def jotter():
    """A pocket organizer's beeper playing for itself: G major, brisk and thin."""
    return tune(112,
        ("chip", ["D5 . B4 . G5 . D5 .", "E5 - D5 . B4 - . -", "C5 . E5 . A5 . E5 .", "F#5 - E5 . D5 - . -",
                  "D5 . B4 . G5 . B5 .", "A5 - G5 . E5 - . -", "C5 . D5 . E5 . F#5 .", "G5 - - - . - - -"]),
        ("chip", ["- - G4 . - - G4 .", "- - G4 . - - G4 .", "- - A4 . - - A4 .", "- - A4 . - - A4 .",
                  "- - G4 . - - G4 .", "- - G4 . - - G4 .", "- - A4 . - - C5 .", "- - B4 . D5 . B4 ."]),
        ("pluck", ["G2 - D3 - G2 - D3 -", "E2 - B2 - E2 - B2 -", "A2 - E3 - A2 - E3 -", "D2 - A2 - D2 - A2 -",
                   "G2 - D3 - G2 - D3 -", "C3 - G3 - C3 - G3 -", "A2 - E3 - D2 - A2 -", "G2 - D3 - G2 - . -"]),
        ["t - t - t - t t"])


def nightjar():
    """Lights far off at night: very slow, A minor, more quiet than notes."""
    return tune(60,
        ("flute", ["E5 - - - - - - -", "- - - - C5 - - -", "D5 - - - - - - -", "- - . - - - - -",
                   "G5 - - - - - E5 -", "- - - - A4 - - -", "C5 - - - B4 - - -", "A4 - - - - - . -"]),
        ("glass", ["- - - - - - B5 -", "- - - - - - - -", "- - - - A5 - - -", "- - - - - - - -",
                   "- - - - - - - -", "- - E6 - - - - -", "- - - - - - - -", "- - - - B5 - - -"]),
        ("pad", ["A2 - - - - - - -", "F2 - - - - - - -", "G2 - - - - - - -", "E2 - - - - - - -",
                 "C3 - - - - - - -", "F2 - - - - - - -", "D2 - - - E2 - - -", "A2 - - - - - - -"]))


def pigeonholes():
    """Wooden boxes, each with something in it: a cheerful mallet tune in C."""
    return tune(100,
        ("mallet", ["E5 - G5 E5 C5 - D5 -", "E5 - - - G4 - - -", "F5 - A5 F5 D5 - E5 -", "F5 - - - A4 - - -",
                    "E5 - G5 C6 - B5 G5 -", "A5 - - G5 E5 - - -", "D5 E5 F5 - B4 - D5 -", "C5 - - - - - . -"]),
        ("pluck", ["- - C4 . - - C4 .", "- - E4 . - - E4 .", "- - D4 . - - D4 .", "- - C4 . - - C4 .",
                   "- - E4 . - - E4 .", "- - C4 . - - C4 .", "- - D4 . - - F4 .", "- - E4 . G4 . E4 ."]),
        ("deep", ["C3 - - - G2 - - -", "C3 - - - E2 - - -", "D3 - - - A2 - - -", "D3 - - - F2 - - -",
                  "C3 - - - E3 - - -", "A2 - - - E2 - - -", "G2 - - - G2 - B2 -", "C3 - - G2 C3 - . -"]),
        ["t - - t t - - -"])


def pipit():
    """Music over the shop's ceiling speaker: an easy walk in B flat."""
    return tune(96,
        ("reed", ["D5 - - F5 - D5 C5 -", "Bb4 - - - . - - -", "Eb5 - - G5 - F5 Eb5 -", "D5 - - - . - - -",
                  "C5 - - Eb5 - D5 C5 -", "D5 - F5 - Bb5 - - -", "G5 - F5 Eb5 - D5 C5 -", "Bb4 - - - - - . -"]),
        ("organ", ["- F4 . - - F4 . -", "- D4 . - - D4 . -", "- G4 . - - G4 . -", "- F4 . - - F4 . -",
                   "- Eb4 . - - Eb4 . -", "- F4 . - - F4 . -", "- G4 . - - Eb4 . -", "- D4 . - - - - -"]),
        ("deep", ["Bb1 - D2 - F2 - A2 -", "G2 - F2 - D2 - B1 -", "C2 - Eb2 - G2 - Bb2 -", "Bb2 - A2 - G2 - F#2 -",
                  "F2 - Eb2 - D2 - C2 -", "Bb1 - D2 - F2 - G2 -", "C2 - Eb2 - F2 - A2 -", "Bb1 - F2 - Bb1 - . -"]),
        ["b - b t b - b t"])


def tern():
    """Gliding past in columns, in a swaying three: D major."""
    return tune(120,
        ("flute", ["F#5 - - - - - A5 -", "- - - - - - . -", "G5 - - - - - E5 -", "- - - - - - . -",
                   "F#5 - - - - - D6 -", "- - - - C#6 - B5 -", "A5 - - - - - E5 -", "- - - - - - . -",
                   "F#5 - - - - - A5 -", "B5 - - - - - . -", "G5 - - - - - B5 -", "A5 - - - - - . -",
                   "F#5 - - - E5 - D5 -", "- - - - E5 - - -", "D5 - - - - - - -", "- - - - - - . -"]),
        ("pluck", ["A3 D4 F#4 A4 F#4 D4 A3 D4", "B3 D4 F#4 B4 F#4 D4 B3 D4", "B3 E4 G4 B4 G4 E4 B3 E4",
                   "A3 C#4 E4 A4 E4 C#4 A3 C#4"]),
        ("deep", ["D2 - - - - - - -", "B1 - - - - - - -", "E2 - - - - - - -", "A1 - - - - - - -"]))


def treecreeper():
    """A small garden: plucked strings in five notes, and a wind chime."""
    return tune(66,
        ("pluck", ["E4 - - G4 A4 - - -", "- - D5 - - - C5 A4", "- - - - G4 - - -", "- - - - - - - -",
                   "C5 - - D5 E5 - - -", "- - D5 - C5 - A4 -", "G4 - - - A4 - - -", "- - - - - - - -"]),
        ("bell", ["- - - - - - - -", "- - - - - - - -", "- - - - - - E6 -", "A6 - G6 - - - - -",
                  "- - - - - - - -", "- - - - - - - -", "- - - - - - - D6", "- G6 - - E6 - - -"]),
        ("deep", ["A2 - - - - - . -", "- - - - - - - -", "G2 - - - - - . -", "- - - - - - - -",
                  "C3 - - - - - . -", "- - - - - - - -", "D3 - - - E3 - - -", "A2 - - - - - . -"]))


def xmbird():
    """Still water under glass: two slow chords apart, F lydian."""
    return tune(56,
        ("glass", ["- - A5 - - - E6 -", "- - - - B5 - - -", "- - G5 - - - D6 -", "- - - - - - - -",
                   "- - C6 - - - B5 -", "- - - - E5 - - -", "- - A5 - - - G5 -", "- - - - - - - -"]),
        ("pad", ["E4 - - - - - - -", "- - - - - - - -", "D4 - - - - - - -", "- - - - - - - -",
                 "E4 - - - - - - -", "- - - - G4 - - -", "F4 - - - - - - -", "E4 - - - - - - -"]),
        ("pad", ["F2 - - - - - - -", "- - - - - - - -", "G2 - - - - - - -", "- - - - - - - -",
                 "A2 - - - - - - -", "E2 - - - - - - -", "F2 - - - - - - -", "C2 - - - - - - -"]))


def bowerbird():
    """A desktop's demonstration song: square chords and a busy melody in A."""
    return tune(116,
        ("organ", ["E5 - A5 - G#5 E5 C#5 -", "D5 - F#5 - E5 - . -", "C#5 - E5 - A5 B5 C#6 -", "B5 - G#5 - E5 - . -",
                   "E5 - A5 - G#5 E5 C#5 -", "D5 - F#5 - B5 - A5 -", "G#5 F#5 E5 - B4 - G#4 -", "A4 - - - . - - -"]),
        ("chip", ["C#4 E4 A4 E4 C#4 E4 A4 E4", "D4 F#4 A4 F#4 D4 F#4 A4 F#4", "C#4 E4 A4 E4 C#4 E4 A4 E4",
                  "B3 E4 G#4 E4 B3 E4 G#4 E4", "C#4 E4 A4 E4 C#4 E4 A4 E4", "D4 F#4 B4 F#4 D4 F#4 B4 F#4",
                  "B3 E4 G#4 E4 B3 D4 E4 G#4", "C#4 E4 A4 E4 A4 - . -"]),
        ("deep", ["A2 . - - E2 . - -", "D2 . - - A2 . - -", "A2 . - - E2 . - -", "E2 . - - B2 . - -",
                  "A2 . - - E2 . - -", "B2 . - - F#2 . - -", "E2 . - - E2 . G#2 .", "A2 . E2 . A2 - . -"]),
        ["k - t - k - t t"])


TUNES = {f.__name__: f for f in (birdcube, wheelbird, bladebird, egret, jotter, nightjar, pigeonholes, pipit, tern,
                                 treecreeper, xmbird, bowerbird)}
