#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate all original diagnostics into a NEW disposable output directory."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--javac', default='javac')
    p.add_argument('--ecj', type=Path, help='optional local Eclipse Java compiler JAR')
    p.add_argument('--without-managed', action='store_true', help='skip J2ME and ONS when Java/fontTools absent')
    ns = p.parse_args()
    ns.output.mkdir(parents=True, exist_ok=False)
    here = Path(__file__).resolve().parent
    for script, group in [('commodore.py', 'commodore'), ('z80-disks.py', 'z80'), ('pc98-sam.py', 'pc98-sam'), ('apple2.py', 'apple2')]:
        subprocess.run([sys.executable, '-B', str(here / script), str(ns.output / group)], check=True)
    if shutil.which('ffmpeg'):
        subprocess.run([sys.executable, '-B', str(here / 'laserdisc.py'), str(ns.output / 'laserdisc')], check=True)
    if not ns.without_managed:
        cmd = [sys.executable, '-B', str(here / 'j2me-ons-generate.py'), str(ns.output / 'managed'), '--javac', ns.javac]
        if ns.ecj:
            cmd.extend(['--ecj', str(ns.ecj.resolve(strict=True))])
        subprocess.run(cmd, check=True)


if __name__ == '__main__':
    main()
