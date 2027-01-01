# Picture in picture

A small video plays over a game. RetroArch shows the window. The separate bird-pip program
plays the video with the MPV library.

## Using it

Open the [in-game menu](GAME_MENU.md) and choose **Video window**. It plays the video you watched last, from where
you left it, with its subtitles. If you [share the handheld](PLAYERS.md), the window chooses a video from your own
Recent list. Everyone shares the place in the video. **Menu + A** gives the buttons to the video and the game waits.

| Button | While the video has the buttons |
| --- | --- |
| Left stick | Moves the window freely |
| D-pad | Puts it against that side. On the RG35XX SP it moves freely in stick mode |
| L1, R1 | Smaller, bigger (220, 300 or 400 pixels wide) |
| A | Pause and play |
| L2, R2 | Back or on 10 seconds |
| Y | Hear the video or the game |
| X | Close the window |
| B or Menu | Back to the game |

On the **RG35XX SP**, press **M + A** to give the video the buttons. Press **M + X** while the window has the buttons to switch between
moving freely and snapping to an edge. This changes the [global D-pad choice](DPAD_STICK.md).
Press **B** to play with that choice. Press **X** alone to close the window.

Subtitles never have a box behind them. A file with its own look (ASS styles, or pictures as on a disc) is shown as it
is, so it gets small with the window. Plain text (SRT, WebVTT) is drawn white with a dark outline and enlarged so that
it can be read.

The window's size and place are kept. **Settings > Screen & sound > Picture-in-picture** takes the row away.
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
- No program runs, and no game looks for the window, until somebody chooses Video window.

The plane has 16 levels of each color, so the video is dithered. A picture can tear where the copy and the
panel meet.

## Cost with a window open, not measured

The video's decoding and sound, and one copy of at most 240 KB per video picture. The game's own sound goes its usual
way, but a busier processor could still make it crackle: that is the first thing to check.

## Cost if you never open one

Measured on builds made on a computer for the handheld's processor, not on a handheld.

| What | Cost |
| --- | --- |
| SYSTEM | About 0.94 MB more: libmpv 2.50 MB (0.89 MB compressed) and bird-pip 133 KB (45 KB) |
| RetroArch's file | 6 KB more code, 2 KB compressed |
| RetroArch's start | Nothing: it doesn't load libmpv, and none of the new code runs at start |
| RetroArch's memory | A few KB of its own code and variables. libmpv is loaded only by bird-pip |
| A game, each picture | One look at a variable. No file is looked for until a window was asked for |
| Tapping Menu | Nothing new |
| Menu + A with no window | One look for the window's file |
| Opening the in-game menu | Two looks for the window's file. In a game that can have a window, also the setting, two program files, the current player and the end of that player's log of launches (at most 8 KB) |
| The full-screen video player | The same size as before; it doesn't use the new library |

The sizes are from GCC 14 builds, stripped, compressed with zstd. libmpv was built without SDL2 and Wayland, which the
real recipe turns on, so the real one may be a little larger.

Tests include `test-bird-pip-recent.py` (the two lists and damaged entries), `test-bird-pip.py` (the real player with
MPV's library) and `test-bird-frame.py`.
