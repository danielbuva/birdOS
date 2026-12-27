# PSP: PSPSDK morph (analysis, held)

The original [GU morph example by Jesper Svennevid](https://github.com/pspdev/pspsdk/blob/3534a9b29b160016cb6ac70f6e31a275ef0860a0/src/samples/gu/morph/morph.c)
is a promising silent source candidate, not a qualified workload.
The exact author PSPSDK revision is
`3534a9b29b160016cb6ac70f6e31a275ef0860a0`. The source declares
the [BSD three-clause license](https://github.com/pspdev/pspsdk/blob/3534a9b29b160016cb6ac70f6e31a275ef0860a0/LICENSE),
permitting source and binary redistribution and modification with
the notices, disclaimer, and non-endorsement condition retained.

The source generates a 64x64 sphere and cube mesh in memory, with
8,192 populated triangles. Each frame sets two complementary
sinusoidal morph weights, rotates the model on all three axes,
uses lighting and depth testing, and submits indexed geometry to
the GU. The 480x272 display uses two buffers and vblank-paced
swapping. An integer frame counter starts at zero, with no
button-dependent scene progression, wall-clock input, sampled
audio, texture asset, proprietary firmware, or external file
in the example. The OS exit callback is not needed for playback.
The actual rendered recurrence and busy interval are unmeasured.

The three files in [source.sha256](source.sha256) were read
individually and verified against Git blob SHA and SHA-256.

| File | Git blob SHA |
| --- | --- |
| src/samples/gu/morph/morph.c | e36766ef3da8a08fd44f26b621e89037835f9134 |
| src/samples/gu/morph/Makefile.sample | b3b9772e0c7dd36e2b59fc9bc8a900a77a9e108b |
| LICENSE | 6a7c199bb9063529bbb70c1387122adf88c96c42 |

## Construction blocker

The [author Makefile](https://github.com/pspdev/pspsdk/blob/3534a9b29b160016cb6ac70f6e31a275ef0860a0/src/samples/gu/morph/Makefile.sample)
uses psp-config, the PSPSDK build.mak, and links the SDK's pspgum
and pspgu libraries to produce the standard EBOOT.PBP. It needs
a clean PSP-targeted compiler and SDK. The actual cloud PATH did
not provide psp-gcc, psp-as, psp-config, PPSSPP, Docker, or Podman;
PSPDEV was unset and the usual SDK directories were absent.

The [official PSPDEV v20261203 release](https://github.com/pspdev/pspdev/releases/tag/v20261203)
advertises a Debian x86-64 build, 167 MB, with published SHA-256
`63ace3d6269e5ab213dcb787237f4904ffc01a91c5dbedbc83cf616cf4ec892b`
in its [asset listing](https://github.com/pspdev/pspdev/releases/expanded_assets/v20261203).
The release's [pinned build workflow](https://github.com/pspdev/pspdev/blob/99dee465c534679f16cc7e0d9fc6a5b92d759d7d/.github/workflows/compilation.yml)
archives the whole PSPDEV install, not a separately inventoried
compiler-only package. The [SDK sample installation rules](https://github.com/pspdev/pspsdk/blob/3534a9b29b160016cb6ac70f6e31a275ef0860a0/src/samples/Makefile.am)
at the source revision copy the example files, including audio
examples. For example, the [SAS example source](https://github.com/pspdev/pspsdk/blob/3534a9b29b160016cb6ac70f6e31a275ef0860a0/src/samples/sascore/main.c)
references two audio asset files. The contents and individual
rights of all bundled assets in the exact release archive were
not established; it was not downloaded. The published checksum
is metadata, not an independently verified download. The
[psptoolchain](https://github.com/pspdev/psptoolchain/releases)
and [PSPSDK](https://github.com/pspdev/pspsdk/releases) project
release listings did not expose standalone binary packages during
this check.

The standard rootless compiler plus clean SDK could in principle
be built selectively from source, but this bounded attempt did
not establish that environment. The full SDK build script has
additional dependencies and fetches SDK packages; no broad
unreviewed SDK archive or samples were retrieved, no substitute
proprietary firmware was used, and no modified executable or
emulator configuration was attempted. The VM briefly disconnected
and one reattachment recovered the review checkout.

| Field | Result |
| --- | --- |
| Source | Exact BSD example and Makefile verified. |
| Rootless compiler and SDK | Not established. |
| Output bytes, two independent builds | Not measured. |
| Emulator/version actually checked | None; executable not produced. |
| Scene recurrence | Unmeasured. |
| 60-second busy interval | Not measured. |
| Cold-start match | Not established. |

This does not change a birdOS core, a product setting, or the
qualified workload catalog. A future attempt needs a verified
clean standard rootless toolchain and SDK, two independent
builds, and ordinary no-input replay. No hardware timing claim.
