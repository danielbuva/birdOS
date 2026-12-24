# Independent ScrollRAM workload (guest, experimental)

Board #5, 2026-12-24: this supersedes the **independence** gap in the
[parent review](../README.md), not its off-default decision. Stop on this
held-out case; the optimizer owner decides. No binaries or recipe changes.

Original HuCard diagnostic, independently authored from Frame.pce: polling
VBlank rather than IRQ-driven updates; 64×32 checkerboard, both axes scroll,
128-frame RAM-heavy/light alternation, and a fixed nonmusical diagnostic
tone adapted from MIT-licensed PCE_Soundtest (source notice included).
No music or copyrighted game content. Build twice with signed Debian
cc65 2.19-2 (ca65/ld65 V2.18); both local 8192-byte results match:

    ca65 --cpu huc6280 -o ScrollRAM.o ScrollRAM.s
    ld65 -C cart.cfg -o ScrollRAM.pce ScrollRAM.o

Source SHA256 13841645f0a2748db76d262004b267d01bb6a6c2fdfee20eb9ed9dff9bd4d84c;
cfg 0b41a9f48ea13bfa45ddbc0a5be25acbeb57d6c8b2712b27df3739f35a248f37;
generated local input 79773152ea1831fae5e8b16b09ab8ce051c1388843a496c2aa8e6ac43191df88.
The PCE pin, source preparation, ordinary Frame.pce PGO training (89
nonempty gcda on each side), GCC 14.2 ARM64 flags, and previous review
candidate are unchanged. Rebuilt baseline and candidate ELF SHA256
fbe37cf624b9ba7cc2f04861aae5e8dad88084eadfd37bff99af28714f392df8 /
922d1ec0b7825d9f4fa556d262e703b0e2ae8ed086d0a248f14109b42852659d
exactly match the earlier evidence. Base current main 5467efc; subsequent main
ad24f56 did not touch these prepared core inputs. Training and replay
rows match. Earlier nine static forms and million-case tests remain
applicable to the byte-identical candidate, not repeated as new results.

## Actual guest replay

QEMU ARM64 user 10.0.13, cortex-a53, existing core-observe; 3000 rows
with BIRD_CORE_RAM=256 exact, including picture, samples and memory
witnesses, 1595 distinct picture hashes, 1654 frames with nonzero
samples. Additional 600 rows BIRD_CORE_RAM=1024 exact. Separately
computed expected first four bytes of region: frame 1 01700372,
2 03840186, 64 40414243, 127 00696b69; 128–255 unchanged at 00696b69,
256 00010203; observed exact. This establishes heavy and light phases,
not a claim that all WRAM is captured per frame. No user files.

Raw state after 3000 frames: 80867 bytes each, SHA256
adf6cbcbec17dfb27aa442a0721d86a9547e5a17f49afef0b04fe17b3d2e107e.
60-frame write continuations and all four 600-frame self/cross-load
continuations byte-equal. Reproduce with existing observer:

    BIRD_CORE_RAM=256 observe CORE ScrollRAM.pce play 0 3000 0
    BIRD_CORE_RAM=1024 observe CORE ScrollRAM.pce play 0 600 0
    observe CORE ScrollRAM.pce write 3000 60 0 STATE
    observe CORE ScrollRAM.pce read 0 600 0 STATE

Use the same ARM64 QEMU loader/sysroot for both arms; compare complete
logs and raw state bytes, not just the witness. The previously authored
Frame.pce proof remains unchanged.

## Performance result: stop

Rebuilt QEMU 10.0.13 from signed Debian source with plugins; the unmodified
cycles.c model passes 34 controls and function/line attribution. Profile
600 from reset without the RAM witness, logs exact with ordinary replay.
All-process totals 2193452219→2197055802 estimated cycles; core-only
via cycles.read() mapped file attribution **1775642848→1779331318**
(+0.208%, worse). Baseline dominant modeled process shares HuC6280_Run
35.7%, IORead 19.4%, VDC_RunFrame 18.2%, DrawBG 2.8%, PSG
UpdateOutput_Norm 1.6% (observer refresh 17.6%, excluded from core-only).
The polling-heavy independent workload does not reproduce the previous
5.5% win. Do not select the patch. No physical latency, energy, cache or
compatibility conclusion; owner may select more real workloads.

For profiles use the existing cycles.py build/report and
qemu-aarch64 -cpu cortex-a53 -plugin cycles.so,out=PROFILE observe CORE
ScrollRAM.pce play 0 600 0, with matching dynamic loader/sysroot. Sum
cycles.read(PROFILE)[actual core ELF path] tuple element 1, as before.
