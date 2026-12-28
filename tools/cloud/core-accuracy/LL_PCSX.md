# LL: PCSX ReARMed author diagnostic (analysis, held)

## Scope and priority

On main 2165082cc3d93e990521dc4527b4c98495e3f123, PCSX ReARMed
is a SYSTEM provider. PlayStation is a plausible high-use family
in the catalog and has no prior author accuracy case in
[LL_CORES.tsv](LL_CORES.tsv). This priority is a product-selection
proxy, not actual player telemetry. No card or profile was read.
FCEUmm is not a current locked provider; the existing NES author
tests are assigned to Nestopia.

The exact current birdOS lock row retains PCSX ReARMed
228c14e10e9a8fae0ead8adf30daad2cdd8655b9, source archive SHA-256
0530dc5772466c31900a5bb8b412b67f82a01d8cbf771e07fe25d5799c161f0a.
The previous LL provider inventory recorded moving HEAD
e18c57469424764a191275868fa292da5899cb42 on 2026-12-27.
That is the previous inventory's source identity, not a fresh HEAD
verification or a new build. The earlier
[workload replay](../emulator-workload-builds/ps1/README.md)
established ordinary native HLE executable loading and moving
pictures at the locked source, not accuracy against hardware.

## Exact author-source preflight

Jakub Czekanski's [ps1-tests repository](https://github.com/JaCzekanski/ps1-tests/tree/f727802fead11f1daa7549285548392ef87749cb)
is a promising independent GPU diagnostic provider. One exact
metadata-only Git fetch returned commit
f727802fead11f1daa7549285548392ef87749cb, tree
39054266185e64bf5bce282c0322b4b5ae1db242, 63 packed metadata
objects. No source or reference-image payload was initially
materialized. The selected original triangle test has a hardware
reference image path; its contents and exact oracle dimensions,
normalization and success conditions remain unverified.

| Selected path | Git blob SHA | Materialization |
| --- | --- | --- |
| LICENSE | f9cf262abb6a27095f09858c88ba41d4b8f090d0 | Verified preserved text |
| README.md | c92fabaf7612fbc48c52b17564d6aebfd2ea146f | Metadata only |
| gpu/triangle/main.c | 0fe9c2b65c2831444ed24bae7dc4beeb6a963dd2 | Metadata only |
| gpu/triangle/Makefile | 38f7bb30159805bd7a22429a7a3b803aca2c7a78 | Metadata only |
| gpu/triangle/vram.png | 9c33a78d0e97a194da37a2fae05d3b5fec902ff2 | Metadata only |

The repository-level [MIT license](https://github.com/JaCzekanski/ps1-tests/blob/f727802fead11f1daa7549285548392ef87749cb/LICENSE)
is 1,073 bytes, SHA-256
562b20e17c730d4a33441257c0941373f6d8aa6105e73a9a77aca04b13f5a63e.
It grants modification and distribution with the permission and
copyright notice preserved. It is not a blanket independent
verification of each image, executable or additional asset.
The nearby rectangles example's metadata lists lena.h
(blob e41e315ef12f0033fb5715c16cee64a109dcb556); this potentially
third-party image was explicitly excluded. No SPU/audio, MDEC,
mixed release archive, firmware or BIOS was fetched or opened.

The narrowly selected text-source read was interrupted by cloud
reconnection before the network approval decision was returned.
One exact reattach recovered 64 packed objects: the original
metadata and only the license blob. The local pack listing
confirmed no additional selected blob. The license was read
locally without lazy network fetch. No retry or alternate
retrieval path was used. No exact author executable is present
in the verified tree inventory, and the new program source and
hardware reference were not cleared or materialized.

## Disposition

The next useful accuracy experiment is an actual original silent
triangle program with its author reference, independently verified
source/license and ordinary supported executable construction,
run on normal HLE builds of the current birdOS pin and freshly
verified provider HEAD. Compare exact visible regions only when
the author's hardware oracle explicitly establishes their mapping;
do not infer an accuracy pass from matching output hashes alone.

This attempt stops before any acquisition of core source because
the diagnostic input is incomplete. There is no new pinned or
current build, no test run, no observed discrepancy and no
upstream fix claim. A GPU rasterization difference could affect
visible gameplay but no such difference was demonstrated here.
The historical cube motion witness remains valid for its original
scope. Current hardware performance, compatibility and accuracy
remain untested. No source payload, game, firmware, BIOS, music,
image, binary, recipe, pin or production change is added.
