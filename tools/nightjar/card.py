#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Put Nightjar's model file on a demo card. Usage: card.py STORAGE"""
import pathlib
import subprocess
import sys

if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1]) / "bird-data/Bird/app-files/nightjar"
    subprocess.run([sys.executable, "-B", pathlib.Path(__file__).with_name("generate-models.py"), out], check=True)
