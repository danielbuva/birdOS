# LL batch 3: Nestopia core and configuration comparison (host)

**Verified native host comparison; report only.** Owner [LL task](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8118600472).
Measured birdOS recipe commit `23857735280fd439af4756dd6617975a81f9f4e6`.
Provider [libretro/nestopia](https://github.com/libretro/nestopia) pin
`5deada54077fae87e2873f5ad9ef77e3ab7af5e1`, tree
`8cabf7a0e6354baa1d9803954665c907b2cba259`, versus exact observed
[provider HEAD](https://github.com/libretro/nestopia/commit/f7f5868259ded630f4d6a6cb5837d11425b37864)
`f7f5868259ded630f4d6a6cb5837d11425b37864`, tree
`64a5fb784c156290c0cca13f6af530fa1d1f467b`. The upstream
snapshot is unmodified. No core, recipe, or pin was changed.

## Source and build identity

Both source trees were first fetched as shallow, filtered Git
metadata: one commit with 20/30 trees respectively, zero blobs.
The selected source/header/build files, COPYING, README and
textual database/schema files were exact Git blobs. The tree
metadata lists three bundled NTSC test ROMs, a test BMP and
an old pinned database ZIP; none was fetched. External palette
files and unrelated translation tooling were also omitted.
Each materialized file matched its Git blob ID, with exact
object-set equality (670 pinned and 681 upstream unique blobs).
Both COPYING files are identical GNU GPL version 2, and the
core source headers grant GPL version 2 or later. No bundled
test payloads, BIOS or music were used.

The scratch-only source acquisition substitution follows
[the mGBA follow-up](LL_GBA_LATEST.md): no reproduction of
the complete provider archive or claim that its SHA matched a
sparse tree. The actual pinned recipe's existing vendor and
option generation functions, CRLF normalization and four
Nestopia patches (state, sprites, pixels, start) all succeeded,
zero allowed patch fuzz. The upstream code was unmodified.
Both built with the existing native flags, GCC/G++ 14.2.0,
`make -j6 platform=unix GIT_VERSION=<first ten revision digits> -C libretro`.
Both linked with the same four dynamic dependencies: libstdc++,
libm, libgcc_s, libc. One VM reconnect preserved source files;
both builds and tests completed after that recovery.

| Artifact | SHA-256 |
| --- | --- |
| Source license COPYING (both) | df84246204e3c54cd24aebbc23714235f5fc41d754d53b65444a2afbf070130f |
| Pin selected manifest (sorted blob SHA-1, space, path, LF) | 6abd5cdedce011d1df2ad3046f529b6ed0597d1a092cd77c8334e46f68e44596 |
| Upstream selected manifest | 7227c62110a20bd4620b5de1a98b3ddec868c8eb5653cb38a6083a73f2c607ec |
| Exact cores.sh | 5df6f89beef4986551bbf300393176489406b52f9897bbf7411ff1e772c61f08 |
| Exact cores.lock | 433a325f8a418cc263338bd0ba9a247363272d25c5ef10d2d076929a0332f70b |
| Exact vendor patch archive | 2f91938caf7e431e0668d7d6f27d5a883e6cd42cb74cb9335cd09786014ca5e8 |
| Scratch recipe with acquisition-only substitution | b3674566a6c910889d7b64d17623003043940925b675cfbb78a25e7eb0bb952e |
| Pin native core, 2,863,736 bytes | 18e4a6c12217709f342e4cd3c279c747d1f91e74a1c0171e35e0ea4c97385e55 |
| Upstream native core, 6,797,160 bytes | 9f91abedb62f8e98a426316307d6dd4b550e4feb533d0908051b2a773e1d9299 |

These ELF lengths are host output only, not installed or
compressed target storage. They are not a comparable handheld
latency or memory measurement.

The allowlist is all files beneath source/ and libretro/ with
extensions cpp, c, h, hpp, inl, inc, s, S, asm, txt, md,
py, mk, xml and xsd, plus named Makefile, Makefile.common,
link.T and control; exclude source/nes_ntsc/tests/ entirely.
Add COPYING, README, NstDatabase.xml, schemadb.xsd and
schemaromset.xsd at the root. Validate the selected blob set
against the immutable tree before invoking the recipe.
No production recipe or existing comparison tool was edited.

## Exact original diagnostics

The existing [author fixtures and oracles](README.md) were used:
[calcwatch/nestests v0.1.2](https://github.com/calcwatch/nestests/tree/v0.1.2)
MIT MMC5 multiplier, and
[pinobatch/holy-mapperel v0.02](https://github.com/pinobatch/holy-mapperel/tree/v0.02)
Zlib MMC1 ROM. Original asset SHA-256:
MMC5 `259da6047f16beb84d57bbf7eb4b4244326faa52e4a468e51c25ce6afc431443`,
MMC1 `3d330d32bb45d41ce6c9666b80f580ff2912444b44f833ee89d062794abdfe32`.
The exact source/release locks already in inputs.py and wide.py
were verified. Holy extraction used isolated py7zr 0.22.0 and
the hash-pinned ordinary PyPI wheel dependencies below. No
global package install or executable payload was introduced
into the repository.

### Existing default-setting run, twice

| Author test | Pinned recipe | Upstream default |
| --- | --- | --- |
| MMC5 multiplier | PASS, all 65,536 byte products, final FF*FF=FE01, 130 frames | PASS, same oracle and frames |
| Holy MMC1 | PASS, mapper 1, PRG 128K, CHR 32K ROM, WRAM 8K present, both error bytes 00, code 0000; 100 frames | UNRESOLVED, no detected author terminal marker within 3600 frames |

Pin output 256x224; upstream output 602x224. Both repetitions
give identical result JSON, table and PNG files. Exit 2 retains
the unresolved upstream default row.

### Matched explicit option control, twice

The upstream [option declarations](https://github.com/libretro/nestopia/blob/f7f5868259ded630f4d6a6cb5837d11425b37864/libretro/libretro_core_options.h#L151-L197)
change Blargg NTSC filter's default from disabled to composite,
and the palette default from cxa2025as to royaltea. The
[pinned declarations](https://github.com/libretro/nestopia/blob/5deada54077fae87e2873f5ad9ef77e3ab7af5e1/libretro/libretro_core_options.h#L135-L181)
have the earlier defaults. The existing Holy reader samples
fixed native-grid positions; the actual geometry difference
motivated this explicit matched control. Both cores support
these options, so no oracle threshold or code was modified.
Set `nestopia_blargg_ntsc_filter=disabled`,
`nestopia_palette=cxa2025as` and the existing
`nestopia_favored_system=ntsc` on both.

| Author test | Pinned recipe | Upstream, matched options |
| --- | --- | --- |
| MMC5 multiplier | PASS, 130 frames | PASS, 130 frames, exact PNG |
| Holy MMC1 | PASS, 100 frames | PASS, 100 frames, exact PNG |

Actual geometry 256x224 on both. All eight observations in the
matched control terminal PASS. Both repeats' output pictures
and full JSON/TSV match; both cross-side PNGs are byte-identical.
No default result was replaced. Total across both experiments:
16 observations, 14 terminal PASS, two upstream default
UNRESOLVED. This is a **setup/reader difference**, not evidence
of a mapper regression or a remedy to the upstream default.

The original run uses compare.py with the two separately
prepared library directories and case selectors NES/mmc5-multiplier
and NES/holy-mmc1. For the control, import compare from its
existing directory and modify only the two selected existing
case dictionaries' options before calling compare.main():

```python
import compare
cases = [x for x in compare.CASES + compare.WIDE_CASES
         if x["id"].startswith("NES/")]
assert len(cases) == 2
for x in cases:
    x["options"].update(nestopia_blargg_ntsc_filter="disabled",
                        nestopia_palette="cxa2025as")
raise SystemExit(compare.main())
```

Pass the same CLI arguments with a fresh output directory,
the identical downloaded fixtures and both native libraries.

| Proof SHA-256 | Existing defaults | Matched explicit options |
| --- | --- | --- |
| Both repetitions' full JSON | 1236ebf1402ff803374b3e1b2619c6f3c065890cbca55a014893eebf23716f47 | 37e9fc07d7baae1e8b8484da12b705c5d1ad59d81c0b320fdc348333d785427e |
| Both repetitions' TSV | ecfbec68ffb42c65ec662cc9b25f8438be17648da0c5a51c27c8ec95e6bbee04 | 94bc39e7433f01ba0b87199451dfb6a9642d2fb0d48725a5b5e57877c935b9a4 |
| Summary | 385dbd286b4662f0d2594e223802bb3f3441e77c9c04e8a300585ff288360fb7 | 7df4a52845b661cb8aca824f8e0db5a86971df9539573c008d1148fe6c0ff7df |
| Same build manifest | 2ce828c744cb518d110f6d3d492f607e024a10114e8143329c9484e5066ddd7a | same |
| Same fixture manifest | 3182ece10be813080cb5cce0e57c903459cd9f98e1dc30639a6dc9fde7a61e1b | same |
| Same wide fixture manifest | 30d70a5120ec4a39df4e697b9169fa59650f8221a156f1dea95bd5ffd92b1134 | same |

## Player-visible priorities and unresolved coverage

1. Upstream's actual default output changes from native to
   composite filtering (602 rather than 256 columns), and its
   chosen palette changes. The setting control demonstrates
   exact native mapper test pictures. Preserve explicit user
   settings in any future migration; no latency measurement
   supports enabling composite by default.
2. Current upstream HEAD's subject is "NstPpu: Improve OAM
   corruption accuracy." The exact [PPU source](https://github.com/libretro/nestopia/blob/f7f5868259ded630f4d6a6cb5837d11425b37864/source/core/NstPpu.cpp#L367-L385)
   carries secondary sprite memory and delayed corrupt state
   across frame boundaries with independent state chunks.
   [Its rendering write path](https://github.com/libretro/nestopia/blob/f7f5868259ded630f4d6a6cb5837d11425b37864/source/core/NstPpu.cpp#L1119-L1123)
   also advances the object counter rather than performing the
   write during rendering. These are plausible sprite/timing
   and save-state correctness improvements, but the present
   author mapper tests do not verify OAM behavior or old/new
   state compatibility. Next coverage should use freely
   licensed original OAM timing tests and cross-state controls.
3. The existing specific MMC5 arithmetic and MMC1 mapping
   tests show no matched-setting failure on either build. No
   claim about all NES games, audio, general accuracy or an
   upstream upgrade. No handheld or speed measurement.

## Isolated decoder wheel lock (Python 3.12, x86-64)

One ordinary dependency resolution used
`pip --dry-run --ignore-installed --only-binary=:all: --report`
from the official PyPI index, then an isolated
`pip install --require-hashes --only-binary=:all: --target`
with this exact lock (SHA-256
`f6fd237ccbd7a1497eae77eb789ea181068ff4af875b1234b4577397a276572a`).
Do not install globally.

```text
py7zr==0.22.0 --hash=sha256:993b951b313500697d71113da2681386589b7b74f12e48ba13cc12beca79d078
inflate64==1.0.4 --hash=sha256:62d1aac3aba094ae42e27ce7581b414c90f218248be0953b6aeb11a127225e5d
pybcj==1.0.8 --hash=sha256:a50b58f9b9d9978c55e3219b6816a1021a778b028a810b36aa754407591cb5ae
pyppmd==1.1.1 --hash=sha256:38b645347b6ea217b0c58e8edac27473802868f152db520344ac8c7490981849
brotli==1.2.1 --hash=sha256:4b9dd0173ca5e01d1eb307d3c184fe8c09bdc168ede560889b1018d216d38c61
multivolumefile==0.2.3 --hash=sha256:237f4353b60af1703087cf7725755a1f6fcaeeea48421e1896940cd1c920d678
pycryptodomex==3.24.2 --hash=sha256:e340408a601003f235b50117cd16f87b2a5b4760765aafe93340eeaadeb0414d
pyzstd==0.20.1 --hash=sha256:668bf7680e8300e9850b818cd80781ebc82b33c5ec06cdbb03a2028a8854e29f
backports.zstd==1.9.0 --hash=sha256:30d3589e6aeee6253a06333efc5452b8eef96e8f2deca6c6fea532bcf01eed32
typing_extensions==4.16.0 --hash=sha256:481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8
psutil==7.2.2 --hash=sha256:076a2d2f923fd4821644f5ba89f059523da90dc9014e85f8e45a5774ca5bc6f9
texttable==1.7.6 --hash=sha256:34ffb8aa73dc6b1f4a2fc277b3352a82c5f73b7e37e1e3b88d484c01afbd52ea
```
