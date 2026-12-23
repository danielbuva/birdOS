#!/usr/bin/env python3
"""Verify the pinned MMC request-preparation backport, host lifecycle only.

Input is a disposable source tree made by current kernel.sh --prepare-only.
The input is read only; only a temporary copy is patched.
"""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FILE = "drivers/mmc/core/queue.c"
BASE = "a282f15d9a83ca3a995fc7164e2eda6d1e3fdcc496194f55abeefefb045aae35"
TRIAL = "c4d4a8c9189963a46af784f5bb67bd9bd054e171dc1aca79c18015aed8f6f1b1"


def check(work, source, sha, cc, candidate):
    content = source.read_bytes()
    if hashlib.sha256(content).hexdigest() != sha:
        raise ValueError("unexpected prepared queue.c")
    text = content.decode()
    fn = text.index("static blk_status_t mmc_mq_queue_rq(")
    a = text.index("if (!(req->rq_flags & RQF_DONTPREP)) {", fn)
    b = text.index("\n\t}", a)+3
    (work/"queue-prepare.inc").write_text(text[a:b]+"\n")
    exe = work/"oracle"
    subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror",
                    "-I",str(work),*(["-DBIRD_CANDIDATE"] if candidate else []),
                    str(HERE/"mmc-request-reset-check.c"),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=15)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared",type=Path)
    p.add_argument("--cc",default="cc")
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="bird-mmc-request-") as td:
        work=Path(td)
        src=work/FILE
        src.parent.mkdir(parents=True)
        src.write_bytes((a.prepared/FILE).read_bytes())
        check(work,src,BASE,a.cc,False)
        with (ROOT/"tools/system/mmc-request-reset.patch").open("rb") as patch:
            subprocess.run(["patch","-p1","--fuzz=0"],cwd=work,stdin=patch,check=True)
        check(work,src,TRIAL,a.cc,True)


if __name__=="__main__":
    main()
