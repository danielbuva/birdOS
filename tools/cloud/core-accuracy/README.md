# Native core accuracy comparison (host)

Run on a disposable Linux cloud checkout with Python 3.12+ (Pillow), GCC,
G++, GNU make/tar/patch, Git, curl, and CMake. No BIOS, commercial games,
network services inside a core, emulator GUI or handheld is required.

```sh
# Two real birdOS recipe revisions. Full/reachable history is needed.
python3 -B tools/cloud/core-accuracy/compare.py /tmp/new-core-comparison \
    --cache /tmp/bird-accuracy-inputs \
    --before-ref 75876bed9c7fa4dce740940404d5fd09fd57927c \
    --after-ref HEAD
```

This uses exact lock entries from each Git tree, verifies source archive
hashes, and invokes the tree's own `cores_vendor_inputs`,
`cores_prepare_source` and `cores_build_source_edits` in scratch. It links
one core at a time with matched native compiler flags, analogous to
`core-try.py`, not the A53 Buildroot release SDK. Where the recipe has the
known target-only disc decompression transformation (`disc-fast.py`),
the scratch adaptation omits that whole transform for **cartridge-only**
tests on both sides. This prevents importing A53 assembly into an x86
native link. It is not a product change and does not test CD decoders.

The historical source recipes use the same five core revisions, but
their actual local patch stacks differ (not a fabricated older upstream
pin). The tool also accepts another pair of actual checkout refs or
separately built host libraries, for example:

```sh
python3 -B tools/cloud/core-accuracy/compare.py /tmp/new-core-replay \
    --cache /tmp/bird-accuracy-inputs \
    --before-dir /tmp/old-host-cores --after-dir /tmp/new-host-cores
```

External builds must use the conventional `<core>_libretro.so` names;
the tool records binary hashes but does not infer their provenance.
Select specific cases with repeatable `--case SYSTEM/name`. The default
covers all nine cases below. Add `--wide` for ten additional licensed
author diagnostics, including actual native-CGB and PCE cases; see
[WIDE.md](WIDE.md) for their setup, input locks, current results and limits.
Two fresh isolated core processes for each
side and case run without BIOS or prior saves (only the explicit palette control gets a new custom palette) and with the same bounded
frame count/options. The audio callbacks discard output.

Each run writes `table.tsv` (verdict and author witness), `results.json`
(options, marker frame, last picture hash), screenshots and logs only
to the new output directory. `summary.json` records whether the two
tables are byte-identical, whether all cases reached an author verdict,
and changed verdict/evidence. Exit 0 means repeatable complete coverage,
**not** that every core passed; exit 2 means missing/unresolved evidence
or inconsistent tables. A reported FAIL is a test result, not an excuse
to fix or change a production core. A launch alone, timeout, missing
firmware or opaque frame never counts as a pass.

Use `--identical` when a change must preserve the results. Each selected
test must give the same verdict, evidence, settings, marker frame and final
PNG bytes on both builds in both runs. The tool checks each picture against
the size and pixel hash in its report. An unchanged FAIL counts as a match.
Any difference, even a change from FAIL to PASS, or any incomplete result
returns exit code 2. See `identity_errors` in `summary.json` for the affected
cases. Run `python3 -B tools/cloud/core-accuracy/test-identical.py` to check
the comparison with deliberate errors.

## Author diagnostics and licenses

All fetched archives, extracted members and generated Mega Drive ROM
are pinned by SHA-256 in `inputs.py`. The tool uses named original
diagnostics, no retail cartridge images, firmware, soundtracks or
art assets outside the author's licensed diagnostic program. Source
and binaries are downloaded/built only at runtime and not committed.

