#!/usr/bin/env python3
"""Ordinary O2EM quad height with an original all-solid bitmap stand-in."""

import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path, help="exact pinned O2EM source directory")
p.add_argument("--cc", default=os.environ.get("CC", "gcc"))
args = p.parse_args()
PATCH = Path(__file__).resolve().parents[3] / "tools/system/o2em-quad-height.patch"
pins = {
    "src/vdc.c": "46bab08d9382a1932fa307483872b157ee08a959",
    "COPYING": "c71cab99848682ca82f705c5efda6bfcccacd6ea",
}


def blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


for path, sha in pins.items():
    assert blob((args.source / path).read_bytes()) == sha, path
prefix = r"""
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#define BMPW 340
#define BMPH 250
#define COL_CHAR 0x80
static long clip_low=0,clip_high=BMPW*BMPH;
static uint8_t cset[512]; /* original synthetic all-solid bits */
static uint8_t got[BMPW*BMPH],want[BMPW*BMPH];
static unsigned writes;
static void mputvid(unsigned ad,unsigned len,uint8_t d,uint8_t c) {
    assert(c==COL_CHAR&&len==2&&ad+len<=sizeof(got));
    got[ad]=got[ad+1]=d;
    writes++;
}
"""
harness = r"""
int main(void){
    memset(cset,0xff,sizeof(cset));
    unsigned correct=0,total=0;
    for(unsigned y=16;y<=30;y+=2)for(unsigned last=0;last<8;last++){
        memset(got,0,sizeof(got));memset(want,0,sizeof(want));writes=0;
        draw_quad(y,40,0,0,0,0,0,0,last,0);
        unsigned rows=7-((y/2+last)&7);
        if(!rows)rows=8;
        for(unsigned line=0;line<2*rows;line++)
            for(unsigned part=0;part<4;part++)
                for(unsigned column=0;column<16;column++)
                    want[(y+line)*BMPW+84+32*part+column]=8;
        int same=!memcmp(got,want,sizeof(got));
        correct+=same&&writes==64*rows;
        total++;
    }
    assert(total==64&&correct==(ENABLED?64:8));
    printf("%u/%u\n",correct,total);
}
"""
with tempfile.TemporaryDirectory(prefix="bird-o2em-height-") as folder:
    work = Path(folder)
    out = []
    old = (args.source / "src/vdc.c").read_bytes().replace(b"\r\n", b"\n")
    for enabled in (0, 1):
        tree = work / str(enabled)
        (tree / "src").mkdir(parents=True)
        path = tree / "src/vdc.c"
        path.write_bytes(old)
        if enabled:
            subprocess.run(
                ["patch", "-p1", "--fuzz=0", "--batch", "-i", str(PATCH.resolve())], cwd=tree, check=True
            )
        text = path.read_text()
        pattern = r"^static void draw_quad\(.*?^\}"
        fn = re.search(pattern, text, re.M | re.S).group()
        assert text.replace(fn, re.search(pattern, old.decode(), re.M | re.S).group()) == old.decode()
        c = tree / "quad.c"
        c.write_text(prefix + "\n" + fn + "\n" + harness)
        exe = tree / "quad"
        subprocess.run(
            [
                args.cc,
                "-std=gnu11",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                f"-DENABLED={enabled}",
                str(c),
                "-o",
                str(exe),
            ],
            check=True,
        )
        out.append(subprocess.check_output([exe], text=True).strip())
    assert out == ["8/64", "64/64"]
    print("ordinary quad heights and complete synthetic pixel buffers:", *out)
