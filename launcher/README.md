# birdOS launcher

[`bird-launcher.c`](bird-launcher.c) is a freestanding AArch64 program with
direct framebuffer and evdev ownership. The build compiles it twice, for the
early initramfs and for final-root recovery. The early process normally keeps
the menu across `switch_root`. The supervisor adopts it and starts a
replacement only when needed. Content runs outside it in its own session.

[ACTIVE_PATH.md](../ACTIVE_PATH.md) owns the readiness boundaries, budgets
and handoff. [`build-bird-local-binary.sh`](../kernel/rocknix/build-bird-local-binary.sh) owns the compile flags. [LIBRARY_INDEX.md](../docs/LIBRARY_INDEX.md)
owns the card catalog. `CLAUDE.md` lists the architectural constraints.

- B goes back on nested pages. On the main page it returns to the first row. It never opens another frontend or changes the boot selector.
- The previous view and row are kept in a volatile record under `/run`, so
  content returns to the same place and a reboot starts at Home.
- [`menu.tsv`](menu.tsv) holds every row, setting and home tile. [MENU](../docs/MENU.md)
  owns its format and the addresses in Favorites and Recent.
- Favorites are such addresses, replaced atomically, loaded after storage.
- Tap Menu to open the quick panel; Menu or B closes it. The optional double tap opens
  [Recent](../docs/RECENT_GAMES.md), and B returns to the same row.
