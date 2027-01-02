# CA8d — original NGP/NGPC scanline and nominal frame cadence

**Host, January 2 2027.** Actual timing observations on an exact
historical Beetle NeoPop native stand-in; not the birdOS-selected core
or a handheld. Reuses retained original CA8a emitter, CA8c solid-tile
setup and existing public Libretro timing adapter. No firmware
download, cartridge dump, commercial content, save operations,
BIOS vector changes, interrupt masking, device or emulator changes.

The original cartridge waits for ordinary VBlank status, reads
RAS.V at address 8009, then counts only actual changes in that
register until the initial scanline value repeats. It does not
draw during that complete scan. At the next VBlank it draws
four independent binary marker rows: transition count, measurement
sequence, read-only REF register value (8006) and initial sampled
scanline. The program services the normal watchdog each completed
measurement without changing timer/power settings. REF is never
written. Four rows track the original ordinary timing values, with
one static reference marker. The next measurement starts after a
fresh VBlank, so observed sequence increments every two frame calls.

The independent reference derives 199 lines, first VBlank line 152,
and normal REF value 198 from the hardware developer documentation.
Hardware cadence is independently computed from 6.144 MHz and
515×199 cycles/frame (the public MAME device configuration).
The native adapter also records cumulative stereo audio callback
counts (not the sample data) and nominal AV metadata. Expected
44.1 kHz counts use fraction arithmetic and allow one sample on
each side of floor/ceil for boundary phase. It independently
checks every cumulative two-frame interval from the initial
checkpoint; no values were fitted from native capture. Native
raster comparison uses the fixed presentation conversion from
CA8a/CA8c, not inferred color fitting.

## Run

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca8-timing.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-ca8-timing.py --core /path/to/mednafen_ngp_libretro.so --core-sha256 7ed9000d2240da73510a6921a39ddd69ad0376f7db902cde0a43a1e086947745
```

Use the exact freely licensed historical openSUSE Leap 15.2 package
and hash procedure already documented in [CA8c](../ca8-input/README.md).
No downloaded core, ROM or other generated file is retained. The
fixture-only gate exits 0; absent core exits 77. A separately detected
nominal FPS mismatch exits 1 after reporting successful actual timing
observations for both models.

## Results

Both independent original 512 KiB constructions matched.
ROM SHA256 NGP
`ca66cef3c0539df4ffa613ec8dfe1313217bbc475aa6d03cad0a3c6ec79b5808`;
NGPC
`721dd55d8093f8f0001d1092d1ab10ac5b3a982420fd71146da53abea87b268a`.

Four native initializations (two NGP, two NGPC); 16 consecutive
two-frame checkpoints per initialization after the setup has
settled (frame calls 150,152,…180). All 64 checkpoints display
199 line transitions, initial scanline 152, unchanged REF=198
and measurement sequences 37–52. **1,556,480 exact raster
placements** matched and complete frame sequences and callback
counts reproduced in each model's separate runs. Image sequence
SHA256 for NGP:
`c736f0206e1ccb987b0e955b384ea226f4df200254444fc5ac55c7a326185df8`;
NGPC:
`4e2f618c25e02e2c1ceda790ac40e9be1a07e197a6b381026d2e205270f35972`.

| Quantity | Independent expectation | Observed | Gate |
|---|---:|---:|---|
| Scanline changes / full scan | 199 | 199 | Pass |
| Initial VBlank line | 152 | 152 | Pass |
| REF readback | 198 | 198 | Pass |
| Sequence increase / two calls | 1 | 1 | Pass |
| Callback sample rate | 44100 | 44100 | Pass |
| Stereo frames / 30 video calls | 22068.303 (allowed 22067–22070) | 22068 NGP; 22069 NGPC | Pass |
| Nominal API FPS | 59.95023662 ±0.01 | 60.25 both | **Fail all four reports** |

Every actual scanline and all 60 cumulative audio timing comparisons
pass. The repeatable nominal metadata is approximately 0.50% higher
than this documented clock-derived rate. It would imply a different
host presentation cadence than the actual emulated scanline/audio
witness; no change to the independent oracle or production core is
made. The exact measured host behavior and declared FPS are reported
separately. The historical binary is not evidence that the birdOS
source-built core has the same metadata discrepancy.

## Public source facts and limits

- [NgpCraft hardware registers](https://tixul.github.io/NgpCraft_dev_ref/01_Hardware/Hardware-Registers/)
  at video K2GE table: RAS.V 8009 counts 0–151 visible and 152–198
  during blank, status bit 6 at 8010, read-only normal REF 0xC6
  (register should not be modified), and watchdog service.
- [MAME NGP device source](https://github.com/mamedev/mame/blob/master/src/mame/snk/ngp.cpp)
  specifies 6.144 MHz raw LCD timing, 515 cycles/line, 199 lines;
  [developer measurements](https://consoleartisan.com/reference/neo-geo-pocket/)
  separately report a refresh near 59.954 Hz.
- [Public Libretro ABI](https://github.com/libretro/RetroArch/blob/master/libretro-common/include/libretro.h)
  for reported fps and stereo frame callbacks; [Beetle NeoPop
  documentation](https://docs.libretro.com/library/beetle_neopop/)
  supplies 44100 Hz nominal sampling.
- [TLCS-900/H opcode map](https://fileformats.org/code/program/tlcs900/opcode-map/)
  and CA8a/CA8c documented original emitter for the new ordinary
  direct byte compare, store, increment and branches.

This is not a CPU instruction-cycle measurement, timer-prescaler or
interrupt service verification, wall-clock latency, panel timing,
actual audio playback clock, commercial BIOS proof or device
validation. No saved data or production implementation involved.
