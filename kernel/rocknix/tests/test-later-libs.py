#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""later-libs.py: a library is loaded at the first call, by several threads at once, and no argument or result changes."""
from pathlib import Path
import os
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "tools/system/later-libs.py"
NAMES = "ints,dbl,ret8,hfa,ld,va"


def tool(*args):
    return subprocess.run([sys.executable, "-B", TOOL, *args], capture_output=True, text=True)


for bad in (["liba.so.1="], ["../a.so=x"], ["liba.so.1=x,x"], ["liba.so=x", "libb.so=x"], ["liba.so=x;y"]):
    assert tool(*bad).returncode, bad
text = tool("liba.so.1=one,two", "libb.so=three")
assert text.returncode == 0 and text.stdout.count(".globl") == 5 and ".zero 24" in text.stdout
# The switch names functions only, and only of libraries that it takes out of the link.
apps = (ROOT / "tools/system/apps.sh").read_text()
for lib in ("lzma", "fontconfig", "wayland-egl", "wayland-cursor", "xkbcommon"):
    assert f" lib{lib}.so." in apps and f"-l{lib}" in apps, lib
assert "_interface" not in apps[apps.index("later-libs.py \\"):apps.index(">bird-later.S")]

cc = shutil.which("gcc") or shutil.which("cc")
if (platform.system(), platform.machine()) != ("Linux", "aarch64") or not cc:
    print("SKIP: running the stand-ins needs arm64 Linux and a compiler")
    sys.exit(77)

SHARED = """
struct big { long a[6]; };
struct quad { double a, b, c, d; };
"""
LIB = SHARED + r"""
#include <stdarg.h>
#include <stdio.h>
__attribute__((constructor)) static void up(void) { puts("loaded"); fflush(stdout); }
long ints(long a, long b, long c, long d, long e, long f, long g, long h, long i, long j)
{ return a + 2*b + 3*c + 4*d + 5*e + 6*f + 7*g + 8*h + 9*i + 10*j; }
double dbl(double a, double b, double c, double d, double e, double f, double g, double h, double i)
{ return a + 2*b + 3*c + 4*d + 5*e + 6*f + 7*g + 8*h + 9*i; }
struct big ret8(long x) { struct big r; for (int i = 0; i < 6; i++) r.a[i] = x + i; return r; }
struct quad hfa(struct quad q) { return (struct quad){ q.d, q.c, q.b, q.a }; }
long double ld(long double a, long double b) { return a * b; }
double va(int n, ...)
{ va_list v; double s = 0; va_start(v, n); while (n--) { s += va_arg(v, int); s += va_arg(v, double); } va_end(v); return s; }
"""
MAIN = SHARED + r"""
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
long ints(long, long, long, long, long, long, long, long, long, long);
double dbl(double, double, double, double, double, double, double, double, double);
struct big ret8(long); struct quad hfa(struct quad); long double ld(long double, long double); double va(int, ...);
#define CHECK(x) do { if (!(x)) { puts(#x); exit(1); } } while (0)
static void *go(void *x)
{
    for (int k = 0; k < 2; k++) {
        CHECK(ints(1, 2, 3, 4, 5, 6, 7, 8, 9, 10) == 385);
        CHECK(dbl(1, 2, 3, 4, 5, 6, 7, 8, 9) == 285);
        struct big b = ret8(7); CHECK(b.a[0] == 7 && b.a[5] == 12);
        struct quad q = hfa((struct quad){ 1, 2, 3, 4 }); CHECK(q.a == 4 && q.d == 1);
        CHECK(ld(1.5L, 4) == 6); CHECK(va(4, 1, .5, 2, .5, 3, .5, 4, .5) == 12);
    }
    return x;
}
int main(void)
{
    puts("main"); fflush(stdout);
    pthread_t t[8];
    for (int i = 0; i < 8; i++) CHECK(!pthread_create(t + i, 0, go, 0));
    for (int i = 0; i < 8; i++) pthread_join(t[i], 0);
    double (*p)(int, ...) = va; CHECK(p(1, 1, 1.0) == 2);
    puts("same");
}
"""
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    (d / "lib.c").write_text(LIB)
    (d / "main.c").write_text(MAIN)
    (d / "later.S").write_text(tool(f"liblater-test.so.1={NAMES}").stdout)
    flags = [cc, "-O2", "-Wall", "-Wextra", "-Werror"]
    subprocess.run([*flags, "-shared", "-fPIC", d / "lib.c", "-o", d / "liblater-test.so.1"], check=True)
    subprocess.run([*flags, "-fPIE", "-pie", d / "main.c", d / "later.S", ROOT / "tools/system/bird-later.c",
                    "-Wl,-z,now", "-lpthread", "-ldl", "-o", d / "main"], check=True)
    for _ in range(20):
        run = subprocess.run([d / "main"], env=dict(os.environ, LD_LIBRARY_PATH=str(d)), capture_output=True, text=True)
        assert run.returncode == 0 and run.stdout == "main\nloaded\nsame\n", run
    run = subprocess.run([d / "main"], env={k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}, capture_output=True, text=True)
    assert run.returncode and "liblater-test.so.1" in run.stderr, run
print("later-libs: PASS")
