# Ordinary graphics API diagnostic — host

This original 8×8 RGBA8 scene uses two public adapters (EGL/OpenGL ES and
Vulkan 1.0); neither depends on birdOS graphics code. A full-frame triangle,
constant fragment colour and scissor isolate a 2×2 red region in otherwise
black pixels. Three depth-tested paints in another quadrant have window
depths 3/4, 1/4 and 1/2, so the middle, green paint remains. Red at alpha
1/2 over opaque blue produces (127.5, 0, 127.5, 255). Two-by-two RGBA
texels are red, green, blue, white; nearest at their centres yields those
exact colours, linear at the centre of all four yields (127.5, 127.5,
127.5, 255). No sRGB or multisampling. The destination is an offscreen
colour-attachment texture/image; GL reads pixels directly and Vulkan
copies the image to host-visible memory.

The literal eight-row oracle in `check.py` specifies every pixel
independently of either adapter, admitting the two neighbouring integers
only where the calculated result is a half-integer. Logical row zero is
the first row of the backend's readback (not a physical screen position).
The two cold runs per backend are checked separately. The digest is useful
replay evidence, not the oracle.

## Running

From the repository root:

```sh
LIBGL_ALWAYS_SOFTWARE=1 python3 -B kernel/rocknix/tests/test-conformance-graphics-gles.py
python3 -B kernel/rocknix/tests/test-conformance-graphics-vulkan.py
```

GL needs ordinary EGL and GLES runtime libraries. Its default EGL platform
is surfaceless; an alternate matched backend can set EGL_PLATFORM.
Vulkan needs a C11 C compiler, Khronos Vulkan headers, glslangValidator,
Vulkan loader and a graphics-capable ICD. The caller may point
BIRD_GRAPHICS_VULKAN_INCLUDE at the SDK include directory and set
GLSLANG_VALIDATOR and standard Vulkan loader environment variables to
explicitly select a reviewed toolchain/backend. No implicit package or
shader download. No display server or physical device needed for Mesa
software rendering. Unavailable facility exits 77; scene/compile errors
after prerequisites fail the test.

The independent specification sources are
[OpenGL ES 2.0.25 specification](https://registry.khronos.org/OpenGL/specs/es/2.0/es_full_spec_2.0.pdf)
(fragment tests, blending, texturing, framebuffer and readpixels),
[Vulkan fragment operations](https://docs.vulkan.org/spec/latest/chapters/fragops.html),
[sampling](https://docs.vulkan.org/spec/latest/chapters/textures.html),
and [image copies](https://docs.vulkan.org/spec/latest/chapters/copies.html).

## Cloud replay evidence

On this Linux host, EGL Mesa llvmpipe (Mesa 25.0.7-2+deb13u1,
LLVM 19.1.7, exposed ES 3.2 implementing the ES2 API used here) and
Mesa Vulkan lavapipe (reports llvmpipe, LLVM 19.1.7) each rendered
the same 256-byte image:
`8acac6a097a1bcb44b0dc84f659ed57d347ea0c7586df81f1df0a98e73f90c31`.

The Vulkan SDK headers were the existing Khronos Vulkan-Headers checkout
[b32b336a4e540ca06c830c48deee337b6f5bca20](https://github.com/KhronosGroup/Vulkan-Headers/tree/b32b336a4e540ca06c830c48deee337b6f5bca20);
the resident glslangValidator printed 15.2.0 and the compiler compiled
with warnings as errors. Without an ICD, the loader explicitly returned
77. The actual software replay used a disposable rootless extraction of
[Debian mesa-vulkan-drivers 25.0.7-2+deb13u1 amd64](https://deb.debian.org/debian/pool/main/m/mesa/mesa-vulkan-drivers_25.0.7-2+deb13u1_amd64.deb),
SHA-256 `caf2f7d296b7522efe74e40a74bce762a3ce84c33b53b5e54e1248ac2e0a13a5`,
matched to the November 21 2026 Debian stable signed index (InRelease
verified with the Debian archive keyring, its amd64 Packages.xz hash
`be3d7d96a040eda0505c1808cccc67f183bbc05dff0842c50f88e6c396557412`
checked). The library directory was supplied in LD_LIBRARY_PATH and
the extracted lvp_icd.json in VK_DRIVER_FILES. No third-party file or
compiled shader is in Git.

This is a narrow cloud software diagnostic, not Vulkan CTS, PanVK or Mali-G31
conformance, a physical panel/readout check, or a latency/energy measurement.
The initial scene alone checks ordinary draws, not second-pass sampling.
Neither scene checks all formats, advanced filtering, presentation, driver
performance, or a hardware renderer's correctness. Run the same oracle against a matching
handheld backend later; keep its observed results separate.

## GLES and Vulkan second-pass render-target sampling — host

`LIBGL_ALWAYS_SOFTWARE=1 python3 -B kernel/rocknix/tests/test-conformance-graphics-gles-second-pass.py`
uses the same original scene as pass one. Without a readback or intermediate
CPU copy, a full-frame pass samples the first colour attachment through
nearest filtering into a distinct RGBA8 attachment. For each destination
pixel centre (x + 1/2, y + 1/2), the shader's texture coordinate is
(1 - (x + 1/2)/8, 1 - (y + 1/2)/8), so the selected source texel is
(7 - x, 7 - y). A final one-pixel draw uses linear filtering to average the
two black and two red source texels around (1/8, 2/8), giving
(127.5, 0, 0, 255); no other pixel changes. The literal second raster in
`check.py` specifies this 180-degree rotation and the one replacement,
without deriving it from backend output. The expected channel values
retain the existing half-integer rounding rule.

Two cold Mesa llvmpipe runs (Mesa 25.0.7-2+deb13u1, LLVM 19.1.7;
ES 3.2 implementing the ES2 API) passed all 128 output-pixel checks
with SHA-256
`1c6038c4cafc172481dcd659efd9964543a4bad2faf822228b7cc685b715a6ba`.
The original GLES diagnostic still passed with its unchanged digest.
The Vulkan counterpart,
`python3 -B kernel/rocknix/tests/test-conformance-graphics-vulkan-second-pass.py`,
uses the same pixel oracle: the first colour attachment transitions from
colour-write to shader-read with a pipeline barrier, then the second
render pass samples it using nearest and linear samplers. Separate
colour and depth attachments are used for the two framebuffers. The
second colour attachment alone is copied to host memory. Two cold
lavapipe runs using the same pinned SDK and verified Debian Mesa driver
above passed all 128 checks with the same second-pass digest. The
original Vulkan diagnostic also passed with its unchanged digest.

This adds an ordinary multi-pass dependency and render-target filtering
check, not a driver timing or physical graphics result. The physical
Mali backend remains unverified.
