# LittleGPTracker

The handheld music tracker in the style of LSDj, from
[djdiskmachine's fork](https://github.com/djdiskmachine/LittleGPTracker), GPL-3.0 (first written by
Marc Nostromo, BSD). This folder is the birdOS [app recipe](../../docs/APPS.md): a pinned commit,
five patches, a start script and the button and sound settings. The engine is not changed.

State: **the package builds, and under qemu it loads a song and keeps the work when stopped. Playing,
rendering and the buttons have not been tried. On no unit.**

## Using it

| What | Where |
| --- | --- |
| Menu | Create > Music > LittleGPTracker |
| Songs | `MEDIA/CREATE/LittleGPTracker/lgpt...` folders, one per song |
| Sample library (WAV) | `MEDIA/CREATE/LittleGPTracker/samplelib`. **Empty at first**: the tracker is silent until samples are put there |
| Rendering to a file | Project screen > RENDER, then play. The file moves to `MEDIA/LISTEN/LittleGPTracker` under the song's name when the tracker starts or closes |
| Saving | Project screen > Save. The exit chord keeps unsaved work beside the song, and it comes back next time. "Load song" goes back to the saved one. Project screen > Exit throws changes away, after asking |
| Controls | Not explained on screen. [Upstream's quick start](https://github.com/djdiskmachine/LittleGPTracker/blob/master/docs/wiki/quick_start_guide.md) |

## What birdOS changes

| Patch | Why |
| --- | --- |
| `0001-safe-save` | Upstream writes over the song file. Now a new file is written, put on the disk and renamed over it |
| `0002-pad-by-name` | Upstream reads raw button numbers. A pad SDL knows is read by name, so one `mapping.xml` fits |
| `0003-keep-work-on-exit` | Upstream drops unsaved work when the system closes it |
| `0004-last-song` | The last song was remembered beside the program, which is read-only here |
| `0005-leave-at-once` | Closing crashed about half the time under qemu while playback objects were torn down. It now leaves as soon as everything is written (12 of 12 closes clean) |

`config.xml` asks for 48 kHz and 4 buffers of 256 frames. Upstream's Linux default is 8 of 1024,
almost 0.2 s behind the buttons.

## Build

`python3 -B tools/apps/app.py build lgpt KEY OUT`, with the same needs as [Kerf](../kerf/README.md#build).
The package is under 0.4 MB.

## Owed on a handheld

1. Every button does what the quick start says, in the screen under bird-kiosk (640x480 centered).
2. Sound without crackle at these buffers, and the press-to-sound delay.
3. Make, save, render, leave with the exit chord, reopen, and play the render from Listen.
4. CPU use and battery drain while idle and while playing.

Still wanted: a starter set of our own drum samples, and the button combinations on screen.
