# PlayStation source-built workload (host, verified)

This NN row fills the previous PS1 original artifact gap without
retrieving the mixed ps1-tests release. The selected author example is
[spicyjpeg's spinning cube](https://github.com/spicyjpeg/ps1-bare-metal/blob/8acb8d09e98b216e9a2e8d78d390f5c2da16b9a9/src/08_spinningCube/main.c)
from the [exact source commit](https://github.com/spicyjpeg/ps1-bare-metal/tree/8acb8d09e98b216e9a2e8d78d390f5c2da16b9a9).
It uses six colored procedural quad faces, GTE projection and rotation,
backface culling, ordering tables, DMA-chain submission and double
buffering. The scene advances each loop, needs no controller input and
has no external texture, soundtrack, sample, proprietary SDK or BIOS
payload. The author's example is built from the same source without
changes.

## Exact inputs and build

* The original program, author build scripts and support code use the
  [MIT license](https://github.com/spicyjpeg/ps1-bare-metal/blob/8acb8d09e98b216e9a2e8d78d390f5c2da16b9a9/LICENSE),
  allowing use, modification and distribution with attribution/notice.
  The included [Marco Paland printf](https://github.com/spicyjpeg/ps1-bare-metal/blob/8acb8d09e98b216e9a2e8d78d390f5c2da16b9a9/src/vendor/printf.c)
  is MIT; [arith64](https://github.com/spicyjpeg/ps1-bare-metal/blob/8acb8d09e98b216e9a2e8d78d390f5c2da16b9a9/src/vendor/arith64.c)
  is explicitly public domain under The Unlicense. Retain their notices
  if redistributing. The author's documented graphics target is
  example08_spinningCube. No other example, external asset or audio
  sample was fetched.
* [source.sha256](source.sha256) locks 35 exact source/header/license and
  author build-tool files, all from the immutable author commit. Both
  build directories use copies of precisely these files. Each was
  independently checked against the Git blob SHA from the author tree,
  then SHA-256. [CMakeLists.txt](https://github.com/spicyjpeg/ps1-bare-metal/blob/8acb8d09e98b216e9a2e8d78d390f5c2da16b9a9/CMakeLists.txt)
  supplies the actual static support-library inventory;
  [setup.cmake](https://github.com/spicyjpeg/ps1-bare-metal/blob/8acb8d09e98b216e9a2e8d78d390f5c2da16b9a9/cmake/setup.cmake)
  supplies the flags and linker script. The shell builder expresses the
  author's release target directly without building other examples or
  acquiring unrelated assets. It uses explicit no-PIE flags for the
  Debian toolchain and the unchanged author
  [ELF conversion script](https://github.com/spicyjpeg/ps1-bare-metal/blob/8acb8d09e98b216e9a2e8d78d390f5c2da16b9a9/tools/convertExecutable.py)
  for standard PS-X EXE packaging. No authored C or assembly is changed.
* Six compiler/toolchain package filenames and SHA-256 are locked in
  [toolchain.tsv](toolchain.tsv), from the signed Debian Trixie package
  index snapshot dated 2026-12-21: GCC/G++ 14.2.0-13cross1 and GNU
  Binutils 2.44-3cross1+nmu1+b1, native x86-64 tools targeting MIPS
  little-endian. GCC is GPL-3.0-or-later with its documented runtime
  library exception; binutils is GPL-3.0-or-later, as stated in the
  packages' extracted copyright files. See
  [GCC licensing](https://gcc.gnu.org/onlinedocs/libstdc++/manual/license.html)
  and [GNU binutils](https://www.gnu.org/software/binutils/). Packages
  are extracted without root, Docker, or any system installation.
  Host runtime was Debian GLIBC 2.41-12+deb13u6.
* All six packages were actually downloaded and verified by the script.
  The ordinary immutable author raw source URL returned HTTP 503 even
  for the LICENSE probe. The exact source files were independently
  acquired via GitHub's supported contents service, verified by Git
  blob and SHA-256, and placed in the isolated source cache. Raw source
  availability remains network-dependent. The script fails closed on
  unavailable or differing bytes; if needed, place those exact original
  files under OUT/cache/source (relative paths from the lock) and run
  it to verify and build. Never substitute a source variant.

Run from the repository:

```sh
bash tools/cloud/emulator-workload-builds/ps1/build.sh /tmp/bird-ps1-build
```

Choose a fresh outside-checkout work directory, optionally populated
with the previously verified cache. Two independent directories build
the full support library and selected example from source. Their
unmodified author-produced `example08_spinningCube.psexe` files are
byte-identical, both **6,144 bytes**, SHA-256
`5980b72fa172b832e121eb917017c8fd6ac733431159f2270543923258923948`.
The expected checksum is locked in [output.sha256](output.sha256).
The final checksum-enforcing entry point was also repeated from a clean
work directory and independently extracted copy of the locked toolchain:
both additional builds and the executable alias match these same bytes.
The builder creates a byte-exact standard `spinningCube.exe` alias
for the emulator's supported executable suffix. This is not a rebased,
patched, or specially loaded executable. The original header starts
with PS-X EXE, entry 0x8001094c, load address 0x80010000, payload 4096
bytes, and the author's standard stack field zero. The toolchain
initially required its extracted binutils library directory in the
loader's path; that is now set explicitly. Both final links reported
the expected console executable load-segment RWX and discarded build-ID
note warnings; the target is an original bare-metal console program,
not an operating-system executable.

## Actual two cold replays

The exact existing birdOS cores.lock source archive of
[PCSX ReARMed at 228c14e10e9a8fae0ead8adf30daad2cdd8655b9](https://github.com/libretro/pcsx_rearmed/tree/228c14e10e9a8fae0ead8adf30daad2cdd8655b9),
archive SHA-256
`0530dc5772466c31900a5bb8b412b67f82a01d8cbf771e07fe25d5799c161f0a`,
was built unmodified with Makefile.libretro platform=unix,
GIT_VERSION=228c14e10e. Native x86-64 library SHA-256
`0305754419221f8b170af7814b352ea891015a032880d8f0defad6996809156e`.
No external BIOS or firmware was supplied; the default HLE path
accepted the ordinary executable. This is not the birdOS product
variant or a canonical fidelity comparison.

Using the approved existing video-only observation path
(review commit 448a3b35f106296ddd1beb6abef9efe7742e4bea) with no controller
input, the two 4,200-frame cold processes produced byte-identical
picture and PCM traces. The initial 120-frame witness also visibly
displayed a colored rotating cube on the gray background, with the
actual last RGB picture SHA-256
`fd3466531df7dac1d6c8e5d7abb7d9331c2e2552a8d214cc3f9b73a552c78dfb`.

| Metric | Result |
| --- | --- |
| Native picture | 320 x 240 RGB565 |
| Changed transitions / 4,199 | 4,198 |
| Distinct pictures | 1,025 |
| Settled changed transitions / 3,899 | 3,899 |
| Settled distinct pictures | 1,024 |
| Longest settled gap between changes | 1 frame |
| Nonzero PCM intervals / 4,200 | 0 |
| Shortest exact settled picture recurrence | 1,024 emulated frames, about 17.07 nominal 60 Hz seconds |
| Verified animated interval | Frame 301 through 4,200, nominally about 5 to 70 seconds |
| Both full trace JSON SHA-256 | `45504ffff65ed3f2facc11354b79ac0ffa7c6df30163513931ec06ebbeb4555c` |

The exact period was established by comparing the entire settled
sequence at each offset 1 through 1,400, not just one repeated frame.
This is a deterministic host workload witness. The actual birdOS
integrated core and RG34XX-SP timing, graphics, power and performance
remain separate, as does the product BIOS policy. No claim of overall
PlayStation accuracy or heavy real-game load is made. All binaries,
archives and captured traces remain disposable and outside the repo.
