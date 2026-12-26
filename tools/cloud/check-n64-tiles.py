#!/usr/bin/env python3
"""Does a repeated texture that is made once and copied (parallel-tiles.patch) hold the same texels as one looked up texel by texel? No game, no GPU.

    check-n64-tiles.py TREE [--textures N] [--cc aarch64-linux-gnu-gcc] [--runner "qemu-aarch64 -L /usr/aarch64-linux-gnu"]

TREE is ParaLLEl N64 with our patches (tools/system/cores.sh). GLideN64's own TextureDecode.c decodes every texture twice, with the short way and
with it turned off. Sizes, formats, palettes, masks, mirrors and clamps come by dice, the texture memory too. The bytes behind a texture must
stay as they were. Planted faults must be found."""
import argparse
from pathlib import Path
import shlex
import subprocess
import tempfile

START = "	if (mask == 0xFFFF || bytes * 2 > sizeof(once) || live < period * 2)\n"
FAULTS = (("a mirrored row repeats too early", "const u32 period = (mask + 1) << (mirror != 0);", "const u32 period = mask + 1;"),
          ("the clamp's texel is not mirrored", "(x & mirror) ? last + mask + 1 : last", "last"),
          ("the clamp is passed over", "const u32 live = n < clamp + 1 ? n : clamp + 1;", "const u32 live = n;"),
          ("one copy too long", "	memcpy(dst, once, left);\n", "	memcpy(dst, once, bytes);\n"))
CHECK = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "Types.h"
#include "gli_tex.h"
#include "gli_texdecode.h"
#define PLACE (1024 * 64 + 1024)
u64 TMEM[512]; u8 *RDRAM; u32 RDRAMSize;
void slow_tex_decode_tmem(const struct gli_tex *t, const gli_tex_format *f, int out32, u32 tlut, u16 *line, void *dst);
int copies(void);
static u32 a[PLACE], b[PLACE];
static unsigned dice(unsigned n) { return rand() % n; }
int main(int argc, char **argv)
{
	int wrong = 0, k, count = atoi(argv[1]);
	srand(7);
	for (k = 0; k < 512; k++) TMEM[k] = ((u64)rand() << 33) ^ ((u64)rand() << 11) ^ rand();
	for (k = 0; k < count; k++) {
		struct gli_tex t; const gli_tex_format *f; u16 one, two; int out32 = dice(2); u32 tlut = dice(4) << 14; size_t bytes;
		memset(&t, 0, sizeof t);
		t.size = dice(4); t.format = dice(5);
		if (t.size == 3 || t.format == 1) { t.size = dice(3); t.format = 0; }
		t.maskS = dice(4) ? dice(8) : dice(11); t.maskT = dice(9); t.mirrorS = dice(2); t.mirrorT = dice(2); t.clampS = dice(2); t.clampT = dice(2);
		t.width = 1 + dice(dice(2) ? 64 : 300); t.height = 1 + dice(64); t.tMem = dice(512); t.palette = dice(16);
		t.clampWidth = dice(3) ? 1 << dice(11) : 1 + dice(1024); t.clampHeight = 1 + dice(128);
		t.realWidth = dice(3) ? 1 << dice(11) : 1 + dice(1024); t.realHeight = 1 + dice(64);
		if (!dice(4)) t.realWidth = t.clampWidth;
		one = two = dice(64); f = gli_tex_format_get(tlut, t.size, t.format);
		bytes = (size_t)t.realWidth * t.realHeight * 4 + 4096;
		memset(a, 0x55, bytes); memset(b, 0x55, bytes);
		slow_tex_decode_tmem(&t, f, out32, tlut, &one, a); gli_tex_decode_tmem(&t, f, out32, tlut, &two, b);
		wrong += one != two || memcmp(a, b, bytes) != 0;
	}
	printf("%d textures, %d rows made by copying, %d textures differ\n", count, copies(), wrong);
	return wrong || !copies();
}
"""


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tree", type=Path); p.add_argument("--textures", type=int, default=20000)
    p.add_argument("--cc", default="aarch64-linux-gnu-gcc"); p.add_argument("--runner", default="qemu-aarch64 -L /usr/aarch64-linux-gnu")
    a = p.parse_args()
    source = a.tree / "mupen64plus-video-gliden64/src"
    core = a.tree / "mupen64plus-core"
    text = (source / "TextureDecode.c").read_text(encoding="latin-1").replace("\r\n", "\n")
    assert text.count(START) == 1, "parallel-tiles.patch is not in this tree"
    end = "	return 1;\n}\n\nvoid gli_tex_decode_tmem("
    assert text.count(end) == 1
    with tempfile.TemporaryDirectory(prefix="bird-n64-tiles-") as td:
        work = Path(td)
        flags = ["-O2", f"-I{source}", f"-I{source}/inc", f"-I{core}/src", f"-I{core}/src/api", f"-I{core}/custom", f"-I{a.tree}/libretro-common/include",
                 f"-I{a.tree}/include", f"-I{a.tree}/libretro", "-DMUPENPLUSAPI", "-D__LIBRETRO__", "-DHAVE_OPENGLES", "-DHAVE_OPENGLES3", "-w"]

        def run(name, change=None):
            new = text
            if change:
                assert new.count(change[0]) == 1, change[0]
                new = new.replace(*change)
            new = new.replace(end, "	made++;\n" + end).replace("static int repeat_row(", "static int made;\nint copies(void) { return made; }\nstatic int repeat_row(")
            slow = text.replace(START, "	if (1)\n").replace("gli_tex_decode_tmem(", "slow_tex_decode_tmem(")
            for n, body in (("new.c", new), ("slow.c", slow), ("check.c", CHECK)):
                (work / n).write_text(body, encoding="latin-1")
            subprocess.run([a.cc, *flags, "-Wl,--unresolved-symbols=ignore-all", "-Wl,-z,muldefs", *(work / n for n in ("check.c", "new.c", "slow.c")), "-lm", "-o", work / "check"], check=True)
            r = subprocess.run([*shlex.split(a.runner), str(work / "check"), str(a.textures)], capture_output=True, text=True, timeout=1800)
            print(f"{name}: {r.stdout.strip() or f'stopped with {r.returncode}'}", flush=True)
            return r.returncode == 0

        good = run("as it is")
        for name, *change in FAULTS:
            good &= not run("planted fault, " + name, change)
    raise SystemExit(0 if good else "not right")


main()
