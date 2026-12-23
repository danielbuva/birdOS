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

**On A, build 15 with Loader 1, started from memory, 2026-12-23.** Linux time in ms, median and range
of five starts each, alternating:

| | Today's menu | Shelf, second version |
| --- | --- | --- |
| Usable | 128 (127-131) | 133 (132-135) |
| Storage ready | 427 (425-429) | 428 (425-434) |
| Applications ready | 790 (780-800) | 790 (790-810) |

- The first version read about 20 cartridge pictures as soon as storage was there. Applications came
  300 ms later and storage 31 ms. The card now belongs to the start until `application-contract-ready`;
  after that one picture at a time is read at idle priority. The storage signal is answered first.
- Fourth version, four starts each: usable 135.5 against 128, storage 433.5 against 430, applications 855 against
  790. It had gone back to the last used cartridge at power-on and read its pictures while the applications loaded.
  The fifth version stays on the first cartridge until a game has been played. **Not measured on a unit yet.**
- Separately, in about one start of six, `bird-mounts` takes 80 to 150 ms instead of 45 and applications wait for
  it, with either menu.
- Motion, fourth version: 2 late pictures in 1,119 for steps, holding, letters, consoles and settings, drawing 7 to
  8.5 ms on average for the shelf. The picker's movement does not hold 60 Hz: 7 late in 68, and 20 in 29 when
  pressing inside it, worst drawing 23 ms. The fifth version shares pictures over 120,000 pixels between three
  cores: 2.5 to 3 times faster on a computer. **Not measured on a unit yet.**
- Early archive, the menu's part packed: 453,836 bytes with today's menu, 428,701 with this one
  (`split.py --light`). Unpacked 1.0 against 2.9 MB.

**On a computer:** shelf, picker and settings matched slot's own frames in the first version, with at most 0.1% of
the pixels visibly different and up to 9% on see-through cartridges while they fade. Later changes to
drawing alter about 300 edge pixels while cartridges fade.

**In the emulated handheld** (build with `-DSLOT_COPY`, because its framebuffer is watched page by page and
several cores writing to it wait for the watcher): no processor time and no wake-up in 4 s of standing still.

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
