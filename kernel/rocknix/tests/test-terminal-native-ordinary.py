#!/usr/bin/env python3
"""T3x: actual Terminal cells/rendering with recipe-pinned libvterm and Spleen.

BIRD_TERMINAL_SOURCE points at an extracted libvterm/ and spleen/ source pair:
libvterm 9d6d2112335080312ef8c36667fa717ded4f7daf; Spleen
0493c34e22791824767c618fed42c434b477662c, as apps/terminal/upstream.tsv specifies.
No downloader or shell session is run by the test.
"""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
KIT=ROOT/"apps/kit"


def pinned_sources():
    path=os.environ.get("BIRD_TERMINAL_SOURCE")
    if not path:
        print("SKIP: extracted pinned libvterm/Spleen sources required (BIRD_TERMINAL_SOURCE)")
        sys.exit(77)
    d=Path(path).resolve()
    paths=sorted([p for r in (d/"libvterm/src",d/"libvterm/include") for p in r.rglob("*")
                  if p.is_file() and not (p.parent.name=="encoding" and p.suffix==".inc")]
                 +[d/"libvterm/tbl2inc_c.pl",d/"spleen/spleen-8x16.bdf",d/"spleen/spleen-12x24.bdf"])
    h=hashlib.sha256()
    for p in paths:
        h.update(str(p.relative_to(d)).encode()+b"\0"+hashlib.sha256(p.read_bytes()).digest())
    assert len(paths)==20 and h.hexdigest()=="075c9dae8e26dd50a4cd0f385f4da72709616cac9625934e07a0e4fefbd9b27c"
    return d


def prepare(work, d):
    for part in ("libvterm/src","libvterm/include"):
        shutil.copytree(d/part,work/part)
    for table in (work/"libvterm/src/encoding").glob("*.tbl"):
        with table.with_suffix(".inc").open("wb") as out:
            subprocess.run(["perl","-CSD",d/"libvterm/tbl2inc_c.pl",table],stdout=out,check=True)
    with (work/"font.h").open("wb") as out:
        subprocess.run([sys.executable,"-B",ROOT/"apps/terminal/font.py",d/"spleen"],stdout=out,check=True)
    return sorted((work/"libvterm/src").glob("*.c"))


def main():
    cc=os.environ.get("CC") or shutil.which("cc")
    if not cc or not shutil.which("perl"):
        print("SKIP: host C compiler and Perl required")
        return 77
    d=pinned_sources()
    with tempfile.TemporaryDirectory(prefix="bird-terminal-native-") as tmp:
        work=Path(tmp)
        sources=prepare(work,d)
        common=["-std=gnu11","-O1","-DBIRD_TERMINAL_INITIAL_REFERENCE","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                "-I",work,"-I",work/"libvterm/include","-I",work/"libvterm/src","-I",KIT]
        for device in (None,"rg35xxsp","rgcubexx"):
            flags=common+([f'-DBIRD_CONTRACT_HEADER="{ROOT/"devices"/device/"bird-device-contract.h"}"'] if device else [])
            binary=work/("terminal-"+(device or "default"))
            subprocess.run([cc,*flags,HERE/"terminal-native-ordinary-host.c",KIT/"bird-kit.c",
                            KIT/"qrcodegen.c",*sources,"-lutil","-o",binary],check=True)
            for size in ("large","small"):
                subprocess.run([binary,size],check=True,timeout=30)
    return 0


if __name__=="__main__":
    sys.exit(main())
