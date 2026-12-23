# P2: WipEout Pulse pacing (analysis and host only)

Board [P2](https://github.com/danielbuva/birdOS/issues/5#issuecomment-7978701102).
Review branch `dot/psp-rate`; no change to the shipped emulator, settings,
card or main. No game was obtained or executed. No Mali hardware in this VM.

## First falsifiable hypothesis

The historical A trace in [FRAME_LATENCY](FRAME_LATENCY.md) counts 444 and 449
new display buffers in 30 seconds (14.8 and 14.97/s), mostly one every four
refreshes. [SCHEDULING](SCHEDULING.md) shows low CPU utilization, not what
the title waits for. A [2007 interview with Studio Liverpool's Tony Buckley](https://games.kikizo.com/features/wipeout_iv_p1.asp)
describes an intended 30 fps target before release. That does not establish
the actual released race's cadence or unique pictures, and PSP vblank
opportunities are not necessarily unique game pictures.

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

## Proposed after evidence

For fresh seed only, a zero fixed count when auto is disabled prevents
inherited skip. An explicit auto-skip selection still needs a nonzero
maximum and user choice must survive. Do not silently reset existing
global or title-specific manual skips. Define that policy with the owner
and test both launch routes before changing seed/wrapper; no automatic
migration in this branch. If skip=0 restores cadence without harming
speed, fidelity, save/load, heat or input, that is a high-leverage fix.
Otherwise do not claim a rate gain; instrument the actual measured wait.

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
