#!/usr/bin/env python3
"""AA3b: real kit code consumes generated ordinary device facts, no device IO."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: native Linux C compiler required");sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-kit-contract-") as tmp:
    at=Path(tmp);tsv=at/"fixture.tsv";header=at/"fixture.h"
    lines=(ROOT/"bird-device-contract.tsv").read_text().splitlines()
    # A fictional build contract, not a new real device or hardware claim.
    changes={"framebuffer.node":"/dev/original-fixture-fb","input.node":"/dev/input/event7",
             "input.name":"Original Test Controller","input.preferred_event":"7","input.scan_count":"12"}
    tsv.write_text("\n".join("\t".join((key,kind,changes.get(key,value)))
                            for key,kind,value in (l.split("\t") for l in lines))+"\n")
    subprocess.run([sys.executable,"-B",ROOT/"generate-device-contract.py",tsv,header],check=True)
    for contract in (ROOT/"launcher/bird-device-contract.h",header):
        exe=at/"fixture"
        subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections",
                        "-Wl,--gc-sections,--wrap=open,--wrap=read,--wrap=close",
                        f'-DBIRD_CONTRACT_HEADER="{contract}"',"-I",KIT,
                        Path(__file__).with_name("kit-device-contract-host.c"),KIT/"qrcodegen.c",
                        "-o",exe],check=True,timeout=90)
        subprocess.run([exe],env={"PATH":os.environ["PATH"],"LC_ALL":"C"},check=True,timeout=10)
print("PASS real original and fictional generated contracts")
