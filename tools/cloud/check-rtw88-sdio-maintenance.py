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
    ("base","07dd361d4e36599716e580839b7ed88cfc480083082105e2bfbcd53d793f0306","9684d8b68266d0bd70fb59fd81605ca90c548f1aca30c5a38502203829f488cd"),
    ("read-result","937db2679a7de834b97494ee83ca177b51af510c35bd4ab0b095dda415317629","9684d8b68266d0bd70fb59fd81605ca90c548f1aca30c5a38502203829f488cd"),
    ("running","39abdbad49db222ed097bfbbe89b6a56f9ef662fe5c5eff2bcc91d4f25d25129","04ee92375394e2921ccf1ab4a2c45ee847ca2f1b780a4b09860a49893afa4fae"),
    ("irq","4b682ebffe84bff195616085347abf49432b26206aab71d364f5bacc9e42bb45","04ee92375394e2921ccf1ab4a2c45ee847ca2f1b780a4b09860a49893afa4fae"),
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
