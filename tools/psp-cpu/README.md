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
