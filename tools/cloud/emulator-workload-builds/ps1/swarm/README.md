# PlayStation swarm (host-built artifact; runtime held)

This is the owner-approved one later retry of the exact
[previously interrupted source route](../MM_3D_HOLD.md) on
[#5](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8120756887).
Tested source base a8993a0a60dbbcb4f1e5932fd4c518b3cea2eca9.
The earlier [spinning cube](../README.md) remains a verified
simple native workload, not proof of this new scene.

## Original program

[scene.c](scene.c) renders 96 independently moving, rotating
procedural boxes, sixteen moving gate markers and 64 floor
tiles. The fixed-seed game-like logic is shared directly with
the original [N64 swarm](../../n64/swarm/scene.c), including
goal changes, 4,560 pairwise collision checks per tick, velocity
updates, boundary reflections and counters. Build-time extraction
of the exact world-logic prefix avoids a second copy needing
maintenance. The original GPL-2.0-or-later scene uses GTE projection,
back-face culling and depth bucket calculation with ordinary GPU
ordered double-buffer submission. The worst-case packet budget,
including all potentially submitted faces even without culling,
is (96 × 6 + 16 + 64) × 6 + 9 = 3,945 words within the
4,096-word SDK capacity. No input, sound, external texture, font,
image, game or other assets are needed.

The geometry submission and double-buffer approach adapts
[spicyjpeg's MIT example 08](https://github.com/spicyjpeg/ps1-bare-metal/blob/8acb8d09e98b216e9a2e8d78d390f5c2da16b9a9/src/08_spinningCube/main.c);
the original author's copyright and complete MIT permission notice
are retained in scene.c. The existing shared support library and
the author conversion script are unmodified. Additional vendor
licenses and the signed rootless Debian toolchain are described
in the [previous verified build](../README.md).

The local host logic command was repeated twice for 4,200 ticks,
with identical output and the same original N64 result:
4,084 goals, 40,661 collisions, hash c38b382559626f46.
These are logic results, not PlayStation video frames.

## Exact construction

The single authorized retry used the same official source:
[spicyjpeg/ps1-bare-metal](https://github.com/spicyjpeg/ps1-bare-metal/tree/8acb8d09e98b216e9a2e8d78d390f5c2da16b9a9),
commit 8acb8d09e98b216e9a2e8d78d390f5c2da16b9a9, tree
1e0db84e8a13b2b9375d07573789397db4c9c331. The metadata-only
Git fetch produced one commit and 32 trees with no blobs;
sparse checkout then retrieved only the same 35
[source.sha256](../source.sha256) paths, and every SHA-256
matched. All six signed [toolchain](../toolchain.tsv)
package filenames and SHA-256 values matched. Their package
content listings (268, 15, 16, 12, 44 and 54 entries for
binutils, cpp, g++, gcc-base, gcc and libgcc respectively)
were checked before extraction; no suspicious firmware/media
path was found. The exact rootless native compiler was Debian
MIPS little-endian GCC 14.2.0-13. The existing cube builder
produced the known 6,144-byte executable twice with its exact
historical SHA-256.

The cloud disconnected after the new source/toolchain had been
verified. One exact reattach preserved them; the original scene
was then implemented and built locally. No source or package
request was repeated. The final reusable entry point was separately
tested with a fresh outside-checkout directory and the same already
verified cached inputs.

To reproduce, populate OUT/cache/source and OUT/cache/debs
with the exact inputs in the parent locks. The verified source
preflight method is the same immutable metadata-only fetch and
sparse selection of those 35 paths, followed by the SHA-256
checks; acquire only the six locked official package files
and verify their hashes before extraction. The new entry point
requires every cached input to match before invoking the existing
parent build script, so an absent cache fails rather than
silently fetching from another source:

```sh
bash tools/cloud/emulator-workload-builds/ps1/swarm/build.sh /tmp/ps1-swarm
```

It reuses the two existing independent support-library builds,
verifies the exact shared world source, checks two independent
host logic runs, and links and converts the new scene in the
two separate build trees using the unchanged SDK driver/linker
and standard author PS-X EXE conversion tool. Source SHA-256
677b5988ccc386e4d4a78aedd4a39e3abfca169eb2e60d9e5e067059b5779196;
entry point SHA-256
74137b9b0b5ede354d461f057fe0dc0b519a4528c77e8c8fd60cd0ab3b0b08cc.
The final program outputs are both 8,192 bytes and byte-identical:
`8f52c620f7ff343fe7a6430a12493220b428fbac8ec21da6f38a765388b84f23`,
locked in [output.sha256](output.sha256). The same digest was
observed in the two preceding scratch builds, four total.

Standard PS-X EXE header: entry 0x800113ec, load address
0x80010000, payload 0x1800 bytes, GP and stack fields zero.
No marker, rebasing or special loader is used. The final two
debug-bearing ELF files are each 119,032 bytes; their SHA-256
values differ (2e01fee1b06d54dec766f4eb1eee914f1bb2e782f7a4b0e465dba1d915ce7566
and 0e0ce0eb704e37c35a59823a438fe33590c5116704d5e566f38df86f3eecf9ab).
The standard PS-X EXE bytes match; identical complete
debug-bearing ELF files or independent native toolchain builds
are not claimed.

## Runtime held

The exact PCSX ReARMed source currently locked by birdOS is
228c14e10e9a8fae0ead8adf30daad2cdd8655b9. A metadata-only
preflight verified tree 4759c816fb921208832149eac0a9bbfc6ca4276f,
one commit, 333 trees, zero blobs; 2,019 blob paths and
two nested Gitlinks. The metadata listing SHA-256 was
ac01a6a21ec59bc2c15bec90c29b0f9b625cb445c92b35d613d929f5a9eb70fc.
It lists the possible embedded font libpcsxcore/sjisfont.h
(blob 0692648bc17ef2eb4394d41415d8b3a0e8eb2bc6) and unrelated
frontend font/image files. Independent provenance of the
embedded font was not established, so the core content was
not materialized or compiled. No proprietary BIOS or
firmware was acquired. This is a rights/provenance hold, not
evidence of a problem in that core or a statement that the
font is necessarily protected. The previously verified native
core binary was not retained in this cloud. No substitute
emulator or alternative loading mechanism was used.

| Runtime criterion | Result |
| --- | --- |
| Source-built original program | Verified, four matching standard EXE builds |
| Fixed-step host logic | Verified twice |
| Actual moving visible 3D objects | Not measured |
| 4,200-frame cold runs | Not run |
| 60-second busy interval and recurrence | Not measured |
| Qualified workload catalog | No change |

This artifact-only source review is not a qualified moving
benchmark, an accuracy result, or device evidence. Neither
retail software nor music, firmware, BIOS, binary, ROM, package,
or build archive is included. No core, recipe, pin, loader,
or production behavior changed.
