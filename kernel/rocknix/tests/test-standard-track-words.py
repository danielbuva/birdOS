#!/usr/bin/env python3
"""Actual in-game music rows; invented title text, no playback or game access."""
import argparse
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

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps/kit"))
from try_app import png

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--baseline", action="store_true")
p.add_argument("--shots", type=Path)
args = p.parse_args()
source = (ROOT / "apps/game-menu/game-menu.c").read_text()
row = re.search(r'add\("music-next", "([^"]+)", "", "k", music.title\);', source)
assert row and row[1] == ("NEXT SONG" if args.baseline else "NEXT TRACK")
assert re.search(r'else if \(!strcmp\(r->id, "music-next"\)\) \{\s*bird_music_tell\("next"\);', source)
langs = ("de", "es", "fr", "it", "ja", "ko", "pt", "ru", "zh")
if not args.baseline:
    glyphs = {chr(int(line.split()[0][2:], 16)) for line in
              (ROOT / "launcher/menu-text/glyphs.txt").read_text().splitlines() if line.startswith("U+")}
    for lang in langs:
        words = dict(line.split("\t", 1) for line in
                     (ROOT / f"launcher/screen-text/{lang}.tsv").read_text().splitlines()
                     if line and not line.startswith("#"))
        assert "NEXT TRACK" in words and all(c in glyphs for c in words["NEXT TRACK"] if ord(c) >= 0x3000)

with tempfile.TemporaryDirectory(prefix="bird-track-words-") as tmp:
    work = Path(tmp)
    fixture = work / "fixture.c"
    fixture.write_text(r'''
#define main game_menu_main
#include "game-menu.c"
#undef main
#include <assert.h>
static uint32_t before[KIT_W*KIT_H];
static void capture(const char *folder, const char *kind, int tongue)
{
    char file[512];
    snprintf(file,sizeof file,"%s/%s-%d.raw",folder,kind,tongue);
    FILE *f=fopen(file,"wb");
    assert(f && fwrite(kit_canvas(),4,KIT_W*KIT_H,f)==KIT_W*KIT_H && !fclose(f));
}
int main(int argc,char **argv)
{
    assert(argc==3);
    const char *langs[]={"","de","es","fr","it","ja","ko","pt","ru","zh"};
    const char *titles[]={"FICTIONAL TRACK","FICTIONAL LONG TRACK TITLE WITH SEVERAL WORDS"};
    const char *ids[]={"music","music-next","music-volume","music-games"};
    const int widths[]={380,440,720};
    strcpy(name,"FICTIONAL GAME"); kit_open_inside(NULL,NULL);
    for(int tongue=0;tongue<10;tongue++) {
        kit_language(langs[tongue]);
        for(int t=0;t<2;t++) {
            music.on=true;music.paused=false;
            strcpy(music.title,titles[t]);strcpy(music.volume,"60");strcpy(music.games,"keep");
            count=0;music_rows();assert(count==4);
            for(int i=0;i<4;i++) assert(!strcmp(rows[i].id,ids[i]));
            assert(!strcmp(rows[1].note,titles[t]) && !*rows[1].value && !strcmp(rows[1].flags,"k"));
            char actual[sizeof rows[1].label];strcpy(actual,rows[1].label);
            for(int w=0;w<3;w++){
                kit_look.width=widths[w];kit_look.border=w==0?12:4;
                kit_look.rows=5;kit_look.x=1;kit_look.y=1;
                top=0;selected=1;asked=-1;measure();
                if (strcmp(argv[2],"before")) assert(kit_text_width(actual,3)<=right-left-24);
                strcpy(rows[1].label,"NEXT SONG");
                kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);draw();
                memcpy(before,kit_canvas(),sizeof before);
                if(w==0&&t==1) capture(argv[1],"before",tongue);
                strcpy(rows[1].label,actual);
                kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);draw();
                uint32_t *now=kit_canvas();
                int differences=0;
                for(int y=0;y<KIT_H;y++) for(int x=0;x<KIT_W;x++) {
                    if(now[y*KIT_W+x]==before[y*KIT_W+x]) continue;
                    assert(y>=list_y+ROW && y<list_y+2*ROW && x>=left && x<right);
                    differences++;
                }
                if(!tongue && strcmp(argv[2],"before")) assert(differences);
                if(w==0&&t==1) capture(argv[1],"after",tongue);
            }
        }
    }
    return 0;
}
''')
    kit = ROOT / "apps/kit"
    exe = work / "menu"
    subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
                    "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections", "-DMENU_NO_GUIDE",
                    "-I", ROOT / "apps/game-menu", "-I", kit, "-I", ROOT / "tools/system",
                    "-I", ROOT / "tools/phone", "-o", exe, fixture, kit / "bird-kit.c", kit / "qrcodegen.c", "-lm"], check=True)
    words = work / "words"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", words], check=True)
    battery = work / "battery"; battery.write_text("64\n")
    left = work / "left"; left.write_text("120\n")
    subprocess.run([exe, work, "before" if args.baseline else "after"], check=True,
                   env={**os.environ, "KIT_WORDS": str(words), "KIT_LANGUAGE": "",
                        "KIT_LAYOUT": str(work / "no-layout"), "KIT_LAYOUT_STYLE": str(work / "no-style"),
                        "KIT_CONTROLS": str(work / "no-controls"), "MENU_BATTERY": str(battery), "MENU_LEFT": str(left)})
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
        for f in work.glob("*.raw"):
            png(args.shots / (f.stem + ".png"), f.read_bytes())
    print("PASS 60 native row comparisons, all notes and other screen pixels unchanged")
