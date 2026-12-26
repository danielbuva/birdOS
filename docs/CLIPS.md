# Clips: the last 30 seconds of a game

Something good just happened. **Menu + B**, or SAVE LAST 30 SECONDS in the in-game menu,
keeps it as a video with sound. It appears in Watch > Clips a few seconds after the game ends,
and [file sharing](TRANSFER.md) sends it to a phone as it is: MP4, H.264, AAC, 640x480 or 720x480.
Asked for by the owner on 2026-12-24.

**It does not work yet, and nothing offers it.** One number is missing: how the H700's encoder is
told that a picture is RGB. No public source has it, so [C has to find it](#on-c) in one run of about
a minute. The rest is written, on `main`, tested on a computer and in an emulated Linux, on no unit.
CLIPS under Manage > Content stays hidden until C has passed.

## How

The H700's video engine has an H.264 encoder that needs no firmware. It reads the picture that
is on the screen where it lies, so nothing copies it and the game is never asked.

| Piece | What it does |
| --- | --- |
| [`bird-clip`](../tools/system/bird-clip.c), the recorder | Starts beside a game, only while `Bird/state/clips` exists. After each refresh it asks which picture is up ([`bird-screen.h`](../tools/system/bird-screen.h)), has a new one encoded, and listens to what the speaker plays |
| [`bird-clip-ve`](../tools/system/bird-clip-ve.c), the driver | One picture in, one coded picture out. A module that only the recorder loads |
| `/run/bird/clip/ring` | The last half minute, in memory. Nothing goes to the card before somebody asks |
| [`bird-clip-save`](../tools/system/bird-clip-save.c), the saver | Copies the ring and returns. A child at idle priority writes the file under another name, waits for the card, and only then names it |
| `/run/bird/clip/hold` | While it exists, time stands still. The [in-game menu](GAME_MENU.md) makes it, so a clip skips the menu |

- **RetroArch is not changed**, nor any other program that plays games. Everything that ends on the
  primary plane can be recorded: RetroArch, PSP, DS, ports.
- **The menu's picture** comes back when the last program lets go of the display. So the game's
  owner (`bird-run.h`) ends the recorder and waits for it before the menu starts, 200 ms at most and 200 ms more after a KILL. One
  that is stuck in the driver even then is left behind, and `/run/bird/clip-stuck` keeps clips off until a restart.
- **Watch:** the saver leaves `/run/bird/clip/saved`, and the supervisor then renews the list behind the menu.
  A clip that is ready only after the game has ended is listed by the saver itself.
- **The saver has a group of its own**, `bird-clip.scope`. In the game's group the menu would wait for the clip, and
  leaving the game with Select and Start would end it. One is written at a time, also across two games (`clip/save.lock`).
- **At least 16 MB stay free** for saves. Below that the saver says NO ROOM FOR A CLIP.

### Why not from the buttons

A clip could also be made later from a saved moment and the buttons since. That costs nothing while playing, but
it gives the same pictures only in a freshly started emulator and only on six systems, one long GBA run went
wrong in the test, and PSP, DS and ports would have no clips.

## What it costs

| | Off | On |
| --- | --- | --- |
| A launch | One look for a file, after the game may start | One process two seconds into the game |
| Memory | 0 | 20 MB for the ring, about 3 MB of contiguous memory |
| Each picture | 0 | Others measured 1.6 ms of the encoder for 720x480 on an H700 handheld with Allwinner's library, conversion included. Ours: not measured |
| Leaving a game | 0 | 30 ms in the emulated Linux, which says little about C |
| The start | 0. The module is not loaded and the device tree does not name it | 0 |

The encoder reads each picture from the same memory the game uses. That is the one way left to
cost a frame, and only a unit can show it.

## What is not in a clip

- Bezels and scanlines: they lie on another plane.
- Messages and a menu that a game draws into its own picture are in it.
- Power off while a clip is being written loses that clip and nothing else.
- The driver and the [film decoder](VIDEO_DECODE.md)'s use the same hardware. Only one can be loaded.

## Tested off a handheld (2026-12-24)

- [`test-clip.py`](../kernel/rocknix/tests/test-clip.py): the driver's real register writes go to a pretend encoder,
  the recorder's code fills the ring, the saver writes the file, ffmpeg reads it. Every picture is exact and at its time,
  sound within 3 ms. Also a ring that went round, a still picture, no sound, too little, a second press in the same game or the next, an end after the game's.
- Linux 7.0.11 for ARM in QEMU, with its virtual display and the same pretend encoder in the driver: 2,459 pictures of a
  test game, none late, with the recorder on and off. The game owned the display although the recorder came first. A hold of three seconds
  was cut out, and time followed the pictures within one refresh. The console's picture came back when the recorder had ended.
- birdOS's audio session on a computer's PipeWire: the stream is linked, left and right are right, the speaker may still go to sleep. With
  eight busy programs on four cores a tone had no holes, after its thread got a priority of its own. Before that it had one.
- **Not tested:** the real encoder, the driver's clocks, reset and interrupt, colours, both programs built with birdOS's own SDK,
  and the full kernel recipe with the module. The driver compiles without warnings against 7.0.11.

## On C

Needs a build that has the module and the two programs. Order matters: CL1 decides whether the rest can run.

- **CL1, the missing number.** `modprobe bird-clip-ve`, then [`bird-clip-trial`](../tools/system/bird-clip-trial.c), built with the SDK. It
  encodes known colours in 96 ways and prints the best. Below 3 is right. The two words go to `/run/bird/clip-isp`, and
  `touch /storage/bird-data/Bird/state/clips` turns clips on for the next game. If none is right, stop: the
  picture then needs another way into the encoder.
- **CL2, never a late picture.** The same minute with clips on and off: SNES, a heavy N64 game, a PSP game and Soulcalibur.
  Late pictures and press to picture must be the same. Any difference rejects it for that kind of game.
- **CL3, a clip looks right.** Colours beside the screen, a flash and its sound together, no torn or mixed pictures.
- **CL4, leaving.** Ten exits on and off: time to the menu, and the menu's picture is there at once.
- **CL5, the rest.** Memory while on, heat and battery over 20 minutes, lid closed and opened, Menu + B twice, a full card,
  a DS game, a port, a TV.
- **CL6, with the owner.** Does the clip open and play on a phone, sent with file sharing?

**When CL1 to CL4 have passed:** write the numbers into `ISP_XRGB` and `ISP_XRGB_STRIDE` in the driver, remove the
`clip-isp` file from the recorder, and turn `manage.content.clips` in [menu.tsv](../launcher/menu.tsv) into a setting of store
`word` in the file `clips` (OFF without a value first, ON with `on`), with its texts in every language.

## Sources

The register order and names come from Bootlin's Cedrus encoder for the V3s (Paul Kocialkowski), and what the H616 family wants beyond it from
[Klebiano's sunxi-cedrus-h616-enc](https://github.com/Klebiano/sunxi-cedrus-h616-enc) and
[gilankpam's mabur-ground](https://github.com/gilankpam/mabur-ground), all GPL-2.0, as our driver is.
[rgsp-cast](https://github.com/codebutler/rgsp-cast) showed that an H700 handheld can do this beside an emulator, with Allwinner's closed
library. Nothing of that library is used here.
