#!/usr/bin/env python3
"""K11: same ordinary charge drawing at 720/640, no power/device operation."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform != "linux":
    print("SKIP: ordinary charge drawing requires Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-charge-width-") as name:
    tmp = Path(name)
    source = tmp / "compare.c"
    # Include the same actual standalone painter in two namespaces.
    source.write_text(r'''
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include "bird-charge-picture.h"
#undef BIRD_CHARGE_PICTURE_H
#undef PICTURE_WIDTH
#undef PICTURE_HEIGHT
#define BIRD_CONTRACT_HEADER "bird-device-640.h"
#define picture_box picture_box_640
#define picture_digit picture_digit_640
#define charge_picture charge_picture_640
#include "bird-charge-picture.h"
#undef picture_box
#undef picture_digit
#undef charge_picture
enum { PAD=16 };
static uint32_t wide[480][720], narrow[480][640+PAD];
int main(void)
{
    assert(PICTURE_WIDTH==640 && PICTURE_HEIGHT==480);
    for(int percent=0;percent<=100;percent++){
        for(int y=0;y<480;y++)
            for(int x=0;x<640+PAD;x++) narrow[y][x]=0xDEADBEEFU;
        charge_picture(&wide[0][0],720,percent);
        charge_picture_640(&narrow[0][0],640+PAD,percent);
        unsigned green=0,red=0;
        for(int y=0;y<480;y++){
            for(int x=0;x<640;x++){
                uint32_t p=narrow[y][x];
                assert(p==wide[y][x+40]);
                assert(p==0||p==0xffffffU||p==0x40c060U||p==0xe04040U);
                green+=p==0x40c060U;
                red+=p==0xe04040U;
            }
            for(int x=640;x<640+PAD;x++) assert(narrow[y][x]==0xDEADBEEFU);
            for(int x=0;x<40;x++) assert(wide[y][x]==0 && wide[y][719-x]==0);
        }
        unsigned filled=(unsigned)(232*percent/100)*96U;
        assert(green==(percent>20?filled:0U));
        assert(red==(percent<=20?filled:0U));
        int left=(640-280)/2;
        assert(narrow[140][left]==0xffffffU && narrow[200][left+275]==0xffffffU);
        assert(narrow[148][left+8]==0 && narrow[139][left]==0);
    }
    puts("101 ordinary percentages: exact centered crop, colors, border and padding");
    return 0;
}
''')
    contract = ROOT / "devices/rg35xxsp/bird-device-contract.h"
    (tmp / "bird-device-640.h").write_text(contract.read_text())
    exe = tmp / "widths"
    subprocess.run([CC, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", tmp, "-I", ROOT / "tools/system", source, "-o", exe], check=True)
    subprocess.run([exe], check=True, timeout=20)
