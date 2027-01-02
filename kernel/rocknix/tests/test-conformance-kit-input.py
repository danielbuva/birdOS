#!/usr/bin/env python3
"""CN: ordinary synthetic USB-style key and controller events through actual kit."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT)
    root = parser.parse_args().repo.resolve()
    cc = shutil.which("clang") or shutil.which("gcc")
    if sys.platform != "linux" or not cc:
        print("SKIP: native Linux C compiler required")
        return 77
    kit = root / "apps/kit"
    source = Path(__file__).with_name("kit-input-ordinary-host.c")
    with tempfile.TemporaryDirectory(prefix="bird-kit-input-") as temp:
        for name, contract in (
            ("base", None),
            ("SP", root / "devices/rg35xxsp/bird-device-contract.h"),
        ):
            exe = Path(temp) / name
            flags = [f'-DBIRD_CONTRACT_HEADER="{contract}"'] if contract else []
            subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
                            "-I", kit, *flags,
                            "-Wl,--wrap=open,--wrap=read,--wrap=write,--wrap=access,--wrap=ioctl,--wrap=poll",
                            source, kit / "qrcodegen.c", "-lm", "-o", exe],
                           check=True, timeout=90)
            print(name, flush=True)
            subprocess.run([exe], check=True, timeout=10)
    return 0

if __name__ == "__main__":
    sys.exit(main())
