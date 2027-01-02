#!/usr/bin/env python3
"""Pinned MPV GPU chroma geometry, no actual video, display or renderer."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
FILES = {
    "video/out/gpu/video.c": "1478ec4687861ce7ead4618f77803ab5a748fa1f",
    "video/out/gpu/utils.h": "dd52c383b14364b2b511e4b4a51d513eb0847b65",
    "video/out/gpu/utils.c": "d18cf6e8e01ad46b03b3d387259067f7699f4225",
}
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path)
a = p.parse_args()
cc = shutil.which("gcc") or shutil.which("cc")
if not cc or not shutil.which("patch"):
    print("SKIP: MPV chroma check needs native C compiler and patch")
    raise SystemExit(77)


def definition(text, token):
    start = text.index(token)
    depth, opening = 0, text.index("{", start)
    for end in range(opening, len(text)):
        depth += (text[end] == "{") - (text[end] == "}")
        if not depth:
            return text[start : end + 1]
    raise AssertionError(token)


shim = r"""
static struct gl_transform measured(int w, int h, int angle, bool flip, float x, float y) {
    struct { struct {int rotate;} image_params; struct {int chroma_w, chroma_h;} ra_format; } fake = {{angle},{2,2}}, *p=&fake;
    struct {bool flipped;} plane={flip}, *t=&plane;
    struct gl_transform chroma={{{0.5f,0},{0,0.5f}},{x,y}}, off[1];
    int n=0, type=1, PLANE_CHROMA=1;
    float ls_w=0.5f, ls_h=0.5f;
"""
main = r"""
    return off[0];
}
int main(void) {
    int misses=0,total=0;
    const float offsets[][2]={{0,0},{0.25f,0},{0.25f,0.25f}};
    for(int angle=0;angle<360;angle+=90)
      for(int flip=0;flip<2;flip++)
       for(int w=720;w<=721;w++)
        for(int h=480;h<=481;h++)
         for(int i=0;i<3;i++) {
            float x=offsets[i][0], y=offsets[i][1],dx=(w%2)*0.5f,dy=(h%2)*0.5f,ex,ey;
            /* Independent expected vectors in top-left image coordinates. */
            switch(angle) {
            case 0: ex=x; ey=flip?-y+dy:y; break;
            case 90: ex=flip?-y+dy:-y; ey=flip?-x+dx:x+dx; break;
            case 180: ex=-x+dx;ey=flip?y:-y+dy;break;
            default: ex=flip?y:y+dy;ey=flip?x:-x;break;
            }
            struct gl_transform got=measured(w,h,angle,flip,x,y);
            misses += got.t[0]!=ex || got.t[1]!=ey || got.m[0][0]!=0.5f || got.m[1][1]!=0.5f || got.m[0][1]!=0 || got.m[1][0]!=0;
            total++;
         }
    printf("%d ordinary chroma geometry comparisons, %d mismatches\n",total,misses);
    return misses!=0;
}
"""
with tempfile.TemporaryDirectory(prefix="bird-mpv-chroma-") as temp:
    work = Path(temp)
    for name, digest in FILES.items():
        data = (a.source / name).read_bytes()
        assert hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == digest, name
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def check():
        source = work / "video/out/gpu"
        video, header, utils = [(source / name).read_text() for name in ("video.c", "utils.h", "utils.c")]
        part = "\n".join(
            (
                definition(header, "struct gl_transform {") + ";",
                definition(header, "static inline void gl_transform_vec("),
                definition(utils, "void gl_transform_trans("),
                definition(video, "static void get_transform("),
                definition(video, "static int chroma_upsize("),
            )
        )
        block = definition(video, "if (type == PLANE_CHROMA) {")
        c, exe = work / "probe.c", work / "probe"
        c.write_text("#include <stdbool.h>\n#include <stdio.h>\n" + part + shim + block + main)
        subprocess.run([cc, "-std=c11", "-O2", str(c), "-o", exe], check=True)
        return subprocess.run([exe], capture_output=True, text=True)

    before = check()
    print("before:", before.stdout.strip())
    assert (
        before.returncode == 1
        and before.stdout.strip() == "96 ordinary chroma geometry comparisons, 46 mismatches"
    )
    with (ROOT / "tools/system/mpv-chroma-rotation.patch").open() as patch:
        subprocess.run(["patch", "--batch", "--fuzz=0", "-p1"], cwd=work, stdin=patch, check=True)
    after = check()
    print("after: ", after.stdout.strip())
    assert (
        after.returncode == 0
        and after.stdout.strip() == "96 ordinary chroma geometry comparisons, 0 mismatches"
    )
