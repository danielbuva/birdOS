#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The existing Vulkan explanatory paragraphs, tested only as native kit text."""
import os
from pathlib import Path
import shutil
import runpy
import subprocess
import sys
import tempfile

cc=shutil.which(os.environ.get("CC","cc"))
if sys.platform!="linux" or not cc:
    print("SKIP: native Vulkan wording needs Linux and a C compiler")
    sys.exit(77)

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / 'apps/kit'
KEYS = ('For ports that need Vulkan. They find it from build 22 on.',
        'This is an experiment. Some games will not start, or draw wrong pictures.')
LANGS = ('de', 'es', 'fr', 'it', 'ja', 'ko', 'pt', 'ru', 'zh')
source = (ROOT / 'apps/vulkan/page-text.h').read_text()
for y, color, key in zip((180, 250), ('KIT_TEXT', 'KIT_QUIET'), KEYS):
    assert f'kit_text_wrap(24, {y}, 390, 2, {color}, "{key}");' in source

glyphs = {chr(int(line.split()[0][2:],16)) for line in (ROOT / 'launcher/menu-text/glyphs.txt').read_text().splitlines()
          if line.startswith('U+')}
translations = {}
for lang in LANGS:
    rows = dict(line.split('\t',1) for line in (ROOT / 'launcher/screen-text' / (lang+'.tsv')).read_text().splitlines()
                if '\t' in line and not line.startswith('#'))
    for key in KEYS:
        assert key in rows and rows[key] != key, (lang,key)
        assert all(c in glyphs for c in rows[key] if ord(c)>=0x3000 or 0x400<=ord(c)<=0x4ff), (lang,key)
        translations[lang,key] = rows[key]
# New glyphs must match their explicit original generator shapes, and the
# native screen must draw every row rather than falling back to '?'.
lower = runpy.run_path(str(ROOT/'tools/menu-glyphs.py'))['LOWER_CYRILLIC']
new_glyphs = "бгдуыэ"
table = {chr(int(line.split()[0][2:],16)): [int(r,16) for r in line.split()[1:]]
         for line in (ROOT/'launcher/menu-text/glyphs.txt').read_text().splitlines() if line.startswith('U+')}
for char in new_glyphs:
    expected = [int(row.replace('.', '0').replace('#', '1'), 2)<<7 for row in lower[char].split()]
    assert table[char] == expected and len(expected)==12 and any(expected), char
assert len({tuple(table[c]) for c in new_glyphs}) == len(new_glyphs)
with tempfile.TemporaryDirectory(prefix='bird-vulkan-description-') as tmp:
    work=Path(tmp); words=work/'words'
    subprocess.run([sys.executable,'-B',ROOT/'generate-launcher-menu.py','--languages',words],check=True)
    c=work/'description.c'
    c.write_text(r'''
#include "bird-kit.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct kit_event none(int limit,void *data){(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
int main(int argc,char **argv){
    kit_open_inside(none,NULL);kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
    if(argc==2){
        kit_text(24,80,2,KIT_TEXT,argv[1]);
        uint32_t *fb=kit_canvas();
        for(int row=0;row<12;row++){
            unsigned bits=0;
            for(int col=0;col<12;col++)if(fb[(78+2*row)*KIT_W+24+2*col]==KIT_TEXT)bits|=1U<<(11-col);
            printf("%x ",bits);
        }
        puts("");return 0;
    }
    assert(argc==4);
    assert(!strcmp(kit_word(argv[2]),argv[3]));
    int top=atoi(argv[1]),bottom=top==180?248:435;
    uint32_t color=top==180?KIT_TEXT:KIT_QUIET;
    int end=kit_text_wrap(24,top,390,2,color,argv[2]);
    uint32_t *fb=kit_canvas();int x0=KIT_W,x1=-1,y0=KIT_H,y1=-1;
    for(int y=0;y<KIT_H;y++)for(int x=0;x<KIT_W;x++)if(fb[y*KIT_W+x]!=KIT_BACK){
        if(x<x0)x0=x;
        if(x>x1)x1=x;
        if(y<y0)y0=y;
        if(y>y1)y1=y;
    }
    printf("%d lines; %d,%d..%d,%d\n",(end-top)/22,x0,y0,x1,y1);
    assert(end>top&&end<=bottom+2&&x0>=24&&x1<24+390&&y0>=top-2&&y1<bottom&&x1>=x0&&y1>=y0);
    return 0;
}
''')
    exe=work/'description'
    subprocess.run([cc,'-std=gnu11','-O1','-Wall','-Wextra','-Werror','-I',KIT,'-I',ROOT/'launcher',
                    c,KIT/'bird-kit.c',KIT/'qrcodegen.c','-lm','-o',exe],check=True)
    for lang in ('',*LANGS):
        env=dict(os.environ,KIT_WORDS=str(words),KIT_LANGUAGE=lang,KIT_LAYOUT=str(work/'layout'),
                 KIT_LAYOUT_STYLE=str(work/'style'),KIT_CONTROLS=str(work/'controls'))
        if lang=='ru':
            for char in new_glyphs:
                rows=[int(x,16) for x in subprocess.check_output([exe,char],env=env,text=True,timeout=10).split()]
                assert rows==table[char], (char,rows,table[char])
        for top,key in zip((180,250),KEYS):
            print(lang or 'en',top,subprocess.check_output([exe,str(top),key,translations[lang,key] if lang else key],
                                                           env=env,text=True,timeout=10).strip())
print('PASS 20 exact native wrapped descriptions and six exact native Cyrillic glyphs')
