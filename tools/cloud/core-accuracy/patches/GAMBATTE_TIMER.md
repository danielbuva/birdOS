# Gambatte timer correction proposal

**Host, verified for the tests below; needs owner review.** Task O, birdOS
#5. Tested and refreshed main
`2f8d33b134666e775bf131a789895b71af3e4677`
(tree `8325e136277361bdc741c3d045205b00982e6100`), pinned Gambatte
`6924c76ba03dadddc6e97fa3660f3d3bc08faa94` (GPL-2.0).
The prior diagnosis is in [NEW_FAILURE_ANALYSIS.md](../NEW_FAILURE_ANALYSIS.md).
[gambatte-div-tima.patch](gambatte-div-tima.patch) is a scratch
proposal, **not enabled**. No core recipe, source pin, serialized field
layout or production setting has changed. No physical device, ARM64
time, battery or gameplay performance is claimed.

## Author diagnostics

Actual native GCC/G++ 14.2.0, CMake 3.31.6, Pillow 13.0.0, Linux x86-64.
The initial preparation followed the full existing pinned birdOS source
recipe. The cloud VM recycled once. The recovered Gambatte-only preparation
without a vendor tree linked the exact same baseline library, also identical
to the G/H results; the other five unchanged cores were rebuilt using
the full existing native preparation (including its documented disc-only
adapter). Their binary hashes exactly match H:

| Core | Native bytes | SHA-256 before |
|---|---:|---|
| Gambatte | 927192 | 6b875c3b1a922a8b85e7271f1ed4417fc75adbb6650803299f433f24d7beae6a |
| mGBA | 3519272 | 32b0528c41ee41c50cf1901ea47ff469245629ac0bccb33881f1d695bd50e6b8 |
| Nestopia | 2863736 | 79d29ff04be58f70330279b0a4c9905ec4674ed51f154dc4ef940bc4268bf9dc |
| Snes9x | 2492384 | dce881f4bcd70e18bdc9d2dd1f3b31807695b85eddc783de0bdf88d389587a2f |
| Genesis Plus GX | 6806880 | 284556dc503eb32696ca086bb5064858b303c0e5ef74887e0a66eb581313a9f5 |
| Beetle PCE Fast | 1180112 | 945306b69f0dae2ef1ff5fb72ab55dfb7b084f5b2ec88093c5eee1cc128bf4e2 |

Only Gambatte changes: 927328 bytes (+136 native bytes), SHA-256
`126b6cd08160cab816a65668a70a62f3c8bb6ae1836ea69178177ea6c0a5308c`.
The proposed file applied to the prepared baseline with zero fuzz; all
three resulting source files compared byte-for-byte with the actual
tested candidate. Other five controls are the exact same binaries on
both sides. This is native evidence, not the canonical ARM build.

### All existing 19 rows, both repetitions

All 76 observations are terminal. Before 13 pass/6 fail, after
14 pass/5 fail. Every baseline row equals the previous H result
(including exact picture hash, details, run count, and options).
Only the timer row changes; the other 18 before/after pictures and
result objects are byte-identical. All 38 terminal PNGs individually
match the second repetition; complete result JSON and TSV are identical.

| Author case | Before | Proposed |
|---|---|---|
| GB acid2 disabled colorization | FAIL 6,254/23,040 RGB5 | same |
| GB acid2 explicit author palette | PASS | exact |
| GBC acid2 | PASS | exact |
| GBA ARM | FAIL 522 | same |
| GBA Thumb | FAIL 230 | same |
| NES MMC5 | PASS 65,536 products | exact |
| SNES full | FAIL 0027 | same |
| SNES basic | FAIL 01d6 | same |
| MD 68k opcode sizes | PASS both CRCs | exact |
| GB Mooneye DAA | PASS | exact |
| GB Mooneye reg_f | PASS | exact |
| GB Mooneye TIMA reload | FAIL six 42 | PASS Fibonacci |
| Native GBC SameSuite BGPI blocking | PASS | exact |
| GBA memory | PASS | exact |
| GBA SRAM | PASS | exact |
| NES Holy Mapperel MMC1 | PASS | exact |
| SNES SPC700 | PASS 0557 | exact |
| MD Plumsg pad | PASS | exact |
| PCE Lamegear VBlank/pad | PASS | exact |

