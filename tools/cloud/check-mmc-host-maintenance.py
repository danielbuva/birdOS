#!/usr/bin/env python3
"""Pinned MMC host maintenance, valid descriptors and ordinary stop results.

No physical DMA, external targets, live media or hardware fault tests.
"""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
HOST=Path("drivers/mmc/host/sunxi-mmc.c")
SD=Path("drivers/mmc/core/sd.c")
BASE_HOST="71a3347ab5976e5781ba9cf061818397a7961effe2533ee6ade56f6031412549"
STOP="0d81264ad359d308280cf3d649063d54cefd4ed11cab3fd7bbd2a5253a9cd1c9"
DMA="83b710aad9e51488ff14dfb84570dbe779ecee66031f47d0f05906837a36e88e"
BASE_SD="40baf005fcff594fcfa8cda176eb363d21797189f14754805bf3140b7f6d2113"
NOIO="a473f8fd897ee1ae4dc52f37547276fc6429d50056e0a3a96aa86c891ef689b3"


def verify(path,expected):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
        raise ValueError("unexpected prepared MMC source")


def oracle(work,text,cc,candidate):
    a=text.index("static void sunxi_mmc_init_idma_des(")
    b=text.index("static int sunxi_mmc_map_dma(",a)
    (work/"mmc-idma-functions.inc").write_text(text[a:b])
    (work/"mmc-idma-flags.inc").write_text("\n".join(
        line for line in text.splitlines() if line.startswith("#define SDXC_IDMAC_DES0_"))+"\n")
    a=text.index("if (!(ri & SDXC_COMMAND_DONE) || (ri & SDXC_INTERRUPT_ERROR_BIT)) {")
    b=text.index("\n}",a)
    (work/"mmc-stop.inc").write_text(text[a:b]+"\n")
    exe=work/"oracle"
    subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror","-Wno-sign-compare",
                    "-I",str(work),*(["-DBIRD_CANDIDATE"] if candidate else []),
                    str(HERE/"mmc-host-maintenance-check.c"),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=15)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared",type=Path)
    p.add_argument("--cc",default="cc")
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="bird-mmc-host-review-") as td:
        work=Path(td)
        for path,sha in ((HOST,BASE_HOST),(SD,BASE_SD)):
            target=work/path
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes((a.prepared/path).read_bytes())
            verify(target,sha)
        oracle(work,(work/HOST).read_text(),a.cc,False)
        for name,path,sha in (("mmc-sunxi-stop-result",HOST,STOP),
                              ("mmc-sunxi-mapped-sg",HOST,DMA),
                              ("mmc-sd-cache-noio",SD,NOIO)):
            with (ROOT/"tools/system"/(name+".patch")).open("rb") as patch:
                subprocess.run(["patch","-p1","--fuzz=0"],cwd=work,stdin=patch,check=True)
            verify(work/path,sha)
        oracle(work,(work/HOST).read_text(),a.cc,True)
        # The exact SD source digest includes the two changed allocation
        # sites; no block layer or allocator behavior claimed by this oracle.
        before=(a.prepared/SD).read_text()
        after=(work/SD).read_text()
        assert after.count("kzalloc(512, GFP_NOIO)")==before.count("kzalloc(512, GFP_NOIO)")+2
        print("two cache-related GFP_NOIO allocations verified")


if __name__=="__main__":
    main()
