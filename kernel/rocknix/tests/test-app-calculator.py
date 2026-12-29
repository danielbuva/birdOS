#!/usr/bin/env python3
"""The calculator's sums, and that a press on its keys reaches them."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
APP = ROOT / "apps/calculator"

def compiler():
    if "CC" in os.environ:
        return shutil.which(os.environ["CC"])
    return shutil.which("clang") or shutil.which("gcc") or shutil.which("cc")


CC = compiler()
if not sys.platform.startswith("linux") or not CC:
    print("SKIP: the calculator needs Linux and a compiler")
    sys.exit(77)

SUMS = r"""
#define main calculator_main
#include "calculator.c"
#undef main
int main(int argc, char **argv)
{
    char out[32];
    for (int i = 1; i < argc; i++) {
        const char *why = solve(argv[i], out, sizeof(out));
        puts(why ? why : out);
    }
}
"""
CASES = {
    "2+3X4": "14", "(2+3)X4": "20", "2(3+4)": "14", "(1+2": "3", "7/2": "3.5", "-3+5": "2", "2X-3": "-6",
    "200+10%": "220", "200-10%": "180", "50%": "0.5", "200X10%": "20", "0.1+0.2": "0.3", "0X-1": "0",
    "1/0": "CAN'T DIVIDE BY ZERO", "2+": "INCOMPLETE CALCULATION", "1..2": "INCOMPLETE CALCULATION",
    "2)": "INCOMPLETE CALCULATION", "99999999X99999999": "9.9999998e+15",
}

with tempfile.TemporaryDirectory() as folder:
    folder = pathlib.Path(folder)
    (folder / "sums.c").write_text(SUMS)
    san = ["-fsanitize=address,undefined", "-fno-sanitize-recover"]
    if subprocess.run([CC, *san, "-x", "c", "-", "-o", "/dev/null"], input=b"int main(void){return 0;}",
                      capture_output=True).returncode:
        san = []
    warn = ["-std=gnu11", "-Wall", "-Wextra", "-Werror", *san]
    kit = [ROOT / "apps/kit/bird-kit.c", ROOT / "apps/kit/qrcodegen.c"]
    subprocess.run([CC, *warn, "-I", APP, "-I", ROOT / "apps/kit", "-o", folder / "sums", folder / "sums.c",
                    *kit], check=True)
    got = subprocess.check_output([folder / "sums", *CASES], text=True).splitlines()
    wrong = [(sum_, want, have) for (sum_, want), have in zip(CASES.items(), got) if want != have]
    assert len(got) == len(CASES) and not wrong, wrong

    subprocess.run([CC, *warn, "-I", ROOT / "apps/kit", "-o", folder / "calculator", APP / "calculator.c", *kit], check=True)
    sys.path.insert(0, str(ROOT / "apps/kit"))
    import time

    import try_app

    app = try_app.App([str(folder / "calculator")])
    app.settle(0.4)
    empty = app.pixels()
    app.press("a")          # 7
    seven = app.pixels()
    assert seven != empty and seven[182 * 720 * 4:] == empty[182 * 720 * 4:]
    app.press("right")
    moved = app.pixels()
    assert moved != seven and moved[:182 * 720 * 4] == seven[:182 * 720 * 4]
    app.press("left")
    assert app.pixels() == seven
    app.press("select")
    assert app.pixels() == empty
    app.press("b")
    assert app.end() == 0
print("ok - sums come out right and keys reach them")
