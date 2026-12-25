#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host-linked BSS names and guest touched bytes on an ordinary 10k film.
Matched by unique symbol name and exact size only; not RSS, not proof that
unused capacity can be removed. Explicitly report all unknown kernel I/O.
"""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("repo", type=Path)
p.add_argument("out", type=Path)
p.add_argument("looks", nargs="*")
p.add_argument("--expect-head", required=True)
p.add_argument("--clang", required=True, type=Path)
p.add_argument("--nm", required=True, type=Path)
p.add_argument("--qemu", required=True, type=Path)
p.add_argument("--plugin", required=True, type=Path)
p.add_argument("--sysroot", required=True, type=Path)
p.add_argument("--gcc-toolchain", required=True, type=Path)
a = p.parse_args()
repo, out = a.repo.resolve(), a.out.resolve()
if repo == out or repo in out.parents:
    p.error("scratch outside checkout required")
head = subprocess.check_output(["git", "-C", repo, "rev-parse", "HEAD"], text=True).strip()
if not head.startswith(a.expect_head):
    p.error("source identity")
out.mkdir(exist_ok=False)
spec = importlib.util.spec_from_file_location("matrix", repo / "tools/cloud/theme-host-matrix.py")
matrix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(matrix)
root = a.sysroot.resolve()
clang, nm, qemu, plugin = (x.resolve() for x in (a.clang, a.nm, a.qemu, a.plugin))
env = dict(os.environ)
compiler = [
    clang, "--target=aarch64-linux-gnu", f"--sysroot={root}",
    f"--gcc-toolchain={a.gcc_toolchain.resolve()}",
    f"-B{root}/usr/aarch64-linux-gnu/bin/", f"-I{root}/usr/include",
    f"-L{root}/usr/lib/aarch64-linux-gnu", "-fuse-ld=lld", "-std=gnu11",
    "-O2", "-w", "-static", "-fno-pie", "-no-pie",
]
guest = [qemu, "-L", root / "usr/aarch64-linux-gnu", "-E",
         f"LD_LIBRARY_PATH={root}/usr/lib/aarch64-linux-gnu:{root}/usr/aarch64-linux-gnu/lib"]
inventory = sorted(x.parent.name for x in (repo / "launcher").glob("*/look.h"))
if set(a.looks) - set(inventory):
    p.error("unknown look")

def map_bss(path):
    inside, base, total, symbols = False, 0, 0, []
    for line in path.read_text().splitlines():
        m = re.match(r"^\s*([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+(\d+)(\s+)(\S.*)$", line)
        if not m:
            continue
        addr, lma, size, align, gap, name = m.groups()
        addr, size = int(addr, 16), int(size, 16)
        if len(gap) == 1:
            if inside:
                break
            if name == ".bss":
                inside, base, total = True, addr, size
            continue
        if inside and len(gap) >= 16 and size and not name.startswith("$"):
            symbols.append(dict(name=name, addr=addr, size=size))
    if not total or not symbols:
        raise RuntimeError("no linked BSS inventory in map")
    # Distinct overlapping entries or out-of-section addresses are not a
    # trustworthy named-byte inventory. Exact aliases count once.
    unique = sorted({(x["addr"],x["size"]):x for x in symbols}.values(),
                    key=lambda x:x["addr"])
    end = base
    for x in unique:
        if x["addr"] < end or x["addr"] + x["size"] > base + total:
            raise RuntimeError("overlapping or out-of-section map symbols")
        end = x["addr"] + x["size"]
    return total, unique

def symbols(exe):
    raw = matrix.run([nm, "-S", exe], env=env).stdout
    bss, marker = {}, {}
    for line in raw.splitlines():
        f = line.split()
        if len(f) != 4:
            continue
        addr, size, kind, name = f
        addr, size = int(addr, 16), int(size, 16)
        if kind in "bB" and size:
            bss.setdefault(name, []).append((addr, size))
        if name in ("touch_begin", "touch_end"):
            marker[name] = addr
    if len(marker) != 2 or not bss:
        raise RuntimeError("missing hosted markers or BSS")
    return bss, marker

def count_bits(data, start, size):
    off = start % 8
    part = data[start // 8:(start + size + 7) // 8]
    return ((int.from_bytes(part, "little") >> off) & ((1 << size) - 1)).bit_count()

def execute(exe, root, plan, log, opts=()):
    h, n = hashlib.sha256(), 0
    with log.open("wb") as f:
        proc = subprocess.Popen([str(x) for x in ["timeout", "180", *guest, *opts, exe, root, plan]],
                                stdout=subprocess.PIPE, stderr=f, env=env)
        for chunk in iter(lambda: proc.stdout.read(1024*1024), b""):
            h.update(chunk)
            n += len(chunk)
        rc = proc.wait()
    if rc or n % (720*480*4):
        raise RuntimeError(f"film failed rc={rc}, bytes={n}")
    s = log.read_text()
    return (h.hexdigest(), n // (720*480*4), matrix.observations(s)), s

def route_ok(sig):
    rows = {x["label"]: x for x in sig[2]}
    return (rows.get("before", {}).get("view") == 3
            and rows["before"]["catalog"] == 10000
            and rows.get("released", {}).get("view") == 3)

results = []
with tempfile.TemporaryDirectory(prefix="bss-", dir=out) as tmp:
    work = Path(tmp)
    card = work / "card"
    catalog = matrix.owner_card(repo, card, 10000)
    src = matrix.film_source(repo, work).read_text()
    marker = "int main(int argc, char **argv) {"
    hook = ('__attribute__((used,noinline)) void touch_begin(void){__asm__ volatile("":::"memory");}\n'
            '__attribute__((used,noinline)) void touch_end(void){__asm__ volatile("":::"memory");}\n')
    if src.count(marker) != 1 or src.count("    int action = application();") != 1:
        raise RuntimeError("film adapter changed")
    adapter = work / "film-touch.c"
    adapter.write_text(src.replace("static long film_wait(", "extern void touch_end(void);\nstatic long film_wait(", 1)
                       .replace("            exit(0);", "            touch_end();\n            exit(0);", 1)
                       .replace(marker, hook + marker)
                       .replace("    int action = application();",
                                "    touch_begin();\n    int action = application();\n    touch_end();"))
    wrapper = work / "map-cc"
    wrapper.write_text('#!/bin/bash\nset -e\nargs=("$@"); out=\n'
                       'for ((i=0;i<${#args[@]};i++));do if [[ ${args[i]} == -o ]];then out=${args[i+1]};fi;done\n'
                       'test -n "$out"\nexec "$BIRD_BSS_CC" "$@" "-Wl,-Map,$out.map"\n')
    wrapper.chmod(0o755)
    for name in a.looks or inventory:
        row = {"look": name}
        results.append(row)
        if name in ("wheelbird", "plumage"):
            row.update(status="OWNER REVIEW" if name != "plumage" else "UNAVAILABLE")
        else:
            try:
                with tempfile.TemporaryDirectory(prefix=name+"-", dir=work) as td:
                    td = Path(td)
                    built = td / "linked"
                    matrix.run(["sh", repo / "tools/look/build.sh", name, built],
                               env={**env, "CC": str(wrapper), "BIRD_BSS_CC": str(clang)}, timeout=120)
                    for profile in ("later", "early"):
                        r = {"status": "UNVERIFIED"}
                        row[profile] = r
                        try:
                            binary = built / ("bird-launcher" if profile == "later" else "bird-launcher-early")
                            total, linked = map_bss(Path(str(binary)+".map"))
                            r["linked_bss_bytes"] = total
                            if profile == "early":
                                r.update(status="LINKED_ONLY",
                                         symbols=sorted([{"name":x["name"],"reserved":x["size"]}
                                                         for x in {(x["addr"],x["size"]):x for x in linked}.values()],
                                                        key=lambda x:-x["reserved"]),
                                         detail="early embedded catalogue before storage handoff; 10k route measured on later build")
                                continue
                            exe = td / "film-later"
                            matrix.run([*compiler, f'-DBIRD_LOOK="{name}/look.h"', "-o", exe, adapter],
                                       env=env, timeout=120)
                            syms, pc = symbols(exe)
                            lo = min(v[0] for values in syms.values() for v in values)
                            hi = max(v[0]+v[1] for values in syms.values() for v in values)
                            plan = td / "later.plan"
                            for keys in ("aaa", "aa", "aaaa"):
                                plan.write_text("1000 p initial\n"+ "".join(f"500 {key}\n300 p key{i:02d}\n" for i,key in enumerate(keys))
                                                +"300 p before\n0 D\n1200 p held\n0 ^\n300 p released\n")
                                root1 = td / ("control-"+keys)
                                matrix.clone_large(card, root1)
                                control, _ = execute(exe, root1, plan, out/f"{name}.later.control-{keys}.log")
                                if route_ok(control):
                                    break
                            else:
                                raise RuntimeError("no ordinary 10k game route")
                            root2 = td / "trace"
                            matrix.clone_large(card, root2)
                            bitmap = td / "later.bits"
                            trace, log = execute(exe, root2, plan, out/f"{name}.later.traced.log",
                                                 ["-plugin",f'{plugin},lo={lo:#x},hi={hi:#x},begin={pc["touch_begin"]:#x},end={pc["touch_end"]:#x},out={bitmap}'])
                            if control != trace or "bird-bss: complete" not in log:
                                raise RuntimeError("trace/control or marker mismatch")
                            raw = bitmap.read_bytes()
                            span = ((hi-lo+63)//64)*8
                            if len(raw) != span*2:
                                raise RuntimeError("bad bitmap size")
                            reads,writes = raw[:span],raw[span:]
                            union = (int.from_bytes(reads,"little")|int.from_bytes(writes,"little")).to_bytes(span,"little")
                            matched, entries = 0, []
                            native_names = Counter(s["name"] for s in linked)
                            host_ranges = Counter(v for values in syms.values() for v in values)
                            for s in linked:
                                x = {"name":s["name"],"reserved":s["size"]}
                                candidates = syms.get(s["name"],[])
                                if (native_names[s["name"]] == 1 and len(candidates) == 1
                                        and candidates[0][1] == s["size"] and host_ranges[candidates[0]] == 1):
                                    start, size = candidates[0][0]-lo,s["size"]
                                    x.update(read=count_bits(reads,start,size),written=count_bits(writes,start,size),
                                             touched=count_bits(union,start,size))
                                    matched += size
                                else:
                                    x["status"] = "unmatched hosted symbol"
                                entries.append(x)
                            r.update(status="MEASURED",linked_named_bytes=sum(x["reserved"] for x in entries),
                                     matched_linked_bytes=matched,
                                     matched_touched_bytes=sum(x.get("touched",0) for x in entries),
                                     symbols=sorted(entries,key=lambda x:-x["reserved"]),route=keys,film_sha256=trace[0],
                                     film_frames=trace[1],
                                     other_syscalls={int(n):{"calls":int(count),"direct_bss_range_argument":int(direct)}
                                                     for n,count,direct in re.findall(r"^bird-bss-other: (\d+) (\d+) (\d+)$",log,re.M)})
                        except Exception as e:
                            r.update(status="UNVERIFIED",detail=str(e),stderr=getattr(e,"stderr","")[-1800:] if getattr(e,"stderr",None) else "")
                    row["status"] = "MEASURED" if row["later"]["status"]=="MEASURED" and row["early"]["status"]=="LINKED_ONLY" else "PARTIAL"
            except Exception as e:
                row.update(status="UNVERIFIED",detail=str(e))
        print(name,row["status"],{k:(row.get(k,{}).get("matched_linked_bytes"),row.get(k,{}).get("matched_touched_bytes"),
                                             row.get(k,{}).get("detail")) for k in ("early","later")},flush=True)
        destination = out/"results.json"
        draft = out/"results.tmp"
        draft.write_text(json.dumps({"source":head,"catalog_sha256":matrix.digest(catalog),"scope":__doc__,"rows":results},indent=2)+"\n")
        draft.replace(destination)
