#!/usr/bin/env python3
"""H700 guest: check independent registrations move before unchanged barrier.

The control and candidate are the same normal kernel config/toolchain.
Trace order uses initcall_debug; do not infer timing or physical rails.
"""
import argparse
from collections import Counter, defaultdict
import gzip
import importlib.util
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
from elftools.elf.elffile import ELFFile

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("boot_order",HERE/"check-boot-order.py")
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
EXTRA_INIT=r'''
static void registration_inventory(void)
{
    mkdir("/proc",0755);
    mount("proc","/proc","proc",0,0);
    char line[256];
    FILE *f=fopen("/proc/filesystems","r");
    while(f && fgets(line,sizeof line,f)) {
        char *name=line + strcspn(line,"\t");
        if (*name=='\t') name++;
        name[strcspn(name,"\r\n")]=0;
        if (*name) printf("FS %s\n",name);
    }
    if(f) fclose(f);
    DIR *d=opendir("/sys/class/regulator"); struct dirent *de;
    while(d && (de=readdir(d))) {
        if(de->d_name[0]=='.') continue;
        char path[256];
        snprintf(path,sizeof path,"/sys/class/regulator/%.80s/name",de->d_name);
        f=fopen(path,"r");
        if(f && fgets(line,sizeof line,f)) {
            line[strcspn(line,"\r\n")]=0;
            printf("REG %s\n",line);
        }
        if(f) fclose(f);
    }
    if(d) closedir(d);
}
'''
INIT=base.INIT.replace("int main(void)",EXTRA_INIT+"\nint main(void)").replace(
    "    int n = klogctl", "    registration_inventory();\n    int n = klogctl")

def device_initcalls(path):
    """Decode actual PREL32 initcall table from matching arm64 vmlinux."""
    with path.open("rb") as f:
        e=ELFFile(f)
        symbols=list(e.get_section_by_name(".symtab").iter_symbols())
        vals={s.name:s["st_value"] for s in symbols}
        start,end=vals["__initcall6_start"],vals["__initcall7_start"]
        sec=next(s for s in e.iter_sections() if s["sh_addr"]<=start and end<=s["sh_addr"]+s["sh_size"])
        raw=sec.data()[start-sec["sh_addr"]:end-sec["sh_addr"]]
        assert len(raw)%4==0 and raw, "not the expected PREL32 table"
        names=defaultdict(set)
        for s in symbols:
            if s["st_info"]["type"]=="STT_FUNC": names[s["st_value"]].add(s.name)
        calls=[]
        for i,(off,) in enumerate(struct.iter_unpack("<i",raw)):
            addr=start+4*i+off
            assert names[addr],(path,"unresolved device initcall index",i)
            calls.append(names[addr])
        return calls

def trace(text,candidate,device_calls):
    # The fixture copies the dmesg ring after first NODE; avoid duplicate lines.
    part=text.split("NODE ",1)[0]
    lines=part.splitlines()
    def index(pattern):
        matches=[i for i,l in enumerate(lines) if re.search(pattern,l)]
        assert matches,(pattern,part[-2000:])
        return matches[0]
    barrier=index(r"initcall pmic_ready_initcall\+.* returned 0")
    assert index(r"AXP717 found")<barrier
    for name in ("init_squashfs_fs","fuse_init"):
        begin=index(r"calling\s+"+name+r"\+")
        done=index(r"initcall "+name+r"\+.* returned 0")
        assert begin<done
        assert (done<barrier) if candidate else (barrier<begin),(name,candidate,barrier,begin,done)
    # Verify each linked device-level initcall has a recorded call after
    # the barrier. Aliases at identical addresses are accepted; not a
    # test of asynchronous hardware rail state or arbitrary probe paths.
    calls=[]
    for i,l in enumerate(lines):
        m=re.search(r"calling\s+(\S+?)\+",l)
        if m: calls.append((i,m[1]))
    pos=0
    for names in device_calls:
        while pos<len(calls) and calls[pos][1] not in names: pos+=1
        assert pos<len(calls),("unobserved device initcall",sorted(names))
        assert calls[pos][0]>barrier,("device level before PMIC settle",calls[pos])
        pos+=1
    fs=Counter(re.findall(r"^FS (\S+)$",text,re.M))
    regulators=Counter(re.findall(r"^REG (.+)$",text,re.M))
    assert {"squashfs","fuse","fusectl"}<=set(fs),fs
    assert regulators, "no regulator inventory"
    return fs,regulators,len(device_calls)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("qemu","dtb","revised_dtb","control","candidate","control_elf","candidate_elf"):
        p.add_argument(name,type=lambda x:Path(x).resolve())
    a=p.parse_args()
    tables=[device_initcalls(a.control_elf),device_initcalls(a.candidate_elf)]
    assert len(tables[0])==len(tables[1])+2
    moved={"init_squashfs_fs","fuse_init"}
    assert [x for x in tables[0] if not (x&moved)]==tables[1], "unexpected device initcall change"
    base.CMDLINE+=" initcall_debug loglevel=8 ignore_loglevel"
    with tempfile.TemporaryDirectory(prefix="bird-pmic-overlap-") as temp:
        w=Path(temp)
        (w/"init.c").write_text(INIT)
        subprocess.run([os.environ.get("CC","aarch64-linux-gnu-gcc"),"-O2","-static",
                        "-o",w/"init",w/"init.c"],check=True)
        archive=subprocess.run(["cpio","--quiet","-o","-H","newc"],input=b"init\n",
                               cwd=w,stdout=subprocess.PIPE,check=True).stdout
        (w/"initrd").write_bytes(gzip.compress(archive))
        with (w/"card").open("wb") as f: f.truncate(64<<20)
        for dtb in (a.dtb,a.revised_dtb):
            for slow in base.SLOW:
                control=trace(base.boot(a.qemu,dtb,a.control,w,slow),False,tables[0])
                candidate=trace(base.boot(a.qemu,dtb,a.candidate,w,slow),True,tables[1])
                assert control[:2]==candidate[:2],(dtb.name,slow,control,candidate)
                print(dtb.name,slow,"device level calls after settle",control[2],candidate[2],
                      "filesystems",sum(control[0].values()),"regulators",sum(control[1].values()),flush=True)
    print("PASS 12 traced guests: selected FS registrations before intact PMIC barrier; device-level calls after it.")
if __name__=="__main__": main()
