#!/usr/bin/env python3
"""AA3: exercise actual build-time QUIRK_DEVICE generation for source targets."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CONSOLE = ROOT / "tools/system/console.sh"
TARGETS = (
    (ROOT / "launcher/bird-device-contract.h", "Anbernic RG34XX-SP"),
    (ROOT / "devices/rg35xxsp/bird-device-contract.h", "Anbernic RG35XX SP"),
    (ROOT / "devices/rg35xxh/bird-device-contract.h", "Anbernic RG35XX H"),
    (ROOT / "devices/rg28xx/bird-device-contract.h", "Anbernic RG28XX"),
    (ROOT / "devices/rgcubexx/bird-device-contract.h", "Anbernic RG CubeXX"),
)

with tempfile.TemporaryDirectory(prefix="bird-console-model-") as tmp:
    root = Path(tmp)
    (root/"etc/profile.d").mkdir(parents=True)
    output = root/"etc/profile.d/002-autostart"
    for header, name in TARGETS:
        subprocess.run(["bash", "-euo", "pipefail", "-c",
                        'source "$1"; console_quirk_device "$2"',
                        "fixture", CONSOLE, header], cwd=root, check=True)
        assert output.read_bytes() == f"export QUIRK_DEVICE='{name}'\n".encode()
        subprocess.run(["bash","-n",output], check=True)
print("PASS five actual generated contracts; original and RG35XX SP export bytes preserved")
