#!/usr/bin/env python3
"""Resolve two narrow storage-only Kconfig proposals on disposable outputs.

Supply the pinned Linux source (prefer canonical prepared tree) and its
normal resolved config. No edits to source/recipe or selected settings.
"""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

KEEP={
    "BLK_DEV_BSG_COMMON":"y","BLK_DEV_BSGLIB":"y","BLK_DEV_BSG":"y",
    "SCSI_MOD":"m","SCSI_COMMON":"m","SCSI":"m","BLK_DEV_SD":"m",
    "BLK_DEV_SR":"m","CHR_DEV_SG":"m","USB_STORAGE":"m","USB_UAS":"m",
}
TRIALS={
    "sas":(["SCSI_SAS_LIBSAS","SCSI_SAS_ATTRS"],{
        "SCSI_SAS_ATTRS m -> n","SCSI_SAS_LIBSAS m -> n","-SCSI_SAS_HOST_SMP y"}),
    "raid":(["RAID_ATTRS"],{"RAID_ATTRS m -> n"}),
}


def value_map(path):
    return dict(line.split("=",1) for line in path.read_text().splitlines()
                if line.startswith("CONFIG_") and "=" in line)


def resolve(source,work,a):
    subprocess.run(["make","-s","-C",str(source),"ARCH=arm64",
                    "CROSS_COMPILE="+a.cross_compile,"O="+str(work),"olddefconfig"],check=True)


def guard(path):
    values=value_map(path)
    for symbol,expected in KEEP.items():
        if values.get("CONFIG_"+symbol)!=expected:
            raise ValueError("preserved SCSI/USB option changed: "+symbol)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kernel",type=Path)
    p.add_argument("normal_config",type=Path)
    p.add_argument("--cross-compile",default="aarch64-linux-gnu-")
    p.add_argument("--work-parent",type=Path)
    a=p.parse_args()
    source=a.kernel.resolve(strict=True)
    config=a.normal_config.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="bird-storage-config-",dir=a.work_parent) as td:
        work=Path(td)
        base=work/"base";base.mkdir()
        shutil.copyfile(config,base/".config")
        resolve(source,base,a);guard(base/".config")
        for name,(symbols,expected) in TRIALS.items():
            trial=work/name;trial.mkdir()
            shutil.copyfile(base/".config",trial/".config")
            for symbol in symbols:
                subprocess.run([str(source/"scripts/config"),"--file",str(trial/".config"),
                                "--disable",symbol],check=True)
            resolve(source,trial,a);guard(trial/".config")
            diff=subprocess.check_output([str(source/"scripts/diffconfig"),
                                         str(base/".config"),str(trial/".config")],text=True)
            changes={line.strip() for line in diff.splitlines() if line.strip()}
            if changes!=expected:
                raise ValueError(f"unexpected {name} semantic changes: {changes}")
            print(f"{name}: "+", ".join(sorted(changes)),flush=True)
        print("SCSI_STORAGE_REVIEW_OK; no production selection")


if __name__=="__main__":
    main()
