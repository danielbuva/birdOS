# Gearsystem fresh-ROM initialization (task 78, experimental)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

**Analysis + host build + AArch64 QEMU-user test, 2026-12-23.**
Not a selected recipe, installed build, cold-card or physical timing result.
This is a small independent startup experiment, not a replacement core.

The selected [Gearsystem pin](https://github.com/drhelius/Gearsystem/tree/4819f8a7f2d3ba5c6d4562055bc5de0cdc612cbd)
is GPL-3.0-or-later (upstream LICENSE and Cartridge.cpp notice).
The verified core archive SHA-256 is
`825a000a7fb814cba68d651d7f7394d236735062cc653b93cd618dd979684ff1`.
The pinned ROCKNIX vendor inputs and already selected birdOS
`gearsystem-state.patch` were applied with existing `cores_prepare_source`;
neither changes Cartridge.cpp. Normal `retro_load_game` calls
`LoadROMFromBuffer` for the content. It calculates padded sizes from 8
and 16 KiB power-of-two banks, performs one fill of the entire ROM
allocation, then copies the actual ROM over that prefix. The trial
[patch](../tools/system/gearsystem-rom-tail.patch) copies the real bytes
first and fills only a nonempty 0xFF tail. For an ordinary N-byte ROM
this removes the initial N-byte redundant write; 512-byte copier
headers are still trimmed exactly as before. No bytes, padding, CRC,
mapper, path, ForceConfig, cheats, reset or saves are intentionally
changed. Keep the separate duplicate metadata/CRC investigation out
of this change; it has different mutable-state consumers.

## Actual ARM64 results

Matched Debian GCC/G++ 14.2 rootless cross build, Cortex-A53 -O2 and
upstream appended -O3/-DNDEBUG, explicit equal revision 4819f8a,
matching target sysroot and frontend header (RetroArch bdba046f).
AArch64 disassembly of actual Cartridge.o shows the control's
full-size memset call preceding memcpy; trial copies then branches
to tail memset only for a nonempty tail. Compiler did not eliminate
the initial full fill in the control. These are byte ranges and
linked code evidence, not a measured hardware or guest latency gain.

| Individual output | Control | Trial |
| --- | ---: | ---: |
| Stripped ELF | 573,744 B | 573,744 B |
| .text | 333,988 B | 334,020 B |
| .rodata | 36,400 B | 36,400 B |
| .bss | 49,192 B | 49,192 B |
| LZ4 -9 -T1 individual stripped ELF | 236,814 B | 236,849 B |
| Zstd -19 -T1 individual stripped ELF | 169,014 B | 169,080 B |

Stripped control SHA-256
`e256defff2a9d543f7fb73297eba6cb8dab843a8d9d2dc473d7a49e5c0504056`,
trial
`e20c68ed81c9b88ed7530da3031e0096f33e113fa0491841fb9c289b3df5a689`.
No archive or SYSTEM compression-size claim.
The committed replay entry point was run independently after the scratch
comparison and all the listed callback and state cases passed again.

**Actual class oracle:** linked the same compiled core objects into the
[disposable oracle](../tools/cloud/gearsystem-rom-oracle.cpp).
48 ordinary combinations (12 sizes from 8 to 1024 KiB, SMS/GG standard
header, with/without 512-byte copier header) checked every prefix and
padding byte, mapper/zone/bank count and CRC, resetting between
different images and preserving ForceConfig. Both arms passed and
complete output matches; 13,369,344 real prefix bytes checked per arm.

**Ordinary active core replay:** existing core-observe, same original
Frame.sms and check-continuity SMS/GG diagnostics, plus generated
ordinary 512-byte copier headers and 48 KiB bank-padding variants
(no commercial content). QEMU-user 10.0.13 with identical target libs:
7 fixtures ×720 callbacks per arm matched exactly, with nonempty
changing pictures, nonzero audio and pressed pad observations. Frame.sms
had 346 distinct picture digests, 708 audible callbacks, 96 pressed
observations and 344 distinct RAM witnesses. Check SMS/GG and the
header/padding variants also showed changing picture and audio.
Three representative fixtures (Frame.sms, Header.gg, Padded48.sms)
matched reset and same-content reload (240 observed calls each), state
write and fresh state reader in **both directions**, no priming.
State bytes independently written by the two binaries were identical
for each fixture (213,816 / 181,023 / 181,017 bytes respectively).
This covers these original ordinary states, not every game, core version,
power-cut or persistent cartridge SRAM. Keep current save ownership.

The candidate removes 65,536 redundant destination bytes for Frame.sms,
32,768 for both Check fixtures after copier header trimming and 49,152
for 48 KiB with 64 KiB bank padding. The removed memory write may still
not improve cold-card or first-display latency; compare matched A
starts including load/picture/audio and complete user paths before
choosing. Do not grow the initial launch footprint for a synthetic
metric or trade state/data compatibility for time.

## Reproduce in disposable roots

Use exact verified core and vendor locks with existing
`tools/system/cores.sh` preparation. This candidate patch is not in the
production series. Build both with equal toolchain, source revision,
platform and flags; no installed files or source archive are committed.

```sh
# From prepared and compiled control/trial roots, each with identical selected
# core patches except the proposed rom-tail patch on trial:
# CXXFLAGS/CFLAGS=-mcpu=cortex-a53 -O2 (upstream appends -O3)
# make -C platforms/libretro platform=unix GIT_VERSION=4819f8a CC=... CXX=...
# Build existing tools/a53/core-observe.c against pinned frontend libretro.h.
python3 -B tools/cloud/check-gearsystem-startup.py CONTROL_SO TRIAL_SO ARM64_OBSERVER --qemu QEMU_ARM64 --sysroot TARGET_SYSROOT
```

The class oracle is linked separately against the ordinary prepared
Gearsystem objects (compile C++11 with the same target SDK and
GS_DISABLE_DISASSEMBLER, GS_DISABLE_VGMRECORDER, __LIBRETRO__, include
the prepared src, link the libretro objects and -lm). Run each oracle
with the same target runtime and compare stdout. The ordinary replay
script uses the existing authored fixture generators and observer; it
creates only disposable temporary files, not a second frontend.

**Needs Mac/owner:** canonical selected toolchain and both build profiles,
cold/warm launch to actual first picture and sound, original SRAM/state
cases under the installed wrapper, user mapper overrides and new/old
state compatibility. No default or physical performance claim.
