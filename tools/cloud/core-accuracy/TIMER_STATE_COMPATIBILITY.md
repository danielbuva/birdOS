# Gambatte saved-state compatibility across the timer proposal

**Host, report only.** Task T, birdOS #5. The [O timer proposal](patches/GAMBATTE_TIMER.md)
is still disabled. Tested main
`68f74dba87d3d63339886db47a7ea511737af263` (tree
`4e438a770a279206dc30ab871590816f7938b97c`), refreshed
`b467d1511dcf40b866b34849bb8995caeff61998` (tree
`25528e724937af7d85ea67e3b0bada6efec36d59`): no intervening changes
to the accuracy inputs, Gambatte source locks, preparation, patches,
or recipe. No core proposal, recipe, production pin, state format or
product behavior changed. No device or target performance claim.

## Result

The two exact native O libraries were rebuilt, using the same pinned
Gambatte source and zero-fuzz review patch. The baseline hash also
matches the previous full-recipe preparation, so the small recovered
source-only preparation without an unused vendor tree is verified:

| Core build | Bytes | SHA-256 |
|---|---:|---|
| Old | 927192 | 6b875c3b1a922a8b85e7271f1ed4417fc75adbb6650803299f433f24d7beae6a |
| Proposed | 927328 | 126b6cd08160cab816a65668a70a62f3c8bb6ae1836ea69178177ea6c0a5308c |

Source pin `6924c76ba03dadddc6e97fa3660f3d3bc08faa94`;
archive SHA-256 `fd6cbfe794c2b59565f62afa96c58501f4abc63ec07f888f4758a92fa61d178c`;
exact O proposal Git blob `250b28f687a89fe878c4625c0e9c520d224c7357`,
SHA-256 `6626b4ff5fec513beaddcd3323c2732afb74a300bd646e79ea28839e43488f2c`.
Native GCC/G++14.2.0, Pillow13.0.0, Linux x86-64.

**Every one of the 320 observed saved positions loads in both
libraries.** Both old and proposed readers produce identical initial
re-serialized bytes and RAM when compared from the same source
position. They preserve the same 130 state labels (including header)
and all lengths, with 27,214 bytes in actual DMG and 51,790 in actual
CGB. This verifies format acceptance and same-position initial load
for the observed inputs, not arbitrary states or identical future
behavior across a corrected operation.

| Comparison | Old → proposed | Proposed → old |
|---|---:|---:|
| Actual saved positions tried per repetition | 160 | 160 |
| Refused load or different state shape | 0 | 0 |
| Immediate cross-reader difference | 0 | 0 |
| All six following frames exact, including serialized bytes | 156 | 149 |
| State-only timer-window difference, no RAM/picture/PCM change | 4 | 4 |
| Actual RAM/picture/PCM continuation changes | 0 | 7 |
| Unexplained cross-reader differences in this matrix | 0 | 0 |

The seven visible mismatches are the old reader rediscovering the
original failing DIV-reset behavior from a new, still-running author
test. They are not a format or load failure. The eight state-only
mismatches are the just-completed disabled reload window, explained
below. A separate narrow source-level probe also establishes that an
old reader loses a **disabled timer's pre-IRQ pending event** if given
such fields. That exact moment was not captured by normal libretro
frame-boundary saves; the proposal is not enabled and a general
rollback guarantee would be wrong.

## Matched workload

[timer-cross-state-review.py](timer-cross-state-review.py) uses the
existing observe.py frontend, author terminal reader, pinned asset
readers and O original RAM diagnostics. The only observer additions
are explicitly requested capture of returned stereo PCM and a
checkpoint immediately after restoring a state. These are not used
by normal author verdicts. Each load is a fresh process with private
system and save directories and exactly the original saved bytes.

