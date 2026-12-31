#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exact language lookup and fit for three static TV/Vulkan button hints.
This is a text renderer test only: no TV source, graphics driver or check runs.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

cc=shutil.which(os.environ.get("CC","cc"))
if sys.platform!="linux" or not cc:
    print("SKIP: native TV and Vulkan wording needs Linux and a C compiler")
    sys.exit(77)

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / 'apps/kit'
KEYS = ('A WATCH   Y FAVORITE   B BACK', 'A WATCH   Y REMOVE   B BACK', 'A RUN THE CHECKS   B BACK')
app = (ROOT / 'apps/tv/app.c').read_text()
vulkan = (ROOT / 'apps/vulkan/page-text.h').read_text()
assert all(f'kit_help("{key}");' in app for key in KEYS[:2])
assert f'kit_help("{KEYS[2]}");' in vulkan
LANGS = ('de', 'es', 'fr', 'it', 'ja', 'ko', 'pt', 'ru', 'zh')
glyphs = {chr(int(line.split()[0][2:], 16)) for line in (ROOT / 'launcher/menu-text/glyphs.txt').read_text().splitlines()
          if line.startswith('U+')}
translations = {}
for lang in LANGS:
    rows = dict(line.split('\t', 1) for line in (ROOT / 'launcher/screen-text' / (lang + '.tsv')).read_text().splitlines()
                if '\t' in line and not line.startswith('#'))
    for key in KEYS:
        assert key in rows and rows[key] != key, (lang, key)
        assert all(c in glyphs for c in rows[key] if ord(c) >= 0x3000), (lang, key)
        translations[lang, key] = rows[key]
with tempfile.TemporaryDirectory(prefix='bird-tv-vulkan-hints-') as tmp:
    work = Path(tmp)
    words = work / 'words'
    subprocess.run([sys.executable, '-B', ROOT / 'generate-launcher-menu.py', '--languages', words], check=True)
    source = work / 'hints.c'
    source.write_text(r'''
#include "bird-kit.h"
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
static struct kit_event none(int limit, void *data) { (void)limit; (void)data; return (struct kit_event){KIT_QUIT,0}; }
int main(int argc, char **argv) {
    assert(argc==3);
    kit_open_inside(none,NULL);kit_page("APP");
    assert(!strcmp(kit_word(argv[1]),argv[2]));
    int width=kit_hint_width(argv[1]);kit_help(argv[1]);
    uint32_t *fb=kit_canvas();int left=KIT_W,right=-1;
    for(int y=435;y<469;y++)for(int x=0;x<KIT_W;x++)if(fb[y*KIT_W+x]!=KIT_BACK){
        if(x<left)left=x;
        if(x>right)right=x;
    }
    assert(0<width&&width<=KIT_W&&0<left&&left<=right&&right<KIT_W-1&&abs(left+right-(KIT_W-1))<=8);
    printf("%d %d %d\n",width,left,right);
    return 0;
}
''')
    exe = work / 'hint'
    subprocess.run([os.environ.get('CC', 'cc'), '-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror',
                    '-I', KIT, '-I', ROOT / 'launcher', source, KIT / 'bird-kit.c', KIT / 'qrcodegen.c', '-lm', '-o', exe], check=True)
    widths = []
    for lang in ('', *LANGS):
        env = dict(os.environ, KIT_WORDS=str(words), KIT_LANGUAGE=lang, KIT_LAYOUT=str(work / 'layout'),
                   KIT_LAYOUT_STYLE=str(work / 'style'), KIT_CONTROLS=str(work / 'controls'))
        for key in KEYS:
            out = subprocess.check_output([exe, key, translations[lang, key] if lang else key],
                                          env=env, text=True, timeout=10)
            widths.append(int(out.split()[0]))
    print(f'PASS {len(widths)} exact localized hints; widest {max(widths)}px')
