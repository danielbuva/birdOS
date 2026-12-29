#!/usr/bin/env python3
"""Saves are compared by bird_sha256() (tools/system/bird-sha256.h). On ARM it uses the SHA-2
instructions: its digests are the known ones, built as console.sh builds bird-carry."""
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

CC = os.environ.get("CC", "cc")
if platform.machine() not in ("aarch64", "arm64") or not shutil.which(CC):
    print("SKIP: needs an ARM64 computer and a C compiler")
    sys.exit(77)
HEADER = Path(__file__).resolve().parents[3] / "tools/system"
# Both sides of the padding, and more than one block of a save.
SIZES = [0, 1, 3, 55, 56, 63, 64, 65, 119, 120, 128, 8192, 131073]
PROGRAM = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bird-sha256.h"
int main(int argc, char **argv)
{
   for (int a = 1; a < argc; a++)
   {
      size_t n = strtoul(argv[a], NULL, 10);
      uint8_t *data = malloc(n + 1);
      char out[65];
      for (size_t i = 0; i < n; i++)
         data[i] = (uint8_t)(i * 7 + 3);
      bird_sha256(out, data, n);
      puts(out);
      free(data);
   }
   return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    source, tool = Path(tmp, "sha.c"), Path(tmp, "sha")
    source.write_text(PROGRAM)
    flags = [] if sys.platform == "darwin" else ["-mcpu=cortex-a53", "-D_FORTIFY_SOURCE=2"]
    subprocess.run([CC, "-O2", "-std=gnu11", "-Wall", "-Wextra", "-Werror", *flags, f"-I{HEADER}", source, "-o", tool], check=True)
    got = subprocess.check_output([tool, *map(str, SIZES)], text=True).split()
want = [hashlib.sha256(bytes((i * 7 + 3) % 256 for i in range(n))).hexdigest() for n in SIZES]
assert got == want, [n for n, a, b in zip(SIZES, got, want) if a != b]
print(f"ok: {len(SIZES)} sizes give the known SHA-256")
