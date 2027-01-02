# CA12h — original Intellivision NTSC/PAL frame cadence witness

**Host, January 2 2027.** Uses the original source-local CP1610 emitter
and public Libretro adapter from CA12b; the adapter has one additional
opt-in timing capture mode. The source-local cartridge selects ordinary
foreground/background mode and a solid GRAM card, registers a minimal
VBlank handler, increments a private 8-bit scratch variable on each
subsequent VBlank and displays its eight bits in separate tiles. A fixed
color-anchor row is untouched. Audio channels are muted; only callback
stereo frame counts, not sample content, are used as a second timing
witness. No commercial ROM, external firmware, original EXEC/GROM,
save data or hardware is involved.

The same cartridge is loaded with ordinary `(NTSC)` and `(PAL)` filename
tags, supported by the pinned ivemu app. Two fresh initializations per
region, 32 warm-up calls followed by 64 scored consecutive native
frame calls. The independently calculated raster comparison includes
all active and inactive marker cells and untouched pixels, using one
palette bijection per region across both initializations. The cartridge
counter must increment by precisely one per frame call; this alone is
not evidence of physical refresh timing.

A separate independent rational arithmetic oracle predicts the audio
callback count from the documented CPU frequency, cycles/video frame,
and 48 kHz stereo sample rate. The per-prefix count permits one sample
on either side of the exact floor/ceil to cover fractional phase and
sample boundary rounding; the tolerance is independent of observed
output. The reported AV timing must match the documented nominal rate
and all native checkpoint image bytes and sample counts must reproduce
across both initialization cycles.

## Run

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca12-intv-timing.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-ca12-intv-timing.py --core /path/to/ivemu_libretro.so --core-sha256 af2a2c8396986e0d0acf8ec2bb377d08587d486daaab6a87802226f49bdf926e
```

Follow the authorized native archive pin and extraction procedure in
[CA12b](../ca12-intv-video/README.md). No core, generated ROM or firmware
is retained. The fixture-only gate exits 0, no core exits 77, and a
detected audio cadence discrepancy causes the native verification to
exit 1 after both region reports.

## Native host evidence

Both original 8192-byte ROM constructions and mapping files matched;
ROM SHA256 `d016f700571c780103e4051eb5c239e94ee987dea3f761a4b1f2c3c291434206`.

Each NTSC and PAL run produced exactly the displayed VBlank sequence
31–94, with no repeated or missed counter value in the 64-frame
measurement. All **3,907,584 logical placements and 15,630,336 doubled
samples** matched (256 frames × 159 × 96 across the two regions and
initializations). The complete image sequence matched byte-for-byte
across all four runs, SHA256
`fae9b77eb6bbf4b78ed36829b3df5c9c859a2a15c3b1958f8128260b8ae30dd7`.

| Region | Core-reported FPS | Expected PCM frames over 64 calls (bounds) | Observed | VBlank counter gate | Audio gate |
|---|---:|---:|---:|---|---|
| NTSC | 59.92274340431231 | 51,265–51,268 | 51,280 | Pass | Fail |
| PAL | 50.080128205128204 | 61,340–61,343 | 61,353 | Pass | Fail |

Reported sample rate equals 48000 Hz in both modes. All measured
counts and images repeat between the two independent runs. The
strict independent clock/audio oracle reported 214 failing prefix
comparisons out of 256; the first was NTSC frame 11 (8,814 instead
of 8,810–8,813). No tolerance was changed. The mismatch is small
(~0.02–0.03%) but repeatable, and distinct from the passing VBlank
counter and nominal AV-rate checks.

A source-supported possible explanation is ivemu 0.1.2's
`Console::run_frame`: it initializes local elapsed cycles to zero
per frame, runs whole CP1610 operations until the nominal cycle
budget is met or exceeded, and clocks audio with the full operation
cycles. The code thus permits a small overrun per frame. Its
nominal reported frame rate instead uses the fixed region cycle
budget. The observed excess corresponds to a few cycle equivalents
per frame, consistent with this hypothesis. This experiment does
not directly count CP1610 cycles or isolate the exact cause.

CA12b static raster regression also passed all prior 488,448 logical
and 1,953,792 doubled pixel comparisons with the opt-in timing
adapter disabled.

## Public references

- [ivemu documented clocks and timing](https://emuforge.org/emulators/ivemu/docs/architecture/#clocks-and-timing):
  NTSC CPU 894886.25 Hz / 14934 cycles per frame; PAL 1000000 Hz /
  19968 cycles; 48000 Hz output.
- [ivemu 0.1.2 app region selection and tags](https://github.com/emuforge/ivemu/blob/0.1.2/apps/ivemu/src/lib.rs)
  and [pinned core frame implementation](https://github.com/emuforge/ivemu/blob/0.1.2/crates/ivemu-core/src/lib.rs):
  source context for the exact native interface.
- [Public interrupt ABI](https://wiki.intellivision.us/index.php/Introducing_Interrupts)
  and [CA12b source facts](../ca12-intv-video/README.md) for CP1610,
  STIC and header layout.

This is a nominal frame/callback consistency check of the specific
native stand-in, not hardware wall-clock refresh, VBlank duration,
cycle timing at instruction boundaries, real audio playback timing,
a production core issue, or a birdOS-device validation.
