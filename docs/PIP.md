# Picture in picture

A small video over a game. **State: written, host tests only. In no build, run on no handheld.** The RetroArch side
compiles in a RetroArch tree on a computer. Nothing here ran on the H700's display.

## Using it

Open the [in-game menu](GAME_MENU.md) and choose **Video window**. It plays the video you watched last, from where
you left it, with its subtitles. **Menu + A** gives the buttons to the video and the game waits.

| Button | While the video has the buttons |
| --- | --- |
| Left stick | Moves the window freely |
| D-pad | Puts it against that side |
| L1, R1 | Smaller, bigger (220, 300 or 400 pixels wide) |
| A | Pause and play |
| L2, R2 | Back or on 10 seconds |
| Y | Hear the video or the game |
| X | Close the window |
| B or Menu | Back to the game |

The window's size and place are kept. **Settings > Screen & sound > Video window** takes the row away.
Without a window open, Menu + A pauses the game as before.

## Which games

The ones that leave the processor room: Game Boy to Game Boy Advance, NES, SNES, Mega Drive, Master System, PC Engine
and the other small consoles (`bird_pip_room` in [bird-pip.h](../tools/system/bird-pip.h)). Not PlayStation, Nintendo 64,
Dreamcast, Saturn or PSP, and not DS or ports, which don't run in RetroArch. The video is decoded in software on the
processor, so a 480p file is the sensible size. Larger ones are unmeasured.

## How it works

The panel has one plane above the game, the one [bezels](PICTURE_FRAMES.md) and the performance display use.

- [bird-pip](../tools/pip/bird-pip.c) is MPV as a library. It draws each picture, subtitles included, at the window's
  size into a file in memory, reads the buttons while the window has them, and saves the video's place as the
  full-screen player does.
- RetroArch copies the newest picture onto the plane before each of its own ([bird-frame.h](../tools/system/bird-frame.h)).
  While the video has the buttons it only shows its last picture again, so the game stands still.
- Nothing runs, and no game looks for anything, until somebody chooses Video window.

The plane has 16 levels of each color, so the video is dithered. A picture can tear where the copy and the
panel meet.

## Cost, not measured

The video's decoding and sound, and one copy of at most 240 KB per video picture. The game's own sound goes its usual
way, but a busier processor could still make it crackle: that is the first thing to check.
SYSTEM grows by libmpv. Tests: `test-bird-pip.py` (the real player with MPV's library) and `test-bird-frame.py`.
