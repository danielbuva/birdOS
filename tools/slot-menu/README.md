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
- **A game loads while its cartridge goes in.** The menu exits at once and a child ends the movement.

## Results so far

Computer and emulated handheld only. The start and the frame times on a unit are still owed.

- Shelf, chip picker and settings match slot's own frames: at most 0.1% of the pixels differ
  visibly, up to 9% on see-through cartridges while they fade (they are one flat picture here).
- Early archive, the menu's part packed: 453,836 bytes with today's menu in build 15, 423,227 with this one
  (`split.py --light`), 691,094 with the wood's colours untouched. Unpacked 1.0 against 2.6 MB. The
  program alone is 32 KB packed.
- In the emulated handheld it uses no processor time and does not wake in 4 s of standing still.

## Try it on a handheld, from memory

```sh
swap.py BOOT/bird-initramfs.cpio.gz slot-menu-early FIRST_DIR slot.cpio.gz
kernel/uboot-fast/jump/trial.py BOOT PAYLOAD OUT --initrd slot.cpio.gz --sample
```

The card needs `ui.pack` and `carts.pack` as `/storage/bird-data/Bird/themes/slot-ui.pack` and
`slot-carts.pack`. Without them the first screen still works. For today's menu started the same way pass
the installed archive as `--initrd`.
