# CA5a — Mega Drive Mode V picture witness

**Host original program and expected pixels; native console replay not run.**
This is a source-only, independent ordinary display check, not an emulator
implementation or hardware timing claim. `diagnostic.py` emits six original
plain 128 KiB cartridges using a small fixed Motorola 68000 word emitter
(Python standard library, no third-party tools/ROM/BIOS files). The source
is offered under CC0-1.0. No generated ROM or picture is tracked in Git.

Run from repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca5-vdp.py --build-only
```

Generate artifacts for an independent run in a new directory:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca5-vdp.py --build-only --output /tmp/md-vdp-witness
```

Run each cartridge with the target's normal ROM launcher, wait until the
static display appears, capture the active 256×224 or 320×224 RGB picture
without scaler, filters or borders. Store the binary PPMs as `<scene>.ppm`
in a separate directory, using the canonical header `P6`, newline, width
space height, newline, `255`, newline. Then use `--captures DIR` to compare
all raster bytes. The default invocation, without `--build-only` or
`--captures`, reports host build checks and exits 77 because a true target
replay is not available in this cloud tool set. `--captures` never launches
an emulator or touches a card. There is no claim a submitted capture came
from a specific core; the person collecting it must record that provenance.

| Fixture | Active size | Scroll coverage |
|---|---:|---|
| h32-full | 256×224 | Full H/V |
| h40-full | 320×224 | Full H/V |
| h32-cell | 256×224 | Per 8-row cell H, full V |
| h40-line | 320×224 | Per scanline H, full V |
| h32-columns | 256×224 | Per 16-pixel column V, zero H |
| h40-columns | 320×224 | Per 16-pixel column V, zero H |

Every scene programs a scrolling A and B tile plane, the top non-scrolling
Window, the palette/backdrop, transparent texels, priority bits, both
flips, and sixteen non-overlapping linked sprites covering each 1–4 cell
width and height combination. Per-line H scroll changes across raster
lines without CPU interrupts. The expected image is calculated in screen
coordinates from the original pattern functions, not by running the
cartridge or parsing its writes. The top-window RGB stripe has a separate
hand-derived assertion. Color channels use only 0/max to avoid DAC curve
ambiguity, so the oracle intentionally does not check intermediate analog
intensity. The build checks vector/header layout, ROM checksum and repeated
byte-identical emission. Six frames contain 387,072 expected pixels.

This initial subset does **not** certify all modes: shadow/highlight,
interlace modes, PAL 240-line output, timing of IRQ/DMA, sprite overflow
or overlap priority, arbitrary analog output, and the hardware scrolling
edge quirks remain open. No audio, input, save or state round trip is
claimed by this video piece. Exact pinned emulator replay remains open;
no pinned console core was found in the existing permitted toolkits.

## Public specifications

* [Sega Technical Overview 1.00, February 1990](https://segaretro.org/images/1/18/GenesisTechnicalOverview.pdf), VDP ports, control command addressing, 68000 memory map.
* [Sega Genesis Software Manual, 1992 revisions](https://nemesis.hacking-cult.org/MegaDrive/Documentation/GenesisSoftwareManual.pdf), VDP registers and scroll specifications pp. 12–19, Window pp. 46–51, sprite format and priority pp. 53–64.
* [Motorola M68000 Family Programmer's Reference Manual](https://www.nxp.com/docs/en/reference-manual/M68000PRM.pdf), MOVE, MOVE to SR, ANDI, Bcc/BRA and addressing modes (source consulted 2027-01-02).

Host result on 2027-01-02: six repeat builds matched, all checks passed.
A real emulator/hardware frame comparison is still unverified.
