#!/usr/bin/env python3
"""K8: generated Games metadata and original flat Welcome display only.

All changes are in disposable source copies. No download, game, voice,
settings action, card, device or theme/art edits.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from square_fixture import ROOT,KIT,contract,kit_source,replace_once
from screen_text_results import check_text_audit

HERE=Path(__file__).resolve().parent
WELCOME=ROOT/"apps/welcome"
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: square Games/Welcome displays need Linux and a compiler")
    sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-square-games-welcome-") as tmp:
    at=Path(tmp);normal,square=contract(at)
    kit,kit_proto=kit_source()
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    catalog=at/"catalog.tsv"
    catalog.write_text("".join(f"GB\tOriginal{i}.gb\t1\t"+("0"*64)+
        f"\tCC0\tOriginal game {i:02d}\tOriginal author\thttps://example.invalid/game{i}\t-\n"
        for i in range(24)))
    with (at/"games-catalog.h").open("wb") as header:
        subprocess.run([sys.executable,"-B",ROOT/"apps/games/pack.py",catalog],stdout=header,check=True)
    welcome=(WELCOME/"welcome.c").read_text()
    for old,new in (
        ('"../kit/bird-kit-layout.h"','"bird-kit-layout.h"'),
        ('"../../tools/system/language-names.generated.h"','"language-names.generated.h"'),
        ('"../scraper/auto-words.h"','"auto-words.h"'),
    ):
        welcome=replace_once(welcome,old,new)
    proposal=welcome
    for old,new in (
        ("int top = (424 - holding * step) / 2 + 8;", "int top = (KIT_H - 56 - holding * step) / 2 + 8;"),
        ("int reply_y = at->reply;", "int reply_y = at->reply + (KIT_H-480)/2;"),
        ("int top = at->middle ? at->middle - lines * scale * 11 / 2 + 2 : 272;",
         "int top = (at->middle ? at->middle - lines * scale * 11 / 2 + 2 : 272) + (KIT_H-480)/2;"),
        ("at->y - QUAIL_SIZE);", "at->y - QUAIL_SIZE + (KIT_H-480)/2);"),
        ("kit_text(36, 246 + i * 32,", "kit_text(36, 246 + (KIT_H-480)/2 + i * 32,"),
        ("step(78, 246 + i * 32,", "step(78, 246 + (KIT_H-480)/2 + i * 32,"),
        ("step(78, KIT_W < 720 ? 374 : 384,", "step(78, (KIT_W < 720 ? 374 : 384) + (KIT_H-480)/2,"),
        ("step(78, KIT_W < 720 ? 398 : 414,", "step(78, (KIT_W < 720 ? 398 : 414) + (KIT_H-480)/2,"),
        ("kit_text_center(48, 4, KIT_ACTIVE,", "kit_text_center(48 + (KIT_H-480)/2, 4, KIT_ACTIVE,"),
        ("list(new_lines, COUNT(new_lines), 130,", "list(new_lines, COUNT(new_lines), 130 + (KIT_H-480)/2,"),
        ("list(can_lines, COUNT(can_lines), 130,", "list(can_lines, COUNT(can_lines), 130 + (KIT_H-480)/2,"),
        ("KIT_W < 720 ? 426 : 432, KIT_W, KIT_W < 720 ? KIT_H - 426 : KIT_H - 432",
         "KIT_H - (KIT_W < 720 ? 54 : 48), KIT_W, KIT_W < 720 ? 54 : 48"),
    ):
        proposal=replace_once(proposal,old,new)
    assert proposal.count("kit_hint_center(0, KIT_W, 440, KIT_BAR, KIT_BACK,")==2
    proposal=proposal.replace("kit_hint_center(0, KIT_W, 440, KIT_BAR, KIT_BACK,",
                              "kit_hint_center(0, KIT_W, KIT_H - 40, KIT_BAR, KIT_BACK,")
    welcome_fixture=replace_once((HERE/"welcome-screen-size-host.c").read_text(),
        '#include "../../../apps/welcome/welcome.c"','#include "welcome-square.c"\n#include "screen-text-audit.h"')
    # Audit the actual positive cards, not the independent reference paths or
    # an artificial input event. Frame state follows existing fixture order.
    welcome_fixture=replace_once(welcome_fixture,"    flat=true;shown=INT_MAX;fade=16;",
        "    int audit_state=0;flat=true;shown=INT_MAX;fade=16;")
    welcome_fixture=replace_once(welcome_fixture,"        draw(&st,false);\n        if(fwrite",
        "        screen_text_frame(\"welcome card\");draw(&st,false);screen_text_report(\"welcome\",audit_state++);\n        if(fwrite")
    welcome_fixture=replace_once(welcome_fixture,"            st.pick=1;draw(&st,false);",
        "            st.pick=1;screen_text_frame(\"welcome choice\");draw(&st,false);screen_text_report(\"welcome\",audit_state++);")
    welcome_fixture=replace_once(welcome_fixture,"    language_picture(9,36);",
        "    screen_text_frame(\"language\");language_picture(9,36);screen_text_report(\"welcome\",audit_state++);")
    welcome_fixture=replace_once(welcome_fixture,"        again_picture(i);",
        "        screen_text_frame(\"again\");again_picture(i);screen_text_report(\"welcome\",audit_state++);")
    welcome_fixture=replace_once(welcome_fixture,"    struct state st={TRY,0};draw(&st,false);panel(0);",
        "    struct state st={TRY,0};screen_text_frame(\"panel\");draw(&st,false);panel(0);screen_text_report(\"welcome\",audit_state++);")
    (at/"welcome-fixture.c").write_text(welcome_fixture)
    (at/"games-fixture.c").write_text('#define main games_main\n#include "'+str(ROOT/"apps/games/games.c")+'"\n#undef main\n'+r'''
#include "screen-text-audit.h"
#include <assert.h>
static struct kit_event done(int ms,void *data){
    (void)ms;(void)data;return (struct kit_event){KIT_QUIT,0};
}
int main(int argc,char **argv){
    assert(argc==2);
    kit_open_inside(done,NULL);
    FILE *out=fopen(argv[1],"wb");assert(out);
    struct shelf shelf=shelves[0];assert(shelf.count==24);
    struct kit_list list={.count=shelf.count,.label=game_label,.value=game_value,.data=&shelf};
    bool guidance=false; here[0]=true;
    for(int i=0;i<3;i++){
        list.selected=i;
        struct game g=game_at(&shelf,i);
        screen_text_frame("original shelf");
        shelf_picture(&shelf,&list,&g,NULL,true,true,&guidance);
        screen_text_report("games",i);
        assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
        printf("shelf rows=%d\n",list.rows);
    }
    assert(!fclose(out));
}
''')
    executables={}
    for h,head in ((480,normal),(720,square)):
        for variant in ("baseline","proposal"):
            for name in ("games","welcome"):
                atkit=at/"kit-square.c";atkit.write_text(kit if variant=="baseline" else kit_proto)
                (at/"welcome-square.c").write_text(welcome if variant=="baseline" else proposal)
                exe=at/f"{name}-{h}-{variant}"
                subprocess.run([cc,"-std=gnu11","-O1","-DKIT_TEXT_AUDIT","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                    f'-DBIRD_CONTRACT_HEADER="{head}"',"-I",at,"-I",HERE,"-I",KIT,"-I",WELCOME,"-I",ROOT/"apps/scraper","-I",ROOT/"tools/system","-I",ROOT/"tools/phone",
                    at/f"{name}-fixture.c",HERE/"screen-text-audit.c",atkit,KIT/"qrcodegen.c","-lm","-ldl","-lpthread","-o",exe],check=True)
                executables[name,h,variant]=exe
    for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
        for name,frames in (("games",3),("welcome",24)):
            captures={}
            for h in (480,720):
                for variant in ("baseline","proposal"):
                    raw=at/"frames.raw"
                    result=subprocess.run([executables[name,h,variant],raw],env={**os.environ,
                        "KIT_WORDS":str(words),"KIT_LANGUAGE":lang,"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},
                        capture_output=True,text=True,check=True,timeout=20)
                    check_text_audit(result,720,lang,name,frames,lambda *_:(0,0,0,0,0))
                    data=raw.read_bytes();assert len(data)==720*h*4*frames
                    captures[h,variant]=(data,result.stdout)
            base,desc=captures[480,"baseline"]
            assert base==captures[480,"proposal"][0],(name,lang,"default")
            old,old_desc=captures[720,"baseline"]
            new,new_desc=captures[720,"proposal"]
            def part(a,h,f,y0,y1):
                return a[(f*h+y0)*720*4:(f*h+y1)*720*4]
            for f in range(frames):
                assert part(base,480,f,435,465)==part(new,720,f,675,705),(name,lang,f,"footer")
                if name=="welcome":
                    assert part(base,480,f,0,432)==part(new,720,f,120,552),(lang,f,"body")
                else:
                    for y in range(80,388):
                        assert part(base,480,f,y,y+1)[50*4:670*4]==part(new,720,f,y,y+1)[50*4:670*4],(lang,f,y)
                    assert len(set(part(old,720,f,480,608)[::4]))==1 and len(set(part(new,720,f,480,608)[::4]))>1
            if name=="games":
                assert old_desc.count("shelf rows=7")==3 and new_desc.count("shelf rows=12")==3
    print("PASS 270 default frame pairs, 30 Games list and 240 Welcome body/foot comparisons, no new text findings")
