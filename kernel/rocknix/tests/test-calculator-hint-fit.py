#!/usr/bin/env python3
"""The actual Calculator footer must fit completely, not simply look centered."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

cc=shutil.which(os.environ.get("CC","cc"))
if sys.platform!="linux" or not cc:
    print("SKIP: Calculator footer needs Linux and a C compiler")
    sys.exit(77)

ROOT=Path(__file__).resolve().parents[3]
kit=ROOT/"apps/kit"
source=(ROOT/"apps/calculator/calculator.c").read_text()
label=re.search(r'kit_help\("([^"]+)"\);',source).group(1)
with tempfile.TemporaryDirectory(prefix="bird-calculator-fit-") as scratch:
    folder=Path(scratch);words=folder/"words"
    subprocess.run([sys.executable,"-B",str(ROOT/"generate-launcher-menu.py"),"--languages",str(words)],check=True)
    c=folder/"fit.c"
    c.write_text(r'''
#include "bird-kit.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include <stdint.h>
static struct kit_event none(int limit,void *data){(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
int main(int argc,char **argv){
    assert(argc==3);kit_open_inside(none,NULL);kit_page("CALCULATOR");
    assert(!strcmp(kit_word(argv[1]),argv[2]));int width=kit_hint_width(argv[1]);
    kit_help(argv[1]);uint32_t *fb=kit_canvas();
    int left=KIT_W,right=-1;
    for(int y=435;y<469;y++)for(int x=0;x<KIT_W;x++)
        if(fb[y*KIT_W+x]!=KIT_BACK){if(x<left)left=x;if(x>right)right=x;}
    printf("%d %d %d\n",width,left,right);
    assert(width<=KIT_W&&left>0&&right<KIT_W-1&&left<=right&&abs(left+right-(KIT_W-1))<=8);
}
''')
    exe=folder/"fit"
    subprocess.run([cc,"-std=gnu11","-Wall","-Wextra","-Werror",
                    "-I",str(kit),"-I",str(ROOT/"launcher"),"-o",str(exe),str(c),str(kit/"bird-kit.c"),
                    str(kit/"qrcodegen.c"),"-lm"],check=True)
    for lang in ("","de","es","fr","it","ja","ko","pt","ru","zh"):
        env=dict(os.environ,KIT_WORDS=str(words),KIT_LANGUAGE=lang,KIT_LAYOUT=str(folder/"layout"),
                 KIT_LAYOUT_STYLE=str(folder/"style"),KIT_CONTROLS=str(folder/"controls"))
        expected=label
        if lang:
            rows=dict(line.split("\t",1) for line in (ROOT/"launcher/screen-text"/(lang+".tsv")).read_text().splitlines()
                      if "\t" in line and not line.startswith("#"))
            expected=rows[label]
        result=subprocess.check_output([exe,label,expected],env=env,text=True).strip()
        print(lang or "en",result)
    print("PASS: actual Calculator footer full span and ink fit in all ten languages")
