#!/usr/bin/env python3
"""Pinned SDIO ordinary lifecycle source check. No radio/traffic tests."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
R=Path("drivers/net/wireless/realtek/rtw88")
HASHES=[
    ("base","0f635a2b465e7007b6533551737e8538b70584f1abdad901f2cf4e2307089b7c","9684d8b68266d0bd70fb59fd81605ca90c548f1aca30c5a38502203829f488cd"),
    ("read-result","4fd678c01235435f75fc77642b0a9db9692045c8ea4119454cfd22d7fa2a8a0e","9684d8b68266d0bd70fb59fd81605ca90c548f1aca30c5a38502203829f488cd"),
    ("running","c7da00eb99c11213038f07560979ec94f0ef1ac1c9f6cf1e4fce7edfcaa6befa","04ee92375394e2921ccf1ab4a2c45ee847ca2f1b780a4b09860a49893afa4fae"),
    ("irq","4e999c8d2b3dfa38a620419a2b32f6656b715b9b5743cd15d58bcf934698178a","04ee92375394e2921ccf1ab4a2c45ee847ca2f1b780a4b09860a49893afa4fae"),
]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared",type=Path)
    p.add_argument("--cc",default="cc")
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="bird-sdio-maintenance-") as td:
        work=Path(td)
        (work/R).mkdir(parents=True)
        for name in ("sdio.c","sdio.h"):
            (work/R/name).write_bytes((a.prepared/R/name).read_bytes())
        for mode,cs,hs in HASHES:
            if mode!="base":
                with (ROOT/"tools/system"/f"rtw88-sdio-{mode}.patch").open("rb") as patch:
                    subprocess.run(["patch","-p1","--fuzz=0"],cwd=work,stdin=patch,check=True)
            for name,expected in (("sdio.c",cs),("sdio.h",hs)):
                if hashlib.sha256((work/R/name).read_bytes()).hexdigest()!=expected:
                    raise ValueError("unexpected prepared SDIO source: "+mode+"/"+name)
            if mode!="running":
                continue
            text=(work/R/"sdio.c").read_text()
            start=text.index("static void rtw_sdio_purge_tx_queues")
            end=text.index("static void rtw_sdio_deep_ps_enter",start)
            rx=text.index("static void rtw_sdio_rx_isr")
            after=text.index("static void rtw_sdio_handle_interrupt",rx)
            (work/"sdio-lifecycle.inc").write_text(text[start:end]+text[rx:after])
            exe=work/"oracle"
            subprocess.run([a.cc,"-std=c11","-O2","-Wall","-Wextra","-Werror",
                            "-I",str(work),str(HERE/"rtw88-sdio-lifecycle-check.c"),"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True,timeout=15)


if __name__=="__main__":
    main()
