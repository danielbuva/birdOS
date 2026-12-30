#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Valid generated language files: every pair of ordinary in-memory switches."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix='bird-menu-language-roundtrip-') as tmp:
    work = Path(tmp)
    card = work / 'card'
    words = card / 'storage/bird-data/Bird/languages'
    words.mkdir(parents=True)
    registry = card / 'storage/bird-data/Bird/apps/installed.tsv'
    registry.parent.mkdir(parents=True)
    registry.write_text('bird-apps 1\n'
                        'row\tclock\ttools\tCLOCK\n'
                        'row\tclock/calendar\ttools\tCALENDAR\n'
                        'row\tcalculator\ttools\tCALCULATOR\n'
                        'row\tbattery\tmanage.battery\tHISTORY\n'
                        'row\tphotos\twatch\tPHOTOS\n'
                        'row\tradio\tlisten\tRADIO\n'
                        'row\ttv\twatch\tTV\n'
                        'row\tpatches\tmanage.games\tTRANSLATIONS\n'
                        'row\tscreen\tmanage.screen\tSCREEN COLORS\n'
                        'end\t9\n')
    subprocess.run([sys.executable, '-B', ROOT / 'generate-launcher-menu.py', '--languages', words], check=True)
    exe = work / 'roundtrip'
    subprocess.run([os.environ.get('CC', 'clang'), '-std=gnu11', '-O1', '-w', '-o', exe,
                    Path(__file__).with_name('menu-language-roundtrip-host.c')], check=True)
    before = {path.relative_to(card): path.read_bytes() for path in card.rglob('*') if path.is_file()}
    subprocess.run([exe, card], check=True, timeout=60)
    assert {path.relative_to(card): path.read_bytes() for path in card.rglob('*') if path.is_file()} == before
