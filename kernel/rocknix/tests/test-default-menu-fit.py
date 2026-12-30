#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ordinary fixed-page labels, choice rows and notes on the plain menu."""
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
cc = shutil.which(os.environ.get("CC", "clang"))
if not cc or sys.platform != "linux":
    print("SKIP: native plain menu needs Linux and clang")
    sys.exit(77)
# Existing name cuts in the 720 menu are also present in the centered 640
# version. Do not alter the default pixels to make the audit pass. Record
# exact language/node/choice keys and reject new or increased cuts.
KNOWN_CUTS = {
    ('row', 0, 'menu-manage-screen-keepplaying', 1): 1,
    ('row', 0, 'menu-manage-screen-pip', 0): 1,
    ('row', 0, 'menu-manage-screen-pip', 1): 1,
    ('row', 0, 'menu-manage-battery-off', 0): 1,
    ('row', 0, 'menu-manage-battery-off', 1): 1,
    ('row', 0, 'menu-manage-battery-off', 2): 1,
    ('row', 0, 'menu-manage-battery-off', 3): 1,
    ('row', 0, 'menu-manage-battery-off', 4): 1,
    ('row', 0, 'menu-manage-games-power', 0): 1,
    ('row', 0, 'menu-manage-games-power', 1): 2,
    ('row', 0, 'menu-manage-games-power', 2): 1,
    ('row', 1, 'menu-manage-screen-pip', 0): 1,
    ('row', 1, 'menu-manage-screen-pip', 1): 1,
    ('row', 2, 'menu-manage-screen-keepplaying', 0): 1,
    ('row', 2, 'menu-manage-screen-keepplaying', 1): 1,
    ('row', 3, 'menu-manage-screen-keepplaying', 0): 1,
    ('row', 3, 'menu-manage-screen-keepplaying', 1): 1,
    ('row', 3, 'menu-manage-screen-pip', 0): 1,
    ('row', 3, 'menu-manage-screen-pip', 1): 1,
    ('row', 5, 'menu-manage-screen-keepplaying', 0): 1,
    ('row', 5, 'menu-manage-screen-keepplaying', 1): 1,
    ('row', 8, 'menu-manage-screen-keepplaying', 0): 1,
    ('row', 8, 'menu-manage-screen-keepplaying', 1): 1,
    ('row', 9, 'menu-manage-screen-keepplaying', 0): 1,
    ('row', 9, 'menu-manage-screen-keepplaying', 1): 1,
}
# Existing GBA choice-page findings have identical geometry at both widths.
# Key = diagnostic, selected row, small-player toggle, title-start toggle,
# emulator index. All four ordinary power values had the same counts.
# Keep explicit ceilings; improvements can pass, new findings cannot.
KNOWN_CHOICE_NARROW = {
    ('OVERLAP', 0, 0, 1, 2): 2,
    ('OVERLAP', 0, 1, 1, 1): 1,
    ('OVERLAP', 0, 1, 1, 2): 2,
    ('OVERLAP', 1, 0, 1, 2): 1,
    ('OVERLAP', 1, 1, 1, 1): 1,
    ('OVERLAP', 1, 1, 1, 2): 1,
    ('OVERLAP', 2, 1, 1, 1): 1,
    ('OVERLAP', 3, 0, 1, 2): 2,
    ('OVERLAP', 3, 1, 1, 1): 1,
    ('OVERLAP', 3, 1, 1, 2): 2,
}
KNOWN_CHOICE_WIDE = {
    ('BOX', 2, 1, 0, 0): 1,
    ('BOX', 2, 1, 0, 1): 1,
    ('BOX', 3, 0, 1, 0): 1,
    ('BOX', 3, 0, 1, 1): 1,
    ('BOX', 3, 0, 1, 2): 1,
    ('BOX', 3, 1, 1, 2): 1,
    ('OVERLAP', 0, 0, 0, 1): 1,
    ('OVERLAP', 0, 0, 0, 2): 2,
    ('OVERLAP', 0, 0, 1, 1): 1,
    ('OVERLAP', 0, 0, 1, 2): 4,
    ('OVERLAP', 0, 1, 0, 1): 1,
    ('OVERLAP', 0, 1, 0, 2): 2,
    ('OVERLAP', 0, 1, 1, 1): 1,
    ('OVERLAP', 0, 1, 1, 2): 4,
    ('OVERLAP', 1, 0, 0, 1): 1,
    ('OVERLAP', 1, 0, 0, 2): 2,
    ('OVERLAP', 1, 0, 1, 1): 1,
    ('OVERLAP', 1, 0, 1, 2): 3,
    ('OVERLAP', 1, 1, 0, 1): 1,
    ('OVERLAP', 1, 1, 0, 2): 2,
    ('OVERLAP', 1, 1, 1, 1): 1,
    ('OVERLAP', 1, 1, 1, 2): 3,
    ('OVERLAP', 2, 1, 0, 1): 1,
    ('OVERLAP', 2, 1, 1, 1): 1,
    ('OVERLAP', 3, 0, 1, 1): 1,
    ('OVERLAP', 3, 0, 1, 2): 4,
    ('OVERLAP', 3, 1, 1, 1): 1,
    ('OVERLAP', 3, 1, 1, 2): 4,
}
with tempfile.TemporaryDirectory(prefix='bird-default-menu-fit-') as tmp:
    work = Path(tmp)
    card = work / 'card'
    languages = card / 'storage/bird-data/Bird/languages'
    languages.mkdir(parents=True)
    subprocess.run([sys.executable, '-B', ROOT / 'generate-launcher-menu.py', '--languages', languages], check=True)
    catalog = work / "catalog.h"
    subprocess.run([sys.executable, "-B", Path(__file__).with_name("made-up-library.py"), catalog], check=True)
    before = {p.relative_to(card): p.read_bytes() for p in card.rglob('*') if p.is_file()}
    for width in (720, 640):
        flags = [] if width == 720 else [
            f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"',
            f'-DBIRD_THEME_HEADER="{ROOT}/devices/rg35xxsp/theme.generated.h"']
        exe = work / f'fit-{width}'
        subprocess.run([cc, '-std=gnu11', '-O1', '-w', '-DBIRD_MENU_TEXT_AUDIT', '-DKIT_TEXT_AUDIT', *flags,
                        '-I', ROOT/'apps/kit', '-o', exe, Path(__file__).with_name('default-menu-fit-host.c'),
                        Path(__file__).with_name('screen-text-audit.c')], check=True)
        print(f"Native menu width {width}", flush=True)
        result = subprocess.run([exe, card], capture_output=True, text=True, errors="replace", timeout=60)
        print(result.stdout, end="")
        if result.returncode:
            print(result.stderr, file=sys.stderr)
            raise SystemExit(result.returncode)
        observed = {}
        for line in result.stdout.splitlines():
            if line.startswith("CUT "):
                _, part, lang, node, choice, count = line.split()
                key = (part, int(lang), node, int(choice))
                observed[key] = observed.get(key, 0) + int(count)
        unexpected = {k:v for k,v in observed.items() if v > KNOWN_CUTS.get(k, 0)}
        assert not unexpected, (width, unexpected)
        print(f"Known cuts: {len(observed)} states, {sum(observed.values())} runs; no new cuts")
        assert {p.relative_to(card): p.read_bytes() for p in card.rglob('*') if p.is_file()} == before
        dynamic = work / f"dynamic-{width}"
        subprocess.run([cc, '-std=gnu11', '-O1', '-w', '-DBIRD_MENU_TEXT_AUDIT', '-DKIT_TEXT_AUDIT', *flags,
                        f'-DBIRD_CATALOG_HEADER="{catalog}"', '-I', ROOT/'apps/kit', '-o', dynamic,
                        Path(__file__).with_name('menu-dynamic-fit-host.c'),
                        Path(__file__).with_name('screen-text-audit.c')], check=True)
        result = subprocess.run([dynamic, card], capture_output=True, text=True, errors="replace", timeout=120)
        if result.returncode:
            print(result.stderr, file=sys.stderr)
            raise SystemExit(result.returncode)
        seen = {}
        for line in result.stdout.splitlines():
            if not line.startswith(("OVERLAP ", "BOX ")):
                print(line)
                continue
            kind, part, lang, view, row, small, starts, core, power, count = line.split()
            assert part == "content" and view == "7" and 0 <= int(power) < 4
            key = (kind, int(row), int(small), int(starts), int(core))
            state = (int(lang), int(power), *key)
            seen[state] = seen.get(state, 0) + int(count)
            known = KNOWN_CHOICE_NARROW if int(lang) < 7 else KNOWN_CHOICE_WIDE
            assert 0 <= int(lang) < 10 and seen[state] <= known.get(key, 0), (width, line)
        for kind in ("OVERLAP", "BOX"):
            counts = [v for k,v in seen.items() if k[2] == kind]
            print(f"Known GBA {kind}: {len(counts)} states, {sum(counts)} runs; no increases")
        assert {p.relative_to(card): p.read_bytes() for p in card.rglob('*') if p.is_file()} == before
