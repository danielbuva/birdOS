# CA10k — native Atari 2600 WSYNC/RIOT timer raster witness

**Host actual independent full emulator execution, no hardware.**
Two original 4 KiB NTSC cartridges reuse the CA10a instruction emitter
and ordinary 3 VSYNC + 37 VBlank + 192 visible + 30 overscan line
schedule. At the end of the last blank line, the program writes 255
to an ordinary RIOT divider (TIM64T or T1024T). During each visible
scanline it reads INTIM (0284h) at a consistent CPU phase aligned by
WSYNC. It writes the actual observed timer byte into PF1 before active
pixels. A fixed PF0 nibble supplies the bright reference; PF2 and
background remain black. The right playfield half repeats the left.
The program never checks its own expected timer or outputs a
predetermined success flag. No proprietary ROM, BIOS, game, music,
external assets, save/state actions, or device.

The independent oracle decodes all 192 actual timer values directly
from the visible raster without relying on Stella's FPS or scanline
metadata. Atari documents 228 color clocks per line and 3 color clocks
per CPU machine cycle: 76 CPU cycles per scanline. The RIOT timer
decrement intervals are 64 or 1024 CPU cycles. For any span of N whole
scanlines before underflow, a periodic countdown can decrement only
floor(N × 76/divider) or ceil(N × 76/divider) times, regardless of
initial timer phase. Every pair among 192 samples (18,336 spans per
capture) must meet that independent strict bound, including spans
of 16 lines (19 exact decrements for divider 64). Both test loads
remain strictly above zero; underflow behavior isn't exercised.

The timer write precedes the first sample within one scanline plus
seven CPU cycles. An exploratory first-value check assumed no short
initial timer interval and expected 254/255; divider 64 actually read
253. The MOS 6532 data sheet specifies the initial short interval
(including its 52×8+1 clock example); the final independent startup
bound includes that first decrement plus complete divider periods
within the 83-cycle bound. The pairwise scanline timing criteria
are unchanged. Neither exact startup phase nor precisely which
initial cycle the first timer decrement occurs on is asserted.

The native adapter takes a paused TIA image after eight ordinary
frames from a fresh isolated Stella process (not a live screenshot
of user data). It verifies native 320×228 geometry, 14 blank upper
and 22 blank lower rows and doubled horizontal pixel pairs, then
compares the 160×192 logical pixels against the decoded counter
and documented playfield ordering. No fitted offset, dynamic crop,
color interpolation or wall-clock timing is used.

## Reproduce

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari2600-timing.py --fixture-only
```

Actual replay uses the existing `atari2600-video/adapter.py` and
native independent GPL Stella 7.0, the same signed-index package
pin and public debugger capture as CA10a. Both dependencies are
present in the current checkout.
[Official Debian package](https://packages.debian.org/trixie/amd64/stella),
[source](https://packages.debian.org/source/trixie/stella). In disposable scratch:

```sh
curl --fail --location -o stella.deb 'https://deb.debian.org/debian/pool/main/s/stella/stella_7.0+dfsg-2_amd64.deb'
printf '%s  %s\n' f5ced781bcd3ce0b5cd40a5808effe8c05cd05816b6d1ca64289d8685cfefac9 stella.deb | sha256sum -c
dpkg-deb -x stella.deb stella
```

From repository root (Pillow required by the existing snapshot adapter):

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari2600-timing.py --stella /path/to/stella/usr/bin/stella
```

The shared adapter checks exact executable SHA256
`251afb191f453a1b4272a0c6d37c5ca74e0c28c11cb687e31c18a906032a4131`.
Optional `--out DIR` creates a new directory with the generated
original cartridges and actual observed timer traces. Default without
native witness returns 77; no executable, ROM or trace belongs in Git.

January 2, 2027: two separate process runs each captured both
original cartridges in independently initialized native Stella
processes. Divider 64 counted 253→27 (226 decrements), divider
1024 counted 254→240 (14 decrements). In all four native captures
there were 768 actual timer-byte observations, 73,344 exact
scanline-span bound comparisons, and 122,880 exact active logical
pixel checks, in addition to fixed blank rows and doubled
horizontal pairs. All four generated output ROM/trace files
reproduced byte-for-byte. Fixture-only passed and no-witness default
returned 77.

| Divider | Original ROM SHA256 | Native trace SHA256 |
|---|---|---|
| 64 | `9f6283339404936be1da6fd1fc2221fe9a92e0bee2537f917fd513478d0a28b9` | `d13af0fab724c3387584f7eea6b4d5a180647d90af8ded2800765b286868f8f5` |
| 1024 | `703ce367402638806dccf1945591f058f3f1b574cbc42613c00cb25184865f82` | `38a474e7dd8e1aaaff7188745e9954622fa61d6bb74656be95ed03aa87fec01f` |

This verifies a meaningful normal native emulator raster/RIOT
timing relationship. Actual physical clock tolerance, exact
cycle phase, RIOT underflow, alternate TV standards, and the exact
birdOS core are outside this result.

## Primary technical references

- [Atari Stella Programmer's Guide, Steve Wright 1979](https://atarihq.com/danb/files/stella.pdf),
  frame/scanline/WSYNC and ordinary timer interval descriptions.
- [MOS 6532 RIOT data sheet](https://retrosix.wiki/uploads/U9%20-%20RIOT%20%286532%29-1.pdf#page=8),
  divider selection, interval countdown and initial timing example.
- [Stella debugger documentation](https://stella-emu.github.io/docs/debugger.html):
  documented frame/snapshot commands, not used as the timing oracle.
