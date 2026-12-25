# Flycast state-load translation budget (host, experimental stop)

Board #5 task 4. No retained translation, cache/protection or production
change. **Stop under the owner's 50 ms frequency-scaled rule on these
known inputs.** This is a host workload measurement, not a handheld
diagnosis or proof of audible recovery.

Current main ad24f56, locked Flycast2021
603814c9f73b773c455d9a497f389d2f93a257fd archive SHA256
8aa94bdd669bab05a10ff03c8a977eccd41a30063271da3f81a7a50b1a72f4ca.
Applied actual pinned preparation (vendor GCC14 and platform patches,
lock/range/ahead/language/voices/lists and option identity/postprocess
transform) and existing unselected state-load diagnostic.
The ARM-only disc acceleration is not buildable on x86; restored the
three ordinary scalar source files from the verified locked archive
in scratch only. No change to the disc owner's implementation and no
disc decoding performance claim. GCC14.2 x86-64 host,
platform=unix ARCH=x86_64 FORCE_GLES=1 HAVE_GL2=1 HAVE_GL3=0 HAVE_VULKAN=0
HAVE_OPENMP=0 HAVE_LTCG=0 GIT_VERSION=603814c, probe macro on,
software EGL. ELF SHA256 753d6cedec25c77d3a30c42f962eb4dfcbbc9dcaf2c94b6c931dc199df1bc283.
No native-code retention or change to verification/reset.

**Review (2026-12-24): the numbers hold, the stop does not reach a real game.** What carries over is the cost of one
block, about 27 us on this host, so at least 50 us at 1416 MHz by the clock alone. A diagnostic of 103 blocks costs 6 ms.
A game that translates a few thousand again after a load would cost 100 ms and more, on a thread that Soulcalibur's fight
keeps busy 93% of the time. The missing number is how many blocks a game translates in the 20 s after a load. The next
recording of that fight on C has it, in the lab map of the translated blocks. Under 1,000: stop, as here.

## Workload and evidence

Earlier source-only probe (6e15a3e, board 8004008171) measured four
translation attempts; it is not a game working set. To avoid stopping
only on that tiny scene, repeat it and a **wider original diagnostic**
that calls 96 ordinary distinct arithmetic routines per loop. Same
existing original GDI fixture builder, no commercial game or BIOS,
same HLE and two state-load checks, no new audio content. Payload
SHA256 tiny 9b1b193374fee3a218483e692723419266ce43692ef27d862c49ee695be93c2f,
wide 0a54dd0aaf2e60aa6baefd215a86632868c1e8a45f05e8f7fa1e778ce96f33f2.
Both use 8192-byte disposable original programs; no image or binary
is committed. Three fresh host sessions per workload, two restores
each (12 total); all expected counters, original/changed emulated
routine checks, audio callback counts and PCM hashes match within
each workload across sessions. Tiny original/restore A/restore B/warm
marks 6686063/106988671/220669454/421274446; wide
426529973/2530322590/2958513796/768703810. State A/B callback samples
88064/88576, **silent PCM in both workloads**. No audible claim.

Use the existing actual compiler-attempt timing and frontend call
counter. Add a disposable harness elapsed timestamp immediately after
unserialize returns through 120 run calls. [translation.tsv](translation.tsv)
has every result, including ordinary state load and reset durations.

| Known workload | Compile attempts per restore | Host compile ms (min/median/max) | Share of post-load window (min/max) | Nominal clock-only 1416 MHz ms (max) |
|---|---:|---:|---:|---:|
| Tiny | 4 | 0.165 / 0.182 / 0.605 | 0.0081% / 0.0294% | 1.110 |
| Wide | 103 | 2.781 / 2.831 / 3.212 | 0.0768% / 0.0943% | 5.889 |

CPU guest-reported AMD EPYC 9V74 nominal 2596.132 MHz, multiplying
host time by 2596.132/1416 is the **frequency-only estimate requested**;
x86/ARM translation backend, IPC, memory and clock behavior differ.
The estimate is not a bound on the RG34XX-SP. The observed post-load
windows roughly 2.0/3.4 seconds include frontend/render/scheduling
work. Raw load time varies 3.8–28.2 ms and reset 0.10–0.43 ms. This
does not account for the real user's ~20 s audio symptom. In this
known wider scene even the most expensive measured translation total
is under 6 ms on the nominal scaling and below 0.1% of the actual
host work window; the board's 50 ms decision gate is not approached.
Do not develop a retention patch on this evidence.

## Repeat

Use current pinned core preparation with a host scalar disc fallback
from the same locked archive (not the protected architecture-specific
disc acceleration), existing unselected state-load diagnostic, and a
host GLES2/software EGL build with the options above.
[prepare-fly-timing.py](prepare-fly-timing.py) makes only disposable
copies of the two existing harness sources, refuses changed originals,
adds elapsed time and builds the wider ordinary workload source.
It reproduces the tested harness files byte-for-byte:

    python3 prepare-fly-timing.py BIRDOS_ROOT NEW_SCRATCH
    python3 -B NEW_SCRATCH/tiny/check-flycast-state-load.py PROBE_SO PREPARED_SOURCE
    python3 -B NEW_SCRATCH/wide/check-flycast-state-load.py PROBE_SO PREPARED_SOURCE

Use existing EGL and SH4 tool options; repeat three times with fresh
profiles as the harness does. Original project-generated inputs only.
No production state or loader modifications. Stop point is not a
fix: real device workload/audio gap attribution, actual game state
coverage and any future reviewed translation validity remain separate
owner work. No hardware or release.
