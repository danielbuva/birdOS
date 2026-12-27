# LL batch 1: Gambatte, pinned versus current provider (host)

**Verified host result; report only.** Owner board LL. Current
birdOS main `413cd12b1ac636a7c42db2f7ba8539ede5dbcf32` (tree
`3d2e64654b1f0f435b699414c18888220b557fcc`). The
[LL inventory](LL_INVENTORY.md) accounts for all locked core
destinations. No core recipe, pin, patch, state guard, or product
setting changed.

## Builds and input identity

The pinned side was built with the existing [build.py](build.py)
`build_side` helper, current recipe and verified source/archive
preparation, including the current Gambatte palette, state,
clock, steps, and link patches. The helper's existing scratch-only
disc transformation omission has no effect on this cartridge-only
Gambatte build. The comparison side was the exact unmodified
current [provider HEAD](https://github.com/libretro/gambatte-libretro/commit/5ab5012179b54dd2f8c142f324d3e714c98cecac)
queried December 27. A normal shallow Git fetch of that exact
revision verified tree `ea268e6a4b4b5c222a34e731a64fab234619d9a4`.
No library payloads or diagnostic ROMs are committed.

| Side | Source ref | Native bytes | Binary SHA-256 |
| --- | --- | ---: | --- |
| Pinned recipe | 6924c76ba03dadddc6e97fa3660f3d3bc08faa94 | 927232 | 249c3d4bfd4bb5fa0208e6c410f74aae4a857a1aa4d4490f3ac7968760608422 |
| Current provider | 5ab5012179b54dd2f8c142f324d3e714c98cecac | 5003032 | f1862bfb9aafffd38c0ee8cf393067fca6a8ccf0734cf3949052a01b7de7811b |

Both sides used GCC/G++ 14.2.0 (Debian 14.2.0-19), native x86-64
Linux, `make -j6 -f Makefile.libretro platform=unix` with the exact
source revision's ten-character GIT_VERSION. The upstream Makefile
defaults are not normalized to the product recipe; binary lengths
are identities, not an ARM64 size or speed comparison. Pillow
13.0.0 produced the exact existing image comparisons.

- Pinned archive SHA-256:
  `fd6cbfe794c2b59565f62afa96c58501f4abc63ec07f888f4758a92fa61d178c`.
- Vendor archive SHA-256:
  `2f91938caf7e431e0668d7d6f27d5a883e6cd42cb74cb9335cd09786014ca5e8`.
- Current cores.lock SHA-256:
  `433a325f8a418cc263338bd0ba9a247363272d25c5ef10d2d076929a0332f70b`.
- Current cores.sh SHA-256:
  `c72f2912c3648d70986fad0dae4f9773109033414add37453d743508f9bb6ec2`.
- Gambatte upstream
  [GPL-2.0 COPYING](https://github.com/libretro/gambatte-libretro/blob/5ab5012179b54dd2f8c142f324d3e714c98cecac/COPYING)
  actual SHA-256
  `ab15fd526bd8dd18a9e77ebc139656bf4d33e97fc7238cd11bf60e2b9b8666c6`.

The author diagnostic inputs and fixed licenses are unchanged from
[inputs.py](inputs.py), [wide.py](wide.py), and
[timer-compare.py](timer-compare.py): Matt Currie acid2 (MIT),
Gekkio Mooneye (MIT), SameSuite (X11) and RGBDS (MIT).
Actual verified source/ROM/reference files and both independent
SameSuite build hashes matched the existing locks. The Mooneye
original build archive SHA-256 was
`5f0694e4e9e58441db23ff057a5ab681870d4cfaed91267e99885936db8e6f1d`.
All diagnostic files were acquired from the existing locked author
paths. No retail ROM, music, protected firmware, or supplied
BIOS is used.

## Existing seven author rows, matched current sources

Two fresh isolated processes per side and test, repeated twice:
**28 terminal observations, 5 PASS and 2 FAIL on each side.**
All seven result objects agree across sides, and both runs'
complete JSON, TSV and all 14 terminal PNGs are byte-identical.
There was no blocked/unresolved result. These are the exact
existing author oracles, not an inferred verdict from launch.

| Case | Pinned | Current upstream | Evidence |
| --- | --- | --- | --- |
| GB/dmg-acid2 | FAIL | FAIL | 6,254/23,040 RGB5 pixels differ; exact four-shade spatial bijection. |
| GB/dmg-acid2-reference-palette | PASS | PASS | 0/23,040 different RGB5 pixels. |
| GBC/cgb-acid2 | PASS | PASS | 0/23,040 different RGB5 pixels. |
| GB/mooneye-daa | PASS | PASS | Terminal PC 6879 and Fibonacci register marker. |
| GB/mooneye-reg-f | PASS | PASS | Terminal PC 4ab4 and Fibonacci register marker. |
| GB/mooneye-tima-reload | FAIL | FAIL | Actual DMG terminal PC 4ab4 and all six registers 42. |
| GBC/samesuite-bgpi-blocking | PASS | PASS | Actual 32KiB CGB RAM, terminal 052e/P, byte sequence c4c5c4c5c4c5c4c5. |

The existing `compare.py` exited 0 for repeatable complete
terminal coverage, not for all PASS. Neither current provider
nor the current recipe fixes the previously identified timer
failure.

## Existing 13 Mooneye DMG timer cases

Expanded the same native pair with the existing timer helper
already used for the held Gambatte timing proposal. Two repetitions,
**52 terminal observations, 2 PASS and 11 FAIL on each side.**
Every result object agrees across both sides and repetitions;
all 26 terminal PNGs are exact across sides and across repeats.
No blocked/unresolved result. The TIMA reload case overlaps
the seven-row comparison, so 19 distinct cases in total,
80 terminal observations including the repeated overlap.

| Author timer case | Pinned | Current upstream |
| --- | --- | --- |
| div_write | FAIL | FAIL |
| rapid_toggle | FAIL | FAIL |
| tim00 | FAIL | FAIL |
| tim00_div_trigger | PASS | PASS |
| tim01 | PASS | PASS |
| tim01_div_trigger | FAIL | FAIL |
| tim10 | FAIL | FAIL |
| tim10_div_trigger | FAIL | FAIL |
| tim11 | FAIL | FAIL |
| tim11_div_trigger | FAIL | FAIL |
| tima_reload | FAIL | FAIL |
| tima_write_reloading | FAIL | FAIL |
| tma_write_reloading | FAIL | FAIL |

All failures reached the original six-42 terminal marker; DIV
write PC 4879, the others 4ab4. All passes reached original
Fibonacci marker at PC 4ab4. The timer helper's existing exit
code 2 is the expected all-PASS candidate gate; the summary
explicitly reports complete terminal results, identical
pictures and unchanged baseline passes, and false
`candidate_all_pass`. Do not relax that gate.

## Player impact and upstream status

These are possible gameplay effects in the tested DMG model,
not demonstrations in a named retail game.

1. The three ordinary timer-period failures (tim00, tim10,
   tim11), DIV write and rapid toggling involve timer phase and
   IRQ behavior, so are the most relevant potential
   stutter/timing/game-logic divergences in this family. The
   passing tim01 and tim00_div_trigger narrow the behavior;
   the test does not establish prevalence in normal games.
2. The remaining DIV-trigger and overflow/reload write cases
   cover more specific timing windows. They are real author
   failures, not an unavailable BIOS or a wrong reader. Their
   player-visible impact is unmeasured.
3. The disabled-colorization DMG picture difference is a
   cosmetic reference-palette mismatch, not a demonstrated
   spatial PPU/layout defect: the author's explicit palette
   gives exact output in both actual libraries. No "fix" based
   on changing expected PNGs is warranted.

The current exact upstream [DIV write](https://github.com/libretro/gambatte-libretro/blob/5ab5012179b54dd2f8c142f324d3e714c98cecac/libgambatte/src/gambatte-memory.cpp#L812-L818)
still resets the exposed divider accumulator and timestamp
without notifying Tima. [Timer update](https://github.com/libretro/gambatte-libretro/blob/5ab5012179b54dd2f8c142f324d3e714c98cecac/libgambatte/src/tima.cpp#L71-L99)
still counts its independent ticks. Both files were inspected
in the actual fetched source, confirming the earlier source
analysis. The matched author runtime evidence now establishes
no fix across these cases at that exact provider HEAD. A prior
related Gambatte-Speedrun design and SameBoy reference source are
documented in [NEW_FAILURE_ANALYSIS.md](NEW_FAILURE_ANALYSIS.md);
they are alternative source directions, not a verified
Gambatte upstream fix.

Do not enable the prior
[local proposal](patches/GAMBATTE_TIMER.md) merely because it
passed the timer suite. The
[saved-state compatibility review](TIMER_STATE_COMPATIBILITY.md)
found same-format acceptance but cross-reader continuation
differences and a disabled timer pre-IRQ pending-event
compatibility limit. That is a higher-priority player
progress/rollback concern. Keep the proposal disabled pending
coordinated resolution and matched state/device proof.

## Reproduce and exact result identities

Use the existing helper on current main in a fresh scratch
directory, for example:

```sh
# Build pinned side only using existing preparation.
PYTHONPATH=tools/cloud/core-accuracy python3 -B - <<'PY'
from pathlib import Path
from build import build_side
root = Path.cwd()
work = Path("/tmp/ll-gambatte")
build_side(root, "413cd12b1ac636a7c42db2f7ba8539ede5dbcf32",
           work / "pinned", work / "cache", 6, ("gambatte",))
PY
# In a separate scratch dir, fetch exact provider source
# 5ab5012179b54dd2f8c142f324d3e714c98cecac and verify its tree;
# make -j6 -f Makefile.libretro platform=unix GIT_VERSION=5ab5012179
# Put the resulting native gambatte_libretro.so in upstream/.
python3 -B tools/cloud/core-accuracy/compare.py /tmp/ll-gambatte/core \
    --cache /tmp/ll-gambatte/cache --before-dir /tmp/ll-gambatte/pinned \
    --after-dir /tmp/ll-gambatte/upstream --jobs 6 \
    --case GB/dmg-acid2 --case GB/dmg-acid2-reference-palette \
    --case GBC/cgb-acid2 --case GB/mooneye-daa --case GB/mooneye-reg-f \
    --case GB/mooneye-tima-reload --case GBC/samesuite-bgpi-blocking
python3 -B tools/cloud/core-accuracy/timer-compare.py /tmp/ll-gambatte/timer \
    --cache /tmp/ll-gambatte/cache \
    --before /tmp/ll-gambatte/pinned/gambatte_libretro.so \
    --after /tmp/ll-gambatte/upstream/gambatte_libretro.so
```

| Source of host evidence | SHA-256 |
| --- | --- |
| Seven-row TSV, each repeat | a3368f23ed168ca09c46eeacedd5e397d6775b40e3c2488483677a505b830525 |
| Seven-row full results JSON, each repeat | 60daefaeb51c02571f961395c20ad024f99c0bda41665c762ee84e7a9a7c7099 |
| Actual original assets manifest | 77898d4ab616719e86eabc5383e2db9a42c4dea92ca8353313f593f7ecd006ed |
| Wider actual assets manifest | 0bc816efca867b718e942f9855723f723512fe036a98a4052687f58add63fde6 |
| Timer TSV, each repeat | c1d4e0a13fbb691a61b6472c70bbc3cd18cb5ef97c752dd8f1c1b65bddea4110 |
| Timer full results JSON, each repeat | d42367da7a23e344333a8154ef6c0b658efee3bcfb177816c2d4d15fe913db6c |
| Timer actual input manifest | 74b6ce6c3d45d6a9f991aa427417830341ab23bef8cf6fe76ed066674df8426a |

Existing synthetic controls separately passed 10 oracle tests,
6 identity tests and 5 observer tests. No state-size guard was
changed. No new core proposal, target/device measurement,
or production dependency changes.
