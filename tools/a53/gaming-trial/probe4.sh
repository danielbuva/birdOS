#!/bin/bash
# Host. probe4.sh OUT.so   Builds probe4.c for the unit with only clang and lld: the two libraries it needs are stood in for by empty ones with their names.
set -e; cd "$(dirname "$0")"; out=$1; L=${LLVM:-/opt/homebrew/opt/llvm/bin}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; cc=("$L/clang" --target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 -fPIC -fvisibility=hidden -Wall -Wextra -Werror)
echo 'const char wl_surface_interface[40], wl_output_interface[40], wl_registry_interface[40];' > "$T/w.c"; : > "$T/c.c"
"${cc[@]}" -fvisibility=default -Wno-error -c "$T/w.c" -o "$T/w.o"; "${cc[@]}" -c "$T/c.c" -o "$T/c.o"
ld.lld -shared -soname libwayland-client.so.0 "$T/w.o" -o "$T/w.so"; ld.lld -shared -soname libc.so.6 "$T/c.o" -o "$T/c.so"
"${cc[@]}" -fno-builtin -fno-stack-protector -c probe4.c -o "$T/p.o"
ld.lld -shared -z now --hash-style=gnu --no-as-needed --unresolved-symbols=ignore-all "$T/p.o" "$T/w.so" "$T/c.so" -o "$out"
