#!/usr/bin/env python3
"""Compare actual pinned N/M search code on ordinary clock requests (host)."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PATCH = ROOT / "tools/system/h700-clock-range.patch"
LOCK = "e56c8356dda01136a6041c6ef832bd0ec99bd2d35dff97832aa5ec10ed014304"
FILES = (
    "drivers/clk/sunxi-ng/ccu_common.h",
    "drivers/clk/sunxi-ng/ccu_common.c",
    "drivers/clk/sunxi-ng/ccu_nm.c",
    "include/linux/math.h",
)

def function(text, signature):
    start = text.index(signature)
    at = text.index("{", start)
    depth = 0
    for end in range(at, len(text)):
        if text[end] == "{":
            depth += 1
        elif text[end] == "}":
            depth -= 1
            if depth == 0:
                return text[start:end+1]
    raise ValueError("unterminated function")


def define(text, name):
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("#define " + name))
    end = start
    while lines[end].endswith("\\"):
        end += 1
    return "\n".join(lines[start:end+1]) + "\n"


def rename(text, prefix):
    return re.sub(r"\b(ccu_nm_calc_rate|ccu_nm_find_best|ccu_is_better_rate_in_range|ccu_is_better_rate)\b",
                  lambda m: prefix + m.group(1), text)


def compile_model(old, new, directory):
    h, c, nm, math = FILES
    struct = function(old[nm], "struct _ccu_nm {") + ";"
    assert struct == function(new[nm], "struct _ccu_nm {") + ";"
    macros = "".join(define(old[math], name) for name in ("abs(x)", "__abs_choose_expr("))
    assert macros == "".join(define(new[math], name) for name in ("abs(x)", "__abs_choose_expr("))
    functions = []
    for prefix, src in (("old_", old), ("new_", new)):
        if prefix == "new_":
            functions.append(rename(function(src[h], "static inline bool\nccu_is_better_rate_in_range("), prefix))
        functions.append(rename(function(src[c], "bool ccu_is_better_rate("), prefix))
        for sig in ("static unsigned long ccu_nm_calc_rate(", "static unsigned long ccu_nm_find_best("):
            functions.append(rename(function(src[nm], sig), prefix))

    prelude = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <limits.h>
#include <stdio.h>
typedef uint64_t u64;
#define do_div(n, b) do { (n) /= (uint32_t)(b); } while (0)
#define BIT(n) (1UL << (n))
struct clk_hw { unsigned long min, max; };
struct ccu_common { unsigned long features; struct clk_hw hw; };
static unsigned long queries;
static void clk_hw_get_rate_range(struct clk_hw *hw, unsigned long *min, unsigned long *max)
{ ++queries; *min = hw->min; *max = hw->max; }
'''
    body = r'''
static unsigned long cases, before_calls, after_calls;
static void sample(unsigned long parent, unsigned long target,
                   unsigned long nlo, unsigned long nhi, unsigned long mlo, unsigned long mhi,
                   unsigned long min, unsigned long max, bool closest)
{
    struct _ccu_nm a = {.min_n=nlo,.max_n=nhi,.min_m=mlo,.max_m=mhi}, b = a;
    struct ccu_common common = {.features=closest ? CCU_FEATURE_CLOSEST_RATE : 0,.hw={min,max}};
    queries = 0;
    unsigned long x = old_ccu_nm_find_best(&common,parent,target,&a);
    unsigned long old_count = queries;
    assert(old_count == (nhi-nlo+1)*(mhi-mlo+1));
    queries = 0;
    unsigned long y = new_ccu_nm_find_best(&common,parent,target,&b);
    assert(queries==1 && x==y && a.n==b.n && a.m==b.m);
    before_calls += old_count;
    after_calls += queries;
    ++cases;
}

int main(void)
{
    assert(sizeof(unsigned long)==8);
    const unsigned long parents[] = {1,12,24,32768,24000000};
    for (unsigned p=0; p<sizeof(parents)/sizeof(parents[0]); ++p) {
        unsigned long pr = parents[p];
        unsigned long targets[] = {0,1,pr-1,pr,pr+1,2*pr,5*pr};
        for (unsigned t=0; t<sizeof(targets)/sizeof(targets[0]); ++t) {
            unsigned long target=targets[t];
            unsigned long bounds[][2]={{0,ULONG_MAX},{target,target},{0,target},
                {target+1, target+10},{pr/2,2*pr},{100*pr,100*pr+1}};
            for (unsigned r=0;r<sizeof(bounds)/sizeof(bounds[0]);++r)
                for(unsigned closest=0; closest<2; ++closest)
                    for(unsigned nlo=1;nlo<=2;++nlo)
                        for(unsigned nhi=nlo;nhi<=4;++nhi)
                            for(unsigned mlo=1;mlo<=2;++mlo)
                                for(unsigned mhi=mlo;mhi<=5;++mhi)
                                    sample(pr,target,nlo,nhi,mlo,mhi,
                                           bounds[r][0],bounds[r][1],closest);
        }
    }
    const unsigned long ordinary[]={90000000,90316800,98000000,98304000,180000000,196000000,
                                    288000000,594000000,2400000000UL};
    for(unsigned i=0;i<sizeof(ordinary)/sizeof(ordinary[0]);++i)
        for(unsigned closest=0;closest<2;++closest) {
            sample(24000000,ordinary[i],12,256,1,64,0,3000000000UL,closest);
            sample(24000000,ordinary[i],12,256,1,2,0,3000000000UL,closest);
            sample(24000000,ordinary[i],12,256,1,64,ordinary[i],ordinary[i],closest);
        }
    struct ccu_common common={.hw={0,96000000}};
    struct _ccu_nm n={.min_n=1,.max_n=4,.min_m=1,.max_m=1};
    assert(new_ccu_nm_find_best(&common,24000000,96000000,&n)==96000000);
    common.hw.max=48000000;
    queries=0;
    assert(new_ccu_nm_find_best(&common,24000000,96000000,&n)==48000000 && queries==1);
    for (unsigned f=0;f<2;++f) {
        common.features=f?CCU_FEATURE_CLOSEST_RATE:0;
        for(unsigned long rate=0;rate<100000000;rate+=1000000) {
            queries=0;
            bool a=old_ccu_is_better_rate(&common,24000000,rate,0);
            assert(queries==1);
            queries=0;
            assert(a==new_ccu_is_better_rate(&common,24000000,rate,0) && queries==1);
        }
    }
    printf("PASS %lu ordinary searches, exact chosen n/m/rate; range queries %lu -> %lu\n",
           cases,before_calls,after_calls);
}
'''
    model = directory / "model.c"
    model.write_text(prelude + define(old[h], "CCU_FEATURE_CLOSEST_RATE") +
                     macros + struct + "\n" + "\n".join(functions) + body)
    exe = directory / "model"
    subprocess.run(["cc","-std=gnu11","-O2","-Wall","-Wextra","-Werror",
                    "-fsanitize=undefined","-fno-sanitize-recover=all",model,"-o",exe],check=True)
    subprocess.run([exe],check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("linux", type=Path)
    parser.add_argument("--prepared", type=Path, help="verify unmodified post-vendor sources too")
    args = parser.parse_args()
    with args.linux.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != LOCK:
            raise ValueError("unexpected Linux archive")
    with tempfile.TemporaryDirectory(prefix="bird-ccu-rate-") as temp:
        directory = Path(temp)
        old = {}
        with tarfile.open(args.linux, "r:xz") as tar:
            for name in FILES:
                data = tar.extractfile("linux-7.0.11/" + name).read()
                if args.prepared and (args.prepared / name).read_bytes() != data:
                    raise ValueError(f"prepared source differs: {name}")
                path = directory / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                old[name] = data.decode()
        subprocess.run(["patch", "-p1", "--batch", "--fuzz=0"], cwd=directory,
                       input=PATCH.read_bytes(), check=True)
        new = {name:(directory/name).read_text() for name in FILES}
        compile_model(old,new,directory)


if __name__ == "__main__":
    main()