| System | Diagnostic; source/license | Verdict |
|---|---|---|
| GB | [Matt Currie dmg-acid2](https://github.com/mattcurrie/dmg-acid2/tree/8a98ce731f96dde032ffb22ec36dc985d78fdb18), ROM v1.0; MIT | Compare author's 160×144 DMG reference with emulated DMG output, exact 5-bit RGB values (normalize quantization only). Separate disabled-colorization and author's explicit four-shade palette control. |
| GBC | [Matt Currie cgb-acid2](https://github.com/mattcurrie/cgb-acid2/tree/04c6ca40cf75b6a93513fe596de4ab797efaff97), ROM v1.1; MIT | Compare author's 160×144 CGB reference, disable color correction/ghosting, exact 5-bit components. |
| GBA | [Julian Smolka ARM and Thumb tests](https://github.com/jsmolka/gba-tests/tree/a7113b67e63f83a9b321696ddd7042ccfad6c881); MIT | Author `m_test_eval`: exact full bitmap glyph pattern of **All tests passed** or **Failed test NNN** using author's verified glyph table. |
| NES | [Richard Calvi MMC5 multiplier test](https://github.com/calcwatch/nestests/tree/8182e4e6583ecb290bea8e7fca474e7f2b3ebefc), ROM v0.1.2; MIT | Author `test_status` in actual 2KB RAM, require observed running then passed=2 with final expected/product both 0xfe01 (all 256×256 products). Failed=3 reports expected/actual, no result from uninitialized flag. |
| SNES | [gilyon 65C816 cputest-full / basic](https://github.com/gilyon/snes-tests/releases/tag/v1.4); MIT | Exact author font **Success** or **Failed**, direct work-RAM test index; full final index 0x649, basic 0x452. On first failure report its index, not all subsequent results. |
| Mega Drive | [realmonster 68000 opcode sizes](https://github.com/realmonster/smd_emu_tests/tree/d8af8194bfddb72a3d5d3ad4596399631148485c); MIT | Author CRC checks 0x5c6da501 (opcode sizes), 0x20ac2324 (skipped opcodes), both calculated from real core work RAM, confirm actual red/green tiles and controller-wait stage. No protected ROMs. |

For Mega Drive, the known original program is assembled **twice** using
the exact pinned [ClownAssembler](https://github.com/Clownacy/clownassembler/tree/9db921d38f892709f345dc84027c3e300a8e2f27)
(AGPL-3.0-or-later) and the single required
[clowncommon](https://github.com/Clownacy/clowncommon/tree/d0f100b029a55de05b0ab91d16146354abf08d5b)
header library (ISC). No unrelated game-disassembly submodules are fetched
or test suite run; the command-line assembler target alone is built. Both
assembled 65,536-byte outputs must match the pinned hash.

These are narrow, repeatable independent diagnostic workloads, not a
general accuracy certification. Acid2 doesn't test all PPU timing; the
NES test focuses on MMC5 arithmetic, SNES on CPU instruction behavior
not PPU/audio/timing, GBA tests a finite instruction set and Mega Drive
opcode-size tests skip some operations by design. No timing, battery,
performance or actual RG34XX-SP hardware claim. Additional tests and
canonical SDK/device trials can be made separate.

```sh
python3 -B tools/cloud/core-accuracy/test-oracles.py
```

Five light synthetic checks prove that altered/missing markers, wrong
bits and inconsistent RAM/visual evidence aren't mistakenly counted as
passes. They do not replace the real diagnostics.

## Verified host result (December 26, 2026)

Actual earlier birdOS recipe `75876bed9c7fa4dce740940404d5fd09fd57927c` versus
`fae0031cfc809658386b590b150139fb90a6129d`: GCC/G++ 14.2.0, CMake 3.31.6,
Pillow 13.0.0, x86-64 Linux. No target-specific decoder transform, no
changes to selected upstream core pins. Latest checked main
`f2d68dcb2fc8bf086394f8e2cc00eee4808a6f5b` has the same relevant source locks,
recipe and preparation inputs. The complete one-command run exited 0.
Each side built five native libraries; **36 terminal outcomes** (9 cases
× 2 sides × 2 runs), four PASS and five FAIL rows on each side, nothing
blocked or unresolved. Before/after pictures and all repeat results
match byte-for-byte; these workloads detected no change.

| Diagnostic | Before | After | Author evidence |
|---|---|---|---|
| GB DMG, colorization disabled | FAIL | FAIL | 6,254/23,040 different RGB5 pixels; all positions match a four-shade bijection. |
| GB DMG, explicit reference palette | PASS | PASS | 0/23,040 different RGB5 pixels. |
| GBC | PASS | PASS | 0/23,040 different RGB5 pixels. |
| GBA ARM | FAIL | FAIL | First failed test 522, STMFD with base in register list. |
| GBA Thumb | FAIL | FAIL | First failed test 230, STM with base in register list. |
| NES MMC5 | PASS | PASS | 65,536 product checks, final FF×FF = FE01. |
| SNES full | FAIL | FAIL | First test 0027, `adc ($F7,x)` emulation-mode indirect wrap case. |
| SNES basic | FAIL | FAIL | First test 01d6, `ldx $FFFF`, 16-bit data across bank boundary. |
| MD | PASS | PASS | Opcode-size CRC 5c6da501, skip CRC 20ac2324, both green terminal tiles and wait stage. |

The strict DMG default-color result is retained: its four grayscale
values differ from the author's palette, not a demonstrated PPU-layout
failure. The independent custom-palette setting uses the author's exact
0/85/170/255 intensities without changing the expected image or core.
The GBA failures are no-BIOS/HLE runs; the named SNES and GBA test cases
are the author's first mismatch, not proof of the user's device root
cause. No failure is fixed by this work.

- Identical two-run TSV SHA-256:
  `53fece0a0efc199fb3ccb306266bbd42f89933a91e46211b90059168a006ee88`
- Identical full per-run JSON (including rendered-picture SHA and frame
  count) SHA-256:
  `6c4bae2564b0e8c2273bc9133390b9a4c558722ccf0f3cb5d232916f07f4809f`
- Two independent complete native A/B build phases had identical
  ten-library byte lengths and SHA-256 values; `builds.json` hash:
  `172cda418f4527d85eca038088950d1b8879cf1cbb6e6cb8e4434111411653b7`
- Both independently assembled Mega Drive ROMs exactly 65,536 bytes:
  `3ddc62fbb8efba31fe5c38eef304d3d6f1715b55fb50db3085adc8f3141f59fe`.

Native stripped status was not forced; binary sizes below are host
evidence, never canonical SYSTEM size or latency.

| Provider | Before bytes | After bytes |
|---|---:|---:|
| Gambatte | 927056 | 927192 |
| mGBA | 3514536 | 3519272 |
| Nestopia | 2854600 | 2863736 |
| Snes9x | 2496704 | 2492384 |
| Genesis Plus GX | 6794568 | 6806880 |

## Optional picture-only observation (host)

The default state-review checkpoint still requests serialized state and
RAM after each frame, with the existing 8 MiB state-size and restore
limits. A separate optional `video_checkpoint(frame, picture)` argument
to `observe` emits the same visible software picture at the same
frame boundary without itself requesting state or RAM. If the state
checkpoint is also requested, it still runs and enforces its guard.
The existing audio callback is independent. No author terminal oracle
is changed, and a picture-only trace is not an accuracy result.

The workload wrapper's explicit `--video-only` option uses this callback
for cores whose serialized state is not needed. Its default remains the
old state checkpoint. Run the isolated observer regression with:

```sh
python3 -B tools/cloud/core-accuracy/test-video-observe.py
```

The original synthetic ABI witness checks repeated and changed pictures,
exact PCM, valid state/RAM collection, no state/RAM requests for
video-only operation, oversized state rejection even with both callbacks,
restore-size rejection and the unchanged default oracle behavior.
See [DS workload follow-up](../emulator-workloads/BATCH3.md#approved-video-only-follow-up-host)
for actual licensed host-input evidence and its blank-output limitation.

## Checks for individual fixes

Give each `check-*.py` here the path to the **unpatched** source directory,
extracted from the matching archive in the build inputs. Each verifies the
source files it will use and runs the affected code in a temporary directory.
Use GNU patch and the native C and C++ compilers on Linux. For example, with
the source directory for A5200 in `$source`, run both checks.

```sh
python3 -B tools/cloud/core-accuracy/check-a5200-analog.py "$source"
python3 -B tools/cloud/core-accuracy/check-a5200-rgb565.py "$source"
```

The other prefixes are freeintv, gearsystem, mgba, nestopia, o2em, prosystem
and mpv. See [the emulator table](../../../docs/EMULATORS.md#cartridge-behavior-and-sound)
for the core checks. The MPV test compares 96 chroma offset calculations on
rotated and flipped video, with 46 mismatches before the fix and zero after.
These fixtures do not measure performance, actual audio or the physical display.
