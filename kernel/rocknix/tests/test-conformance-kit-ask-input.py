#!/usr/bin/env python3
"""CN: actual bird-ask text dialog gets the same answer from two input routes."""
import argparse
import hashlib
import os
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
    source = Path(__file__).with_name("kit-ask-input-host.c")
    with tempfile.TemporaryDirectory(prefix="bird-kit-ask-input-") as temp:
        work = Path(temp)
        layout, style = work / "layout", work / "style"
        layout.write_bytes(b"nintendo\n")
        style.write_bytes(b"plain\n")
        for name, contract, width, height in (
            ("base", None, 720, 480),
            ("SP", root / "devices/rg35xxsp/bird-device-contract.h", 640, 480),
        ):
            exe = work / name
            flags = [f'-DBIRD_CONTRACT_HEADER="{contract}"'] if contract else []
            subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
                            "-I", kit, *flags,
                            "-Wl,--wrap=kit_open,--wrap=open,--wrap=ioctl,--wrap=poll",
                            source, kit / "bird-ask.c", kit / "bird-kit.c",
                            kit / "qrcodegen.c", "-lm", "-o", exe],
                           check=True, timeout=90)
            for case, start, answer, status in (
                ("edit", "b", b"b2 W1\n", 0),
                ("unicode", "Café", "Caf1\n".encode(), 0),
                ("back", "Bird", b"back\n", 1),
            ):
                images = []
                for path in ("pad", "keys"):
                    frame = work / f"{name}-{case}-{path}.raw"
                    env = {"PATH": os.environ["PATH"], "LC_ALL": "C",
                           "KIT_LANGUAGE": "", "KIT_LAYOUT": str(layout),
                           "KIT_LAYOUT_STYLE": str(style),
                           "BIRD_ASK_FIXTURE_ROUTE": f"{path}_{case}",
                           "BIRD_ASK_FIXTURE_FRAME": str(frame)}
                    result = subprocess.run([exe, "ask", "Name", "An original field", start],
                                            env=env, capture_output=True, timeout=10)
                    assert (result.returncode, result.stdout, result.stderr) == (status, answer, b""), (
                        name, case, path, result.returncode, result.stdout, result.stderr)
                    image = frame.read_bytes()
                    assert len(image) == width * height * 4
                    images.append(image)
                assert images[0] == images[1], (name, case)
                print(f"PASS {name} {case}: both output and {width*height} pixels identical; {hashlib.sha256(images[0]).hexdigest()[:16]}")
        assert layout.read_bytes() == b"nintendo\n" and style.read_bytes() == b"plain\n"
    return 0

if __name__ == "__main__":
    sys.exit(main())
