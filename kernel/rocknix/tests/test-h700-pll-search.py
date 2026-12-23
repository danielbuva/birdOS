#!/usr/bin/env python3
"""h700-pll-search.patch gives the same PLL factors as the search it replaces.

Both functions come out of the patch itself, which carries the whole function."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
PATCH = ROOT / "tools/system/h700-pll-search.patch"
HEAD = r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
typedef uint64_t u64;
typedef uint32_t u32;
#define do_div(n, base) ((n) /= (u32)(base))
#define div64_u64(a, b) ((u64)(a) / (u64)(b))
struct _ccu_nkmp {
	unsigned long n, min_n, max_n, k, min_k, max_k, m, min_m, max_m, p, min_p, max_p;
};
static unsigned long work;
'''
MAIN = r'''
static unsigned long tried, spent_old, spent_new;
static void same(unsigned long parent, unsigned long rate, struct _ccu_nkmp shape)
{
	struct _ccu_nkmp a = shape, b = shape;
	work = 0;
	unsigned long x = old_find(parent, rate, &a);
	spent_old += work;
	work = 0;
	unsigned long y = new_find(parent, rate, &b);
	spent_new += work;
	tried++;
	if (x != y || a.n != b.n || a.k != b.k || a.m != b.m || a.p != b.p) {
		printf("parent %lu rate %lu: %lu n%lu k%lu m%lu p%lu, now %lu n%lu k%lu m%lu p%lu\n",
		       parent, rate, x, a.n, a.k, a.m, a.p, y, b.n, b.k, b.m, b.p);
		exit(1);
	}
}
int main(void)
{
	/* min_n, max_n, max_k, max_m, max_p */
	static const unsigned long shape[][5] = {
		{12, 256, 1, 2, 2},	/* H616 DE, VE, DDR */
		{12, 256, 1, 2, 1},	/* H616 GPU */
		{12, 256, 1, 1, 4},	/* H616 CPU */
		{12, 256, 1, 1, 1},
		{1, 32, 4, 4, 8},	/* older chips, with K */
		{1, 128, 1, 32, 2},
	};
	unsigned seed = 1;
	for (unsigned i = 0; i < sizeof(shape) / sizeof(*shape); i++) {
		struct _ccu_nkmp s = {.min_n = shape[i][0], .max_n = shape[i][1], .min_k = 1,
			.max_k = shape[i][2], .min_m = 1, .max_m = shape[i][3], .min_p = 1,
			.max_p = shape[i][4]};
		/* What the display engine asks, and every whole MHz */
		for (unsigned long d = 1; d <= 16; d++)
			for (long off = -1; off <= 1; off++)
				same(24000000, 600000000 * d + off, s);
		for (unsigned long mhz = 0; mhz <= 7000; mhz++)
			same(24000000, mhz * 1000000, s);
		/* The ends, and rates nobody asks for */
		same(24000000, ~0ul, s);
		same(24000000, ~0ul - 1, s);
		same(24000000, 1, s);
		same(0, 600000000, s);
		same(0, 0, s);
		for (int j = 0; j < 20000; j++) {
			unsigned long parent = 32768 + rand_r(&seed) % 100000000;
			same(j & 1 ? 24000000 : parent, (unsigned long)rand_r(&seed) * 5, s);
		}
	}
	printf("%lu searches give the same factors, %lu rates worked out instead of %lu\n",
	       tried, spent_new, spent_old);
	return 0;
}
'''


def side(drop):
    """The patched file's text before ('+' dropped) or after ('-' dropped)."""
    lines = PATCH.read_text().split("\n@@", 1)[1].split("\n")[1:]
    return "\n".join(line[1:] for line in lines if line[:1] != drop)


def function(text, start):
    text = text[text.index(start):]
    return text[:text.index("\n}\n") + 3]


def main():
    compiler = shutil.which("clang") or shutil.which("cc")
    if not compiler:
        print("SKIP: no C compiler")
        return 77
    source = HEAD
    for name, drop in (("old", "+"), ("new", "-")):
        text = side(drop)
        rate = function(text, "static unsigned long ccu_nkmp_calc_rate(")
        rate = rate.replace("u64 rate = parent;", "u64 rate = parent;\n\twork++;")
        find = function(text, "static unsigned long ccu_nkmp_find_best(")
        source += (rate + find).replace("ccu_nkmp_calc_rate", name + "_rate") \
            .replace("ccu_nkmp_find_best", name + "_find")
    with tempfile.TemporaryDirectory() as folder:
        c, program = Path(folder) / "t.c", Path(folder) / "t"
        c.write_text(source + MAIN)
        subprocess.run([compiler, "-O2", "-Wall", "-Werror", "-fsanitize=undefined",
                        "-fno-sanitize-recover", str(c), "-o", str(program)], check=True)
        return subprocess.run([str(program)]).returncode


if __name__ == "__main__":
    sys.exit(main())
