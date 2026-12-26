# Launcher BSS inventory (experimental host/guest measurement)

This is an ordinary positive 10,000-game placeholder catalog. No game runs,
no physical card or device, and no product code changes. Link the later and
early menu with the ordinary `tools/look/build.sh` flags plus a linker map.
Trace successful accesses to named later BSS in the corresponding statically
linked ARM64 film adapter, using the existing theme matrix's card and film
helpers. Early firmware is linked-only since storage has not been handed off
yet. Compare control and traced raw film hashes, count and observed state
before attributing the bytes. Never infer a physical resident set or that
unaccessed capacity can safely disappear.

## Reproduce

Use a host C compiler, Clang/LLD with an AArch64 Linux sysroot and GCC
toolchain, ARM64 nm, and QEMU user mode with plugin support (tested QEMU
10.0.13). The QEMU header and GLib include paths must match your build.
All output goes into a fresh scratch directory outside the checkout.
Set paths for your own toolchain; the binaries are not part of birdOS.

```sh
cc -shared -fPIC -O2 -Wall -Wextra -Werror \
  -I"$QEMU_SRC/include/qemu" $(pkg-config --cflags glib-2.0) \
  tools/cloud/launcher-bss-touch.c -o "$SCRATCH/launcher-bss-touch.so"

python3 tools/cloud/theme-bss-touch.py "$REPO" "$SCRATCH/bss-look" xmbird albatross \
  --expect-head "$(git -C "$REPO" rev-parse HEAD)" \
  --clang "$CLANG" --nm "$ARM64_NM" --qemu "$QEMU_AARCH64" \
  --plugin "$SCRATCH/launcher-bss-touch.so" --sysroot "$ARM64_SYSROOT" \
  --gcc-toolchain "$ARM64_GCC_TOOLCHAIN"
```

Give multiple look names for a bounded batch; no names measures the
whole inventory. Every completed row atomically replaces `results.json`.
Run the smoke source `launcher-bss-touch-smoke.c` as an ARM64 static
non-PIE binary, with a seven-byte regular input file and symbol addresses
from `nm -S`. The plugin arguments are `lo=<bytes address>,hi=<address+128>,
begin=<touch_begin PC>,end=<touch_end PC>,out=<scratch bitmap>`. The 32-byte
result contains two little-endian 128-bit bitsets: read bits 1 and 16..22,
write bits 0..2 and 16..22, including I/O. Require the complete marker.

The trace includes actual guest reads/writes in the bounded BSS interval and
successful byte-counted syscalls (read/write/pread/pwrite/getdents/readlink/
getrandom). It reports counts for other syscalls, including ones with
arguments inside the monitored range. Those are not guessed at; unmodeled
kernel effects, unmatched or ambiguous hosted symbols, alias/padding, artwork
not exercised on this route and early-only work remain coverage gaps.
No guest memory contents are recorded, only membership bits. A named symbol
matches only by unique name and exact size; linked bytes and touched bytes
are separate columns. Artbook is a plain fallback without its external pack.
Wheelbird remains owner review; Plumage needs its unavailable pack.
