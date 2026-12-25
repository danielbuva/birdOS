# Vulkan CTS handheld probe (experimental)

This is a selected offscreen regression workload, **not** a Khronos conformance submission. It is not installed by birdOS, and no binary or upstream shader archive is stored in Git. The pinned Vulkan CTS tag is `vulkan-cts-1.4.7.2`; all source archive hashes are in `sources.lock`. Upstream source and case identities originate from Khronos VK-GL-CTS (Apache-2.0 and accompanying upstream notices). The build target is `vulkan_headless`: no X11, Wayland, EGL or GLES WSI dependency.

Use a clean build directory and an ARM64 Linux CMake toolchain with glibc ≤ 2.41 and compatible libstdc++. Host needs CMake, Ninja, Python 3, curl and the cross-binutils. Set `STRIP` and `READELF` if your toolchain uses different names. `CACHE` optionally points to a verified source archive directory. `JOBS` sets compile concurrency.

```
./build.sh /path/to/new-work /path/to/arm64-toolchain.cmake
cd /path/to/new-work/stage
python3 run.py --binary ./deqp-vk --cases cases.txt --results results.jsonl --driver-label DRIVER_VERSION
```

Leave the journal and its `.meta.json` together to resume; use a different output name for different drivers, binaries, lists or timeouts. Each case gets a fresh process, exact QPA status, timeout (default 30 s), and durable one-line JSON result. Non-supported is reported separately from Pass; process failure or missing QPA never becomes Pass. `--jobs` is an optional 1–4 process cloud test setting; default serial is appropriate for the device. For QEMU user mode, pass each prefix argument separately (`--prefix=/path/qemu-aarch64 --prefix=-L --prefix=/path/to/arm64/sysroot`) and configure the guest Vulkan loader/ICD. This does not require changing the device's driver.

The 3,000 exact case names are reproducibly selected from the pinned mustpass list: descriptor indexing 115, subgroups 700, image load/store 685, render pass 650 (32/64/128/512 explicit extents), indirect draw 450, synchronization 400. The generation script reuses upstream case identities rather than guessing names. Eight source shader resources (3,547 bytes) are listed explicitly; this is the identified resource set, not yet a completed runtime proof. No Amber corpus or unrelated upstream assets are copied. Test runner resilience with `python3 -B test-runner.py`.

**Host/guest evidence (2026-12-25):** the SHA-checked selection regenerates byte-identically; mocked normal results, stopped process, timeout, missing QPA, NotSupported, following case, resume, torn journal and changed list are covered. Verified ARM64 glibc 2.41 cross configure with GCC 14.2/CMake 3.31.6, explicit `DE_CPU_ARM_64`, and real Vulkan instance/device enumeration under QEMU 10.0.13 on Mesa 25.0.7 lavapipe (LLVM 19.1.7). The VM lost its scratch during compilation. No linked CTS binary size, ELF ABI proof, real CTS results or device runtime yet. Finish the link and run the full list, recording each result and actual staged binary/data size, before using this runner for device claims. The approximately 20-minute handheld target is not measured.
