# File Transfer helper package (CF1)

**Host, verified:** actual `apps/file-transfer/build.sh` built its
static AArch64 helper and generated embedded browser page twice from
independent copied source roots, with input mtimes and
SOURCE_DATE_EPOCH 946684800 / 1577836800. GCC 14.2.0 cross compiler,
glibc sysroot and the recipe's existing Python generator. Only
source and public project metadata were inputs. No network request,
service startup, device, card or actual user data was involved.
The helper and embedded page were never executed.

Both unmodified 1,075,720-byte executables differed at zero-based
offset 472. Their absolute qrcodegen.c assertion path differs
between the independent source roots, and the GNU build ID differs.
Both notices and generated page are identical. The one-line recipe
correction applies `-ffile-prefix-map` to the checkout path. This
keeps the assertion checks and makes their diagnostic path relative
(`./apps/kit/qrcodegen.c`). No helper logic, network behavior or
security code was changed.

The complete corrected recipe pair through the existing extended
gate passes all names, mode bits and package bytes exactly. Both
embedded page generators report 20,388 compressed payload bytes;
the generated 73,827-byte C header is compared separately and not
installed. There is no differing byte.

| Output | Bytes | Mode | SHA256 |
| --- | ---: | --- | --- |
| bin/transfer | 1,075,720 | 755 | da9d9bb8cd8afbc7f41bfa0faa5222bf45d3f1c8fb4f90cb71eb2df27f64160a |
| LICENSES/GPL-2.0 | 18,092 | 644 | 8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643 |
| LICENSES/qrcodegen-MIT | 1,236 | 644 | adf9fc352901c471b16017816d79d509299fd402488964781b01563478ee3834 |
| Generated page header | 73,827 | 644 | 1464d8be3feaed50b082a1d41cbb8f50bb66b0d1145e9f0929b80796eb43dc31 |

Installed package: 1,095,048 bytes across three regular files.
Combined gate comparison: 1,168,875 bytes across three package
files and one generated header.

Replay with a complete static-capable AArch64 cross toolchain:

```sh
python3 kernel/rocknix/tests/test-conformance-app-reproducibility.py --app file-transfer --compiler /path/to/arm64-cc
```

This is a build-only package reproducibility check, not network,
service, transfer, browser security or device validation.
