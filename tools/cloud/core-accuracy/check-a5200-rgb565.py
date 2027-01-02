#!/usr/bin/env python3
"""A5200 pinned source-only color regression, no emulator, BIOS or game.

Pass a directory with the two pinned libretro C files. Compile only the
actual color expressions in isolation. Apply the patch to a copy.
"""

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
    "libretro/a5200_osk.c": "7be2676fa6d81de481c3c30e78e6605dac08daa6",
}
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path)
a = p.parse_args()
cc = shutil.which("gcc") or shutil.which("cc")
if not cc or not shutil.which("patch"):
    print("SKIP: source color check needs native C compiler and patch")
    raise SystemExit(77)
prefix = r"""
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#define A5200_VIDEO_WIDTH 1
#define A5200_VIDEO_HEIGHT 1
#define A5200_PALETTE_SIZE 256
static uint32_t a5200_palette_ntsc[256];
static uint16_t a5200_palette_rgb565[256];
static uint16_t current, previous;
static uint16_t *video_buffer=&current,*video_buffer_prev=&previous;
"""
main = r"""
static unsigned rgb565(unsigned r,unsigned g,unsigned b) {
    return ((r&0xf8)<<8)|((g&0xfc)<<3)|(b>>3);
}
int main(void) {
    unsigned palette=0, ghost=0, osk=0;
    for(unsigned i=0;i<256;i++) a5200_palette_ntsc[i]=i<<8;
    initialise_palette();
    for(unsigned i=0;i<256;i++) palette+=a5200_palette_rgb565[i]==rgb565(0,i,0);
    unsigned green=a5200_palette_rgb565[255];
    a5200_palette_ntsc[0]=0xffffff;
    initialise_palette();
    unsigned white=a5200_palette_rgb565[0];
    const unsigned persists[]={83,95,109,122};
    for(unsigned k=0;k<4;k++) {
        unsigned p=persists[k];
        for(unsigned i=0;i<64;i++) for(unsigned j=0;j<64;j++) {
            current=i<<5;previous=j<<5;
            switch(p) {
                case 83: BLEND_FRAMES_GHOST(83);break;
                case 95: BLEND_FRAMES_GHOST(95);break;
                case 109: BLEND_FRAMES_GHOST(109);break;
                case 122: BLEND_FRAMES_GHOST(122);break;
            }
            unsigned mix=((i*(128-p))>>7)+((j*p)>>7);
            unsigned expected=(mix>i?mix:i)<<5;
            ghost+=(current==expected && previous==expected);
        }
    }
    osk+=OSK_TEXT_COLOUR==rgb565(0xff,0xf1,0x33);
    osk+=OSK_BUTTON_COLOUR==rgb565(0x49,0x49,0x49);
    osk+=OSK_FRAME_COLOUR==rgb565(0x2d,0x2d,0x2b);
    osk+=OSK_CURSOR_COLOUR==rgb565(0xf3,0xf3,0xf3);
    printf("%u %u %u %04x %04x\n",palette,ghost,osk,green,white);
    return palette==256 && ghost==16384 && osk==4 && green==0x07e0 && white==0xffff ? 0 : 1;
}
"""
with tempfile.TemporaryDirectory(prefix="bird-a5200-color-") as temp:
    work = Path(temp)
    for name, digest in FILES.items():
        data = (a.source / name).read_bytes()
        assert hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == digest, name
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def check():
        lib = (work / "libretro/libretro.c").read_text()
        osk = (work / "libretro/a5200_osk.c").read_text()
        macro = lib[lib.index("#define BLEND_FRAMES_GHOST(") : lib.index("static void blend_frames_mix(")]
        palette = lib[
            lib.index("static void initialise_palette(void)\n{") : lib.index(
                "static void init_input_descriptors(void)\n{"
            )
        ]
        colors = re.findall(r"(?m)^#define OSK_(?:TEXT|BUTTON|FRAME|CURSOR)_COLOUR.*$", osk)
        assert len(colors) == 4
        c, exe = work / "probe.c", work / "probe"
        c.write_text(prefix + "\n".join(colors) + "\n" + macro + palette + main)
        subprocess.run([cc, "-std=c11", "-O2", str(c), "-o", str(exe)], check=True)
        return subprocess.run([exe], text=True, capture_output=True)

    before = check()
    print("before palette ghost osk green white:", before.stdout.strip())
    assert before.returncode == 1
    with (ROOT / "tools/system/a5200-rgb565.patch").open() as patch:
        subprocess.run(["patch", "--batch", "--fuzz=0", "-p1"], cwd=work, stdin=patch, check=True)
    after = check()
    print("after  palette ghost osk green white:", after.stdout.strip())
    assert after.returncode == 0 and after.stdout.strip() == "256 16384 4 07e0 ffff"
