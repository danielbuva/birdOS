#!/usr/bin/env python3
"""Pinned A5200 ordinary option/mapping regression, no BIOS or emulator."""

import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
FILES = {
    "libretro/libretro.c": "1956f797b63e58a492bc592e35513238807f46f8",
    "libretro/libretro_core_options.h": "b3d1981d6f332eafd54f63cf1571971218a0e5e6",
    "emu/input.h": "72bf1c0afe9f5b63e5b0dff4586b5070b9f77047",
}
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path)
a = p.parse_args()
cc = shutil.which("gcc") or shutil.which("cc")
if not cc or not shutil.which("patch"):
    print("SKIP: analog regression needs native C compiler and patch")
    raise SystemExit(77)
prefix = r"""
#include <stdbool.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
#define INLINE inline
#define RETRO_ENVIRONMENT_GET_VARIABLE 15
struct retro_variable { const char *key, *value; };
static const char *response;
static bool input_analog_quadratic;
static int input_analog_deadzone;
static bool string_is_empty(const char *value) { return !value || !*value; }
static bool string_is_equal(const char *a,const char *b) { return !strcmp(a,b); }
static bool environ_cb(unsigned cmd, struct retro_variable *var) {
    assert(cmd==RETRO_ENVIRONMENT_GET_VARIABLE && !strcmp(var->key,"a5200_analog_response"));
    var->value=response;return true;
}
"""
main = r"""
int main(void) {
    const int points[]={-32768,-24576,-16384,-8192,0,8192,16384,24576,32767};
    const unsigned linear[]={8,34,61,87,114,141,167,194,220};
    const unsigned quadratic[]={8,54,87,107,114,121,141,174,220};
    const char *modes[]={"linear","quadratic","linear"};
    unsigned count[3]={0};
    for(unsigned m=0;m<3;m++) {
        response=modes[m];
        read_response();
        for(unsigned i=0;i<9;i++) count[m]+=a5200_get_analog_pot(points[i])==(m==1?quadratic[i]:linear[i]);
    }
    printf("%u %u %u\n",count[0],count[1],count[2]);
    return count[0]==9 && count[1]==9 && count[2]==9 ? 0 : 1;
}
"""
with tempfile.TemporaryDirectory(prefix="bird-a5200-analog-") as temp:
    work = Path(temp)
    for name, digest in FILES.items():
        data = (a.source / name).read_bytes()
        assert hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == digest, name
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def check():
        lib = (work / "libretro/libretro.c").read_text()
        opts = (work / "libretro/libretro_core_options.h").read_text()
        header = (work / "emu/input.h").read_text()
        scope = opts.split('"a5200_analog_response",', 1)[1].split("   },", 1)[0]
        assert '"linear"' in scope and '"quadratic"' in scope
        constants = re.findall(r"(?m)^#define JOY_5200_(?:MIN|CENTER|MAX)\s+\d+", header)
        assert len(constants) == 3
        analog_range = re.search(r"(?m)^#define LIBRETRO_ANALOG_RANGE\s+0x[0-9a-fA-F]+", lib).group()
        option = lib[
            lib.index("   /* Analog Joystick Response */") : lib.index("   /* Analog Joystick Deadzone */")
        ]
        calc = lib[
            lib.index("static INLINE unsigned int a5200_get_analog_pot(") : lib.index(
                "static INLINE unsigned int a5200_get_mouse_pot("
            )
        ]
        c, exe = work / "probe.c", work / "probe"
        c.write_text(
            prefix
            + "\n".join(constants)
            + "\n"
            + analog_range
            + "\nstatic int joy_5200_analog_min=JOY_5200_MIN, joy_5200_analog_max=JOY_5200_MAX;\n"
            + "static void read_response(void) { struct retro_variable var;\n"
            + option
            + "}\n"
            + calc
            + main
        )
        subprocess.run([cc, "-std=c11", "-O2", str(c), "-o", str(exe)], check=True)
        return subprocess.run([exe], text=True, capture_output=True)

    before = check()
    print("linear / quadratic / linear before:", before.stdout.strip())
    assert before.returncode == 1 and before.stdout.strip() == "9 3 9"
    with (ROOT / "tools/system/a5200-analog-response.patch").open() as patch:
        subprocess.run(["patch", "--batch", "--fuzz=0", "-p1"], cwd=work, stdin=patch, check=True)
    after = check()
    print("linear / quadratic / linear after: ", after.stdout.strip())
    assert after.returncode == 0 and after.stdout.strip() == "9 9 9"
