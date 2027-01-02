# CA7d — native PC Engine VDC/timer IRQ counting

**Host actual independent full emulator execution, no BIOS or device.**
Two original headerless 32 KiB HuCards configure the standard
224-line VDC background and select 262-line VCE timing. Each
uses the existing CA7a original emitter and shared public libretro
adapter, both present in the current checkout. No proprietary ROM,
BIOS/game assets, music, save/state action, or physical device.
The original diagnostic and expected result are CC0.

The program enables normal VDC VBlank IRQ1 and HuC6280 timer IRQ,
leaving external IRQ2 masked. The timer reload is 3 or 7. Separate
interrupt handlers increment an 8-bit frame counter and a 16-bit
timer counter in disposable RAM and acknowledge their normal
sources (VDC status read and 1403h write, respectively). In each
VDC handler, actual observed VBlank flag and both counter values
are displayed as 25 independently decoded white/black bars.
The original CPU code does not compare against expected timing
or emit a predetermined success flag. Frame count starts at F0h
to exercise ordinary wrap. The CPU executes in high-speed mode;
the documented timer clock is independent of the CPU speed switch.

The expected ratio does not rely on emulator-reported FPS or any
wall-clock measurements. A 262-line field at 1365 master cycles
per line is 357,630 master cycles, and the internal timer decrements
each 3072 master cycles (1024 high-speed clock periods). An
interrupt occurs after reload+1 decrements. Therefore:

| Reload | Timer period (master cycles) | Timer IRQs per field |
|---|---:|---:|
| 3 | 12288 | 29.10400390625 |
| 7 | 24576 | 14.552001953125 |

With unknown initial timer phase, the exact number of regular
timer events over any span of N full VBlank intervals is either
floor(N × ratio) or ceil(N × ratio). The oracle compares every pair
among 40 consecutive frame observations (780 spans per execution)
against this independent bound, checks exactly one VDC frame IRQ
per consecutive callback including wrap, and requires actual VBlank
status to be set. It uses fixed central active rows [48,176) in the
256×243 native capture, the same documented repeated-row geometry
as CA7c, with exact logical pixel placement and no fitted offset.
The first sample anchors the relative counter sequence only; absolute
initial startup phase and edge cycle latency are not asserted.

## Reproduce

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca7-irq-timing.py --fixture-only
```

The optional exact independent GPL Debian Beetle PCE Fast
0.9.38.7+git20160609-2 is the same stand-in as CA7c.
[Official Debian package and checksum](https://packages.debian.org/bullseye/amd64/libretro-beetle-pce-fast/download).
In disposable scratch:

```sh
curl -fL -o pce.deb 'https://deb.debian.org/debian/pool/main/libr/libretro-beetle-pce-fast/libretro-beetle-pce-fast_0.9.38.7+git20160609-2_amd64.deb'
printf '%s  %s\n' e55540eaae919ab99c435fa29d5b409fd3d83243322fdadb2b2538c169b2c8c1 pce.deb | sha256sum -c
dpkg-deb -x pce.deb pce
```

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca7-irq-timing.py --core /path/to/mednafen_pce_fast_libretro.so --core-sha256 1ecb8ee0c72aa129f00a425e8f72517ad0a2be49e258c8c9ce8261439ace5655
```

Default without the core witness returns 77 after fixture checks.
Optional `--out DIR` writes both generated original HuCards and
observed CSV traces into a new directory. No binary or downloaded
archive belongs in Git.

Jan 2, 2027 host: two separate processes each cold-started both
reload configurations and captured 40 consecutive frames. Both
observed VDC count 248..255→0..31, VBlank flag set each capture.
Reload 3 timer count 224→1359 (1135 events over 39 intervals);
reload 7 count 112→679 (567 events). Every pairwise span passed
the independent floor/ceil rule in both runs: 3,120 comparisons,
160 frame/status/counter observations and 5,242,880 exact logical
picture pixels total. All four output files reproduced byte-for-byte.
The old core logs an unrelated unhandled mouse-sensitivity setting
but only a standard joypad device is selected; no mouse operation
or user data. Isolated directories contain solely the original
generated HuCards; no BIOS/CD/backup RAM or saved files.
Fixture-only passed; default no-witness returned 77.

- Reload 3 ROM SHA256:
  `2f21c518c2f0261659837fe618d144bd523cb2d17ef0ee24fe15f05f3f211a6c`
- Reload 7 ROM SHA256:
  `b5df1a453e6dc7109ea48cef690a65cb6d7d45e302fee6df1825c71e8580ab24`
- Native CSVs:
  `bf9fd733b45d89444a793236b2e9336294236e876ef33873d4a8a73885c7da33`
  and `5ac9245609e7012e6deab2200c493fe775e3c0044bd9d651f82c0545296c32ac`.

This verifies actual normal VDC/timer IRQ cadence in the independent
software emulator, not every IRQ priority/edge case, precise
instruction latency, VDC raster IRQ, low-speed mode, 263-line
configuration, physical timing, or birdOS's exact core.

## Technical references

- [Manufacturer HuC6280, HuC6260 and HuC6270 manuals](https://github.com/langel/pce-dev-kit/tree/main/documents/official).
- [Charles MacDonald measured TurboGrafx-16 technical reference](https://github.com/asterick/TurboSharp/blob/master/Text/pcetech.txt),
  sections 2.1–2.4: normal IRQ source masks/acknowledgment, timer
  period and speed independence.
- [PCEdev timing reference](https://pce.nesdev.org/wiki/Timing) and
  [independent MAME HuC6260 implementation](https://sources.debian.org/src/mame/0.289%2Bdfsg1-1/src/devices/video/huc6260.cpp):
  master clock/line timing (1365 clocks per line).
- [PCE CPU developer reference](https://magicengine.com/mkit/doc_hard_cpu.html)
  and [VDC reference](https://magicengine.com/mkit/doc_hard_vdc.html):
  ordinary interrupt/timer/register control.
