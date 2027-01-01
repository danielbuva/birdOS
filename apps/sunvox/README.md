# SunVox

[SunVox](https://warmplace.ru/soft/sunvox/) by Alexander Zolotov: a modular synthesizer with a
tracker. It is freeware, not open source. Its [license](https://github.com/warmplace/sunvox/blob/master/docs/license/sunvox.txt)
lets anyone pass copies on, so the package carries the unchanged official program, fetched from the
author's GitHub at build time. Nothing of SunVox is in our Git.

## Buttons

SunVox reads a mouse and a keyboard, no game pad. `pad.c` turns the pad into both, draws the
pointer and shows this list on the first start and on Select. It is MIT, because a closed program
loads it.

| Button | Does |
| --- | --- |
| Left stick | Pointer (L1 held: slow) |
| A | Click, hold to drag |
| R1 | Right click |
| Y held | Shift (drag between modules to connect them) |
| D-pad | Arrow keys |
| Right stick | Scroll |
| Start | Play / stop |
| B | Escape: close a dialog; on the main screen "Exit to OS?" |
| X | Delete |
| L2 | Undo |
| R2 | Edit mode on / off |
| Select | This list |

On the RG35XX SP, **M + X** switches the D-pad between arrow keys and
the pointer. This changes the [global choice](../../docs/DPAD_STICK.md).
In arrow mode hold **L1** and press **Up** or **Down** to scroll. In pointer
mode hold **L1** for fine movement. The first start uses a 640×480 window.
An existing configuration stays as the person left it.

The button list follows the system language. The app package includes a
small picture for each translation, drawn with the birdOS letters on the
build computer. On the first request for help, the adapter reads the chosen
sheet once. If it is missing or incomplete, the built-in English list still
works. SunVox itself keeps its own language.

## Files

Songs are in `CREATE/SunVox`, with the instruments and effects copied there on the first start. A
WAV exported into that folder is also copied to `LISTEN/SunVox`. The song being worked on is saved
when SunVox closes, also by the exit chord, and once a minute. SunVox writes that file in place, so
the start script keeps a copy of the last one that was whole and puts it back after a power cut.
Songs you save yourself are written the same way by SunVox and have no copy.

## Tests on a computer

[Button sheets](../../kernel/rocknix/tests/test-sunvox-help-sheets.py)
checks both button layouts in every packaged language, including fallback
when a sheet is damaged.

[Pad mapping](../../kernel/rocknix/tests/test-sunvox-pad-ordinary.py) uses the
real adapter with the pinned SDL2 headers and a local fake event sink.
[Stick response](../../kernel/rocknix/tests/test-sunvox-tilt-ordinary.py) checks
all 65,536 values, and the [help picture budget](../../kernel/rocknix/tests/test-sunvox-help-first-picture-budgets.py)
measures its isolated overlay. These do not start SunVox, play sound or
measure a handheld.

## Owed on a handheld

Built and tried on a computer only, with a virtual pad. Open: the pointer's speed with the real
stick, button names against the printed ones, the 1024-frame buffer (about 21 ms; no crackles with
a heavy song?), CPU load, and the time of the first start's copy.
