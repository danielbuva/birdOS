# Warbler

birdOS as a classic music player: three stacked metal windows, green digits, a running title and
a spectrum, with a small yellow warbler on them. Two parts, each usable without the other:

It opens on your games as the list, and a window beside the player shows the chosen one's cover (Settings > Appearance > Home brings the places back). Covers are read one at a time, when no button waits.

| Part | What |
| --- | --- |
| **Warbler**, this folder | The menu theme ([look](../../launcher/warbler/warbler.h)): player window on top, the shut equalizer's bar saying where you are, the menu's rows in the list window |
| **Warbler Deck**, [`apps/warbler-deck`](../warbler-deck) | The player. Songs under Listen open in it |

State: in the source, **on no unit**. Host runs only.

## The menu

Every button does what it does in the plain menu. The green digits are the time of day in the
Clock app's zone. The running title is the lit row: its number, name, value and note, or what is
queued. The slider shows how far down the list you are. The chosen game's cover stands in a window
of its own beside the player. **The bars here are not sound:** they jump at a press and fall back.

## The player

Title, time and spectrum are the song's own, and the equalizer changes the sound.

| Button | |
| --- | --- |
| A | Play the lit song, or pause |
| X | Stop |
| L1, R1 | Song before, song after |
| Left, Right | 5 seconds back or on |
| L2, R2 | The player's volume |
| Y | Equalizer: Left and Right pick a slider, Up and Down move it, A on or off, X flat |
| Select | In order, repeat all, shuffle |
| Start | Every button on one card, also shown at the first start. X there takes the next skin |
| B | Leave. The music stops |

A closed lid keeps playing. While the panel is off nothing is measured or drawn.

One mpv plays. While the panel is lit a second one decodes the same file into a pipe at the pace
of the first, and the app measures 19 bands of that. The sound that is heard goes through
nothing for it.

The Deck help page draws before it needs a skin or a song list. Its buttons
stay live while it waits for the player. With no animation in view, input or
a player event wakes the page. A skin change reads and validates the new
block before giving up the old one. The drawing uses that block directly.
If the change fails the current skin and choice survive.

## Your own skin

Copy a classic skin file (`.wsz`) into `MEDIA/LISTEN/Warbler/` on the card. One skin is used by
itself; with several, Start then X goes through them and back to ours. The player turns it into
`skin.bin` in its own folder, which the menu reads once applications are ready. Until then the
menu shows our skin, so **with your own skin the menu changes its look once, shortly after it
appears**. A new choice reaches the menu when you leave the player.

A skin file is read as hostile ([`skin.py`](../warbler-deck/skin.py)): Python, nothing unpacked to
the card, sizes bounded, only plain or run-length BMPs, and a result of a fixed size that the menu
only checks for being whole. A picture that is missing or bad keeps ours. The list uses birdOS's
letters, not the skin's font.

## What it costs (host, never a handheld)

| | |
| --- | --- |
| Early program, gzip -9 | 233 KB. Ours is 220 KB plus a 388 KB wallpaper that a theme start leaves out, so about 375 KB less to load: about 16 ms sooner (estimate from 4.2 ms per 100 KB) |
| Before the first picture | Unpacks the 1.1 MB skin from 39 thousand runs. Not timed on an A53 |
| A press | A whole 720 x 480 frame is composed and copied, then up to about half a second of falling bars (the player window only) |
| Idle | A running title stops 8 s after a press. A wake once a minute for the clock until the screen dims, then none |
| Memory | About 2.5 MB over the plain menu: the skin and a frame |
| Player | 2.4% of one x86 core playing with spectrum (player, decoder and drawing), the equalizer about 1.5% more. About 120 MB resident for the two mpv, mostly shared libraries. **Battery not measured** |

The first attempt measured the spectrum with filters inside the playing mpv: 6% of an x86 core,
about 20 times the second decoder.

**To measure on a handheld** (`tools/look/trial.py` takes it): as built, `-DLOOK_ANIMATE_AFTER_APPS`
(no bars or running title before applications are ready) and `-DWARBLER_STILL` (none ever). The
player: CPU, battery with the lid shut and open, and whether the bars are in time with the speaker.

## Legal

Not legal advice. All art and code are ours. Nothing of Winamp is used: no code (its published
source may not be reused), no picture, font or default skin, and not its name on screen.

* **Look and layout.** Three stacked windows of these sizes are recognizably Winamp's, whose
  owner may claim the trade dress.
* **Skin format.** We read the file layout so a person can use a file they have. Skins belong to
  their makers, and many copy other people's art. **Ship none without the right to.**
* **Names.** "Warbler" has had no trademark search. "Winamp" appears only in our notes.
* **Patents.** None searched.

## Build

```sh
python3 -B tools/look/demo.py warbler /tmp/out      # film the real menu on a computer
python3 -B tools/warbler/generate.py                # after our skin changed
sh apps/warbler/build.sh FOLDER                     # the theme
CC=aarch64-birdos-linux-gnu-gcc sh apps/warbler-deck/build.sh FOLDER
./run-host-tests.sh warbler
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
