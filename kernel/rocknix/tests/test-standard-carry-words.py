#!/usr/bin/env python3
"""Save carry's existing stop notice, isolated renderer without save work."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

cc=shutil.which(os.environ.get("CC","clang"))
if sys.platform!="linux" or not cc:
    print("SKIP: native wording fixture needs Linux and a C compiler")
    sys.exit(77)

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"apps/kit"))
from try_app import png
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--shots",type=Path);p.add_argument("--baseline",action="store_true")
a=p.parse_args()
source=(ROOT/"tools/system/bird-carry-screen.h").read_text()
m=re.search(r'static void card_trouble\(void\)\s*\{\s*if \(open_screen\(\)\)\s*kit_message\("([^"]+)",\s*((?:"[^"]+"\s*)+)\);',source)
assert m
title,raw=m.groups()
body="".join(re.findall(r'"([^"]+)"',raw))
assert title==("NOT NOW" if a.baseline else "COULD NOT START GAME")
assert body=="The card is full or could not be written. Your saves are as they were. Make room on it, then start the game again."
engine=(ROOT/"tools/system/bird-carry.c").read_text()
assert re.search(r'static int trouble\(void\)\s*\{\s*card_trouble\(\);\s*return GO_BACK;\s*\}',engine)
if not a.baseline:
    glyphs={chr(int(l.split()[0][2:],16)) for l in (ROOT/"launcher/menu-text/glyphs.txt").read_text().splitlines() if l.startswith("U+")}
    for lang in ("de","es","fr","it","ja","ko","pt","ru","zh"):
        words=dict(l.split("\t",1) for l in (ROOT/f"launcher/screen-text/{lang}.tsv").read_text().splitlines() if l and not l.startswith("#"))
        assert title in words and body in words,lang
        assert all(c in glyphs for key in (title,body) for c in words[key] if ord(c)>=0x3000),lang
kit=ROOT/"apps/kit";src=(kit/"bird-kit.c").read_text()
draw=src.split("static bool box_ask(",1)[1].split("    bool answer = false;",1)[0]
draw=draw[draw.index("    title = words_of(title);"):]
draw=draw.replace('        kit_message(title, "Couldn\'t open it.");\n        return false;','        abort();')
assert "kit_text(BOX_X + 24, y + h - 34, 2, KIT_ACTIVE, line);" in draw
with tempfile.TemporaryDirectory(prefix="bird-carry-words-") as d:
    at=Path(d);words=at/"words"
    subprocess.run([sys.executable,ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    c=at/"render.c"
    c.write_text(r'''
#include "apps/kit/bird-kit.c"
#include <assert.h>
static void render(const char *dir,int lang){
    const char *title='''+json.dumps(title)+r''',*text='''+json.dumps(body)+r''',*yes="OK",*no=NULL;
    char line[128];
    kit_page("SAVES");
''' + draw + r'''
    assert(kit_text_width(line,2)<=BOX_W-48 && y>=4 && y+h<=KIT_H-4);
    char path[512];snprintf(path,sizeof(path),"%s/carry-%d.raw",dir,lang);
    FILE *f=fopen(path,"wb");
    assert(f && fwrite(kit_canvas(),4,KIT_W*KIT_H,f)==KIT_W*KIT_H && !fclose(f));
    box_close(under);
}
int main(int argc,char **argv){
    assert(argc==3);kit_open_inside(NULL,NULL);
    const char *langs[]={"","de","es","fr","it","ja","ko","pt","ru","zh"};
    for(int i=0;i<(!strcmp(argv[2],"before")?1:10);i++){kit_language(langs[i]);render(argv[1],i);}
    return 0;
}
''')
    exe=at/"render"
    subprocess.run([cc,"-std=gnu11","-O1","-Wall","-Wextra","-Werror",
                    "-I",ROOT,"-I",kit,c,kit/"qrcodegen.c","-o",exe],check=True)
    subprocess.run([exe,at,"before" if a.baseline else "after"],check=True,
                   env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":"",
                        "KIT_LAYOUT":str(at/"no-layout"),"KIT_LAYOUT_STYLE":str(at/"no-style")})
    if a.shots:
        a.shots.mkdir(parents=True,exist_ok=True)
        for f in at.glob("*.raw"):png(a.shots/(f.stem+".png"),f.read_bytes())
    print("PASS source stop notice and isolated native rendering, no save I/O")
