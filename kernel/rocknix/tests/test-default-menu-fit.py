#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ordinary fixed-page labels, choice rows and notes on the plain menu."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix='bird-default-menu-fit-') as tmp:
    work = Path(tmp)
    card = work / 'card'
    languages = card / 'storage/bird-data/Bird/languages'
    languages.mkdir(parents=True)
    subprocess.run([sys.executable, '-B', ROOT / 'generate-launcher-menu.py', '--languages', languages], check=True)
    exe = work / 'fit'
    subprocess.run([os.environ.get('CC', 'clang'), '-std=gnu11', '-O1', '-w', '-o', exe,
                    Path(__file__).with_name('default-menu-fit-host.c')], check=True)
    before = {p.relative_to(card): p.read_bytes() for p in card.rglob('*') if p.is_file()}
    subprocess.run([exe, card], check=True, timeout=60)
    assert {p.relative_to(card): p.read_bytes() for p in card.rglob('*') if p.is_file()} == before
