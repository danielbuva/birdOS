# Kerf

A sample slicer and 16-step sequencer: chop a sound with the two sticks, play the slices, build a
beat. By [David Marques](https://github.com/dferreiramarques/kerf), MIT. This folder is the birdOS
[app recipe](../../docs/APPS.md): a pinned commit, two patches and a start script. Kerf's engine is
not changed.

State: **the package builds and its start program runs under qemu. On no unit.**

## Using it

| What | Where |
| --- | --- |
| Menu | Create > Music > Kerf |
| Samples and projects (WAV, MP3, FLAC) | `MEDIA/CREATE/Kerf`, so file transfer or a computer can fill it. A demo beat is put there once |
| Exported songs | Start > Export song to WAV in the sequencer. They go to `MEDIA/LISTEN/Kerf` and show in Listen |
| Leaving | B in the library with nothing loaded, Start > Quit, Select + Start for a second, or the exit chord |
| Controls | On screen, and Start > Controls / help |

Work is saved by itself as it changes (Kerf's autosave, on here), so no way out loses it.

## What birdOS changes

| Patch | Why |
| --- | --- |
| `0001-save-flush-folder` | The folder is flushed after a project is renamed into place, so a power cut can't undo the save. Worth offering upstream |
| `0002-birdos` | Folders from the environment (the package is read-only), the library first with B leaving from it, song export to WAV, and a damaged project opening from the backup Kerf already keeps |

Upstream's self-updater is off because its script is not packaged. Updates come from the app store.

## Choosing between the music apps

SunVox and LittleGPTracker are not packaged yet. Why Kerf came first: it builds as it is against the
system's SDL2, saves safely, explains its controls on screen and has its own tests (37 pass with the
patches, on x86-64). LittleGPTracker (GPL-3.0) is the classic tracker and renders to WAV itself, but
overwrites its song file in place, which needs a patch first. SunVox is closed freeware: its terms for
passing the app on were not found, so a wrapper would start a copy the person adds.

## Build

`python3 -B tools/apps/app.py build kerf KEY OUT`. It needs Docker, or a Linux host with
`g++-aarch64-linux-gnu` and `libsdl2-dev:arm64`. The package is 1.5 MB.

## Owed on a handheld

Nothing here was measured on one.

1. Buttons and both sticks match the hints (A/B and X/Y not swapped).
2. No crackle at 256 frames and 48 kHz while four or more slices play; note the press-to-sound delay.
3. The exit chord right after an edit, then reopen: the edit is there.
4. Export, then play the file from Listen.
5. A USB microphone records (the handheld has none of its own).
6. CPU use and battery drain while idle on a page and while playing. Kerf wakes 100 times a second
   when nothing moves, which is a candidate for a patch.
