# N64 alternate provider and cartridge header (host / analysis)

Owner follow-up on [#5](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8120756887).
Main a8993a0a60dbbcb4f1e5932fd4c518b3cea2eca9. The unchanged
swarm and its original build results are documented in [README.md](README.md).

## Provider identity

The name mupen64plus_next in the current installed-core catalog is
not a second supported N64 implementation. The exact
tools/system/cores.lock row is:

```
fbc32797e66f54007784a93fa7f2972227f086f862edaa1203efd29a80eb55a6 mupen64plus_next parallel-n64 . libretro/parallel-n64 7c5fcd0b31529e6ff987d90507d22cfc4d400d8d
```

The comment and recipe at tools/system/cores.sh lines 243–246
explicitly retain the earlier core name for the catalog and saves.
Lines 651–655 build parallel_n64_libretro, and gaming-inventory.py
maps the destination to parallel_n64. There is no second locked
N64 provider in this tree. Running the old test through this
catalog alias would be the same implementation, not a distinct
control. The original ordinary unmodified native Parallel-N64 run
refused the exact historical swarm ROM before any picture or
PCM output. Its cause is still unestablished; no repeat of that
loader attempt or new emulator run was made here.

## Independent fresh SDK reproduction gate

The merged source build script was run once from its own fresh
outside-checkout directory. The official compiler package was
reacquired and verified: 105,106,762 bytes, SHA-256
fac8e6572493a66468b7d45df41b042f90b1a630ec96aa218bd5fb1f320a0a4d.
The 2,386-entry package contents check passed. Libdragon commit
e356bf3f56f7afbf7e5246329562f145965cfdfc, tree
0e4c1bee6abcdce466ff3f206cb062e4ab0f43ee, was materialized
using the merged exact source selection, verified as 342 blobs,
one commit and 87 trees. No test or music assets were added, and
the independent open IPL3 digest matched its original lock.
The SDK installed; cloud transport disconnected while the host
packaging tools were being built. One exact reconnect preserved
the compiler, SDK, and build objects; ordinary local make
completed only the remaining tool build, without new downloads.

All four packaging host tools matched their original
[sdk-installed lock](sdk-installed.sha256). The two cross-library
archives did not:

| Archive | Locked SHA-256 | Fresh actual SHA-256 |
| --- | --- | --- |
| libdragon.a | 2843b6bb6743aec13bb9186c5b3b6d322005aead8dd449d186e1c756fc777718 | ab43229742f6910653f4c3e7a8ddef76581ef77aef4cc212c24ff263e184f177 |
| libdragonsys.a | 36913a977cc0b1c3294eb11dd021835668d8afd19fce3ec3bbd6df08f33722b2 | 98f336fab2c8819afd383d1ca9858f0a215fd640f9dd0e60eed9de82625772bb |

Actual sizes were 3,764,212 and 60,720 bytes. Both contain
absolute extracted compiler include paths pointing to the new
private prefix, including mips64-elf/include/machine and
lib/gcc/mips64-elf/16.2.0/include. The SDK Makefile
uses N64_BACKTRACE_FILE_PREFIX=libdragon and n64.mk maps
the source directory, not the entire compiler prefix. These
observed strings are a plausible path-dependent drift source;
the original archive bytes are not retained, so the complete
cause is not established. The exact checksum gate failed and
stopped before scene building. The original script and locks
remain unchanged. A full from-zero reconstruction of the
historical swarm is not established by this attempt.

## Separate packaging controls, using the newly built SDK

A separate explicitly experimental host control was authorized,
not a continuation that overrides the original guard.
It used the same verified compiler/source and matching four
host packaging tools, but the two differing SDK archives above.
The swarm source itself was unchanged: SHA-256
60ff3b6b1ebf8c2a00393df15e413dd97dd40a2336799ce598b9199c62e6bc5d.
A newly written original no-asset plain control used the same
normal installed n64.mk and packaging tools:

```c
/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Original no-input, no-asset packaging control; not a render benchmark. */
int main(void) {
    for (;;) {}
}
```

```make
BUILD_DIR = build
include $(N64_INST)/include/n64.mk
all: plain.z64
plain.z64: N64_ROM_TITLE = "BirdOS Plain"
$(BUILD_DIR)/plain.elf: $(BUILD_DIR)/plain.o
```

Its C SHA-256 was
02132d47c5622c1f90f60fae2f70460f8e4a25bccd974eb611e4b04d00439a4e,
Makefile SHA-256
9b9feb4b585ab6eebfdcb24594f68fcda8da2f6af425755f25bb95db1383d07f.
The control is original, not upstream's helloworld example, whose
two source paths were inspected only as tree metadata. No new
example source was acquired. Neither control was executed in an
emulator.

| Artifact | Actual bytes | SHA-256 |
| --- | ---: | --- |
| Swarm control ROM | 163,840 | 6851293d5f2c86de2df77d1eb907b9cc6f4c8cd64f1e3b519419ae3e1a58b147 |
| Swarm control ELF | 758,224 | b78f592152f94fda00b1aefd245f570823add1a4d1c339088e4b0b384511d2c6 |
| Plain control ROM | 131,072 | 4859a81e14483720d1da35c65a8fb1e597f5098a82fb68f903c662c0dea95e47 |
| Plain control ELF | 520,308 | 96220d53fe53178354c404793b01cb2473ae328a8f0681bf9aba8f1144cb2678 |

The swarm control ROM length matches the historical length, but
its digest differs from 06e5625dd43b5522b0ca1656790ae9aaed17d43df3e0c739801e53691b27689a;
the ELF length is 1,156 bytes larger and its digest differs.
This is not the original exact ROM. No core was run with it.

The following fields were parsed directly from both actual
control ROM outputs (big endian; offsets hexadecimal):

| Field | Offset | Swarm control | Plain control |
| --- | --- | --- | --- |
| PI magic | 00 | 80371240 | 80371240 |
| Clock | 04 | 00000000 | 00000000 |
| Entry | 08 | 80000400 | 80000400 |
| Release | 0c | 00000000 | 00000000 |
| CRC1 | 10 | 00000000 | 00000000 |
| CRC2 | 14 | 00000000 | 00000000 |
| Title | 20 | BirdOS Swarm, NUL padded | BirdOS Plain, NUL padded |
| Category | 3b | 4e (N) | 4e (N) |
| Cartridge ID | 3c | 0000 | 0000 |
| Region | 3e | 00 | 00 |
| Version | 3f | 00 | 00 |
| Size / 16 KiB | — | 10 blocks | 8 blocks |

Only title byte positions 39, 40, 42 and 43 (decimal)
differ in the first 64 bytes. The header SHA-256 values are
2e7b50ad5d28bfa641df391210e3c7a8bc04c59e26ac1a45290fb2a8344dc533
and 9920f2f214f84e0f7aa53a769f05408729c41dae6f0d515f5da246b6c6a0dcec
respectively. Bytes 64 through 6,343 match exactly in both,
SHA-256 4bb3b85be13e4856a26e7c4d6106dc526191b3563922c83346fa8b6821b91a11,
the historically verified independent open IPL3 payload.
The actual pinned open IPL3 template itself has 6,344 bytes
and SHA-256 7e4a1506edc288823d3cdbf5850a12e3a952b1d8ce0708cdda32e5a53c898c07;
its CRC fields are zero before packaging, not a measured
output-ROM result. The pinned n64tool.c source SHA-256
cdd6dca2fa4b9d71895a439000cbd23b132bbd25d8b8cff22fb09e019c846f7e
copies its open template, pads output to 16 KiB, and writes
title/category/region and the ELF-derived entry; it has no
CRC-field rewrite. No manual header edit was applied here.

Thus the observed zero CRC fields and 16 KiB alignment can be
normal outputs of this exact libdragon toolchain, not evidence
by themselves of a corrupt cartridge. This does not prove
the historical swarm's full header, why its loader refused,
or any other emulator's acceptance. A separate unshipped
upstream provider would require a separately authorized test.

No actual new emulated frame, active interval, picture recurrence,
device performance, production change, or qualified new workload
is claimed. No compiled asset, ROM, BIOS, firmware, music, or
archive is committed.
