# CA9d — original WonderSwan blank timer and scanline witness

**Host, January 2 2027; a detected legacy cadence discrepancy, not a
birdOS or physical-device finding.** The source-local 80186-compatible
cartridge configures standard horizontal monochrome / color video
with LCD line-total register value 158 for 159 scanlines, then enables
ordinary one-shot HBlank and VBlank timers with a 65535 reload.
Interrupts remain disabled. No counter reset during measurement,
EEPROM, saved data, cartridge storage writes or external firmware.

The program polls the ordinary current scanline register from one
line-144 VBlank edge to the next, incrementing a counter only when
the scanline changes. No drawing occurs during that full measured
scan; it then displays transition count, observed HBlank/VBlank
timer counters, sequence and LCD total readback in separate binary
marker rows with a persistent anchor. Each independent measurement
is two frame calls apart (full scan then another VBlank before
beginning the next). Expected HBlank timer delta is therefore 318
and VBlank delta 2; the polled full scan must count 159 transitions.

The public Libretro frontend separately counts delivered stereo
PCM frames (no sample content scoring) and verifies reported AV
timing. The rational arithmetic oracle derives frame cadence from
the documented 3.072 MHz CPU clock, 256 cycles per line and 159 lines,
at a fixed 44.1 kHz callback rate. Cumulative audio bounds permit
one sample on either side of floor/ceil for discrete phase. No
adjustment based on observed results. Full raster checks independently
validate every marker cell and unchanged background pixel. Observed
register values are then judged against separate numeric expectations,
not deemed correct because a picture repeats.

## Run

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca9-timing.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-ca9-timing.py --core /path/to/mednafen_wswan_libretro.so --core-sha256 b1f50c4e4f5dc68c95a1c6add268ab9877d195dc360dbafba246177d10b705af
```

Use the exact freely licensed historical openSUSE Leap 15.2 RPM/core
verification instructions in [CA9c](../ca9-input/README.md).
GNU Binutils 2.44 is required (observed tool hashes as in CA9a).
The original 128 KiB cartridges matched across two build directories
per model:
WS SHA256 `ccb0dc41c6778e84e6134c4d427067a570c235c1e54747b4fcd7b7d65a65240b`,
WSC SHA256 `d234eb89ed84bd60e783513acc432108297e7440ec32a3caf563c1a6c6350281`.
Fixture-only exits 0, absent core exits 77, native discrepancy
exits 1 after both models reported.

## Actual native host evidence

Four initializations (two each for WS and WSC), 16 scored
checkpoints every two frame calls (13,15,…43), 30 intervals of
nominal frame time between first and last checkpoint in each run.
All 64 full 224×144 images decoded intact: **2,064,384 raster
placements**. Images and audio callback counts repeat across both
initializations and both modes. Concatenated native image SHA256:
`e3322f2f1446aa3de64c9599ca003e60537ef4271730f0ffa0aa660420fe5c36`.
Only the original cartridge appeared in each runtime directory.

| Witness | Documented expected | Observed | Gate |
|---|---:|---:|---|
| LCD total register readback | 158 | 158 | Pass all 64 |
| Scanline transitions per full scan | 159 | 145 | Fail all 64 |
| HBlank timer decrease per two frames | 318 | 290 | Fail all 60 |
| VBlank timer decrease per two frames | 2 | 2 | Pass all 60 |
| Measurement sequence per two frames | +1 | +1 | Pass all 60 |
| Nominal reported FPS | 75.472 approx. | 75.47 | Pass |
| Nominal reported sample rate | 44100 Hz | 44100 Hz | Pass |
| Audio stereo frames over 30 calls | 17528–17531 | 15986 | Fail all 60 cumulative prefixes |

The configured total is read back but the native scanline and HBlank
counters reflect exactly 145 lines per frame. Audio counts independently
agree with the shortened interval: 30 ×145×256 cycles at the documented
CPU/sample rates equal 15,986.25 samples before rounding. This diagnostic
consistency is **not** a replacement passing oracle. The expected
159-line oracle remains unchanged and the native gate returns failure.

The exact historical source-RPM mirror metadata request returned
404; exact source-level cause is undetermined. The current public
[Beetle Cygne graphics source](https://github.com/libretro/beetle-wswan-libretro/blob/master/mednafen/wswan/gfx.c)
uses LCDVtotal for scanline wrapping, but is not the 2020 binary's
source. No current birdOS conclusion or production edit follows from
this legacy observation.

## Independent references and limits

- [WSdev timing](https://ws.nesdev.org/wiki/Timing): 159 default lines,
  144 visible, 256 cycles per line, 3.072 MHz CPU.
- [WSdev timers](https://ws.nesdev.org/wiki/Timers): ordinary HBlank
  and VBlank countdown (at line 144), timer reload/counter ports.
- [WSdev display I/O](https://ws.nesdev.org/wiki/Display/IO_Ports):
  scanline and LCD total register meanings.
- [Beetle Cygne geometry and timing](https://docs.libretro.com/library/beetle_cygne/#geometry-and-timing):
  nominal 75.47 Hz and 44100 Hz.
- [Libretro public ABI](https://github.com/libretro/RetroArch/blob/master/libretro-common/include/libretro.h):
  public stereo callback counts.

No claim about physical panel timing, instruction-exact CPU timing,
interrupt latency, timer reload/wrap, analog output, actual handheld
or birdOS-selected core. No emulator implementation change.
Downloaded binaries and generated cartridges remain disposable.