- [`bird-page.h`](bird-page.h) shows [pages that another program fills](../docs/MENU.md#pages-with-a-program-behind-them), such as Wi-Fi. That program starts when the page opens.
- It is built for size, and [its loops over pixels are written out by hand](../docs/MENU.md#the-menus-own-size).
- Storage readiness changes state without redrawing the screen.
- The launcher runs at real-time priority 1, so background work cannot hold
  up a press. It must keep sleeping between events and start no children.

## After a move

Each visible move saves the view and row for the next launcher. That used to
create, write, close and rename a file, read the clock and write a log line.
After the first game that log is a file on the card, and the next press had
to wait for all of it. Now it is one 20-byte write to an open file under
`/run`, and moves are not logged. Other log records are written whole, one
write each, instead of piece by piece.

ARM guest (QEMU, Ubuntu 6.8 kernel, n=360 idle and 180 under load, three runs
each, launcher kept off the measuring CPU). Injected press to the changed
pixel, median ms per run:

| | Before | Now |
| --- | ---: | ---: |
| Nothing else running | 9.5, 12.2, 11.1 | 9.6, 8.2, 10.5 |
| Three busy programs | 22.9, 23.1, 25.1 | 7.2, 8.8, 9.3 |
| Six busy programs | 26.1, 34.8, 37.4 | 6.4, 7.7, 10.1 |

An emulated CPU is far slower than the H700. The guest shows that load no
longer delays a press, not how many milliseconds the handheld gains. The idle
difference is within noise.

## Return from content

The development launcher commits the view and selection before handoff.
On the exact one-page panel it can also save a v6 record under `/run`.
The record covers the displayed battery, Favorites and selected text
offset. Require an exact length, intact digest, valid counts, both catalog
identity words and a matching UI checkpoint. No return record authorizes a
launch. Old, damaged or missing records take the normal full-render path.

The previous launcher read all 1,382,400 bytes twice to leave a matching
page alone. Those reads are slow on C. After input opens, rebuild each
16-row strip in 48 KiB of aligned static scratch and publish every pixel
once. This keeps text and backdrop together even if the application changed
every pixel. One barrier publishes the complete menu. Deferred cleanup
discards the scratch pages. The early
binary has no strip buffer. Boot artwork verification, ordinary dirty
updates and the separate optional slot launcher retain their own paths.

## Active visual and asset architecture

The current 720x480 visual architecture is inspired by Mister Menu's ES-DE
presentation, implemented entirely by the freestanding launcher rather than by
ES-DE, a compositor or a widget toolkit. The home screen uses a narrow vertical
rail labeled `HOME` and leaves the cream top bar battery-only. Nested views
reuse the rail for their local label and add paths such as
`PLAY / SYSTEMS / <SYSTEM>` to the top bar, with the vertical battery retained at the
right. The backdrop is covered by a fixed opaque burgundy content panel; there
is no runtime alpha blend. The centered 400x288 content frame matches the
reference panel's 1.39 width-to-height ratio while retaining nine complete
32-pixel rows. Fixed labels use 2x2 bitmap cells, the spaced vertical rail uses
3x3 cells and selectable rows use square 3x3 cells. Controls are drawn directly
over a restored wallpaper strip, with no opaque footer panel or visible
diagnostic line.

The source artwork is the huddle, nine quails in an autumn wood, drawn by
[`brand/menu-backgrounds`](../brand/menu-backgrounds/README.md) and pinned as
a 720x480 RGB picture at
[`firmware/assets/bird-launcher-backdrop.png`](../firmware/assets/bird-launcher-backdrop.png)
(SHA-256
`f93534128f21ae786c273c70992289dc35d94a8ac5b7d4e50a2886d5e40fc85e`).
[`firmware/generate-launcher-bootlogo.py`](../firmware/generate-launcher-bootlogo.py)
validates and decodes it only at build time, composites the fixed chrome for
U-Boot, then deterministically emits the frame-zero BMP, boot-frame digest
contract, a full native XRGB8888 verification page and a fixed-region native
wallpaper asset. The verification page is 720x480, top-down, 2,880-byte stride,
one page at offset 0:0, with bytes in `B,G,R,X` memory order. The shipped asset
packs only the nine wallpaper regions not hidden by the opaque top bar, menu
container and three-pixel menu shadow. It has no runtime header or parser; the
launcher copies the generated regions through fixed offsets and strides.
The PNG is the only editable wallpaper source in the repository. A release can
instead take a configurator theme's PNG through `BIRD_BACKDROP` plus
`BIRD_BACKDROP_STATIC_SHA256` (see `configurator/README.md`); the layout and
launcher code are unchanged. Neither it nor
the BMP enters the handheld image or a launcher runtime decode path.

A replacement wallpaper should use the same exact input contract: 720x480,
8-bit RGB, non-interlaced, no alpha, with sRGB color intent. The selected file
is pinned by SHA-256 and converted to native XRGB at build time. A continuous
loop is deliberately not part of the active architecture: each uncompressed
frame is 1,382,400 bytes and even 6 fps would store about 8.3 MB/s while adding
a periodic idle wakeup. Multiple build-time frames remain technically possible,
but animation stays deferred until it has explicit binary, framebuffer-write
and battery budgets.

Final-root recovery always installs the fixed-region native asset as
`/flash/bird/launcher-base.xrgb`: exactly 852,848 bytes, with SHA-256
`017dfa6aade7a27340bb5f92965067d3cb4c1ef948bddcb7febf6f8194b6091d`.
Until `BIRD_REUSE_UBOOT_FRAME` has a byte-identical hardware-verified contract,
the early initramfs carries the same asset at
`/opt/bird/launcher-base.xrgb` and has a 786,432-byte compressed-overlay
budget. A verified reuse build would omit that early duplicate and retain the
262,144-byte compressed-overlay budget; it does not remove the final-root
recovery asset. At startup the launcher copies the fixed regions and draws
opaque chrome into the skipped areas before one
framebuffer barrier. It can do that before evdev is ready, but withholds every
selectable row until the named input has opened, then draws the interactive
overlay and publishes first-frame readiness.

The original full-page wallpaper matched the framebuffer layout directly.
Packing just the nine visible regions removes 529,552 bytes hidden under
opaque chrome. The asset alone compresses to 387,374 bytes, down from
403,990. The build reports the complete compressed overlay size.

Separate volatile 64-bit writes kept display stores explicit. The native
copy and fill loops now group four pixels per volatile write so Cortex-A53
Clang emits paired 64-bit stores. Packed rows guarantee eight-byte alignment.
Odd-x copies and short tails retain scalar handling. Deep profiling counts
64-bit words, so the cold base and menu still total 1,448,860 bytes written.

The 5×7 font previously searched a list and painted each lit cell separately.
It now indexes the space-through-Z range directly, with blank rows for
unsupported bytes. Each run of ink becomes one rectangle, vertical for
the rotated sidebar. The host test checks all 256 byte values against the
original font fingerprint and compares both orientations to cell rendering.

Once startup work is done, only two footer strips are ever restored from the
artwork. Both launchers copy those 51 KB and close the asset. The early copy
lives in the initramfs, where the open file used to keep 833 KiB in RAM until
the first game ([idle memory](../docs/IDLE_MEMORY.md#changed-in-source)). View
changes never repaint the backdrop, so nothing needs the asset again.

## Solid backgrounds

Solid-color background: building with `BIRD_BACKGROUND_COLOR=rrggbb`
(`kernel/rocknix/build-bird-local-binary.sh`) compiles the launcher with
`-DBIRD_SOLID_BACKGROUND=0xrrggbb`. The launcher then never opens or maps
`launcher-base.xrgb`: it fills the visible regions with the color directly and
skips the footer read-back. The default build is unchanged (same machine code).

Earlier proofs, timings and muOS handoffs are in the
launcher history (`git show b9ba081:docs/history/LAUNCHER.md`).
