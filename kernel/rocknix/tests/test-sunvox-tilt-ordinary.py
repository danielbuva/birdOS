#!/usr/bin/env python3
"""Exercise the exact SunVox adapter's ordinary stick response without SDL."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC:
    print("SKIP: SunVox tilt fixture requires Linux and a compiler")
    sys.exit(77)
source = (ROOT / "apps/sunvox/pad.c").read_text()
body, = re.findall(r"static float tilt\(int value\) \{.*?\n\}", source, re.S)
with tempfile.TemporaryDirectory(prefix="bird-sunvox-tilt-") as tmp:
    tmp = Path(tmp)
    probe = tmp / "tilt.c"
    probe.write_text("#include <assert.h>\n#include <math.h>\n#include <stdio.h>\n"
                     + body + r"""
int main(void)
{
    float previous = tilt(-32768);
    assert(previous >= -1.0001f && previous <= -1.f);
    for(int v=-32767;v<=32767;v++) {
        float got=tilt(v);
        assert(got>=previous);
        previous=got;
        assert(got == -tilt(-v));
        assert(got>=-1.f && got<=1.f);
        if(v>=-5898 && v<=5898) assert(got==0.f);
    }
    assert(tilt(32767)==1.f && tilt(-32767)==-1.f);
    assert(tilt(5899)>0.f && tilt(-5899)<0.f);
    const int points[]={8192,16384,24576,32767};
    for(unsigned i=0;i<sizeof(points)/sizeof(*points);i++) {
        double v=points[i]/32767.0;
        double fraction=(v-0.18)/0.82;
        assert(fabs((double)tilt(points[i])-fraction*fraction)<1e-6);
    }
    puts("SunVox tilt: all 65,536 ordinary axis positions monotonic; dead zone, symmetry and four reference points exact within tolerance");
    return 0;
}
""")
    exe = tmp / "tilt"
    subprocess.run([CC, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    probe, "-lm", "-o", exe], check=True)
    subprocess.run([exe], check=True, timeout=10)
