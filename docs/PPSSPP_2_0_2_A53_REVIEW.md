# PPSSPP 2.0.2 IR JIT on Cortex-A53 (analysis only)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

Evening board task 5. Source reviewed at upstream
[v2.0.2 `facf1f401c5fe1cf56c66463352c80ec1f2f7419`](https://github.com/hrydgard/ppsspp/tree/facf1f401c5fe1cf56c66463352c80ec1f2f7419).
Board reports WipEout's emulation thread busy 83–93%, GPU 25–34%; this
points to the emulation thread, not yet to a specific instruction sequence.
No recipe, settings, old 1.20.2 work, or production code changed. The
upstream branch checked at `6711a8bba8c5b0f33b1d25eb3bb8e8ee0bab2655`
is two commits beyond the tag (Clang ARM64 build fixes, no established
new backend optimization). Track the owner's 2.0.2 integration separately.

## First measure the right cost

* The tag already has native [`--jit-profile FILE`](https://github.com/hrydgard/ppsspp/blob/facf1f401c5fe1cf56c66463352c80ec1f2f7419/Core/CmdLine.cpp#L234)
  and [`IRNativeCommon.cpp`](https://github.com/hrydgard/ppsspp/blob/facf1f401c5fe1cf56c66463352c80ec1f2f7419/Core/MIPS/IR/IRNativeCommon.cpp#L606-L809)
  attributes sampled emulator-thread time to emitted blocks, dispatcher,
  common routines and host code. Use the existing private owner diagnostic
  rather than adding resident instrumentation; retain only aggregate
  attribution in public notes. Profiling overhead is separate, and no
  raw game data/disassembly is published. Compare matched unprofiled
  replays too: same WipEout race/controls, normal clocks, graphics and
  audio settings, full emulation speed, unique frames and thermal state.
  No inferred physical performance from an x86 host/ARM64 guest.
* If compilation/clearing is the measured issue, existing
  [`IRJit::BenchmarkCompile()`](https://github.com/hrydgard/ppsspp/blob/facf1f401c5fe1cf56c66463352c80ec1f2f7419/Core/MIPS/IR/IRJit.cpp#L393-L474)
  separates frontend, passes, backend/finalization, cache clearing,
  emitted bytes and IR hash. v2.0 already landed faster frontend/passes,
  scratch reuse and bounded clearing (`5c252172`, `13e275ac`, `7079ea8d`,
  `0535a69f`, `cbee1200`); don't repeat those patches. Warm same-process
  and cold launch/restore are different workloads.
* The tagged [`Arm64VfpuDot.h`](https://github.com/hrydgard/ppsspp/blob/facf1f401c5fe1cf56c66463352c80ec1f2f7419/Core/MIPS/ARM64/Arm64VfpuDot.h#L87-L93)
  explicitly schedules accurate dot products for in-order A53 and
  [four-dot SIMD](https://github.com/hrydgard/ppsspp/blob/facf1f401c5fe1cf56c66463352c80ec1f2f7419/Core/MIPS/ARM64/Arm64VfpuDot.h#L203-L233).
  Upstream includes four-dot fusion, resident operands and unused-lane
  elimination. Inaccurate paths were deliberately removed. Do not
  replace reference arithmetic with approximate fast math.

## Ranked conditional experiments (not patches)

| Rank | Exact opportunity | Gate before attempting |
| --- | --- | --- |
| 1 | Vector-register-pair flush at runtime/helper exits. Scalar GPR/FPR pairing is already implemented; only the vector-quad TODO remains in [`Arm64IRRegCache.cpp`](https://github.com/hrydgard/ppsspp/blob/facf1f401c5fe1cf56c66463352c80ec1f2f7419/Core/MIPS/ARM64/Arm64IRRegCache.cpp#L807-L916) and [alias handling](https://github.com/hrydgard/ppsspp/blob/facf1f401c5fe1cf56c66463352c80ec1f2f7419/Core/MIPS/ARM64/Arm64IRRegCache.cpp#L209). | Only if profile shows heavy vector spill/flush work; compare exact guest outputs, FP/lane/ABI state, emitted loads/stores and native instruction counts. No altered memory, synchronization or verification guards. |
| 2 | Profile-driven static register allocation. [`Arm64IRRegCache.cpp:96–111`](https://github.com/hrydgard/ppsspp/blob/facf1f401c5fe1cf56c66463352c80ec1f2f7419/Core/MIPS/ARM64/Arm64IRRegCache.cpp#L96-L111) already assigns SP, V0/V1, A0/A1 and RA. Existing [`IRJit` REGUSE](https://github.com/hrydgard/ppsspp/blob/facf1f401c5fe1cf56c66463352c80ec1f2f7419/Core/MIPS/IR/IRJit.cpp#L149-L236) ranks IR interpreter loads/stores weighted by exits, not native timing. | Measure a repeatable material spill/load/store imbalance across WipEout and held-out games; verify exit/call behavior and native accuracy before touching static mapping. Don't optimize one profile at the expense of other scenes. |
| 3 | Shorter or better-scheduled *identified* hot emitted sequence. Existing pointer cache, branch link, batch icache flush, paired scalar load/stores and A53 VFPU scheduling are not missing work. | Use actual aggregate JIT attribution to choose one hot sequence, not blanket compiler flags or global math changes. Compare equal guest semantic outcomes, per-block instructions, code size, and matched normal speed/power. |

If samples mostly land in GE/HLE/helper work or timer advancement rather
than emitted code, follow those results rather than changing the JIT just
because it is present. Native tests already exist: [`Arm64Emitter`,
`IRPassSimplify`, `JitDotBench`, `CPUEquivalence`, `CPURoundingMode`,
`VFPUDotJit`](https://github.com/hrydgard/ppsspp/blob/facf1f401c5fe1cf56c66463352c80ec1f2f7419/unittest/UnitTest.cpp#L5479-L5531)
under the existing `UNITTEST=ON` build. These are proposed correctness
oracles, not tests run by this analysis. Require unchanged state, rendering,
rounding/special values, audio and speed. Physical A53 frame and audio
latency remain owner acceptance. No source patches or setting changes
until a measurable bottleneck is identified.