- All 13 MIT Mooneye timer cases from author revision
  [31510e12](https://github.com/Gekkio/mooneye-test-suite/tree/31510e12eea6286d36eea060a6adde755e1067aa/acceptance/timer),
  plus MIT DAA and reg_f, using the pinned archive and individual
  ROM/symbol hashes in timer-compare.py and wide.py; actual 8 KiB
  DMG RAM required.
- The prior three project-original O fixtures (ordinary timer,
  active pending timer, repeated toggle) generated at runtime by the
  existing timer-state-review.py code. These record RAM, not a
  commercial game.
- MIT DMG and native-CGB acid2 motion controls, with 8 KiB and 32 KiB
  RAM respectively. No external boot ROM, no protected game
  assets or music. CGB acid2 is not a native-CGB timer-suite test.

For each of 20 programs and two source builds, run 70 real frames
and capture all actual states. The **predeclared eight save frames**
are 1, 2, 3, 4, 8, 16, 32, 64. At each position run both a fresh
same-version restore and a cross-version restore, then six further
frames. Compare immediate re-serialization and RAM, followed by
exact serialized bytes, system RAM, RGB picture and returned stereo
PCM digest plus sample count, and the original Mooneye completion
marker. Compare same-version restore with the uninterrupted captured
continuation too. The two independent replay repetitions reopen
the same immutable saved bytes; we do not claim separately
created snapshots with clock state are byte-identical.

320 source positions, 640 real restore processes per repetition,
1,280 total. Every one of the 640 replay trace JSONs is byte-identical
to its counterpart in repetition two, including PCM and RAM/picture
hashes. All 4,480 corresponding raw replay state files (initial load
and six frames per process) are byte-identical across repetitions.
The complete per-position difference reports match exactly:

- Result JSON SHA-256
  `a639d6ae32f8b8e22f598742f882c54122264ed191ff7cd4e0d8fd6a0ece7ea0`
  (both).
- Summary SHA-256
  `8148733df04659095b9de7e92c4ad390fda651b1c7210032f430d4349664c087`.
- Input manifest SHA-256
  `37160d1fdd9529ce57b3b741ccf5004ba79d8149fd840d5d32c60599e568c452`;
  independently verified core hashes JSON
  `f427cccedbbccf835bb040314c923ee3cdd4652a1cc9ad3eef4c5363397cb648`.

The captured 320 positions included 210 active ordinary, 95 disabled
ordinary, 12 active pending, two active reload-window and one
disabled reload-window positions, based on actual serialized TAC,
cycle counter and reload timestamp. Across all 2,800 captured
frame-boundary positions (not all replayed), the corresponding
counts are 1,861, 820, 94, 21 and four. None has a disabled-clock
timestamp strictly in the future. Of the 240 selected Mooneye
positions, 53 have already reported PASS, 33 FAIL and 154 have
not reached the author terminal marker; the 80 other positions
are bounded motion/RAM controls, not author verdicts.

| Program | Old→new differing / 8 | New→old differing / 8 |
|---|---:|---:|
| cgb-acid2 | 0 | 0 |
| daa | 0 | 0 |
| div_write | 0 | 7 |
| dmg-acid2 | 0 | 0 |
| ordinary | 0 | 0 |
| pending | 0 | 0 |
| rapid_toggle | 0 | 0 |
| reg_f | 0 | 0 |
| tim00 | 0 | 0 |
| tim00_div_trigger | 0 | 0 |
| tim01 | 0 | 0 |
| tim01_div_trigger | 0 | 0 |
| tim10 | 0 | 0 |
| tim10_div_trigger | 0 | 0 |
| tim11 | 0 | 0 |
| tim11_div_trigger | 0 | 0 |
| tima_reload | 0 | 0 |
| tima_write_reloading | 0 | 0 |
| tma_write_reloading | 0 | 0 |
| toggle (O original) | 4 | 4 |

## Every observed difference

### A. Same-version control: preexisting PPU normalization, not the timer

Five native CGB acid2 source positions per side (frames 1, 2,
3, 4, 8) contain xpos=00 and endx=00. Both old and new readers
restore xpos=00/endx=08, with no other immediate source→reader
byte difference; all 310 other source positions re-serialize
exactly back to their source bytes. This is a common load
normalization already present in the pinned
[PPU::loadState](https://github.com/libretro/gambatte-libretro/blob/6924c76ba03dadddc6e97fa3660f3d3bc08faa94/libgambatte/src/video/ppu.cpp#L1629-L1632):
it reconstructs the tile end from current position and wrapped
low bits, advancing the end by eight when the reconstructed
end is not beyond xpos.

Both same-version and cross-version restored positions therefore
start the same; the uninterrupted source has not run that
normalization yet. In each version, four positions differ from
uninterrupted for six frames and frame 8 differs for four,
28 state-only frames per side (56 total), **endx alone**. RAM,
RGB pictures, PCM samples and completion behavior all remain
exact. It clears when the rendering path advances. No cross
difference in CGB acid2, no timer proposal effect on this
baseline reader behavior.

### B. Old↔new toggle: eight single-frame, state-only differences

The O original toggle fixture repeatedly changes TAC and reads
TIMA/DIV/IF into RAM. The two readers initially agree; four
source positions in each direction differ at exactly one
following frame, in the single existing tmatime field.

| Source frame point (both directions) | Following frame | Absolute frame | Current cc | Proposed tmatime |
|---:|---:|---:|---:|---:|
| 1 | 2 | 3 | 46384 | 46383 |
| 2 | 1 | 3 | 46384 | 46383 |
| 16 | 4 | 20 | 60544 | 60543 |
| 32 | 5 | 37 | 41936 | 41935 |

These are three distinct encountered reload windows per direction
(the first two saves reach the same event). In all rows TAC=F8
(disabled), TIMA=TMA=FF, IF=E5; the old reader uses sentinel
FFFFFFFF, the proposed reader retains the actual completed reload
timestamp (cc−1) until its existing four-clock reload window
expires. This is the explicit disabled-clock completion in the
proposal, not an incompatible label, length, or parser. The first
differing state is **after execution**, not after restore. The
other five frames, RAM, picture, PCM samples and all other state
fields are exact. Replayed actual new frame 3 (already in the
disabled reload window) with the old reader as well: initial
state and all six following frames exact. There is no hidden
pending IRQ at that frame; IF already contains the request.

### C. New→old div_write: the author test is still running when restored

Seven new-source positions at frames 1, 2, 3, 4, 8, 16 and 32
have not yet reached the author quit marker. In every case,
source PC=0165 (the loop in the actual 32 KiB author ROM), TAC=FC,
DIV=00, TIMA=FF. Both readers load and re-serialize the exact
same original bytes; the proposed same-version continuation
equals uninterrupted. Within the first ensuing frame, the old
reader, which does not rephase TIMA when DIV is written, leaves
the loop. Example source frame 1: same-version next cc41692,
PC0165, DIV00, TIMAFF; cross old next cc41692, PC48C9,
DIV0E, TIMA43. The author's symbol file identifies PC48C9 in
the drawing/wait path of the quit routine. No decode or state
layout error preceded this branch.

The [author div_write program](https://github.com/Gekkio/mooneye-test-suite/blob/31510e12eea6286d36eea060a6adde755e1067aa/acceptance/timer/div_write.s#L25-L65)
deliberately starts TIMA at FF with an enabled interrupt, then
resets DIV repeatedly in its 65,535-iteration loop. An interrupt
during that loop is the named failure. The pinned old
[DIV write](https://github.com/libretro/gambatte-libretro/blob/6924c76ba03dadddc6e97fa3660f3d3bc08faa94/libgambatte/src/gambatte-memory.cpp#L709-L722)
only resets its DIV timestamp; the [O proposal](patches/gambatte-div-tima.patch)
also updates TIMA phase and associated IRQ schedule. The differing
RAM, CPU, PPU and audio data are the actual consequence of
executing the failure path instead of continuing the loop.

We extended **each of the seven exact same saved bytes** for up
to 64 frames on both readers, twice, using the existing author
terminal marker/symbol and exact register checks. The outcome
is not inferred from differing state or pictures:

| Saved new frame | Proposed same-reader PASS after | Old reader FAIL after |
|---:|---:|---:|
| 1 | 51 | 11 |
| 2 | 50 | 11 |
| 3 | 49 | 11 |
| 4 | 48 | 11 |
| 8 | 44 | 11 |
| 16 | 36 | 11 |
| 32 | 20 | 11 |

Every terminal PC=4879, bank 1, with the author's Fibonacci
registers on the proposed reader and six 42 bytes on the old.
Both extension logs match exactly (SHA-256
`e1d078223364e3347a1275d28c3b190b8dbedad3579264a0c7c215d0cc95ea92`).
All 42 six-frame continuation state/RAM rows differ, 35 picture
rows, 32 PCM rows. The frame-64 new position has already
completed and is exact in both readers. Old→new positions
already on the historical test's path do not retroactively
undo its execution; acceptance of a prior state does not
imply an old diagnostic failure is rewound.

### D. Separate pre-IRQ disabled-clock compatibility limit

The fixed matrix and all 2,800 actual libretro captures contain
no disabled-clock pending timestamp strictly after cc. This
is not a universal impossibility proof: in the normal pinned
CPU path, [FF_WRITE / WRITE](https://github.com/libretro/gambatte-libretro/blob/6924c76ba03dadddc6e97fa3660f3d3bc08faa94/libgambatte/src/cpu.cpp#L131-L140)
call the memory write, then advance the instruction counter
by four clocks. The proposal's reload is scheduled at cc+3;
the CPU frame-boundary snapshot can therefore already be one
clock into the completed window. The actual toggle witness
above is exactly that case.

To distinguish the unobserved internal moment from a general
rollback claim, [timer-pending-cross-probe.cpp](timer-pending-cross-probe.cpp)
compiles the actual pinned Tima and InterruptRequester classes
from each source separately. It uses their real save/load
methods: candidate timer generates the disabled pending
event at cc8 (TAC=00, TIMA=00, TMA=FF, due=11); transfer only
those exact saved fields to each reader. This is a source
component witness, **not a fabricated full libretro state**.

| Internal state from actual producer | Old reader | Proposed reader |
|---|---|---|
| New disabled pending cc8, due11 | no next event (FFFFFFFF); TIMA=00, IF=00 at due | schedules 11; TIMA=FF, IF=04 at due; no recurrence |
| Old enabled pending cc16, due19 | schedules19; TIMA=FF, IF=04, next35 | exactly same |

Both probes repeat exactly (log SHA-256
`8b26e8598914c8a42180a698c788f2f604922f4903a7b7c06cc1994acb7672f8`).
The old [Tima::loadState](https://github.com/libretro/gambatte-libretro/blob/6924c76ba03dadddc6e97fa3660f3d3bc08faa94/libgambatte/src/tima.cpp#L39-L53)
only schedules a timer event while TAC is enabled; the proposed
reader preserves an already queued reload regardless. This is
a genuine semantic old-reader limitation for those fields even
though the format is unchanged. No such actual pre-IRQ disabled
state was observed at the libretro save boundary. If another
save entry point can expose it, new→old continuation there
would lose the event. Do not advertise unrestricted rollback.

## Reproduce and limits

Use the [O build instructions](patches/GAMBATTE_TIMER.md)
for exact native old and proposed libraries. In a new private
output directory, run:

```sh
python3 -B tools/cloud/core-accuracy/timer-cross-state-review.py /tmp/timer-cross \
  --cache /tmp/accuracy-inputs \
  --old /tmp/before/gambatte_libretro.so \
  --new /tmp/after/gambatte_libretro.so --jobs 5
```

The tool retains counts, field differences and per-reader trace
and state files in this temporary folder, not Git. It refuses
failed negotiation or a blocked load, rather than counting a
missing observation as compatible. To repeat the seven
extended author continuations, the same existing run function
accepts an explicit source state and frame bound; for example:

```python
import runpy
from pathlib import Path
run = runpy.run_path("tools/cloud/core-accuracy/timer-cross-state-review.py")["run"]
root = Path("/tmp/timer-cross")
for point in (1, 2, 3, 4, 8, 16, 32):
    saved = root / "origins/div_write-new" / f"{point:04d}.state"
    for side in ("before", "after"):
        rows = run(Path("/tmp") / side / "gambatte_libretro.so",
                   root / "assets", root / "cases/div_write.json", 64,
                   root / f"long-{point}-{side}", saved)
        print(point, side, next(x for x in rows if x["terminal"])["terminal"])
```

Use a new directory name for any repeat. For the separate source
component witness, PRE and POST are the already prepared Gambatte
source directories:

```sh
probe=tools/cloud/core-accuracy/timer-pending-cross-probe.cpp
g++ -O2 -std=c++98 -DHAVE_NETWORK -I"$PRE/libgambatte/src" -I"$PRE/common" \
  "$probe" "$PRE/libgambatte/src/tima.cpp" "$PRE/libgambatte/src/interruptrequester.cpp" \
  -o /tmp/pending-before
g++ -O2 -std=c++98 -DHAVE_NETWORK -DPROPOSAL -I"$POST/libgambatte/src" -I"$POST/common" \
  "$probe" "$POST/libgambatte/src/tima.cpp" "$POST/libgambatte/src/interruptrequester.cpp" \
  -o /tmp/pending-after
/tmp/pending-before create active >/tmp/active-fields
/tmp/pending-after create disabled >/tmp/disabled-fields
for f in /tmp/active-fields /tmp/disabled-fields; do
  /tmp/pending-before load "$f"
  /tmp/pending-after load "$f"
done
```

The existing 10 author oracle self-tests passed. The original
13 timer author tests reran through the extended observer and
produce the unchanged O table and exact repeated JSON
(`ae4bd38a041c98b805356947faaa5d15548a4a426c820dfd63e26ef1abd6d820`).
No generated game content, ROM, state file or binary committed.

**Decision: keep the patch a proposal.** The observed old→new
states all load and preserve observable continuation in this
sample, with four explained timestamp-only differences. The
new→old reader demonstrably reintroduces the DIV timer fault
and would drop an internal disabled pending event if that
state is exposed. No claim that all old/new saves across
arbitrary games, CGB speed changes, debugger/internal
save points or physical-device builds are semantically
interchangeable. Owner review of rollback behavior, canonical
target ABI, representative game/persistence and hardware
cost remains required.
