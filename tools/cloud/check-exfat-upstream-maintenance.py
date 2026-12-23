#!/usr/bin/env python3
"""Check eight pinned defensive exFAT source reviews, valid metadata only.

Input is the current disposable prepared kernel tree; never modify it.
Verify exact source hashes after every patch and compile the existing-entry
metadata preservation oracle. No malformed-image or device reproduction.
"""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
STAGES=[
    ("base","4ec3b4bb92c4f54d38ca628c86298ab5595118a57fdfe950ee59b167298ee2c7"),
    ("preserve-secondary","72bd53f21e642f0fe221bf2298225d24e08417690488b5cf3208b4c8ed962dd3"),
    ("move-order","72a001f84a62f33335ff294bd950544d9cebc9ec24d6049d169bfee36090fcde"),
    ("cluster-accounting","e1bb19ee9578302c99390d9487896276c76dd6c7d1f03b424fa14a4075a4df06"),
    ("bitmap-lock","d72ec242f464674b0eb574d32c770103dcee4b474dda5e5ebe3fe59e86fc87c4"),
    ("dir-zero-cleanup","0cc628a9037cf51f295c8b40203e4563c9bada6e049950665c4629600da86343"),
    ("entry-cleanup","3655cc479be9c3bbc86819e8be87b715232121a8af8e36a15b77ee21b1ac232c"),
    ("remount-dirty","a852f05fb7ed5d70b046dfa244961f89ab610be391914b3903f3d8d4ef742096"),
    ("entry-lifetime","96e49a775e142696425bc73d9fc1057a14d18f4807e819e7a2f3cf5f9c356eb3"),
]


def verify(src,expected):
    d=hashlib.sha256()
    for f in sorted(src.iterdir()):
        if f.suffix in (".c",".h"):
            d.update((f.name+" "+hashlib.sha256(f.read_bytes()).hexdigest()+"\n").encode())
    if d.hexdigest()!=expected:
        raise ValueError("unexpected prepared exFAT source digest")


def between(text,a,b):
    start=text.index(a)
    return text[start:text.index(b,start)]


def oracle(src,work,cc):
    f=(src/"exfat_fs.h").read_text();d=(src/"dir.c").read_text();m=(src/"misc.c").read_text()
    types=(between(f,"#define ES_IDX_FILE","#define EXFAT_FILENAME_ENTRY_NUM")
           +between(f,"#define TYPE_UNUSED","#define MAX_CHARSET_SIZE")
           +"#define MAX_NAME_LENGTH 255\n"
           +between(f,"struct exfat_uni_name {","/* directory structure */"))
    for line in f.splitlines():
        if line.startswith(("#define CS_DEFAULT","#define CS_DIR_ENTRY")):
            types+=line+"\n"
    (work/"entry-types.inc").write_text(types)
    funcs=(between(m,"u16 exfat_calc_chksum16(","u32 exfat_calc_chksum32(")
           +between(d,"unsigned int exfat_get_entry_type(","static void exfat_init_stream_entry(")
           +between(d,"static void exfat_init_name_entry(","void exfat_init_dir_entry(")
           +between(d,"void exfat_init_ext_entry(","int exfat_put_dentry_set("))
    (work/"entry-functions.inc").write_text(funcs)
    exe=work/"oracle"
    subprocess.run([cc,"-std=gnu11","-O2","-Wall","-Wextra","-Werror",
                    "-I",str(work),"-I",str(src),str(HERE/"exfat-secondary-check.c"),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=15)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared",type=Path)
    p.add_argument("--cc",default="cc")
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="bird-exfat-review-") as td:
        work=Path(td)
        src=work/"fs/exfat"
        shutil.copytree(a.prepared/"fs/exfat",src)
        for name,expected in STAGES:
            if name!="base":
                with (ROOT/"tools/system"/f"exfat-review-{name}.patch").open("rb") as patch:
                    subprocess.run(["patch","-p1","--fuzz=0"],cwd=work,stdin=patch,check=True)
            verify(src,expected)
            print(f"verified {name}",flush=True)
        oracle(src,work,a.cc)


if __name__=="__main__":
    main()
