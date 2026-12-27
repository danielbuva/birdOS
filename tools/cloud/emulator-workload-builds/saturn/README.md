# Saturn: Yaul VDP2 zooming (analysis, held)

Israel Jacquez and shazz's original silent
[VDP2 zooming example](https://github.com/yaul-org/libyaul-examples/blob/48ac623f5a6d71dfdf0ba37dd497e2985b16a35d/vdp2-zooming/vdp2-zooming.c)
is a narrow scrolling-background workload candidate. The exact
source revision is
`48ac623f5a6d71dfdf0ba37dd497e2985b16a35d`.
The source header references the repository
[MIT license](https://github.com/yaul-org/libyaul-examples/blob/48ac623f5a6d71dfdf0ba37dd497e2985b16a35d/LICENSE),
which permits use, modification, and redistribution with its
copyright and permission notice retained.

The original generates sixteen solid-color character tiles in
video memory, a sixteen-color palette, page maps via SCU DMA,
and an NBG1 four-plane cell-format screen. After initialization,
the loop scrolls in both directions by 16 pixels each iteration
and oscillates the reduction factor in fixed steps of 0.125,
synchronizing the picture after each register update. There is no
controller polling in this example, no audio or sampled music
path, and no source-image files. The scene uses fixed starting
values. Its actual frame recurrence and active interval have not
been measured. It is a 2D VDP2 workload, not a broad CPU or 3D
performance benchmark.

The [original Makefile](https://github.com/yaul-org/libyaul-examples/blob/48ac623f5a6d71dfdf0ba37dd497e2985b16a35d/vdp2-zooming/Makefile)
has empty BUILTIN_ASSETS and a single C source. It uses Yaul's
standard ISO/CUE packaging rules. The three author files in
[source.sha256](source.sha256) were independently verified
against their exact Git blob SHA and SHA-256.

| File | Git blob SHA |
| --- | --- |
| vdp2-zooming/vdp2-zooming.c | 1bfd5680e7088648266e3e318d350c1ec61bdc1d |
| vdp2-zooming/Makefile | e37f3066d3135b11d7543ec540171366a5c11028 |
| LICENSE | 9887760c8c27787608f0dff39460548ee96edaea |

## Bounded construction attempt

The example needs a standard sh2eb-elf-compatible compiler and
the independent open-source [Yaul SDK](https://github.com/yaul-org/libyaul/tree/e509124d99ac36bda2ea4149b817cecd19068277),
not historical proprietary Sega SDK libraries. The inspected
Yaul SDK revision `e509124d99ac36bda2ea4149b817cecd19068277`
has [MIT license](https://github.com/yaul-org/libyaul/blob/e509124d99ac36bda2ea4149b817cecd19068277/LICENSE)
Git blob 8977ce334308e9278891d4feedc9dea22e65076c,
SHA-256
`9db907067e45bc051dee507d262af7f48353b73466310ab546c6511ce40b12d7`.
The [SDK README](https://github.com/yaul-org/libyaul/blob/e509124d99ac36bda2ea4149b817cecd19068277/README.md)
describes the toolchain and SDK installation; its exact Git blob
5116322b717af5818d7ded21b2084bc69358c11d, SHA-256
`079ac30b02e9980dd35a95e62068ed9b859cd0bbe4b600fb42b4745723c9c9bf`
were verified. These are source and license identities, not a
claim that the complete SDK library/toolchain input graph was built.

The actual VM had no sh2eb-elf-gcc, sh2-elf-gcc, sh-elf-gcc,
Yabause, Mednafen, Kronos, Docker or Podman on PATH. YAUL_INSTALL_ROOT
was unset and the ordinary SDK locations were missing. One
metadata-only HTTPS request to
`https://packages.yaul.org/linux/x86_64/` returned HTTP 503,
without a package download. The pinned SDK instructions provide
Arch packages over HTTP with optional signatures and trust-all
configuration, but direct Debian users to building from source.
No insecure fallback or relaxed package verification was used.
The separate [SH2 GCC project release listing](https://github.com/kentosama/sh2-elf-gcc/releases)
exposed no release packages. A verified standard compiler and
SDK were therefore not established within the bounded cloud
attempt. No historical Sega library, copyright-uncleared
example archive, or proprietary BIOS was acquired.

| Field | Result |
| --- | --- |
| Source | Original MIT candidate, Makefile and license verified. |
| Rootless compiler/SDK | Not established, package host returned HTTP 503. |
| Two builds/bytes | Not measured. |
| Native emulator/version tested | None; no executable or disc produced. |
| No-input cold match | Not established. |
| Actual scene period | Unmeasured. |
| 60-second busy interval | Not measured. |

A future attempt requires trusted pinned standalone SH-2 tooling,
the independent Yaul library and ordinary disc packaging with
its exact clean input inventory, followed by two builds and real
no-input playback. No core or device claim is made.
