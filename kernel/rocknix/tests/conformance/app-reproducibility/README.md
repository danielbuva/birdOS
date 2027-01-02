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
