# J2ME and ONScripter input/audio diagnostics (host only)

Original content, GPL-2.0-or-later: `j2me-ons-BirdDiag.java` and
`j2me-ons-generate.py`. No commercial ROM, firmware, game data, artwork,
font import, or recording. The JAR contains only two diagnostic classes
and the manifest (Java class-file version 52). Locally generated API
signatures used for compilation are not in the JAR. The ONS script and
its two BMPs, isolated 440 Hz WAV pulse, and minimal geometric TTF are
generated locally. The TTF is needed because upstream initializes
`default.ttf` even when the script draws no text. All six original files
matched byte for byte across two generations using the same tool versions;
the ONS runtime's separate generated `envdata` is not an input.

## Generate and run

```sh
# Requires JDK 8-compatible javac and fontTools for ONS.
python3 tools/cloud/core-tests/j2me-ons-generate.py /tmp/bird-diag
# Alternatively, a local Eclipse compiler JAR and Java runtime:
python3 tools/cloud/core-tests/j2me-ons-generate.py /tmp/bird-diag-2 --ecj /path/to/ecj.jar
```

The host verification used Java 21.0.13.1, ECJ 3.40.0 (Maven Central
SHA256 `05cc22a24e7982970f63a405fc6c820bc80b806f27f3c5a6236fc475f8f7152b`),
Python 3.12.16 and fontTools 4.61.1. The C/C++ builds used GCC 14.2.0 and
CMake 3.31.6. Neither diagnostic needs an external BIOS.

Host core sources and exact build inputs:

- `https://github.com/lucinhu/nano_j2me` at
  `da36de8175b6d7fad464f6e8c7b29f2d1fd728dd`. CMake Release,
  `-DNJ_BUILD_TESTS=OFF -DNJ_GENERATE_FIXTURES=OFF
  -DNJ_FIXTURES_FETCH_GAMES=OFF -DNJ_BUILD_CLI=OFF
  -DNJ_BUILD_SDL2=OFF -DNJ_BUILD_LIBRETRO=ON`.
  Linked direct dependencies: libm, libcurl, libc. Upstream default
  `NJ_BUILD_POSIX_NETWORK=ON` acquired the libcurl dependency; the
  MIDlet performs no network operation. A narrower build with
  `-DNJ_BUILD_POSIX_NETWORK=OFF` is possible by source inspection,
  but this result does not attest to that build.
- `https://github.com/iyzsong/onscripter-libretro` at
  `ec4ff1842d498faaa844d570becf561d088deea0`. Its documented
  `update-deps.sh` followed by CMake Release builds from the upstream
  source dependency archive `libretro-onscripter-deps-20240118.tar.xz`
  (SHA256 `09269ef2262c00d479ac602cb73820081a69d38e2145337c74d23775efde20f2`)
  and libretro-common submodule `7edbfaf17baffa1b8a00231762aa7ead809711b5`.
  The dependency sources cover ONS 20230825, SDL/SDL mixer/image/TTF,
  FreeType, libogg/libvorbis, libmad, bzip2. Linked direct dependencies:
  libstdc++, libm, libgcc_s, libc.

Run the ordinary entry point and the paired control/A-only probe:

```sh
python3 tools/cloud/core-try.py J2ME_SO /tmp/bird-diag/birddiag.jar /tmp/j2me.png 600
python3 tools/cloud/core-tests/probe.py J2ME_SO /tmp/bird-diag/birddiag.jar --frames 600 --press-frame 240 --hold-frames 8 --frame-delay 0.01 --var nano_j2me_font=builtin --no-press
python3 tools/cloud/core-tests/probe.py J2ME_SO /tmp/bird-diag/birddiag.jar --frames 600 --press-frame 240 --hold-frames 8 --frame-delay 0.01 --var nano_j2me_font=builtin

# Use separate fresh generated directories for ONS runs; it writes envdata.
python3 tools/cloud/core-try.py ONS_SO /tmp/bird-diag/ons/0.txt /tmp/ons.png 600
# Start with fresh independent content for each matched run.
python3 tools/cloud/core-tests/j2me-ons-generate.py /tmp/bird-ons-control --only ons
python3 tools/cloud/core-tests/j2me-ons-generate.py /tmp/bird-ons-press --only ons
python3 tools/cloud/core-tests/probe.py ONS_SO /tmp/bird-ons-control/ons/0.txt --frames 600 --press-frame 240 --hold-frames 8 --frame-delay 0.01 --report-before-unload --no-press
python3 tools/cloud/core-tests/probe.py ONS_SO /tmp/bird-ons-press/ons/0.txt --frames 600 --press-frame 240 --hold-frames 8 --frame-delay 0.01 --report-before-unload
```

Replace `J2ME_SO` and `ONS_SO` with absolute paths. Each test has only
one input (RetroPad A); no Start, B, keyboard or pointer action. J2ME
default maps A to FIRE, ONS to SDLK_RETURN. J2ME uses an explicit core
option to keep host-installed fonts out of the matched test.

## Observed host results

| Core | Control final | A-only before/final | A-only post-press nonzero PCM frames | Peak |
| --- | --- | --- | ---: | ---: |
| nano_j2me | same before/after | ff5d0d12… / fb74954b… | 15,433 | 4200 |
| ONScripter | same before/after | 13216fef… / 3dee2bf9… | 15,424 | 8000 |

Both controls and both pressed runs had zero nonzero pre-press PCM
frames; controls remained silent. Each pressed test read A eight times.
J2ME changed frames at index 243, after the input at 240. ONS changed at
249, following the input release. These are host frontend frame indices
with explicit 10 ms pacing, not latency measurements or guaranteed
timings. J2ME returned from teardown. ONS exits the host process when the
core's SDL_QUIT unload runs, so the probe captures its result *before*
unload and does not verify teardown.

The ordinary unpaced `core-try.py` loaded J2ME, sampled four colors and
reported first sound at frame 371; it loaded ONS but returned before the
worker had a video surface (no callbacks in that run). That is why ONS
requires explicitly paced evidence. ONS logs six missing optional cursor
BMP names, but draws the authored backgrounds and responds to Return.

No claims about wider title compatibility, complete state/save support,
handheld performance, or device validation. Generated artifacts are
disposable; keep only these sources and evidence.
