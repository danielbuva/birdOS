# Fixed RG34XX-SP XOR boot candidate

The generic ARM64 kernel calibrates XOR implementations because it serves
unknown CPUs. The RG34XX-SP uses one Cortex-A53 configuration; captured boots
selected upstream `32regs` after a 4.758–4.763 ms calibration interval. This
candidate selects that same implementation through Linux's existing
`XOR_SELECT_TEMPLATE` hook. It changes no XOR algorithm, kernel configuration,
module, DTB, input policy, or application behavior.

This removes measured existing work; **a 4.76 ms device boot improvement has
not been measured**. Power-edge-to-interactive timing still requires the device.
No absolute boot-time limit is claimed.

## Reproduction

Run the pinned source builder into two distinct new output directories, with
`FIXED_XOR=1`, `DEFER_WIFI_PRESCAN_POWERUP=1`, `SKIP_RAID6_BENCHMARK=1`,
`IRQ_GPIO_BUTTONS=1`, `FIXED_GPIO_FASTPATH=1`, `CHANGED_INPUT_SYNC=1`,
`SINGLE_INPUT_SYNC=1`, `SINGLE_GPIO_READ=1`, and `BUILTIN_JOYPAD=1`.
Use the accepted shipping kernel and embedded initramfs inputs. The defaults
for subsequent consumers are `kernel/work/rocknix-source-fixed-xor-a/build`
and `kernel/work/rocknix-source-fixed-xor-b/build`.

`BIRD_BOOT_PAIR_PROFILE=fixed-xor sh kernel/rocknix/build-no-raid6-benchmark-pair.sh`
rebuilds U-Boot twice, compresses and compares both kernel inputs, verifies
roundtrip and address separation, and publishes `kernel/work/bird-fixed-xor-pair`.
It cannot write a card. The verifier pins both Image/frame identities and the
source authority independently. The only accepted U-Boot binary change is
three bytes in `kernel_comp_size`: `0x10c0592` to `0x10c014d`.

The payload is 17,563,981 compressed bytes, 1,093 fewer than its predecessor.
The uncompressed Image remains 30,926,856 bytes. Startup archive font pruning
and any SYSTEM/IWD changes are separate candidates and are not included.

## Full-release boundary

`--fixed-xor-kernel` is a canonical full-release profile. It is not a local
`dev-current` update. The source-kernel provider, parity record, exact LZ4
payload, optional manifest input, early launcher authority, runtime verifier,
and host updater all recognize this distinct identity. The previous accepted
provider remains supported unchanged.

The canonical flow first verifies the paired host artifacts, activates and
verifies the new immutable kernel, then invokes the transactional raw installer
before archive/retirement. The unmodified pinned U-Boot LZ4 decoder is tested
under ASan/UBSan with both bounds, three trailing-memory patterns and an
allocation containing only the actual smaller frame: it produces the identical
Image without reading trailing bytes. Thus the old larger bound safely handles
the new kernel while that sequence is incomplete; no new fallback is needed.
This is host decoder evidence, not physical whole-boot acceptance.

The paired raw installer has an additional fixed-XOR gate: it requires a fully
verified selected immutable release whose exact KERNEL and source authority
match the requested bound, and refuses all mutable development and cleanup
state. A predecessor kernel cannot be paired with the smaller new bound.
The same restriction applies to restoring the old bound: the selected kernel
must match the declared predecessor. No fallback or alternate selector is added.

The candidate source is on `main`. Two local builds reproduced the pinned
kernel and U-Boot pair, and the decoder and ordered-deployment host tests
passed. Candidate deployment still requires the clean canonical source/build
gate and physical acceptance on the RG34XX-SP.
