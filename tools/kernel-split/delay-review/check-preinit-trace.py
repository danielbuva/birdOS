#!/usr/bin/env python3
"""Profile actual, fully loaded control or reordered kernel up to synthetic /init.

Uses the ordinary QEMU plugin API, not a fault simulation or usable menu.
Inputs must be the exact linked Image/ELF and static test BusyBox.
"""
import argparse
import bisect
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import time
from elftools.elf.elffile import ELFFile

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("qemu","image","elf","busybox","module","plugin","trace_dir","dtb","revised_dtb"):
        p.add_argument(arg,type=lambda x:Path(x).resolve())
    p.add_argument("--require-zero",action="store_true",help="require no late-region reads, writes or instruction hits")
    a=p.parse_args()
    assert a.module.name=="uhid.ko", "only matched UHID diagnostic"
    a.trace_dir.mkdir(exist_ok=True)
    spec=importlib.util.spec_from_file_location("delay",Path(__file__).with_name("check-delay-module.py"))
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    with a.elf.open("rb") as f:
        e=ELFFile(f); syms=list(e.get_section_by_name(".symtab").iter_symbols())
        vals={s.name:s["st_value"] for s in syms}
        va=vals["_text"]
        if "bird_late" in vals:
            begin=vals["bird_late"]-va; end=vals["bird_late_end"]-va
        else:
            if a.require_zero: p.error("--require-zero needs a reordered image")
            begin=0; end=(vals["_etext"]-va + 4095) & ~4095
        funcs=sorted((s["st_value"]-va,s["st_size"],s.name) for s in syms
                     if s["st_info"]["type"]=="STT_FUNC" and va+begin<=s["st_value"]<va+end)
    with a.busybox.open("rb") as f:
        e=ELFFile(f)
        assert e.header["e_type"]=="ET_EXEC","requires fixed-entry diagnostic BusyBox"
        entry=e.header["e_entry"]
    starts=[x[0] for x in funcs]
    allfuncs=sorted((s["st_value"]-va,s["st_size"],s.name) for s in syms
                    if s["st_info"]["type"]=="STT_FUNC" and s["st_size"] and s["st_value"]>=va)
    allstarts=[x[0] for x in allfuncs]
    for dtb in (a.dtb,a.revised_dtb):
        with tempfile.TemporaryDirectory(prefix="bird-preinit-trace-") as tmp:
            w=Path(tmp); initrd=m.archive(w,a.busybox,a.module,"ordinary")
            card=w/"card"
            with card.open("wb") as f: f.truncate(64<<20)
            trace=w/"trace"; ser=w/"serial"
            # H700 model load address matches the existing trace.c study.
            plugin=f"file={a.plugin},va={va:#x},pa=0x40200000,begin={begin:#x},end={end:#x},entry={entry:#x},out={trace}"
            cmd=[str(a.qemu),"-M","h700","-m","2G","-display","none","-monitor","none",
                 "-serial",f"file:{ser}","-accel","tcg,thread=single","-kernel",str(a.image),
                 "-dtb",str(dtb),"-initrd",str(initrd),"-append","quiet fbcon=map:1 panic=5 bird.delay=0",
                 "-drive",f"if=sd,index=0,format=raw,file={card}","-plugin",plugin]
            with (w/"stderr").open("wb") as err:
                proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=err,
                                      env={**os.environ,"H700_SLOW":os.environ.get("H700_SLOW","5")})
                try:
                    deadline=time.monotonic()+60; msg=""
                    while time.monotonic()<deadline and proc.poll() is None:
                        msg=ser.read_text(errors="replace") if ser.exists() else ""
                        if "BIRD_DELAY END" in msg: break
                        time.sleep(.05)
                    assert "BIRD_DELAY END ordinary loaded" in msg,(msg[-1500:],(w/"stderr").read_text(errors="replace")[-1500:])
                    lines=trace.read_text().splitlines()
                    assert lines and lines[-1].startswith("END "),lines[-3:]
                    hits=set(); unknown=0; sources={"R":set(),"W":set()}; targets={"R":set(),"W":set()}
                    for l in lines[:-1]:
                        fields=l.split()
                        if fields[0]=="A":
                            _,kind,off,target=fields
                            x=int(off,16); targets[kind].add(int(target,16)); idx=bisect.bisect_right(allstarts,x)-1
                            if idx>=0 and allfuncs[idx][0]<=x<allfuncs[idx][0]+allfuncs[idx][1]:
                                sources[kind].add(allfuncs[idx][2])
                            else: sources[kind].add("<unattributed>")
                            continue
                        _,off=fields; x=int(off,16); idx=bisect.bisect_right(starts,x)-1
                        if idx>=0 and funcs[idx][0]<=x<funcs[idx][0]+funcs[idx][1]: hits.add(funcs[idx][2])
                        else: unknown+=1
                    (a.trace_dir/(dtb.stem+".names")).write_text("\n".join(sorted(hits))+"\n")
                    print(dtb.name,lines[-1],"unique function names",len(hits),"unattributed insns",unknown,flush=True)
                    print("access source functions", {k:sorted(v) for k,v in sources.items()},flush=True)
                    print("access targets", {k:[hex(x) for x in sorted(v)] for k,v in targets.items()},flush=True)
                    if a.require_zero:
                        assert not hits and not unknown and not targets["R"] and not targets["W"], lines[-1]
                finally:
                    if proc.poll() is None: proc.kill()
                    proc.wait()
if __name__=="__main__": main()
