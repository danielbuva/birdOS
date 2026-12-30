#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Render all unique, direct literal kit_help calls in apps, in every language.

Only the shared rendering component runs. Dynamic hints, complete app screens,
button actions and language fluency are separate checks.
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

cc = shutil.which(os.environ.get('CC', 'cc'))
if sys.platform != 'linux' or not cc:
    print('SKIP: native kit hints need Linux and a C compiler')
    sys.exit(77)

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / 'apps/kit'
keys = {}
for path in sorted((ROOT / 'apps').rglob('*')):
    if path.suffix not in ('.c', '.h') or KIT in path.parents:
        continue
    for key in re.findall(r'kit_help\s*\(\s*"([^"\\]+)"\s*\)\s*;', path.read_text()):
        keys.setdefault(key, []).append(str(path.relative_to(ROOT)))
assert keys
assert 'apps/playtime/code.h' in keys['PRESS 4 BUTTONS   SELECT BACK']
assert 'apps/scraper/settings-screen.h' in keys['A CHANGE   B BACK']
with tempfile.TemporaryDirectory(prefix='bird-app-hint-fit-') as tmp:
    work = Path(tmp)
    words = work / 'words'
    subprocess.run([sys.executable, '-B', ROOT / 'generate-launcher-menu.py', '--languages', words], check=True)
    source = work / 'hint.c'
    source.write_text(r'''
#include "bird-kit.h"
#include <stdio.h>
static struct kit_event none(int limit, void *data) {
    (void)limit; (void)data; return (struct kit_event){KIT_QUIT,0};
}
int main(int argc, char **argv) {
    kit_open_inside(none,NULL);
    kit_page("APP");
    for (int i=1;i<argc;i++) {
        int width=kit_hint_width(argv[i]);
        kit_help(argv[i]);
        uint32_t *fb=kit_canvas();
        int left=KIT_W,right=-1;
        for (int y=435;y<469;y++) for (int x=0;x<KIT_W;x++) {
            if (fb[y*KIT_W+x]!=KIT_BACK) {
                if (x<left) left=x;
                if (x>right) right=x;
            }
        }
        printf("%d %d %d\n",width,left,right);
    }
    return 0;
}
''')
    exe = work / 'hint'
    subprocess.run([cc, '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-O1',
                    '-I', KIT, '-I', ROOT / 'launcher', source, KIT / 'bird-kit.c',
                    KIT / 'qrcodegen.c', '-lm', '-o', exe], check=True)
    worst, passed = 0, 0
    failures = []
    for lang in ('', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'pt', 'ru', 'zh'):
        env = dict(os.environ, KIT_WORDS=str(words), KIT_LANGUAGE=lang,
                   KIT_LAYOUT=str(work / 'layout'), KIT_LAYOUT_STYLE=str(work / 'style'),
                   KIT_CONTROLS=str(work / 'controls'))
        out = subprocess.check_output([exe, *keys], env=env, text=True, timeout=10).splitlines()
        assert len(out) == len(keys)
        for key, line in zip(keys, out):
            width, left, right = map(int, line.split())
            worst = max(worst, width)
            if not (0 < width <= 720 and 0 < left <= right < 719 and abs(left + right - 719) <= 8):
                failures.append((lang or 'en', key, keys[key], width, left, right))
            else:
                passed += 1
    assert not failures, failures
    print(f'PASS {len(keys)} literal hints, {passed} language/hint combinations; largest span {worst}px')
