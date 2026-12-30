#!/usr/bin/env python3
"""Warbler's real original skin and EQ drawing, no player or audio."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

cc=shutil.which(os.environ.get("CC","clang"))
if sys.platform!="linux" or not cc:
    print("SKIP: native wording fixture needs Linux and a C compiler")
    sys.exit(77)

ROOT=Path(__file__).resolve().parents[3]
APP=ROOT/"apps/warbler-deck"
sys.path[:0]=[str(APP),str(ROOT/"apps/kit")]
import skin as make_skin
from try_app import png

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--shots",type=Path)
parser.add_argument("--baseline",action="store_true")
args=parser.parse_args()
keys=("LEFT RIGHT SELECT  UP DOWN GAIN  X RESET  B BACK",
      "LEFT RIGHT SELECT  A ON/OFF  X RESET  B BACK")
if not args.baseline:
    source=(APP/"deck.c").read_text()
    assert all('"'+key+'"' in source for key in keys)
    glyphs={chr(int(l.split()[0][2:],16)) for l in (ROOT/"launcher/menu-text/glyphs.txt").read_text().splitlines() if l.startswith("U+")}
    for lang in ("de","es","fr","it","ja","ko","pt","ru","zh"):
        words=dict(l.split("\t",1) for l in (ROOT/f"launcher/screen-text/{lang}.tsv").read_text().splitlines() if l and not l.startswith("#"))
        assert all(key in words for key in keys),lang
        assert all(c in glyphs for key in keys for c in words[key] if ord(c)>=0x3000),lang
with tempfile.TemporaryDirectory(prefix="bird-eq-words-") as d:
    at=Path(d);words=at/"words"
    (at/"own.skin").write_bytes(make_skin.block(make_skin.load()))
    subprocess.run([sys.executable,ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    c=at/"render.c"
    c.write_text(r'''
#define main deck_main
#include "apps/warbler-deck/deck.c"
#undef main
#include <assert.h>
static u32 expected[WB_W*WB_H];
static void shot(const char *dir,int lang,int which){
    char path[512];snprintf(path,sizeof(path),"%s/eq-%d-%d.raw",dir,lang,which);
    FILE *f=fopen(path,"wb");assert(f && fwrite(kit_canvas(),4,WB_W*WB_H,f)==WB_W*WB_H && !fclose(f));
}
static __attribute__((unused)) unsigned count(const u32 *p,int n){
    unsigned hits=0;for(int i=0;i<n;i++)hits+=!!p[i];return hits;
}
int main(int argc,char **argv){
    assert(argc==4);kit_open_inside(NULL,NULL);
    FILE *f=fopen(argv[1],"rb");assert(f && fread(&skin,1,sizeof(skin),f)==sizeof(skin) && !fclose(f));
    eq_view=1;idle=1;strcpy(title,"Sample track");
    const char *langs[]={"","de","es","fr","it","ja","ko","pt","ru","zh"};
    for(int i=0;i<(!strcmp(argv[3],"before")?1:10);i++){
        kit_language(langs[i]);
        for(int which=0;which<2;which++){
            lit=which?-1:1;draw();shot(argv[2],i,which);
            memset(expected,0,sizeof(expected));set_now();
            wb_main(expected,&skin,&now);wb_eq(expected,&skin,eq_on,gain,lit);
            assert(!memcmp(kit_canvas(),expected,(WB_UNDER_Y+232)*WB_W*4));
''' + ("" if args.baseline else r'''
            unsigned footer=count(kit_canvas()+(WB_UNDER_Y+232)*WB_W,(WB_H-WB_UNDER_Y-232)*WB_W);
            const char *help=eq_help();
            int scale=eq_help_scale(help);
            assert(scale==((i>=5&&i<=6)||i==9?1:2));
            assert(kit_text_width(help,scale)<=WB_W-16);
            kit_fill(0,0,WB_W,WB_H,0);
            kit_text_center(100,scale,KIT_QUIET,help);
            assert(footer>0 && footer==count(kit_canvas(),WB_W*WB_H));
''') + r'''
        }
    }
    return 0;
}
''')
    exe=at/"render";kit=ROOT/"apps/kit"
    subprocess.run([cc,"-std=gnu11","-O1","-Wall","-Wextra","-Werror",
                    "-ffunction-sections","-fdata-sections","-Wl,--gc-sections","-I",ROOT,"-I",APP,
                    "-I",kit,"-I",ROOT/"launcher",c,kit/"bird-kit.c",kit/"qrcodegen.c","-lm","-o",exe],check=True)
    subprocess.run([exe,at/"own.skin",at,"before" if args.baseline else "after"],check=True,
                   env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":"",
                        "KIT_LAYOUT":str(at/"no-layout"),"KIT_LAYOUT_STYLE":str(at/"no-style")})
    if args.shots:
        args.shots.mkdir(parents=True,exist_ok=True)
        for f in at.glob("*.raw"):png(args.shots/(f.stem+".png"),f.read_bytes())
    print("PASS original EQ skin rendering; no playback, filter or settings changes")
