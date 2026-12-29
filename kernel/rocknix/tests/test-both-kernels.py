#!/usr/bin/env python3
"""The clock chip's word about a build's two kernels: tools/system/bird-unfinished.h against the table in
kernel/bird-boot/README.md, "The word". START's side runs in tools/cloud/check-bird-boot.py with WHOLE."""

import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
COUNT = 0x42534600
TRIED, FAILED = 0x42545232, 0x42545230
NAME, OTHER = 'v0.1.0-iabc', 'v0.1.0-idef'


def name_part(name):
    total = 2166136261
    for letter in name.encode():
        total = (total ^ letter) * 16777619 & 0xffffffff
    return total & ~255


def table():
    """state: what START takes, the state after a good start, after one that didn't end, and where another build begins."""
    text = (REPO / 'kernel/bird-boot/README.md').read_text()
    part = text[text.index('#### The word'):]
    rows = {}
    for line in re.findall(r'(?m)^\| `.*$', part[:part.index('\n- ')]):
        states, _, takes, well, not_ended, begins = (cell.strip() for cell in line.strip('|').split('|'))
        first, *last = (int(state, 16) for state in re.findall(r'`(\w\w)`', states)[:2])
        for state in range(first, (last or [first])[0] + 1):
            def after(cell):
                found = re.match(r'`(\w\w)`', cell)
                return state if cell == 'stays' else state + 1 if cell == 'one more' else int(found[1], 16) if found else None
            rows[state] = 'uboot' if 'U-Boot' in takes else 'whole' if takes.startswith('whole') else 'fast', after(well), after(not_ended), after(begins)
            if takes == 'the same':
                rows[state] = rows[state - 1][0], *rows[state][1:]
    return rows


def start(program, word, runs, before=0, ready=1, release=NAME, fast=True, count=None, trial=0, short=False):
    """One start: the word before it, which kernel runs and who started it, unfinished starts before it."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        chip, chosen, build = root / 'sys/devices/platform/soc/7000000.rtc/nvmem0', root / 'proc/device-tree/chosen', root / 'flash/bird-releases' / release
        for path in chip, chosen, build, root / 'run/bird':
            path.mkdir(parents=True)
        words = bytearray(32)
        struct.pack_into('<I', words, 12, word)
        struct.pack_into('<I', words, 24, COUNT | before + 1 if count is None else count)
        struct.pack_into('<I', words, 28, trial)
        if short:
            del words[-1]       # the trial word cannot be read in full
        (chip / 'nvmem').write_bytes(words)
        (root / 'proc/cmdline').write_text(f'quiet bird_release={release} panic=5\n')
        if runs != 'uboot':
            (chosen / 'bird,boot-form').write_bytes(runs.encode() + b'\0')
        if fast:
            (build / 'FAST').write_bytes(b'x')
        assert subprocess.run([program, folder, str(ready)]).returncode == 0
        words = (chip / 'nvmem').read_bytes()
        assert struct.unpack_from('<I', words, 24)[0] == (0 if count is None else count)
        assert words[:12] == bytes(12) and words[16:24] == bytes(8) and words[28:] == struct.pack('<I', trial)[:3 if short else 4]
        return struct.unpack_from('<I', words, 12)[0]


def main():
    compiler = shutil.which('cc') or sys.exit('no C compiler')
    own, other = name_part(NAME), name_part(OTHER)
    rows = table()
    assert sorted(rows) == [0, 1, *range(0x10, 0x1b), 0x1f, 0x20, 0x21, 0x2f, 0x30, 0x31, 0x40, 0x50, 0x51], [hex(state) for state in rows]
    with tempfile.TemporaryDirectory() as folder:
        source, program = Path(folder) / 'word.c', Path(folder) / 'word'
        source.write_text('#include "bird-unfinished.h"\n#include <stdlib.h>\n'
                          'int main(int n, char **v) { return n != 3 || clear_unfinished(v[1], atoi(v[2])) ? 1 : 0; }\n')
        subprocess.run([compiler, '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-I', REPO / 'tools/system', '-o', program, source], check=True)
        for state, (runs, well, not_ended, begins) in rows.items():
            word = own | state if state else 0
            # The one try: START has written "under way" before the fast one runs.
            begun = own | 0x21 if state == 0x1a else word
            after = start(program, begun, runs)
            assert after == (own | well if well else after & own), (hex(state), hex(after))
            assert (after & 255) == well, (hex(state), hex(after))
            # Switched off in order before applications were ready, even during the one fast try.
            assert start(program, begun, runs, ready=0) == word, hex(state)
            for before in 1, 2:             # U-Boot starts the whole one after it, however often it took
                assert start(program, begun, 'uboot', before) == own | not_ended, hex(state)
            assert start(program, begun, 'uboot', 1, ready=0) == own | not_ended, hex(state)
            # The same word with another build's name.
            foreign = other | state
            if begins is None:              # its second try, which failed or never began: the old build's own word again
                back = own | {0x50: 0x00, 0x51: 0x30}[state]
                assert start(program, foreign, 'whole') == start(program, foreign, 'uboot', 1) == back, hex(state)
                assert start(program, foreign, 'whole', trial=FAILED) == back, hex(state)
                assert start(program, foreign, 'uboot', 1, ready=0) == foreign, hex(state)
            else:
                runs, well, not_ended, _ = rows[begins]
                assert start(program, foreign, runs) == (own | well if well else foreign), hex(state)
                assert start(program, foreign, 'uboot', 1) == start(program, foreign, 'uboot', 1, ready=0) == own | not_ended, hex(state)
            assert start(program, foreign, runs, ready=0) == foreign, hex(state)
            # In a new build's try nobody moves it, whoever ran and whatever came before. After it, all is as without one.
            for each in word, foreign:
                for by, before in (runs, 0), ('uboot', 1):
                    assert start(program, each, by, before, trial=TRIED) == each, hex(state)
                    assert start(program, each, by, before, trial=FAILED) == start(program, each, by, before), hex(state)
            # Nothing that isn't a start of this build's two kernels moves it: the spare, a build with one kernel, a start already told.
            assert start(program, word, 'whole', 3) == word
            assert start(program, foreign, 'whole', 3) == foreign
            assert start(program, word, 'uboot', 1, fast=False) == word
            assert start(program, word, runs, count=0) == word
        # The tenth good slow start opens the try, whoever started it.
        for by in 'whole', 'uboot':
            word = own | 0x10
            for number in range(1, 12):
                word = start(program, word, by)
                assert word == own | min(0x10 + number, 0x1a)
        # Only START's fast kernel can give this build back its one try. The same word after
        # a hard cut selects the whole kernel, and a failure that U-Boot saw still counts.
        trying = own | 0x21
        assert start(program, trying, 'fast', ready=0) == own | 0x1a
        assert start(program, trying, 'fast') == own | 0x30
        assert start(program, trying, 'whole') == own | 0x20
        assert start(program, trying, 'uboot', 1, ready=0) == own | 0x20
        for by in 'whole', 'uboot', 'fastx', 'fast\0x':
            assert start(program, trying, by, ready=0) == trying
        for kw in [dict(before=3), dict(count=0), dict(trial=TRIED), dict(release=OTHER)]:
            assert start(program, trying, 'fast', ready=0, **kw) == trying
        # An unreadable trial word gives no permission to change the selected build's word.
        for ready in 0, 1:
            assert start(program, trying, 'fast', ready=ready, trial=TRIED, short=True) == trying
    print(f'PASS: {len(rows)} states as the table has them')


if __name__ == '__main__':
    main()
