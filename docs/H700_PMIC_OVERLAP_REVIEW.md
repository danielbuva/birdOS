# Row 6: independent FS init before PMIC settle (guest + host, experimental)

Board [row 6](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8014383928).
Same normal kernel prepared from main `405aaa2`, locked Linux 7.0.11
and vendor archive verified. Rootless GCC14.2.0/ld2.44, normal resolved
config SHA `2d1856bd14dddc3dbf000c1911b2e9c270b15047b2c325abba235a595f9beb2e`.
Same inputs, kernel config, host and final overlay-applied panel DTBs.
Existing H700 QEMU 8.2.2 model patch applied to exact previously
signature-verified archive. No hardware or production changes.

## Candidate (unselected)

[Patch](../tools/system/h700-pmic-overlap-review.patch) moves only
built-in SquashFS and FUSE registration to fs_initcall_sync. If built
as modules, the ordinary module_init entry remains. SquashFS creates
its inode cache and registers the filesystem. FUSE registers its
cache, filesystem, fixed misc device, sysfs and control filesystem;
misc initialization and VFS infrastructure precede this phase.
CUSE stays in its existing later phase. No hardware drivers move.

The existing `boot-order.patch` PMIC barrier in drivers/base/dd.c
remains untouched: rootfs_initcall pmic_ready_initcall executes the
async/deferred settle sequence before device-level initcalls.
Do not move dynamic BSG char major allocation or network/crypto/
certificate initialization merely because it lacks a regulator.
Their dependency/order/verification contracts are separate. This is
a conservative subset of the proposed estimated 4–5 ms, not the full
list, and makes no physical latency promise.

## Actual linked images and traced order

Control Image SHA
`d858a4e5d5aa57e21a114a3b57908eb4c27f8ea6361a3655ecb547349b9fe0c9`;
candidate Image SHA
`8d9b39cd73c096aab687478e53591e578bf2bee24470f167cdb3b04b828e2822`.
Row 5 was reversed and original pinctrl bytes compared before applying
the separate row 6 patch at zero fuzz. Two filesystem objects rebuilt
and actual kernel relink, matched config.

[check-pmic-overlap.py](../tools/cloud/check-pmic-overlap.py) uses
the actual matching ARM64 ELF PREL32 device-level initcall tables
and the existing H700 probe fixture with initcall_debug.
Control: 308 entries; candidate: 306, exactly the two named FS
registrations removed, every remaining entry in the same order.
Both panels at 1/5/40 power-chip bus slowdowns × control/candidate:
**12/12 traced guests**. AXP717 found before PMIC settle returned.
Control both FS callbacks started after settle; candidate both
returned successfully **before** settle. Every linked device-level
callback was observed after the barrier in both arms. 28 filesystem
registrations and 23 regulator names matched exactly in each pair.

The unmodified boot-order runner also passes **36/36** normal
boot observations (two panels × three bus speeds × three repeats ×
two images), all 23 fixed IDs and whole reported device maps match.
Bus×5 /init median control/candidate 1030/1003 ms on panel 1 and
1062/1055 ms on panel 2 (guest only, small sample; not a device
latency claim).

This establishes the existing barrier ordering of device-level
callbacks and that the patch changes no real driver registration
phase. It does not prove physical rails/voltage, arbitrary async
driver behavior, accessory delivery or actual usable menu. Debug
console timing is not used for speed. No change to PMIC readiness,
trust, crypto or recovery. Keep unselected pending owner review;
no production recipe switch or hardware test.
