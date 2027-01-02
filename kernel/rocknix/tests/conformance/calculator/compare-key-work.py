#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare actual Calculator ordinary routes against an explicitly supplied pre-change source.
Analysis only; no hardware timing, production source edits or baseline extraction.
"""
import argparse
import collections
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
KIT = ROOT / 'apps/kit'
CASES = ('long','fresh-digit','fresh-plus','equal-key','delete-key','full','move','digit','equals','delete','clear')
LANGUAGES = ('en','de','es','fr','it','ja','ko','pt','ru','zh')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', required=True, type=Path, help='local pre-change Calculator source file')
    parser.add_argument('--cc', default='gcc')
    args = parser.parse_args()
    cc = shutil.which(args.cc)
    if not cc:
        print('SKIP: native C compiler unavailable')
        return 77
    before = args.before.resolve(strict=True)
    after = ROOT / 'apps/calculator/calculator.c'
    counts = collections.defaultdict(lambda: [0]*4)
    pairs = pixels = 0
    with tempfile.TemporaryDirectory(prefix='bird-calc-key-work-') as tmp:
        work = Path(tmp)
        subprocess.run(['python3','-B',ROOT/'generate-launcher-menu.py','--languages',work/'words'],check=True)
        (work/'layout').write_text('normal\n'); (work/'style').write_text('colour\n')
        env = {**os.environ,'KIT_WORDS':str(work/'words'),'KIT_LAYOUT':str(work/'layout'),'KIT_LAYOUT_STYLE':str(work/'style')}
        for shape,contract in (('wide',None),('narrow',ROOT/'devices/rg35xxsp/bird-device-contract.h'),('square',ROOT/'kernel/rocknix/tests/square-display-contract.h')):
            executables = []
            for variant,source in (('before',before),('after',after)):
                exe = work / f'{variant}-{shape}'
                switches = [f'-DBIRD_CONTRACT_HEADER="{contract}"'] if contract else []
                subprocess.run([cc,'-std=gnu11','-Os','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-Wl,--wrap=strlen,--wrap=strcmp,--wrap=strcat,--wrap=kit_text_width',*switches,f'-DCALCULATOR_SOURCE="{source}"','-I',KIT,HERE/'compare-key-work-host.c',KIT/'bird-kit.c',KIT/'qrcodegen.c','-lm','-o',exe],check=True)
                executables.append(exe)
            for lang in LANGUAGES:
                for case in CASES:
                    result = []
                    for exe in executables:
                        raw=work/'frame.raw'
                        proc = subprocess.run([exe,case,'new',raw],check=True,capture_output=True,text=True,timeout=20,env={**env,'KIT_LANGUAGE':lang})
                        result.append((raw.read_bytes(),[[int(x) for x in line.split()] for line in proc.stdout.strip().splitlines()]))
                    assert result[0][0] == result[1][0], (shape,lang,case,'pixels')
                    assert result[0][1][0] == result[1][1][0], (shape,lang,case,'startup calls')
                    assert all(x >= y for x,y in zip(result[0][1][1],result[1][1][1])), (shape,lang,case,'press calls')
                    for i,(x,y) in enumerate(zip(result[0][1][1],result[1][1][1])):
                        counts[case][i] += x-y
                    pairs += 1; pixels += len(result[0][0])//4
    print('matched final rasters:',pairs,'pixel positions:',pixels)
    for case,count in counts.items():
        print(case,'removed strlen strcmp strcat kit_text_width',count)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
