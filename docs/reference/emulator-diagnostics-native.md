# Native Jaxe ordinary raster witness

Historical links to revision `42b42f23` are evidence only; the files
were removed from current main and are not current commands or inputs.

**BC3 / verified host, 2027-01-02 UTC.** Follow-up to the
[diagnostic input catalog](emulator-diagnostics.md). This is actual native
libretro execution of original code, not an internal-symbol unit test,
commercial game benchmark, guest or device result.

## Exact input and build

The checkout revision was
`906a7e2d9f47c544a8516b91730f9354afef01da`. The existing
[locked source fetch and recipe helper](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/tools/cloud/core-accuracy/build.py)
downloaded and verified these official source archives from the existing
[core lock](../../tools/system/cores.lock) and [vendor lock](../../tools/system/sources):

| Archive | Revision | SHA-256 |
|---|---|---|
| [Jaxe](https://github.com/kurtjd/jaxe/tree/c767afd785e01a15bcd575a2d93b737add82b675) | c767afd785e01a15bcd575a2d93b737add82b675 | 66e8336f4262e67a7ff63d7a371f33b1e3dfef727049779dd12163250aa9cb44 |
| [libretro-common](https://github.com/libretro/libretro-common/tree/996376e36d3f4f56eba202cb96230568628d2583) | 996376e36d3f4f56eba202cb96230568628d2583 | 9451d8775f9660057b4703822b74307550c202773071ee0ff601738d5e1683fa |
| [vendor archive](https://github.com/ROCKNIX/distribution/tree/3e4ee5852e6ca5ea73a38369d2639fad2262648b) | 3e4ee5852e6ca5ea73a38369d2639fad2262648b | 2f91938caf7e431e0668d7d6f27d5a883e6cd42cb74cb9335cd09786014ca5e8 |

Used `build.get_recipe`, `build.sources`, `build.fetch`,
`build.private_env`, `cores_vendor_inputs`,
`cores_prepare_source ... jaxe aarch64` and
`cores_build_source_edits jaxe` unchanged. The native cross-check used
`make -j2 platform=unix -f Makefile.libretro GIT_VERSION=c767afd785`
with GCC Debian 14.2.0-19 and isolated HOME/recipe/source directories.
The actual ELF was 36,432 bytes; SHA-256
`6bcdd77dabde41537c1fda658a41cbfe945fd2c83edbcc1a65db03ba81ddae68`.
The Makefile attempted a Git query in the extracted non-Git source tree
and reported that it was not a repository, but the actual compiler flags
carried the explicit pinned version above; link succeeded. A second independent native build on merged main `e72c518c` reproduced
the same 36,432 bytes exactly (same SHA-256). This is not an ARM64
production byte build.

## Outcome

The original [external raster regression](../../kernel/rocknix/tests/test-conformance-jaxe.py)
creates a 23-byte CHIP-8 program: clear the image, draw two five-pixel
diagonal sprites at known positions, then idle. No imported diagnostic
or graphics. A separate algorithm constructs the whole expected 128×64
black/white 2x-scaled picture (40 white pixels and 8,152 black).
It computes the existing observer's frame digest before seeing the
result. No input is supplied; audio is intentionally silent.

Build the existing [core-observe](../../tools/a53/core-observe.c) with
the pinned Jaxe libretro header; supply the exact prepared library to
the new check. The observer calls the normal public libretro
`retro_get_system_av_info` after loading (the pinned Jaxe declares its
pixel format in that call).

Observed: XRGB8888, advertised 60 Hz and 44,100 Hz audio, all **240
frames** (120 on each of two independent cold loads) contained 8,192
pixels and digest `7835f51acf80d095`, matching the independent
whole-picture oracle. All audio was silent and both sessions closed
normally. The complete logs were byte-identical.

| Witness | SHA-256 |
|---|---|
| Generated program | f8d54640e64e55666f5ea8c234a98d9b2988f0ef75afb6b6cf7f1f7cc6e4bbc7 |
| Both observer logs | a7b2af2496ddeb0a8c3edf9d4c6cfdb5ebf88fb774f684ac32aeedc4e0f54600 |

**Retained rejected approach:** the existing Python `core-tests/probe.py`
load completed twice but did not call `retro_get_system_av_info`; it
therefore decoded this core's 32-bit buffer using its fallback 16-bit
interpretation. Both incorrect PPMs matched each other but did not match
the independently expected picture. The above existing C observer
negotiates the format correctly and supplies the valid witness. No
existing frontend or production files were modified to conceal that
distinction.

This covers elementary original draw instructions and exact static
output through the prepared native core; it does not establish the
complete CHIP-8 variant semantics, input, audible output, performance,
battery life, save compatibility, or target device correctness.
The source/make scratch and binary outputs are disposable, not
repository artifacts.

The fixture meaning now lives alongside the external adapter in
`kernel/rocknix/tests/conformance/jaxe/meaning.json`. Run the relocated
entry point with the prepared observer and exact native core:

```sh
python3 -B kernel/rocknix/tests/test-conformance-jaxe.py OBSERVER CORE
```

With no supplied artifacts, the default entry point returns 77 rather
than implicitly fetching, rebuilding or claiming a pass. The prior
observed run used the same original bytes and digest calculation;
the fixture refactor separates the image oracle and data from the
test entry point. A second clean source build ran the relocated test
with all 240 exact frames, silent PCM, identical core/ROM/log digests
and both sessions closed. Core provenance must be established independently.
