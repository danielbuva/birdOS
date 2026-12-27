# PPSSPP CPU experiments

Offline only. Nothing here runs in the provider recipe. The control starts from
the SHA-256 in [providers.sources](../system/providers.sources) and applies the
four patches and copied headers in [provider order](../system/providers.sh).
Use the release archive, which includes pspautotests and the submodules.

From the repository root, with CMake 3.31, Ninja and a Linux AArch64 toolchain
with GLES, EGL, zlib and libpng, run

```sh
lab=$PWD/tools/psp-cpu
mkdir -p kernel/work/psp-cpu
cd kernel/work/psp-cpu
curl -fLO "$(awk '$2=="ppsspp-2.0.2.tar.xz"{print $3}' "$lab/../system/providers.sources")"
"$lab/prepare.sh" ppsspp-2.0.2.tar.xz base
"$lab/configure.sh" base build -DCMAKE_TOOLCHAIN_FILE="$PWD/cross.cmake"
ninja -C build PPSSPPHeadless PPSSPPUnitTest
```

Set the toolchain's processor to aarch64 and both compilers to
`-mcpu=cortex-a53`. This uses the release core at the provider's default
`-O2` with the headless and test frontends, bundled FFmpeg and no Wayland.
The SDL window, board sysroot, provider link order and physical GPU are
outside this test.

## Inputs

Build with [PSPDEV for Debian](https://github.com/pspdev/pspdev/releases/tag/v20261203)
(`pspdev-debian-latest.tar.gz`, SHA-256
`63ace3d6269e5ab213dcb787237f4904ffc01a91c5dbedbc83cf616cf4ec892b`).
Export `PSPDEV` pointing to its extracted directory and put `$PSPDEV/bin`
on PATH. Run `"$lab/loads/build.sh" loads`. Only the four resulting ELF
files are run. No downloaded art, music, user input or card data is needed.

* **integer** mixes shifts, bit fields and data-dependent loads/stores in 16 KiB.
* **vector** uses aligned quad loads, products, sums, differences and dot
  products. The full outputs go to RAM.
* **skin** builds the SDK's BSD-licensed GU skinning example by Jesper
  Svennevid and Renaldas Zioma locally, with a fixed stop and stereo probe.
  Four indexed cylinders use eight weights per vertex and moving bones.
* **draws** changes scissor, pixel mask and shading around 512 small sprites.

All run for 16 buffer swaps. Picture 12 doubles the loop count in the
three original homebrew programs. All four queue 704 stereo sample pairs
per picture. The build checks the sample source before editing a private
copy. Neither its source nor any SDK/test binaries are redistributed here.
