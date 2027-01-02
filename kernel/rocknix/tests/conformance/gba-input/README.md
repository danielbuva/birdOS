# CA3c — original Game Boy Advance ten-button witness

An original ARM7TDMI cartridge reads KEYINPUT once per VBlank, inverts the
lower ten active-low bits, and writes ten corresponding black or white
8×8 squares to Mode 3 bitmap VRAM. One invariant black square and the
white background anchor digital shade classes. The independent oracle
maps requested physical button names directly to picture coordinates,
not the cartridge's register accesses. [GBATEK keypad and LCD video
controller](https://www.akkit.org/info/gbatek.htm) and [Tonc key
input](https://www.coranac.com/tonc/text/keys.htm) document the public
hardware facts. The original entry/header and linker script are shared
with [CA3a](../gba-video/README.md); no proprietary BIOS/logo bytes or
external game content. Freely licensed LLVM clang/LLD 19.1.7 build two
identical 64 KiB original ROMs in independent working folders.

```
python3 -B kernel/rocknix/tests/test-conformance-gba-input.py --fixture-only
```

Use the same exact SHA-pinned verified Debian mGBA host stand-in described
in CA3a for optional actual execution (not the birdOS-pinned core):

```
python3 -B kernel/rocknix/tests/test-conformance-gba-input.py --core mgba/usr/lib/x86_64-linux-gnu/libretro/mgba_libretro.so --core-sha256 1ebfd9fe60ead75a5f949b617775a38febffd0cc13ac4f0eef14ab9cc1b6602f
```

Jan 2 2027: **1,382,400 digital pixel positions** exactly match across
36 held/changed/released observations, two independent ROM construction
and game initialization cycles. Eighteen scheduled states per cycle cover
all ten individual buttons (including both shoulder buttons), normal
diagonals and action-button combinations, release to neutral. Used BIOS
OFF/skip ON in disposable working directories; no BIOS or user files.
Thirty settling frames and twelve frames per state are intentional and
not an input-to-picture latency measurement. No claims about real hardware,
KEYCNT interrupts or switch bounce. Missing native facility explicitly
skips; only sources retained.
