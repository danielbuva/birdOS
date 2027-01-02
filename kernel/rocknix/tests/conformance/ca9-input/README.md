# CA9c — original WonderSwan / WonderSwan Color keypad witness

**Verified (host stand-in only).** An original CC0 cartridge scans all
three physical matrix rows during vertical blank and displays each raw
bit in a separate 8×8 black tile on a white background. A fixed tile
identifies the live diagnostic even when all keys are released. The
Python expected picture comes from the documented physical matrix,
not from a recorded emulator picture. The unused action-row bit
must remain clear. Both monochrome and color modes are exercised.

Sources: [WSdev keypad](https://ws.nesdev.org/wiki/Keypad),
[display registers](https://ws.nesdev.org/wiki/Display/IO_Ports),
[palette](https://ws.nesdev.org/wiki/Display/Palette),
[libretro controller mapping and license](https://docs.libretro.com/library/beetle_cygne/),
[libretro ABI](https://github.com/libretro/libretro-common/blob/master/include/libretro.h).
The public mapping documents X cursor on the D-pad, Y cursor left/right
on L1/R1 and down/up on L2/R2, and action buttons B/A/Start.
Rotation, power and sound controls are outside this horizontal test.

Run from the repository root:

```sh
python3 kernel/rocknix/tests/test-conformance-ca9-input.py
python3 kernel/rocknix/tests/test-conformance-ca9-input.py --core /path/to/mednafen_wswan_libretro.so
```

The first command compares two separate builds using GNU assembler and
objcopy (binutils 2.44 in the cloud); it **does not** execute an emulator.
The second checks the native host stand-in's SHA-256 before loading.
An alternate approved, separately pinned core can be passed via
`--sha256`; it must implement the same controller contract.

Stand-in: official openSUSE Leap 15.2
[libretro-beetle-wswan-0~git20200120-lp152.1.3.x86_64.rpm](https://download.opensuse.org/distribution/leap/15.2/repo/oss/x86_64/libretro-beetle-wswan-0~git20200120-lp152.1.3.x86_64.rpm),
GPLv2, [upstream source](https://github.com/libretro/beetle-wswan-libretro).
The [publisher mirrorlist](https://download.opensuse.org/distribution/leap/15.2/repo/oss/x86_64/libretro-beetle-wswan-0~git20200120-lp152.1.3.x86_64.rpm.mirrorlist)
gave RPM SHA-256 `36704115d28af4d6555229c25efbd74d16da604de0183349e7394491f02b3843`,
verified against downloaded bytes. Only
`./usr/lib64/libretro/mednafen_wswan_libretro.so` was extracted
from its XZ-compressed CPIO payload (equivalent to selecting that member
with rpm2cpio/cpio). Core SHA-256:
`b1f50c4e4f5dc68c95a1c6add268ab9877d195dc360dbafba246177d10b705af`.
This is a historical distro package, not the current birdOS pinned build.

Observed 2 January 2027:

- Two independent builds of each 128 KiB original image matched:
  WS `7dfb758c019293a8870a10bac5b97229006e12f5440387f6e29d4cd5c53ae921`;
  WSC `59c507def3b4d0a416ef6c46169995c56e04f582792591b859fcac68bc3257fc`.
- Two initializations per model, 23 five-frame phases each. All 11
  keys separately, neutral, prolonged hold, changed/released
  subsets, same-pad diagonals, cross-pad combinations, action
  combinations and final release.
- Two checkpoints per phase: 46 complete 224×144 RGB images per run,
  184 total, exact 5,935,104 pixel comparisons, zero differences.
  The witness is intentionally steady for the last two frames of a phase;
  it does not measure first-frame input latency.
- Empty synthetic runtime directories remained empty. No BIOS,
  commercial ROM, actual user data, save API, device or production
  artifact used. Generated images and provider binary not committed.

**Remaining:** execute the same positive witness on the exact current
birdOS source-built ARM core and handheld; this does not establish
hardware input latency, sound, rotation or end-to-end launcher behavior.
