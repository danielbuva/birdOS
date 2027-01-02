# Achievements standalone application package (CF1)

**Host, verified:** actual `apps/achievements/build.sh` built the
standalone application twice from separately copied app sources
and upstream trees, with source mtimes and SOURCE_DATE_EPOCH
946684800 / 1577836800. Two more full builds through the existing
extended gate repeated the result. The emulator integration
subdirectory was not copied or compiled. No executable or online
helper was run, account signed in, game/content accessed, or
device/network operation performed.

Shared cloud toolchain: Debian Clang 19.1.7 AArch64 / LLD with
the existing cross glibc sysroot and curl 8.14.1 headers/library.
The wrapper disables build IDs. The linked binary declares
libcurl.so.4, libm.so.6 and libc.so.6. Local curl library
SHA256: `98c0caeb9ff368f8ecc9223f1f22a922d2fd28c2326969d38eaba85316850b16`.
This establishes repeatability with a shared toolchain, not
identical bytes across toolchain versions.

The local upstream extracted source trees were already available.
Their exact tree hashes (sorted relative path, NUL, raw SHA256
of each file) are checked in the test:

| Extracted tree | Regular files | SHA256 |
| --- | ---: | --- |
| rcheevos (with repository patch) | 117 | accbe7ccacaa7ba5c9adbc1840b468034afaad07593685c7f05dda24c3cb4f3d |
| chdr | 131 | 7c77d918e018c0c1fe4ffd34b90586c50a8005b3bb37b49ac5be04e6cd0ac270 |

The repository's upstream lock and patch file hashes are also
checked. The local rcheevos patch passed a reverse dry-run,
confirming it is already applied. Original source archive bytes
were not present for re-verification here; the extracted-tree
hashes are not archive checksums.

All ten package files, mode bits and 362,525 bytes match exactly;
there is no differing byte. No production correction.

| Installed output | Bytes | Mode | SHA256 |
| --- | ---: | --- | --- |
| bin/achievements | 338,152 | 755 | 7abb04fe0e05d367585c80072ab715b8fd3c7692247f221c3b17569df036f66d |
| bin/achievements-online | 147 | 755 | 2195dd3ef07b4a858628c813077808d1009ed4e499f3ce26eabe6391b8e22fa0 |
| app.tsv | 284 | 644 | 66001d8c1b0a9073026e1ee591a1642a82c4c73eddd52cea9465e2c1a64dd423 |

Seven license notice files also match exactly, mode 0644.

Replay with the prepared local source directory and a cross
compiler wrapper exposing the curl development inputs:

```sh
python3 kernel/rocknix/tests/test-conformance-app-reproducibility.py --app achievements \
  --achievements-inputs /path/to/patched-rcheevos-and-chdr \
  --compiler /path/to/arm64-cc
```

**Held:** Scraper requires pinned mbedtls, curl and certifi sources,
a musl cross toolchain and prepared picture-index input. These
were unavailable in the cloud workspace; no network acquisition
or picture-index fetch was attempted. No runtime Achievements or
Scraper behavior, service or hardware validation claimed.
