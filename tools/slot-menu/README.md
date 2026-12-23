# The cartridge shelf as a birdOS menu (experiment)

A test of one question: can a rich, animated menu live in the early start, drawn by the processor
alone? It redraws the shelf of [slot](https://github.com/slot-cfw/slot) (commit `cf33f97`) with its
own pictures and timings. No build uses it, today's menu is unchanged.

**License and credit.** Design, motion and pictures are slot's: GPL-3.0-or-later, art by Markus
(MarkusMaribu), console bezels CC BY-SA. The code here and in `launcher/slot-menu/` is
GPL-3.0-or-later for that reason, unlike the rest of birdOS. No picture, and nothing made from one, is in
this repository. slot asks that its name is kept for ports of slot itself, so a shipped version needs
its own name, and its own art or permission.

| Part | What it does |
| --- | --- |
| `launcher/slot-menu/slot-raster.h` | Draws a list of pictures row by row, only the rows and columns that changed |
| `launcher/slot-menu/slot-scene.h` | Every screen, movement and button |
| `launcher/slot-menu/slot-menu.c` | The program: panel, pad, card, battery, game start |
| `bake.rs` | Runs inside a slot checkout and writes its pictures as `ui.pack`, `carts.pack` and `slot-pack.h` |
| `split.py` | Takes the first screen out for the early archive |
| `build.sh` | Compiles the early and final programs |
| `play.c`, `compare.py`, `pairs.py` | Play an input script on a computer and compare it with slot's own frames |
| `guest-init.c`, `check-guest.py` | An emulated handheld: late pad, late card, root change, game start, return |
| `swap.py` | Puts it into a built early archive in place of today's menu |
| `pace.py` | Presses buttons on the handheld and reads a `-DSLOT_PACE` build's timings |

## How it works

- **The first screen is in the early archive**, everything else comes from the card. A picture that
  is not in memory yet shows as a plate in its label's colour. No frame waits for the card.
- **It draws behind the vertical blank into the panel's own buffer.** No second buffer, no graphics
  chip, no frame of delay. The price: a frame that wakes too late tears instead of being dropped.
- **Buttons are read right after the blank**, in every state. No animation blocks a press.
- **It sleeps while nothing moves**, apart from one look at the clock and battery each minute.
- **Large pictures are shared by three cores**, rows taken from the top so the beam stays behind. The two
  helpers sleep in the kernel otherwise. bird-launcher has no such thread and this is no reason to give it one.
- **A game loads while its cartridge goes in.** The menu exits at once and a child ends the movement.

## Results

**On A, build 15 with Loader 1, started from memory, 2026-12-23.** Fifth version, four starts each,
alternating, Linux time in ms, median and every start:

| | Today's menu | Shelf |
| --- | --- | --- |
| Usable | 127 (129, 127, 127, 127) | 131.5 (130, 132, 131, 133) |
| Storage ready | 429.5 (430, 426, 429, 431) | 431 (433, 429, 427, 434) |
| Applications ready | 795 (790, 780, 800, 880) | 825 (800, 790, 850, 940) |
| of which `bird-mounts` | 46, 45, 62, 125 | 46, 44, 101, 193 |

- **The menu is usable about 4 ms later.** The slow applications are the starts with slow mounts, a card write in
  bird-init that both menus meet. In the two starts each without it applications came at 800 and 790 against 790 and
  780. Four starts can't show whether the shelf adds a few ms there.
- **An early menu must leave the card alone until `application-contract-ready`.** The first version read about 20
  pictures at storage ready: applications 300 ms later, storage 31 ms. The fourth went back to the last used
  cartridge at power-on and read its pictures: applications about 65 ms later (four starts).
- **Motion holds 60 Hz: 1 late picture in 1,247** over steps, holding, reversing, the picker, presses inside its
  movement, letters, consoles and settings. Drawing takes 3 to 4 ms on average, a press is drawn after 8 to 15 ms on
  average and 23.6 at worst. With one core the picker missed 20 of 29 pictures when pressed inside its movement.
- Early archive, the menu's part packed: 453,836 bytes with today's menu, 428,701 with this one
  (`split.py --light`). Unpacked 1.0 against 2.9 MB.

**On a computer:** shelf, picker and settings matched slot's own frames in the first version, with at most 0.1% of
the pixels visibly different and up to 9% on see-through cartridges while they fade. Later changes to
drawing alter about 300 edge pixels while cartridges fade.

**In the emulated handheld** (build with `-DSLOT_COPY`, because its framebuffer is watched page by page and
several cores writing to it wait for the watcher): no processor time and no wake-up in 4 s of standing still.

## Worth taking over for a menu of our own

dani, 2026-12-23: the menu stays in the early start, and this is kept as a reference for building our own.
The ideas below are free to use. The code is GPL-3.0-or-later and slot's pictures are not ours, so a menu
under birdOS's own license writes its own code and draws its own art.

**Motion** (`slot-scene.h`)

| What | Value |
| --- | --- |
| Row of covers | critically damped spring, 16 per second, solved exactly for any time step, so a late picture never changes the path |
| Neighbours | 0.78 of the size, growing with the distance to the middle |
| Holding a direction | 400 ms, then steps of 110, 85, 65 and 50 ms |
| Name under the row | in 200 ms, still 1,200 ms, out 800 ms |
| Overlay | opens in 420 ms, closes in 320 ms, choice inside it moves in 180 ms |
| Refusal | 300 ms, 6 px, 14 shakes a second |
| Starting a game | cover goes in for 450 ms while the game already loads |

A press never waits for a movement: it changes the target, and the spring carries on from where it is. After a
pause, set the clock before reading the buttons. Otherwise a tap counts as a held button and an
overlay opens without its movement.

**Loading pictures**

- Early archive: only what the first view shows, plus one step to each side. Everything else is on the card.
- Stay on that first view at power-on. Going back to the last place costs card reads at the worst moment.
- Between storage ready and `application-contract-ready` read nothing unless somebody presses a button.
- After that read one picture at a time at idle priority, nearest first, small shared pictures before covers.
- Map the file and ask `mincore` before drawing. Show a plain cover until the picture is in memory.
- Answer the storage signal before anything else, and open every directory needed later at that moment: after the root
  moves, old paths are dead.
- Write the saved place only while nothing moves.

**What cost time, and what helped**

| Cost | Answer |
| --- | --- |
| Early archive: the wood was 473 KB packed | five of eight colour bits: 203 KB, no work for the program, not visible side by side |
| 300 ms and 65 ms later applications | the card rules above |
| 31 ms later storage | answer the signal at once, not with the next picture |
| Up to 150 ms gaps in motion | names and chips read ahead, never first touched while a picture is due |
| Large moving overlays, 17 to 23 ms a picture on one core | three cores take rows from the top; nothing is drawn under an opaque part; a shadow and its cover in one pass |
| Waiting for a helper core by spinning | look briefly, then sleep in the kernel |

Drawing straight into the panel's buffer right after the vertical blank worked on A: no tearing was measured in the shelf,
no second buffer, no extra frame of delay. The rows must stay ahead of the beam, about 32 us each.

## Compared with the original

| Part | State |
| --- | --- |
| Shelf: spring, scale, repeat, letters, names, wrap, three consoles, favorites | done |
| Emulator picker: lid, chips, hop, refusal | done |
| Cartridge going in and out, screen opening, failed start | done |
| Settings pages, about label, wallpaper tint, footer, battery, clock | done |
| A press | changed: acts at once in every movement; A and the menu button act on press, not on release |
| See-through cartridges | changed: one flat picture, slightly different while fading |
| Screen before the game's picture | changed: no pixel grid |
| Cart Studio, save-state pictures, guide, network and art pages, light theme, collections, date editor, button mapping, menu inside a game, sounds, Nintendo DS | missing |

## Try it on a handheld, from memory

```sh
swap.py BOOT/bird-initramfs.cpio.gz slot-menu-early FIRST_DIR slot.cpio.gz
kernel/uboot-fast/jump/trial.py BOOT PAYLOAD OUT --initrd slot.cpio.gz --sample
```

The card needs `ui.pack` and `carts.pack` as `/storage/bird-data/Bird/themes/slot-ui.pack` and
`slot-carts.pack`. Without them the first screen still works. For today's menu started the same way pass
the installed archive as `--initrd`.
