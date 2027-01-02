# Emulator diagnostic inputs and oracle map

Historical links to revision `42b42f23` are evidence only; the files
were removed from current main and are not current commands or inputs.

**BC3 / analysis, 2027-01-02 UTC.** Reviewed the merged tree at
`6b8994a2`. This is an input and coverage reference, not an accuracy
certification, a firmware acquisition guide, or a product-content list.
No new external ROMs, firmware, media, BIOS, or emulator binaries were
acquired. No hardware or account was used.

## What already runs in birdOS research

The [core accuracy runner](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/tools/cloud/core-accuracy/README.md),
[wide suite](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/tools/cloud/core-accuracy/WIDE.md) and
[hash locks](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/tools/cloud/core-accuracy/inputs.py) already define
19 separately observable author diagnostic cases. Those documents contain
the precise build identities, source grants, asset hashes, and terminal
oracles, and retain negative results. Reuse their implementation instead
of developing a second frontend.

| Family | Existing author input (version/source identity and grant recorded in the runner) | Required outcome |
|---|---|---|
| GB/GBC | [Matt Currie dmg-acid2, MIT](https://github.com/mattcurrie/dmg-acid2/tree/8a98ce731f96dde032ffb22ec36dc985d78fdb18), [cgb-acid2, MIT](https://github.com/mattcurrie/cgb-acid2/tree/04c6ca40cf75b6a93513fe596de4ab797efaff97) | Exact 160×144 reference at specified palette and quantization; no arbitrary grayscale reinterpretation. |
| GB | [Mooneye MIT, pin](https://github.com/Gekkio/mooneye-test-suite/tree/31510e12eea6286d36eea060a6adde755e1067aa), including timer and instruction acceptance | Terminal register signature and observed terminal PC; separate per-case results. |
| GBC | [SameSuite X11, pin](https://github.com/LIJI32/SameSuite/tree/f15645fb049a47ea235f6d2c9a033e72d8087901) | Native CGB palette-index case: terminal state and expected palette bytes. |
| GBA / alternative core | [jsmolka MIT, pin](https://github.com/jsmolka/gba-tests/tree/a7113b67e63f83a9b321696ddd7042ccfad6c881) | Author's terminal bitmap, first failed test or all tests passed for ARM, Thumb, memory, SRAM. |
| NES | [calcwatch MIT, pin](https://github.com/calcwatch/nestests/tree/8182e4e6583ecb290bea8e7fca474e7f2b3ebefc), and [Holy Mapperel v0.02, Zlib](https://github.com/pinobatch/holy-mapperel/tree/v0.02) | All products with final arithmetic value; MMC1 configured bank/mapper and error fields. |
| SNES | [gilyon v1.4, MIT](https://github.com/gilyon/snes-tests/releases/tag/v1.4) | Terminal text plus expected final index for CPU full/basic and SPC700. |
| Mega Drive | [realmonster MIT, pin](https://github.com/realmonster/smd_emu_tests/tree/d8af8194bfddb72a3d5d3ad4596399631148485c), [Plumsg original pad test, MIT](https://github.com/cochimbo/plumsg/blob/6e2285f1ffe9f46d4b8e24fef6635c6b9febad73/tests/pad_test_rom.h) | CPU checksums and terminal tiles; independently verify pad input bits and return. |
| PCE | [Lamegear GPL-3.0, pin](https://github.com/hmderdoc/lamegear_triple_plus/blob/8bb30e8b56b456dbaf415cfe41aa49f8585b14b6/tools/make_test_rom_pce.py) | Original test's VBlank-paced input/RAM recurrence, not whole-system conformance. |

The source links and exact case mappings above are retained from the
earlier verified audit, not claimed to be newly executed or individually
downloaded in BC3. The pinned DMG author README was independently reopened
and confirms that it checks rendering behavior rather than T-cycle timing.
The first [accuracy comparison](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/tools/cloud/core-accuracy/README.md#verified-host-result-december-26-2026)
reported four passes and five failures on each of two matched builds,
with identical repeated results, while the wide suite retained a timer
discrepancy. Later reports in that directory distinguish source fixes
from actual author outcomes. Do not turn matching failures into passes.

## New original-author candidates

This shortlist fills missing diagnostic categories without duplicating
the existing 19 cases. Author release identity, permission and outcome
were checked from the original project, not ROM-host labels. Each row is
**source-verified / runtime held**. Only select ordinary, self-contained
positive tests; do not run whole mixed suites blindly. Releases are
candidate identities, not yet binary SHA-256 locks or full SDK provenance.

| Target | Source and grant | Ordinary oracle and conditions |
|---|---|---|
| Master System (and Game Gear in SMS mode) | sverx [SMSmemtest 0.40](https://github.com/sverx/SMSmemtest/releases/tag/v.0.40), commit `12771ed`, [Unlicense](https://raw.githubusercontent.com/sverx/SMSmemtest/12771ed/LICENSE.md) | [Original main.c](https://raw.githubusercontent.com/sverx/SMSmemtest/12771ed/src/main.c) displays per-stage RAM/VRAM status; require completion plus success indications, with one deliberate button press between stages. Stop after the system and video RAM checks; no cartridge SRAM writes are needed for this diagnostic. SMS mode is not native GG display-mode proof. Author ROM release exists; verify the actual binary and linked SDK notices before use. |
| Atari Lynx | Ignacio Sanchez Gines [Lynx Tests 1.4.9](https://github.com/drhelius/lynx-tests/releases/tag/1.4.9), commit `b583dc4`, [MIT](https://raw.githubusercontent.com/drhelius/lynx-tests/b583dc4/LICENSE) | [README at commit](https://raw.githubusercontent.com/drhelius/lynx-tests/b583dc4/README.md) specifies per-test terminal statuses with diagnostic bytes, based on the author's actual hardware analysis. Start with ordinary unsigned arithmetic or basic audio channel observations, after auditing the selected complete ROM and dependencies. Not proof of audible sound or a physical refresh rate. If the core cannot boot the diagnostic without unavailable firmware, hold. |
| CHIP-8 | Timendus [v4.3](https://github.com/Timendus/chip8-test-suite/releases/tag/v4.3), commit `29996e2`, [GPLv3](https://raw.githubusercontent.com/Timendus/chip8-test-suite/29996e2/LICENSE) | [Pinned author's guide](https://raw.githubusercontent.com/Timendus/chip8-test-suite/29996e2/README.md) specifies visible version, flags/checkmarks and mode-specific expected behavior. Start with Corax+ instructions/flags; require all expected checks for the interpreter's particular CHIP-8 model and no unexplained skips. Exclude the IBM logo and any unverified borrowed assets. Native-mode quirks differ, so do not compare a SUPER-CHIP picture against ordinary CHIP-8. |
| PlayStation | Jakub Czekański [ps1-tests commit f727802fead1](https://github.com/JaCzekanski/ps1-tests/commit/f727802fead1), [MIT](https://raw.githubusercontent.com/JaCzekanski/ps1-tests/f727802fead1/LICENSE) | [Pinned README](https://raw.githubusercontent.com/JaCzekanski/ps1-tests/f727802fead1/README.md) describes deterministic primitive drawing and geometry. Prefer flat original rectangle/triangle/line patterns and compare against an independently checked author reference for that specific case; absent a reference, label only visual observation. Use no proprietary BIOS, graphics, music, external disc or mixed archive; no random/fault or unusual memory/IO cases. First inspect the exact selected source, reference and dependencies. |

Other author leads are deliberately not ready as executable inputs:

- [FluBBaOfWard WSCpuTest v0.7.1](https://github.com/FluBBaOfWard/WSCpuTest/releases/tag/v0.7.1)
  is author-released and its [README](https://github.com/FluBBaOfWard/WSCpuTest)
  describes an explicit terminal result and first mismatch. No explicit
  redistribution license was verified in the repository; do not acquire
  or redistribute under a guessed permission.
- [lemmy-64 n64-systemtest](https://github.com/lemmy-64/n64-systemtest)
  displays an MIT grant and describes an extensive CPU/RSP/RDP suite, but
  no tagged release was found, and the complete boot/toolchain/input
  provenance and ordinary subset remain unverified. Do not fetch a mixed
  binary or run the whole suite from the moving branch.
- [240p Test Suite](https://github.com/ArtemioUrbina/240pTestSuite) describes
  GPL-licensed display calibration patterns for multiple systems.
  [Oscar Toledo's ColecoVision/MSX/SG1000 port](https://github.com/nanochess/240pTestSuite_colecovision)
  describes GPLv2-or-later source; [pinobatch's 8-bit ports](https://github.com/pinobatch/240p-test-mini)
  explicitly replace some artwork to keep their programs free. These are
  valuable display/input workloads, not automatic pass/fail hardware
  certificates. Pick a pinned original geometric-pattern subset with its
  asset grants and derive its explicit expected frame. Do not assume the
  entire multi-platform release or every asset is cleared.

## Original birdOS inputs and their separate roles

- [Ten-system original diagnostics](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/tools/cloud/core-tests/README.md):
  VIC-20, Plus/4, C128, PET, PC-88, Sharp X1, PC-98, SAM Coupé, J2ME,
  ONScripter. Their generator and paired A/control observer distinguish
  meaningful input and PCM output from bare loading. C128 invalid stride,
  PC-98 host adaptation, SAM BIOS-only result and ONS teardown limitations
  are explicit; preserve them.
- [Source-built workloads](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/tools/cloud/emulator-workload-builds/README.md):
  six platforms, only PS1 with a qualified moving host witness; N64
  reproduced bytes but runtime held, four more SDK-held. These are not
  conformance or gaming performance certifications.
- [Existing workload catalog](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/tools/cloud/emulator-workloads/README.md):
  freely licensed original demos and their replay traces measure actual
  motion/behavior, not full hardware agreement. Reuse only granted
  original graphics and silent or original generated audio.
- [Original progress ROM generator](../../tools/system/save-count/rom.py)
  and [cross-build position runner](../../tools/system/check-positions.py):
  distinct purpose: an ordinary valid resume must advance the diagnostic
  counter without a new start. Restrict future work here to positive,
  generated disposable profiles; do not run the runner's fault variants,
  real game route or user save data in this investigation. This is
  application ownership/progress evidence, not CPU or renderer accuracy.
- [Provider coverage matrix](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/tools/cloud/core-accuracy/LL_CORES.tsv)
  accounts for distinct locked destinations, including alternatives.
  Its zero author-case rows should not be mistaken for lack of all
  functional evidence or a core failure. For unsupported/unverified
  firmware or proprietary programs, retain a held row rather than
  substituting a different provider or commercial game.

## Runtime disposition for BC3

A read-only search of the cloud checkout/workspace, shared workspace and
temporary directory found no `*_libretro.so` binaries or RetroArch
executable; GCC and Python 3 were available on PATH. Consequently no
independently provenance-verified exact pinned native core and diagnostic
payload pair was available to replay in this pass. Prior results remain
prior results. No installation of a substitute, product pin change,
fabricated outcome, or new runtime harness was warranted.

When that pair is available, reuse the native core-accuracy observer in
fresh isolated dirs, lock exact inputs and provider recipe hashes, use
a bounded ordinary author case twice, retain options and first/terminal
evidence, and compare against the author's documented result. Keep
reference pixels and third-party binaries out of the tree. Explicitly
report missing input, unresolved result, and unsupported adapter
separately. No guest or device performance claims follow from native
x86-64 results.
