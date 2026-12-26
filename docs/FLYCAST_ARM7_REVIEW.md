# Flycast AICA logical flags (verified guest, proposed review patch)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

Current `cores.lock` Flycast2021 source is metallic77/flycast
603814c9f73b773c455d9a497f389d2f93a257fd, archive SHA-256
8aa94bdd669bab05a10ff03c8a977eccd41a30063271da3f81a7a50b1a72f4ca.
The selected `flycast-lock.patch` is applied first (zero fuzz).
Main fd2a1c1 is unchanged at these inputs.

Adapt [upstream 5eb52090](https://github.com/flyinghead/flycast/commit/5eb52090ad934a0b230f9a6b77ebd05a124e5698)
by Joe Mattiello to the older source's `core/hw/arm7/arm64.cpp`.
Affected upstream source is GPL-2.0-or-later; preserve its notices
and the original attribution. The patch is not applied by any recipe.

ARM7 logical flag-setting operations preserve V, but the old AArch64
emitter's TST/ANDS-style operations clear it. A direct newer-source
copy uses w3 as temporary; this older `RenameRegReset` begins at r1
and can use w3 as a renamed destination. Use dead shifter scratch w15
after the logical result instead. The input PSR in RN_PSR_FLAGS is still
available: decoder flags and VirtualizeOpcode load input flags before the
emitter and store results afterward. Keep the existing shifter carry
merge, conditional wrapper, arithmetic and non-S paths.

## Evidence (isolated actual code generation, not whole game)

`tools/cloud/check-flycast-arm7-logic.py ARCHIVE --cxx aarch64-linux-gnu-g++`
checks the locked hash, applies the selected save-state fix, extracts
actual register definitions and emitter functions, and links the pinned
vendored VIXL files from Makefile.common. Each trial runs its own emitted
AArch64 operations on authored register inputs. Native ARM64 or
`BIRD_FLYCAST_RUNNER` QEMU-user prefix; optional `--link-flag` supplies
the cross sysroot. No real ROM, BIOS, game or device.

Verified twice on GCC/G++14.2 and QEMU-user 10.0.13:
258 cases each; control **114** reference flag mismatches, all exactly
the expected lost V; trial **zero**. AND/EOR/TST/TEQ/ORR/MOV/BIC/MVN,
negative/zero/positive, C and V combinations, w3 destination,
non-S and not-taken conditions, LSL/LSR/ASR/ROR/RRX carry,
ADD/SUB and VS/GE tests each compare actual result/flags/condition.
The assembly buffer is local temporary test memory and is never executed
on a physical device.

This is a correctness result, not a sound quality, frame-rate or energy
measurement. Before selecting it, link the actual canonical Flycast
core; run authored AICA code through the full ARM7 interpreter and
recompiler including conditional sequences, shifted operands, save/load
both ways, meaningful audio and frame pacing on the target. No disc,
video renderer, other core or production trust changes.
