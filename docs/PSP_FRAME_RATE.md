# P2: WipEout Pulse pacing (analysis and host only)

Board [P2](https://github.com/danielbuva/birdOS/issues/5#issuecomment-7978701102).
Review branch `dot/psp-rate`; no change to the shipped emulator, settings,
card or main. No game was obtained or executed. No Mali hardware in this VM.

## Owner's A result (hardware, not cloud)

The [board owner measured](https://github.com/danielbuva/birdOS/issues/5#issuecomment-7980529470)
the actual global FrameSkip=3, AutoFrameSkip=False with no WipEout
title-specific INI. This confirms the config path but **rejects removing
skip as a fix**: 3 gave 97% game speed and 448 pictures in 30 s; 0 gave
about 25% game speed and 484 pictures. Keep the current default and user
choices. CPU roughly 60% idle is a clue, not proof of GPU saturation.
The reported PaperPlane libretro comparison has a different clock,
emulator and skip policy, so is not a matched result.

## First falsifiable hypothesis

The historical A trace in [FRAME_LATENCY](FRAME_LATENCY.md) counts 444 and 449
new display buffers in 30 seconds (14.8 and 14.97/s), mostly one every four
refreshes. [SCHEDULING](SCHEDULING.md) shows low CPU utilization, not what
the title waits for. A [2007 interview with Studio Liverpool's Tony Buckley](https://games.kikizo.com/features/wipeout_iv_p1.asp)
describes an intended 30 fps target before release. That does not establish
the actual released race's cadence or unique pictures, and PSP vblank
opportunities are not necessarily unique game pictures.

The original investigation below identified the real fixed-skip mechanism;
it did not establish the bottleneck, and the owner result above rules out
simply switching it off.

The source pin is PPSSPP `afbc66a318b86432642b532c575241f3716642ef`
(`tools/system/providers.sources`). The ROCKNIX pin is
`3e4ee5852e6ca5ea73a38369d2639fad2262648b`. Its
[H700 INI](https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/packages/emulators/standalone/ppsspp-sa/sources/H700/ppsspp.ini#L105-L111)
has FrameSkip=3 and AutoFrameSkip=True. Its
[starter](https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/packages/emulators/standalone/ppsspp-sa/scripts/start_ppsspp.sh#L45-L50)
defaults AutoFrameSkip to False while leaving FrameSkip alone. birdOS
copies the seed in [install-providers.sh](../tools/system/install-providers.sh)
and the native owner's `psp_ready()` in [bird-run.h](../tools/system/bird-run.h)
checks AutoFrameSkip but not FrameSkip. Both paths can therefore
retain an accidental fixed skip. This is a **hypothesis** until the
installed global and actual title configuration and runtime are read.
It does not exclude a genuine graphics limit.

The [pinned skip policy](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HLE/sceDisplay.cpp#L405-L446)
and [cap, dirty/duplicate and actual flip paths](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HLE/sceDisplay.cpp#L589-L705)
make a fixed skip count of 3 mean one draw opportunity in four, provided
the cap/throttle path applies. Zero permits all opportunities, not
necessarily unique pictures. RenderDuplicateFrames is conditional on
zero skip and buffered rendering; shader requirements can also affect
presentation. Neither flip count nor this isolated policy proves game FPS.

## Host proof and read-only interpretation

```sh
python3 -B kernel/rocknix/tests/test-psp-rate.py
python3 -B tools/a53/psp_rate.py /path/to/copied/ppsspp.ini --title /path/to/copied/ACTUAL_ID_ppsspp.ini
# Omit --title only if the identified game really has no title INI.
python3 -B tools/a53/check-psp-frame-policy.py /path/to/pinned/Core/HLE/sceDisplay.cpp
```

Host GCC/G++ 14.2.0 and Python standard library.
Eight authored host cases pass, including CLI byte preservation,
global vs title precedence, preserved explicit choice, duplicate sections
and keys, absent settings, post-load cleanup, and unknown ordinary syntax.
The source policy check verifies the exact source SHA-256
`a204fce0be985fcb41536d7918e8e2de98200778f3a212f5549dc842f7159314`
before compiling the pinned policy with a small mock state. In 120
synthetic opportunities: fixed3=30, fixed0=120, fixed2=40,
auto3/on-time=120, auto3/late=30, recording pending=120.
It runs no emulator, GE workload or hardware renderer. The exact pinned H700 seed (Git blob
`8be2d8b3ab0bb6bcbd32f20a8f2d2b349fd15366`) was also read in scratch:
original N=3/auto=True → adaptive; replacing only AutoFrameSkip with
False as in the starter → fixed 1/4; replacing only FrameSkip with 0
thereafter → 1/1 with the configured duplicate path enabled. This is a
source-config experiment, not a device readback.

Source interpretation: [Config.cpp global loading](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/Config.cpp#L1266-L1286),
[title load and save](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/Config.cpp#L1838-L1934),
and [ConfigSettings](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/ConfigSettings.cpp#L15-L47)
show global load followed by present title keys, not filename guesswork.
The title writer normally emits only PER_GAME settings; the reader
accepts present keys. The tool reports provenance and unknown syntax;
it isn't a PPSSPP config parser replacement or proof of runtime overrides.
A legacy VSyncInterval key is not the pinned VerticalSync setting.
Do not change it or readback/effect policy in the single-variable test.

## Owner's controlled same-race capture (needs hardware)

Read only the pacing fields from
`/storage/.config/ppsspp/PSP/SYSTEM/ppsspp.ini` and the actual title's
`*_ppsspp.ini` (use the title ID, no unrelated settings/saves). See
[board readback command](https://github.com/danielbuva/birdOS/issues/5#issuecomment-7978796818).
If effective FrameSkip=3 and AutoFrameSkip=False, compare 3 vs 0 in
ABBA order; close the game before each config edit, preserve exact
original bytes/modes, and verify only the chosen effective key changed.
Same A, card, game/race, save, power, renderer, 1x resolution, kiosk and
30-second interval. Restore original INIs with the game exited, verify hashes.
If actual setting is different, return readback instead of changing it.
A separate diagnostics run may enable FPS/speed overlay or frame-drop logging;
the launcher may rewrite these settings.

* Display: `play-trace` same race, displayed buffers per refresh,
  unique picture cadence (capture or comparison), input-to-picture.
* Emulator: [Display counters](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HW/Display.cpp#L73-L116)
  distinguish emulated VPS, actual/dirty frame counts; the
  [debug overlay](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/UI/DebugOverlay.cpp#L468-L484)
  can show them and speed. Audio production (64-frame blocks at 44.1 kHz,
  [HLE interval](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HLE/__sceAudio.cpp#L59-L95))
  is independent evidence of emulated speed. Check audio and saves.
* CPU vs GPU: record GE CPU list timing, draw calls, uploads, full/partial
  readbacks and GPU awake/frequency alongside CPU scheduling and RSS/PSS,
  temperature. [Frame-drop logging](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Core/HLE/sceDisplay.cpp#L393-L430)
  includes `GPUCommonHW.cpp` debug stats; logging changes work, so collect in
  its own diagnostic run. The GL render queue's waits, fences and readback
  completion are CPU-visible wall time, not GPU execution time.
* If this isn't fixed skip, measure GE work
  ([GPUCommon.cpp](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/GPU/GPUCommon.cpp#L728-L741)),
  [framebuffer readbacks](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/GPU/Common/FramebufferManagerCommon.cpp#L1051-L1084),
  and [GL render manager](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Common/GPU/OpenGL/GLRenderManager.cpp#L295-L370).
  Device counters are needed for Mali. A GE capture is a separate run:
  the recorder-pending path disables skip and the dump may hold game
  textures. Keep it on the owner machine; share only aggregate counts.
  Preserve existing [title compatibility](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/assets/compat.ini#L1571-L1578)
  (light effects); do not turn off readback or effects blindly.

## No frame-skip change selected

For fresh seed only, a zero fixed count when auto is disabled prevents
inherited skip. An explicit auto-skip selection still needs a nonzero
maximum and user choice must survive. Do not silently reset existing
global or title-specific manual skips. Define that policy with the owner
and test both launch routes before changing seed/wrapper; no automatic
migration in this branch. The observed skip=0 does not restore speed; no seed, wrapper or existing
INI change. Instrument the actual measured wait instead.

### Separate Panfrost profiling run (needs owner; optional)

The pinned [Linux 7.0.11 Panfrost fdinfo implementation](https://github.com/gregkh/linux/blob/v7.0.11/drivers/gpu/drm/panfrost/panfrost_drv.c#L745-L787)
exports cumulative fragment and vertex/tiler job estimates when profiling
is enabled, alongside frequencies. The driver notes IRQ latency and
pipelined job overlap can overestimate elapsed time and cycles. GPU
runtime-awake time from play-trace is not GPU execution time.

On the single-GPU H700 only, in an isolated diagnostic run, the owner
can collect the same clients before and after 30 seconds of the exact
race. Confirm the observed process names/PIDs rather than guessing; if
ambiguous, stop. No profile changes from the cloud. With owner approval
for the diagnostic, confirm the attribute exists
(`/sys/devices/platform/soc/1800000.gpu/profiling`), preserve its exact
0/1 value, install a shell exit trap restoring it before temporarily
enabling profiling, and use the same profiling state in both arms.
Read-only snapshots are also valid if the attribute is unavailable, but
missing engine counters then mean **unobserved**, not zero.

```sh
snapshot() {
    read -r uptime idle </proc/uptime
    printf 'BIRD_DRM_SNAPSHOT %s\n' "$uptime"
    for name in ppsspp bird-kiosk; do
        pid=$(pidof "$name") || return 1
        case "$pid" in *' '*) return 1;; esac
        for f in /proc/"$pid"/fdinfo/*; do
            grep -q '^drm-driver:[[:space:]]*panfrost$' "$f" || continue
            printf 'BIRD_DRM_FD %s %s %s\n' "$name" "$pid" "${f##*/}"
            grep -E '^drm-(driver|client-id|engine-(fragment|vertex-tiler)|cycles-(fragment|vertex-tiler)|curfreq-(fragment|vertex-tiler)|maxfreq-(fragment|vertex-tiler)):' "$f" || return 1
        done
    done
}
snapshot >/tmp/psp-before.txt
# Run the existing 30-second play-trace, same scene and matched settings.
snapshot >/tmp/psp-after.txt
```

Restore original profiling state before leaving the lab. Keep raw game
data private; the snapshot contains only time, process/fd IDs and driver
counter fields. Offline:

```sh
python3 -B tools/a53/psp_gpu_usage.py psp-before.txt psp-after.txt
python3 -B kernel/rocknix/tests/test-psp-gpu-usage.py
```

Six authored host cases passed: per-client deltas, alias/shared-client
deduplication, distinct PPSSPP/kiosk owners, frequency-only unknown,
changed identity/regressing-counter refusal, and read-only CLI. Capture is
not atomic, and duplicated descriptors are sampled sequentially, so the
reader uses the maximum cumulative observation, without summing aliases.
It rejects mismatched client sets and owner PIDs, and reports no
percentage as exact GPU utilization. The owner must keep the same process
lifetime and device in both snapshots. Driver counters not measured here.

## PaperPlane's settings against our seed (source, Dec 23)

Read in the pinned source (`afbc66a`). PaperPlane's own program is newer (`ad7d299`), so its unset
values were not compared.

| Setting | Ours | PaperPlane | Can it matter for WipEout Pulse here? |
| --- | --- | --- | --- |
| `SkipGPUReadbackMode` | 1, skip | 1, skip | Same already. 0 reads back and is the accurate one, 2 copies to a texture |
| `BloomHack` | 2 | 3 | No. `compat.ini` forces 3 for this game, and at internal resolution 1 the value changes nothing in any game (`FramebufferManagerCommon.cpp`, `force1x`) |
| `AnisotropyLevel` | 4 | 0 | No. The OpenGL texture cache always passes 0 |
| `RenderDuplicateFrames` | True | False | No. It only counts when `FrameSkip` is 0 |
| `FrameSkip`, automatic | 3, fixed | 1, automatic | **Yes**, the only one |

So settings don't explain PaperPlane's 31 to 58 pictures a second against our 15. Left are the GPU
clock, Mesa with its buffer patch and the PPSSPP version. Not yet run on a unit: read-back 0 and 2, a
count of real read-backs, and frame skip 1, 2 and automatic 1 with the best of the patches below.

## Measured on A (Dec 23)

0002 and 0001 are in the recipe, both together: WipEout goes from 86 to 100% speed
([numbers and conditions](GAMING_STACK.md)). Positions saved by the shipped build open in the new one and the other
way round, in WipEout and No Gravity. Paused pictures from one position are the same byte for byte, apart from
the blinking menu line in WipEout. They are not installed yet. 0003 has not run on a unit. The
[texture walk](../tools/system/psp-gpu-trials/0004-texture-range.patch) is measured, but in no recipe: PPSSPP 2.0
has its own answer to it.

**A PSP dialog flashes when 1 or 3 pictures are skipped.** The game draws its menu before the picture change and the PSP's
own window (saving, loading) after it. With an even cycle one of the two buffers never gets the window. Pictures
shown with it and without it, in one game's load window, one run each:

| Skip | Installed (Dec 23) | With both patches |
| --- | --- | --- |
| 3 | 181 / 59 | 180 / 60 |
| 2 | 180 / 0, card icon mostly missing | 240 / 0 |
| 1 | 90 / 90 | not run |
| 0 | 240 / 0 | not run |

Skip 2 is no way out on the installed version: that game's race start then runs at 78 to 84% speed and the sound breaks
up over 1000 times a minute, against 5 with the installed skip 3.

## Three independent graphics trials (source and host, Dec 23)

[Owner P2 follow-on](https://github.com/danielbuva/birdOS/issues/5#issuecomment-7980529470)
asks for nuubOS's changes in order 0002, 0001, 0003, each against the same
current standalone PPSSPP recipe. All started as **candidate review files** under
[psp-gpu-trials](../tools/system/psp-gpu-trials). providers.sh now
applies 0002 and 0001, and no save, speed, clock, renderer or settings
default changed. Source rechecked against current main's provider locks
and existing PPSSPP patch; those files match the frozen review base.

### Credit and adaptation

nuubOS Project, GPL-2.0-or-later (PPSSPP's license), package at
[7be237d327576ab97c873c89740e2e602ea515cb](https://github.com/baf93/nuubOS/tree/7be237d327576ab97c873c89740e2e602ea515cb/package/libretro/libretro-ppsspp).
Their package is PPSSPP v1.20.4; birdOS pins afbc66a3 v1.20.2.
Original patch identities (Git blobs) and originating commits:

| Order | Upstream blob / origin | Independent branch file |
|---|---|---|
| 0002 index bounds | `7aaa5a9549a55302b6917f20e7b80edc6a98cb91` / [313acd45](https://github.com/baf93/nuubOS/commit/313acd45c3b82f58e83eec3c82cd9c3c5092aa66) | [ppsspp-index-range.patch](../tools/system/ppsspp-index-range.patch), exact original |
| 0001 wait avoidance | `a943f5a4d66b7c2359acfd8d1222b302099162ba` / [d0459397](https://github.com/baf93/nuubOS/commit/d045939710bb0b382bf87b689055db137a4b36c9) | [ppsspp-avoid-waits.patch](../tools/system/ppsspp-avoid-waits.patch), vendor gate and SYNC fallback adapted |
| 0003 reuse | `2b82cbfbfc5066d64ff486523d05c45dd597af9c` / [7c2aeafb](https://github.com/baf93/nuubOS/commit/7c2aeafbc80b0e08d3a188131089c6e6753a3a72), [52d74e99 fence correction](https://github.com/baf93/nuubOS/commit/52d74e999dfa69fee16f61d0f4071eddaf9ed307) | [0003-fenced-push-reuse.patch](../tools/system/psp-gpu-trials/0003-fenced-push-reuse.patch), conservative same-context fence poll |

The pinned [GLFeatures.cpp](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Common/GPU/OpenGL/GLFeatures.cpp#L162-L201)
does not classify the literal Mesa vendor as GPU_VENDOR_MESA. Upstream
[7ea1260e](https://github.com/hrydgard/ppsspp/commit/7ea1260ef0acdd65bc0da037474e792f69f83dd6)
added classification and a separate GLES3 fallback. Rather than importing
global vendor behavior (which can also alter post-shader blacklist policy),
0001/0003 set a local POD trial predicate for exact Mesa vendor and Mali
renderer only. [Mesa 24.0.9 Panfrost source](https://github.com/chaotic-cx/mesa-mirror/blob/mesa-24.0.9/src/gallium/drivers/panfrost/pan_screen.c#L82-L98)
supplies these identity strings; actual A app log must confirm them and
GLES3 negotiation. No change to GLES version fallback. The existing
[GL3 stub](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Common/GPU/OpenGL/gl3stub.c#L145-L221)
also checks range and fence entrypoints.

### Which can reach the race?

| Change | Exact reachable mechanism | Caveat / correctness decision |
|---|---|---|
| 0002 | Hardware and software indexed GE paths in [DrawEngineGLES](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/GPU/GLES/DrawEngineGLES.cpp#L274-L312) pass decoded-vertex-count minus one; software path uses post-expansion `numDecodedVerts_` ([lines 418–430](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/GPU/GLES/DrawEngineGLES.cpp#L418-L430)). [Mesa u_vbuf](https://github.com/chaotic-cx/mesa-mirror/blob/mesa-24.0.9/src/gallium/auxiliary/util/u_vbuf.c#L1680-L1697) can avoid index scanning when bounds are known. | Likely in a 3D race; actual count unknown. Unknown bound, GLES2, instanced and non-indexed draws retain old path. No vertex format or geometry change. |
| 0001 image copies | [Mesa Panfrost](https://github.com/chaotic-cx/mesa-mirror/blob/mesa-24.0.9/src/gallium/drivers/panfrost/pan_resource.c#L1801-L1815) installs CPU resource copy and default buffer subdata. [PPSSPP color transfer](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/GPU/Common/FramebufferManagerCommon.cpp#L3475-L3546) already tests same size, in bounds, nonoverlap, otherwise uses nearest blit/raster. | WipEout's light-effects compatibility proves effects matter, not that this copy path occurs. Disable copy only on matching Mesa+Mali GLES3 with blit available, keeping ordinary GLES2 and depth alternatives. Capture counts and compare actual effects. |
| 0001 partial discard | [PresentationCommon](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/GPU/Common/PresentationCommon.cpp#L847-L873) ordinarily uploads first four of twelve vertices, remaining eight explicitly unused. 96 B → 288 B upload (192 zero B extra); full postshader write already unchanged. [Mesa u_transfer](https://github.com/chaotic-cx/mesa-mirror/blob/mesa-24.0.9/src/gallium/auxiliary/util/u_transfer.c#L21-L34) allows full-range discard, but allocation or pending writes can still wait. | Directly reachable at default presentation, not a claim of whole-race dominance. Mesa+Mali only, offset zero and partial discard only; full, nonzero-offset, non-discard and other vendor writes unchanged. |
| 0001 invalidating push map | Per-frame GL push buffers [unmap→RunSteps→map](https://github.com/hrydgard/ppsspp/blob/afbc66a318b86432642b532c575241f3716642ef/Common/GPU/OpenGL/GLRenderManager.cpp#L480-L525); invalidating map permits fresh driver allocation, not guaranteed wait-free. | SYNC can remap a live write pointer within the same frame, so variant selects ordinary synchronized FRAME_UNMAP for SYNC; invalidate only completed SUBMIT. Measure page faults and memory too. |
| 0003 fenced reuse | Same GL buffer remapping; [vendor patch](https://github.com/baf93/nuubOS/blob/7be237d327576ab97c873c89740e2e602ea515cb/package/libretro/libretro-ppsspp/0003-gl-map-push-buffers-unsynchronized-on-mesa-panfrost.patch) notes GPU access faults before fences. | Do not use verbatim EGL wait: it ignores timeout/failure, and SYNC can remap before PRESENT's fence. This independent variant polls an actual GL fence on the GL thread immediately after RunSteps, before exposing mapped bytes, including SYNC. Unsync only on ALREADY_SIGNALED or CONDITION_SATISFIED. Null sync, missing symbols, timeout or error → existing invalidating completed-SUBMIT map or synchronized preserving SYNC map. Every valid sync deleted. With skipGLCalls, no fence or map. No extra cross-thread EGL/context dependency. May often fall back; no promise of speed, wait-free behavior or GPU correctness until actual device comparison. |

### Reproduce precisely

The [check script](../tools/cloud/check-psp-gpu-trials.py) verifies the exact
locked PPSSPP archive SHA-256 `8938e3e947292c9ff592c70b489d5b5827174065ff30a62e8587df6d8eb669ad`
and ROCKNIX patches archive `2f91938caf7e431e0668d7d6f27d5a883e6cd42cb74cb9335cd09786014ca5e8`;
applies all existing standalone vendor patches in recipe order, then
tests each independently after the existing birdOS patch.
It also independently checks that the single-trial concatenated recipe
has identical resulting touched files, including unchanged save-owner and
movie-fix patches. Every temporary tree is disposable.

```sh
python3 -B tools/cloud/check-psp-gpu-trials.py /cache/providers/ppsspp.tgz /cache/patches.tgz \
  --gles-headers /path/to/host/GLES-headers-root
```

Host GCC/G++ 14.2.0 on x86-64, Debian signed libgles-dev headers, GLES2
build define matching standalone: three independent applies and combined
recipe checks pass, nine affected GLES C++ translation units syntax
checked. Source-extracted ordinary host policy fixtures pass: 0002
known/unknown bounds, GLES2, instancing, vertex zero; 0001 exact Mesa
gate, blit availability, partial/full presentation upload bytes and SYNC
preservation; 0003 missing functions, null fence, timeout, wait error and
both signaled responses, valid fence deletion, and RunSteps→remap→SYNC
publication order. These are not linked PPSSPP, a GE capture, Mali
rendering or device speed.

Owner can build **one at a time** as separate disposable review build
commits on their own machine (after the freeze), no permanent selector:
use the same pinned `dot/psp-rate` base for every trial, append exactly one
file to the existing `tools/system/ppsspp.patch` in that trial checkout
(with a separating newline), and build the same provider/full recipe.
The check script verifies that exact concatenated patch form. Do not
stack the patches: 0001 and 0003 deliberately share some adapted mapping
logic but neither needs the other. A separate source trial commit makes
the source identity and selected bytes explicit. Preserve original INIs,
game, settings, saves, clock, renderer and power policy. Compare the
unpatched build to 0002 first, then 0001, then 0003 independently (not
successive cumulative trials), same A and race, alternate and repeat.
Record speed/VPS/audio, unique pictures, press-to-picture, temperature,
PSS, GL errors and any job faults plus exact save/load and picture
comparison. If a diagnostic run is needed, count known-range vs fallback
draws, actual image-copy/blit, partial discard, fence signaled/timeout/error
and fallback outcomes separately; keep instrumentation out of the
performance comparison if it changes work. No settings change is the
fix based on the board's current A measurements.