Repeated TSV SHA-256
`abc75355bb574c3663e3b4ffc36ca1f69ca8df9c1bce44a137d5a23e34e12cf7`,
complete JSON
`7852592b4871c500c3c57fe87c70dc0becfa452766529f68ea8b7c8f17ed68b6`.
Assets manifest
`4983a4cbb1798a73526a94a49f35227bb25e51040bb621783b7268c1463ca09c`,
wide manifest
`9f494be0a30682540ceda49a785517b0d95416587e37326b9416189670a84796`.
Existing 10 planted oracle checks pass; the only observer edit is an
optional explicit state capture/replay hook, not used by normal author
oracles. No test assets, pictures or binaries committed.

### All 13 Mooneye acceptance/timer cases, actual DMG

The existing pinned MIT author archive at
[31510e12](https://github.com/Gekkio/mooneye-test-suite/tree/31510e12eea6286d36eea060a6adde755e1067aa/acceptance/timer)
contains these 13 programs. The new
[timer-compare.py](../timer-compare.py) locks each consumed ROM and
symbol member separately, reuses the existing fixed-bank terminal
and six-register oracle, and requires actual DMG RAM and option
readback. No boot ROM. This includes TIMA reload already present in
the 19-row set; it is not a new distinct case counted twice.
Before 2 pass/11 fail, after 13 pass/0 fail, 52 terminal
observations across both sides and two independent repetitions.

| Test | Before | Proposed |
|---|---|---|
| div_write | FAIL | PASS |
| rapid_toggle | FAIL | PASS |
| tim00 | FAIL | PASS |
| tim00_div_trigger | PASS | exact |
| tim01 | PASS | exact |
| tim01_div_trigger | FAIL | PASS |
| tim10 | FAIL | PASS |
| tim10_div_trigger | FAIL | PASS |
| tim11 | FAIL | PASS |
| tim11_div_trigger | FAIL | PASS |
| tima_reload | FAIL | PASS |
| tima_write_reloading | FAIL | PASS |
| tma_write_reloading | FAIL | PASS |

Both previously passing results and pictures remain exact; both
complete timer result JSONs and all 26 corresponding PNGs match
the second repeat. Initial proposal rephasing DIV/TAC passed 12
of 13, but rapid_toggle failed. Keeping the already queued
overflow IRQ when TAC stops the clock cleared that case. The
final version additionally preserves disabled-clock reload
completion and restoration. The original author markers, input
files, options and bound are unchanged; no hand-adjusted threshold.

The final timer command produced repeated TSV
`9d80e04dbe0005f31405de7bc24aa21ea97faa1116d1287741d974a28a432cd6`,
JSON `ae4bd38a041c98b805356947faaa5d15548a4a426c820dfd63e26ef1abd6d820`,
input manifest `74b6ce6c3d45d6a9f991aa427417830341ab23bef8cf6fe76ed066674df8426a`.

## Existing and new saved positions

[timer-state-review.py](../timer-state-review.py) uses the same
ordinary native software libretro frontend, an isolated process per
capture/replay and original generated diagnostic cartridges that
sample timer/IF and advance a RAM byte. The motion control uses
MIT DMG acid2 from the existing input lock, not a commercial game.
No game, boot ROM or serialized position is committed. The original
generated ROM SHA-256 values (ordinary, pending, toggle) are
`05e83ab6ebf5d74c4ac1e32ac91d9904a68f7393f4a60e0a1bc2f3d8ea61f15d`,
`a584d8d8e37ea3934548d7459cd895dac466c96d354a604529dad6af7674c8e0`,
and `70695273bfa099f1879a8cc91f18906ebf7880951952a532d32a18cce3cf4dcf`.

For each old position, restore the exact untouched old state in
both the old and proposed library, advance twelve frames and
compare actual serialized bytes, RAM digest and picture digest at
every frame. For the new-to-new disabled-window position, compare
against the uninterrupted new-core continuation, not just another
load. Three independent executions of the controls produced the same
four results, including the final stricter actual-RAM and frame check. Independent captures can have different full-state hashes
(e.g. clock state), so the requirement is exact paired replay from
the same bytes, not equality of all separately generated positions.

| Actual position | Required witness | Result |
|---|---|---|
| Old ordinary timer, frame 1 | cc 37000, TAC FD, TIMA FF, active RAM change | old→old / old→new exact |
| Old overflow pending, frame 2 | cc 41696, reload 41699, TAC FD, TIMA 00 | old→old / old→new exact |
| Old acid2 motion, frame 1 | changing actual pictures and RAM | old→old / old→new exact |
| New disabled reload window, frame 3 | cc 46384, reload 46383, TAC F8, TIMA FF | new→new matches uninterrupted exact |

Note the final row is already in the post-overflow reload window,
not a disabled-clock state captured before IRQ. The latter is a
much narrower witness. The libretro frame-boundary sweeps did
not expose that three-clock interval. A separate compiled test of
the actual candidate Tima and InterruptRequester classes
([gambatte-timer-state-probe.cpp](gambatte-timer-state-probe.cpp))
generates a disabled-clock overflow at cc 8, saves through
Tima::saveState and InterruptRequester::saveState, restores
through both real load routines, and asserts the event stays
scheduled for cc 11. TIMA=00 before, exactly one timer IRQ, TIMA=FF
after, and no recurring event. This source-level test passed; it
does not substitute for a full libretro capture at cc 8.

The existing field names and sizes stay intact, using the original
divider timestamp, timer timestamp, TMA/TIMA/TAC and pending
reload timestamp. Already stored phases stay as saved until the
program reaches a corrected clock-control write. The old→new
continuation tests deliberately contain no previously incorrect
DIV/TAC action after the snapshot except the separate author
motion control. The change intentionally corrects such actions;
do not claim old erroneous timer behavior survives. New→old
behavior of a newly possible disabled-pending position is not
established (the old implementation did not schedule that event).
Do not enable without owner compatibility review. Old→new
positions above are verified, not a claim for every game or arbitrary
position, or forward/backward compatibility of every new position.

## What changed and why

The current core kept a separate timestamp for TIMA increments and
never notified it of DIV reset. The target-specific divider value
can be reconstructed from the existing DIV byte and elapsed cycles
since its timestamp, without any additional saved field. A DIV write
updates the timer then checks whether the selected internal bit was
high before the reset; TAC changes evaluate old and new selected
signals. A falling edge increments TIMA. Ordinary timer clock phase
is reanchored to the appropriate divider phase. The exact
three-clock internal reload scheduling constant is retained.

If overflow is queued when the clock is stopped, it belongs to
the pending event, not to future recurring ticks, so keep that
timestamp and scheduled IRQ and complete it even with TAC off.
Old save state parsing is unchanged; restore schedules a pending
reload if present even when the clock is off. The disabled
pending path reuses existing fields; no parallel timer model,
global state or new state version. Existing timer-update arithmetic
for ordinary elapsed clocks is preserved. The final candidate is
larger than the initial DIV/TAC-only sketch because the latter
lost queued IRQ and newly created disabled-window save/load
behavior needed checking.

Needs owner review: guest ARM64/ARM32 and real console cycles,
normal/double speed timer differences, rapid toggle edge cases
outside the 13 actual DMG programs, save compatibility beyond the
tested cases (especially new→old), representative game and latency
cost. The native CGB palette case is unchanged, but this is not a
native CGB timer-suite result. No production activation.

## Reproduce

Use the existing build.py routine to make the six current native
baseline libraries in a disposable output directory. Apply the
proposal with `patch -p1 --fuzz=0 --batch --forward` immediately
after the usual Gambatte source preparation, before compiling
with the same flags. Use the build_side wrapper pattern in
[README.md](README.md), changing the proposal and selected core
to Gambatte; no production recipe edits. Put the same five other
baseline libraries in both directories. From the repo:

```sh
python3 -B tools/cloud/core-accuracy/compare.py /tmp/proposal-wide \
    --cache /tmp/accuracy-inputs --before-dir /tmp/before \
    --after-dir /tmp/after --wide
python3 -B tools/cloud/core-accuracy/timer-compare.py /tmp/proposal-timers \
    --cache /tmp/accuracy-inputs --before /tmp/before/gambatte_libretro.so \
    --after /tmp/after/gambatte_libretro.so
python3 -B tools/cloud/core-accuracy/timer-state-review.py /tmp/proposal-states \
    --cache /tmp/accuracy-inputs --before /tmp/before/gambatte_libretro.so \
    --after /tmp/after/gambatte_libretro.so
```

Use a fresh output directory each time. The state tool generates
its original diagnostics at run time, with no redistribution of
binary payload or prior position. To verify the narrow pending
state before the IRQ, with the same prepared and patched
Gambatte source directory in SRC:

```sh
g++ -O2 -std=c++98 -DHAVE_NETWORK -I"$SRC/libgambatte/src" -I"$SRC/common" \
    tools/cloud/core-accuracy/patches/gambatte-timer-state-probe.cpp \
    "$SRC/libgambatte/src/tima.cpp" "$SRC/libgambatte/src/interruptrequester.cpp" \
    -o /tmp/gambatte-timer-probe
/tmp/gambatte-timer-probe
```
