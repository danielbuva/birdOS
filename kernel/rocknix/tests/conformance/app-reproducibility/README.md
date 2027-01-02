# CF1 — package recipe repeatability

Host/build evidence only; no installed image or device result. The gate calls
ordinary existing `apps/<app>/build.sh` with distinct source and output paths,
source mtimes and SOURCE_DATE_EPOCH values (2000 and 2020), then compares the
complete regular-file inventory, mode and bytes. It reports the first differing
byte, not a normalized hash; file timestamps themselves are not compared.

Run from the repository with a working AArch64 GCC for glibc 2.41 or older:

```sh
python3 -B kernel/rocknix/tests/test-conformance-app-reproducibility.py --compiler /path/to/aarch64-linux-gnu-gcc
```

Use `--app calculator` (repeatable option) for a subset. Missing compiler is
an explicit facility skip (77); a failed recipe or differing file fails the
check. Only temporary copies are built, and removed after comparisons.

## Observed 2027-01-02, cloud host

Debian AArch64 GCC 14.2.0-19, rootless cross sysroot and GCC runtime from the
existing signed Debian toolkit. All six pairs of recipe outputs matched:

| App | Files | Total package bytes | Program bytes |
|---|---:|---:|---:|
| Calculator | 3 | 87,528 | 68,200 |
| Picture | 3 | 87,672 | 68,344 |
| Battery | 3 | 87,704 | 68,376 |
| Shortcuts | 3 | 87,600 | 68,272 |
| Clock | 4 | 751,384 | 134,072 + 597,984 |
| Playtime | 3 | 814,104 | 794,776 |

Clock’s wait helper and Playtime use the supplied compiler’s static glibc,
not the optional production musl toolchain.

The initially available compiler wrapper could compile but not link; locating
its existing GCC runtime and using the sysroot root (not its multiarch library
subfolder) resolved the standard linker scripts without changing build inputs.
No recipe changes or output normalization were needed. This is not a comparison
of independently acquired complete toolchains; packed data, remaining apps,
full SYSTEM construction, and device execution are separate gates.

## CF1c: Files and Radio

The actual Files recipe builds five files (1,048,928 bytes; program
991,400 bytes and generated tables.json 13,838 bytes) with the supplied
static AArch64 glibc compiler; both folders match byte-for-byte. It only
invokes the file-routing table generator. No real card data is accessed.

Radio initially differed at **byte 640** (zero-based) in both clean
builds. `strings` isolated an absolute host source path from qrcodegen's
assertion `__FILE__` text; the ELF build ID also differed. The recipe
now uses a canonical source root and `-ffile-prefix-map` to give source
paths a stable diagnostic identity. Assertions, code sources, feature
selection and runtime logic are unchanged; no stripping/normalizing of
comparison output. Both Radio packages now match: 3 files, 153,632 bytes;
program 134,304 bytes, unchanged from original size. Offline native
Radio/TV panels (14, English 640×480) completed with unchanged simulated
home/source. TV had the same path drift and remains separate.

## CF1d: TV

TV initially differed at the same zero-based byte 640, and the same
qrcodegen absolute path in assertion text was the only substantive string
difference in the two stripped programs. The TV recipe uses a canonical
root and the same `-ffile-prefix-map` as Radio. Both independent package
builds now match, 3 files and 155,928 bytes total; program 136,600 bytes
(unchanged size). Build ID is naturally deterministic after the path fix;
no output normalization. Nine app recipes now have repeat witnesses.

## CF1e / CF2b: Terminal package and Spleen-generated font

Opt-in independent-source repeat using Terminal's declared libvterm v0.3.3
(commit `9d6d2112335080312ef8c36667fa717ded4f7daf`) and Spleen 2.2.0
(commit `0493c34e22791824767c618fed42c434b477662c`). Use their exact extracted
source directories under a disposable input folder. The check pins the 24
actual source files consumed by this recipe (libvterm `src/`, `include/`,
`tbl2inc_c.pl`, license, Spleen 8x16 and 12x24 BDFs and license): sorted relative
UTF-8 path + NUL + SHA256 digest, aggregate
`28a3d6e7752fb99b1c91f73aa46a6ef67ae7ab531e45df9e8f983b3be19c5e9a`.
The original cloud extraction had been obtained from the pinned public source;
no network acquisition, no terminal execution or shell access in this run.

```
python3 -B kernel/rocknix/tests/test-conformance-app-reproducibility.py --compiler /path/to/aarch64-linux-gnu-gcc --app terminal --terminal-inputs /path/to/pinned-extracted-source
```

Jan 2 2027 AArch64 GCC14.2.0-19: two true independent package builds
matched all five output files (221,931 bytes; executable 200,192), plus
independently generated font.h 147,343 bytes,
SHA-256 `c8e2159cec60080b28dbf9003d5bebadd9da7199d4332832ee9e4c962b4990c2`.
All file modes and bytes identical; no first differing byte. The retained
source hash is checked before any build. Missing or different explicitly
pinned inputs skip77. No recipe change or output normalization needed;
Current measured scope is ten app build recipes and one additional standalone
font generator, not a reproducible full SYSTEM. No physical or shell activity.

## Cumulative scope, Jan 2

Sixteen actual standalone recipes have now been independently rebuilt:
Calculator, Picture, Battery, Shortcuts, Clock, Playtime, Files, Radio,
TV, Terminal, Photos, Screen Colors, Free Games, File Transfer,
Achievements, and Warbler Deck. Each individual witness lists its compiler
and exact input/output constraints; these are independent build roots, not
independent toolchain provenance or a complete SYSTEM build.

Additional witnesses: [Photos](../photos-package-reproducibility/README.md),
[Screen Colors](../screen-package-reproducibility/README.md),
[Free Games](../games-package-reproducibility/README.md),
[File Transfer](../file-transfer-package-reproducibility/README.md),
[Achievements](../achievements-package-reproducibility/README.md),
and [Warbler Deck](../warbler-deck-package-reproducibility/README.md).
The path fixes preserve assertion metadata and are build-only; no music,
game, service, account or hardware operations.

Remaining independent work held in this cloud environment: Guide lacks
its pinned MuPDF source; Scraper lacks its pinned mbedtls/curl/certifi
inputs, musl build environment and prepared picture index; Notes is an
integrated rather than a standalone recipe. Browser/Moonlight external
build inputs and Patches' pinned database were not established.
Backup/save-restore, external services, emulator/driver build owners,
startup and updater are outside this lane. No substitute inputs or new
release workflow are used merely to claim success.
