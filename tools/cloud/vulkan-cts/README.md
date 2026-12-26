# Vulkan CTS handheld probe (experimental)

This is a selected offscreen regression workload, **not** a Khronos conformance submission. It is not installed by birdOS, and no binary or upstream shader archive is stored in Git. The pinned Vulkan CTS tag is `vulkan-cts-1.4.7.2`; all source archive hashes are in `sources.lock`. Upstream source and case identities originate from Khronos VK-GL-CTS (Apache-2.0 and accompanying upstream notices). The build target is `vulkan_headless`: no X11, Wayland, EGL or GLES WSI dependency.

Use a clean build directory and an ARM64 Linux CMake toolchain with glibc ≤ 2.41 and compatible libstdc++. Host needs CMake, Ninja, Python 3, curl and the cross-binutils. Set `STRIP` and `READELF` if your toolchain uses different names. `CACHE` optionally points to a verified source archive directory. `JOBS` sets compile concurrency.

```
./build.sh /path/to/new-work /path/to/arm64-toolchain.cmake
cd /path/to/new-work/stage
python3 run.py --binary ./deqp-vk --cases cases.txt --results results.jsonl --driver-label DRIVER_VERSION
```

Leave the journal and its `.meta.json` together to resume; use a different output name for different drivers, binaries, lists or timeouts. By default every case gets a fresh process, exact QPA status, timeout (default 30 s), and durable one-line JSON result. Optional `--batch-size 2..32` uses the CTS native case-list executor with its watchdog and a bounded outer process deadline; completed exact QPA records are retained and only unfinished/terminated cases are tried independently. JSONL records retain the method, any batch exit and elapsed batch time (no invented individual duration). A nonzero batch exit can be the normal CTS aggregate for failed tests; it does not on its own identify a particular crashed case. The isolated path remains the default. Non-supported is reported separately from Pass; process failure or missing QPA never becomes Pass. `--jobs` is an optional 1–4 process cloud test setting; default serial is appropriate for the device. For QEMU user mode, pass each prefix argument separately (`--prefix=/path/qemu-aarch64 --prefix=-L --prefix=/path/to/arm64/sysroot`) and configure the guest Vulkan loader/ICD. This does not require changing the device's driver.

The 3,000 exact case names are reproducibly selected from the pinned mustpass list: descriptor indexing 115, subgroups 700, image load/store 685, render pass 650 (32/64/128/512 explicit extents), indirect draw 450, synchronization 400. The generation script reuses upstream case identities rather than guessing names. Eight source shader resources (3,547 bytes) are listed explicitly; this is the identified resource set, not yet a completed runtime proof. No Amber corpus or unrelated upstream assets are copied. Test runner resilience with `python3 -B test-runner.py`.

**Host/guest evidence (2026-12-25):** the SHA-checked selection regenerates byte-identically; mocked normal results, stopped process, timeout, missing QPA, NotSupported, following case, resume, torn journal and changed list are covered. Verified ARM64 glibc 2.41 cross configure with GCC 14.2/CMake 3.31.6, explicit `DE_CPU_ARM_64`, and real Vulkan instance/device enumeration under QEMU 10.0.13 on Mesa 25.0.7 lavapipe (LLVM 19.1.7). The first VM lost scratch during compilation. The sustained retry built all 1,487 actions; stripped AArch64 PIE **66,306,088 bytes**, SHA-256 `954e8405ad660c8c26cdf3068e9b3b9fee47b0cbd0e74c70e50bed1c4a3a6314`, highest GLIBC_2.38; direct NEEDED libstdc++, libm, libgcc_s, libc. Eight staged shaders 3,547 bytes, regenerated case list SHA-256 `a32c2a92b6505a48bba9e612fec2b0070202d296e0d13529234e7edc8d1c8770`. Six actual isolated ARM64 lavapipe cases spanning the six chosen families passed; the same six native batch cases passed in both ordinary and watchdog runs. Mock batch crash, timeout, subsequent isolated retry, journal resume and mismatch checks pass. Full matrix below; the linked build and exact runner evidence are reported on the task board. The approximately 20-minute handheld target is not measured. No device compatibility or full conformance claim.

## Complete 3,000-case guest matrix

**Verified guest, ARM64 QEMU 10.0.13 / Mesa 25.0.7 lavapipe / LLVM 19.1.7**, same linked binary and exact selected list. Three workers, 24-case native batches, two llvmpipe threads per guest, 60 s watchdog and per-isolated-case limit. The approximately 28-minute cloud run exercised every selected case exactly once, in valid completed QPA records; no timeouts, crashed cases or incomplete fallback were observed. Exit 1 because four tests failed, not because the runner stopped. A resume run left the complete journal byte-identical (SHA-256 `51b5781ffca8326348ff56635de0d65a117317783e2d7022a544dced57a290ff`). Nonzero batch exit was reported on 48 rows belonging to the two batches that contain real failed cases; it does not mean 48 case failures.

| Family | Pass | NotSupported | Fail |
|---|---:|---:|---:|
| Descriptor indexing | 111 | 0 | 4 |
| Subgroups | 277 | 423 | 0 |
| Image | 427 | 258 | 0 |
| Renderpasses | 494 | 156 | 0 |
| Indirect draw | 389 | 61 | 0 |
| Synchronization | 173 | 17 | 0 |
| Synchronization2 | 183 | 27 | 0 |
| **Total** | **2,054** | **942** | **4** |

Every observed Fail reproduced when re-run as an independent isolated process (and in a separate four-case native run). Exact names:

- `dEQP-VK.descriptor_indexing.misc_common_nonuniform_index_arraysize_64_at_mid`
- `dEQP-VK.descriptor_indexing.misc_common_nonuniform_index_arraysize_64_at_0`
- `dEQP-VK.descriptor_indexing.misc_common_nonuniform_index_arraysize_8_at_mid`
- `dEQP-VK.descriptor_indexing.misc_common_nonuniform_index_arraysize_8_at_0`

The unsupported results include absence of subgroup support in particular stages, `VK_AMD_shader_image_load_store_lod`, certain image formats/types and optional queues. All four failures are reproducible on this **software Vulkan guest stack**; QPA gives general `Fail` rather than a proven underlying driver cause. Neither unsupported nor failed guest cases say what works on Mali G31. The selected suite is not Khronos device conformance or physical timing. The device must run the same source-built binary and case list with its actual Vulkan driver in a future owner trial.
