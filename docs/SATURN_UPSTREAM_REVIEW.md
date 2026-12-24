# Saturn independent upstream patch review (experimental)

Board #5 item B6. The recipe takes the three patches only with `saturn_nuub=1`, which is
off. Together they are measured on B: [GAMING_STACK](GAMING_STACK.md#saturn-games-at-speed).
Each applies separately after the locked YabaSanshiro source
`39535a6abcad5abf9f71c8b2a7975f005ee12ed6`, archive SHA-256
`56aa4dc17f1c9e61e60274a66c71b33371786688df001ac0ca56569d94cc8b3b`,
normal CRLF normalization and selected `saturn-sound.patch`, then
`saturn-state.patch`. Source files are GPL-2.0-or-later. Preserve the
[nuubOS exact upstream revision](https://github.com/baf93/nuubOS/tree/7be237d327576ab97c873c89740e2e602ea515cb/package/libretro/libretro-yabasanshiro)
original attribution; the 0004 adaptation retains our state handoff.
No 0003 branding, 0005 pipeline delay or subsequent patches are selected.

| Upstream | exact Git blob | Review patch |
| --- | --- | --- |
| 0001 | `a61c093d079e2d161b448424c1960405403979ec` | [atlas](../tools/system/saturn-nuub-atlas.patch) |
| 0002 | `1b4b99b9d3a23085fe9d1b37a8e5bf2d88d45c22` | [dirty bitmap](../tools/system/saturn-nuub-dirty-bitmap.patch) |
| 0004 | `48c958973d766916cad1388e8e15259c22bb40d0` | [SCSP backoff](../tools/system/saturn-nuub-scsp-idle.patch) |

## Independent host checks (verified)

```sh
python3 -B tools/cloud/check-saturn-upstream.py LOCKED_TARBALL --include GLES_HEADER_DIR --work-parent SCRATCH
```

The [check script](../tools/cloud/check-saturn-upstream.py) enforces
archive digest, exact selected state/sound patches and separate trial
copies (zero fuzz; 0002 has two harmless -2 line offsets). No production
source tree edited. Source extraction selects only the actual Yabause
subtree; no third-party game/BIOS or bundle publication. Host checks ran
on Linux, GCC/G++ and Mesa llvmpipe LLVM 19.1.7 software GLES3.

* **0001 atlas:** actual pinned texture-manager functions compiled from
  each selected source, real software GLES3 context. Authored RGBA
  pixels match normal full/partial retained updates, double push,
  teardown/reinit and ten queued real sampling draws (one readback
  after ring wraps). Height growth retained expected pixels in both.
  Independent width-growth oracle found 88 differing pixels in the old
  flat PBO-copy path, zero in the candidate row-wise copy. The fixture
  stubs only the unrelated color-RAM and rotation-sync functions; it
  does not prove concurrent VDP rotation or a full Saturn game image.
  One mapped PBO + one texture becomes one cached memory atlas + four
  textures: nominal 2→5 ×4wh bytes, +3 MiB at 512², +12 MiB at 1024²,
  +48 MiB at 2048², before driver tiling/retired allocations. Rotation
  does not prove no wait if more than four uploads remain in flight.
  If incorrect, stale texture generation or wrong resize stride produces
  visible corruption; verify real VDP1/VDP2 scene, sprite, growth,
  reinit/resume and queued GPU uploads. Memory tradeoff needs owner data.
* **0002 dirty bitmap:** actual patched C++ `CompileBlocks::setDirty`
  methods with fixture insertion and the same reset lookup clearing
  (not actual generated code). Both ordinary and candidate produce
  four invalidations, four self-modification records IDs 11/22/33/55;
  overlap, odd/even alias, end-of-high-RAM, stale/empty list, failed
  compile entry, reset retaining parent lists and reinsertion covered.
  Nonempty list always has a set bit. Source has two parent insertions
  (normal and delay opcode) and both call `noteParent`. Do not clear
  bitmap on reset alone; parent lists survive existing Init. Stale bits
  may cost slow path, not skip a populated list. Memory cost +64 KiB,
  actual JIT cache misses/latency not measured. Incorrect false-negative
  invalidation executes stale emulated instructions; needs actual high
  work-RAM compile, self-modification, delayed opcode and saved/restored
  state in both directions on target, not merely this fixture.
* **0004 async SCSP:** exact pinned follow loop with authored
  counter/stop/restore inputs, no threaded audio or scheduler simulation.
  63, 64 and 80 idle-read cases, stop on read 64 and restored counter
  all retain identical timeline/pending-cycle observations. Candidate
  asks for 0, 1, 17, 0 and 1 idle sleeps respectively, control 0.
  `follow_from` atomic handling, lock, batch/realtime paths stay intact;
  count saturates and resets on follow. A 50 µs sleep request is not a
  scheduler bound. Wrong backoff can starve audio or hang stop/restore;
  run actual existing diagnostics (including follow with slow SH2 clock),
  IRQ-sensitive cases, save/back/fresh load and both-direction restore.

Host checks do not alter state schema or serialization implementation,
except that compiled-code invalidation and scheduler timing can affect
behavior. Actual game state bytes and backwards compatibility are not
established by these narrow oracles. No throughput, physical latency,
energy or GPU memory consumption inferred from host/software rendering.

## Canonical integration question (needs owner review)

Current `cores.sh:266` requests `platform=rockpro64`. A dry-run of the
locked source Makefile emits ARM32-specific flags and `USE_ARM_DRC` for
that branch, although the production state checker is ARM64. The pinned
source separately supports `arm64_cortex_a53_gles3` with AArch64 dynarec
and Cortex-A53 flags. Ask the owner which canonical toolchain/normalization
is used before treating an independent build as recipe equivalence (board
7992141852). Do not edit their production recipe. Build actual source
control and each trial with matched AArch64 flags and explicit locked
revision, use existing `check-saturn` target-object diagnostics rather
than duplicating whole-core testing. No core is selected by this review.

## Independent target-object results (verified, ARM64 QEMU-user only)

Against current recipe inputs (unchanged through main fd2a1c1), four
fresh copies of the locked source were independently linked with
GCC/G++ 14.2, Cortex-A53 flags, signed Debian ARM64 GLES and libc inputs,
`FORCE_GLES=1 platform=arm64_cortex_a53_gles3 HAVE_NEON=0
GIT_VERSION=39535a6`. This is an actual AArch64 core, not a claim
of canonical rockpro64/SDK equivalence. One trial per patch; no
combined-patch or selected production build.

| source arm | ELF bytes | strip --strip-unneeded bytes |
| --- | ---: | ---: |
| control | 2165776 | 1857368 |
| 0001 atlas | 2165360 | 1857352 |
| 0002 dirty bitmap | 2165816 | 1857368 |
| 0004 async idle | 2165376 | 1857368 |

All four actual target-object checkers passed the existing
`tools/system/check-saturn.py` eight authored-ROM suite under
QEMU-user 10.0.13: 0/120 differing frames and 0/60 after resume
per ROM, exact 5,218,436-byte state, matching marks and older-state load.
The target checker deliberately has no frontend or picture.

Additional `tools/cloud/check-saturn-upstream-state.py compare CONTROL
CANDIDATE` probes on each patch separately: stream at save frames 30
and 1, quiet at 30, and IRQ/request at 30. Sixty ordinary frame records
and complete state bytes match; both directions of fresh and mid-session
cross-load match self-load and uninterrupted suffix records exactly.
The later fresh suffix has zero audible samples in BOTH baseline and
candidate, not an extra confirmed audible replay. The added early
checkpoint verifies genuinely audible fresh replay: 7,164 samples in
each direction on each trial. Mid-session back has 9,954 samples for
the early stream and 2,790/3,530/2,846 at the later stream/quiet/request
checkpoints. The existing complete suite remains unchanged.

For 0002, `prepare-dirty OUTPUT` adds an original SH2 high-work-RAM
program to the existing authored sound ROM and a positive target-memory
witness to the existing checker. Compile emitted checker C with the
same flags/objects as check-saturn.c, then pass the emitted ROM to
`compare --dirty-rom OUTPUT/dirty-rom.img CONTROL CANDIDATE`.
The .text is 1,012 bytes; complete fixture SHA-256
`fd057f88e2f53042929efc3ad184a7a0cb9ad55d73f27e358a874192719e362f`.
Actual guest checks execute normal and delay-slot instruction changes
through the RAM alias, read the result marker and counter every frame,
and preserve all 60 frame records and exact full state at both early
and late checkpoints in both fresh/back directions. Early fresh
cross-replay has 7,122 audible samples; later fresh is silent in both.
This is targeted generated-code evidence, not every game instruction
path or device timing.

Set `BIRD_SATURN_RUNNER` to the QEMU-user command and target library
prefix when running cross-checks on an x86 Linux host. Generate the
optional original ROM with SH2 binutils; do not publish generated
ROMs, core binaries or external game data. Test only disposable profile
and save state objects. A current full system image is still not
established by these independent source builds.

The 0004 asynchronous `follow` path also ran quiet and IRQ/request
diagnostics separately, with `SLOW=100000` (a diagnostic delay per SH2
step, NOT a latency measurement). Control and candidate each ran
12 frames and saved at frame 1, then loaded the other's state in a
fresh session for 10 frames. All eight runs completed, all emitted
the expected number of frame records, with audible samples throughout
(the four cross-load totals were 4,694/3,516/4,694/3,576).
Follow mode is intentionally scheduler-dependent; those sample counts
are evidence of functioning sound and cross-load in this guest, not
deterministic equivalence or a proof of real deadline safety. Retain
the device audio/frame-pacing/power gate.

## Which game scenes decide each patch (evening board item 4; proposed)

The [three original nuubOS patches at 7be237d](https://github.com/baf93/nuubOS/tree/7be237d327576ab97c873c89740e2e602ea515cb/package/libretro/libretro-yabasanshiro)
all use **Virtua Fighter 2 active combat** as their direct discriminator.
Replicate that same scene first. The reported measurements are on another
H700 configuration, not birdOS or a guaranteed performance improvement.
Use legally held content, same version/region, starting state, ring,
characters, repeated input, camera, recipe, resolution, normal clocks,
power setting, frameskip, and frontend. Alternate control/trial/control/
trial, one patch at a time; count unique frames, emulated speed, missed
deadlines and audio, not merely presentation calls. Keep the already-passing
authored diagnostics and cross-load checks as correctness gates.

| Patch | Scene and reason | What would distinguish a gain |
| --- | --- | --- |
| 0001 atlas | **Virtua Fighter 2**, a full active fight then replay if available. Upstream 18.5→27.5 fps on RG CubeXX, memcpy 28→5% of emulation thread, buffer waits 7→<1%. Additional proposed stress: [Panzer Dragoon](https://ages.sega.jp/vol27/panzer.html) first in-engine flight (not FMV), camera turns and sprite-heavy passage, plus scene transition. | Measure upload dimensions/bytes, copy and GPU wait time, peak RSS/atlas size, unique frame times and pixels. Check retained sprites, resize stride, queued uploads, teardown/reload, real VDP1/VDP2. Reject stale imagery, memory pressure or latency regression. |
| 0002 dirty bitmap | **Virtua Fighter 2**, same fight and input loop; upstream `setDirty` consumed 5% of emulation-thread samples, no isolated FPS result given. Optional proposed [Sega Rally Championship](https://www.sega.jp/history/hard/column/column_05.html) repeated Forest practice, same car/camera, only if a normal high-work-RAM profile actually shows frequent empty-list lookups. | Count high-RAM dirty calls vs real invalidations, empty-list fast path, emulation thread CPU and late frames. Preserve actual authored RAM instruction-change/delay-slot witness and both-direction state/first-use checks; never switch correctness for throughput. |
| 0004 SCSP backoff | **Virtua Fighter 2**, same fight with music/effects on, **follow** sound mode only. Upstream sound thread occupancy 97→32% of one A53, 28.6→28.2 fps within observed spread; efficiency, not a proved FPS gain. Optional quiet menu or same Rally race with engine/music only if trace shows counter waiting; batch mode is a separate control. | Compare SCSP thread CPU and wakeups, frame p95/p99, actual audio underruns and 10-minute listening incl. repeated save/resume; ensure sound remains audible, complete state and first sample ordering stay correct. Requested 50 μs wait is not a scheduler bound. |

Suggested second game scenes are hypotheses, not previously measured
nuubOS results. Do not test all combinations or add a combined patch arm
until each independent candidate passes. Owner confirmed canonical
`rockpro64` flag effects remain unverified; keep explicit A53 source
comparison as documented above and do not edit the production platform.
