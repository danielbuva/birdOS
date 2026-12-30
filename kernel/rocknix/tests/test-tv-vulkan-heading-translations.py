#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check ordinary localized TV breadcrumbs and Vulkan status as text only."""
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
KEYS = ('TV', 'TV / FAVORITES', 'TV / GROUPS', 'WATCH / TV', 'CHECKING...')
LANGS = ('de', 'es', 'fr', 'it', 'ja', 'ko', 'pt', 'ru', 'zh')
source = (ROOT / 'apps/tv/app.c').read_text()
assert all(f'kit_page("{key}");' in source for key in KEYS[:-1])
assert 'kit_status("CHECKING...");' in (ROOT / 'apps/vulkan/page.c').read_text()
glyphs = {chr(int(line.split()[0][2:], 16)) for line in (ROOT / 'launcher/menu-text/glyphs.txt').read_text().splitlines()
          if line.startswith('U+')}
words = {}
for lang in LANGS:
    rows = dict(line.split('\t',1) for line in (ROOT / 'launcher/screen-text' / (lang + '.tsv')).read_text().splitlines()
                if '\t' in line and not line.startswith('#'))
    for key in KEYS:
        assert key in rows, (lang,key)
        assert all(c in glyphs for c in rows[key] if ord(c)>=0x3000), (lang,key)
        words[lang,key] = rows[key]
with tempfile.TemporaryDirectory(prefix='bird-tv-vulkan-heading-') as tmp:
    work=Path(tmp); languages=work/'words'
    subprocess.run([sys.executable,'-B',ROOT/'generate-launcher-menu.py','--languages',languages],check=True)
    c=work/'heading.c'
    c.write_text(r'''
#include "bird-kit.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static struct kit_event none(int limit,void *data){(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
int main(int argc,char **argv){
    assert(argc==3);kit_open_inside(none,NULL);assert(!strcmp(kit_word(argv[1]),argv[2]));
    int status=!strcmp(argv[1],"CHECKING...");
    int width=kit_text_width(argv[1],status?2:3);
    assert(width>0&&width<=(status?620:590));
    kit_page(status?"VULKAN":argv[1]);if(status)kit_status(argv[1]);
    uint32_t *fb=kit_canvas();int count=0,lo=KIT_W,hi=-1;
    for(int y=status?400:18;y<(status?426:64);y++)for(int x=0;x<KIT_W;x++)if(fb[y*KIT_W+x]!=KIT_BACK){
        count++;if(x<lo)lo=x;if(x>hi)hi=x;
    }
    assert(count&&lo>0&&hi<KIT_W-1);printf("%d\n",width);return 0;
}
''')
    exe=work/'heading'
    subprocess.run([os.environ.get('CC','cc'),'-std=gnu11','-O1','-Wall','-Wextra','-Werror',
                    '-I',KIT,'-I',ROOT/'launcher',c,KIT/'bird-kit.c',KIT/'qrcodegen.c','-lm','-o',exe],check=True)
    widths=[]
    for lang in ('',*LANGS):
        env=dict(os.environ,KIT_WORDS=str(languages),KIT_LANGUAGE=lang,KIT_LAYOUT=str(work/'layout'),
                 KIT_LAYOUT_STYLE=str(work/'style'),KIT_CONTROLS=str(work/'controls'))
        for key in KEYS:
            widths.append(int(subprocess.check_output([exe,key,words[lang,key] if lang else key],env=env,text=True,timeout=10)))
    print(f'PASS {len(widths)} exact localized headings/statuses; widest {max(widths)}px')
