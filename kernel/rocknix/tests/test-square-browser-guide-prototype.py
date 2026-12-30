#!/usr/bin/env python3
"""K5: square Browser controls/Guide native draw-only prototype.

No webview, URL fetch, service, real guide, game, card or device.
"""
from array import array
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from square_fixture import ROOT,KIT,contract,kit_source,replace_once
from screen_text_results import check_text_audit

HERE=Path(__file__).resolve().parent
GUIDE=ROOT/"apps/guide"
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: square Browser/Guide displays need Linux and a compiler")
    sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-square-browser-guide-") as tmp:
    at=Path(tmp);normal,square=contract(at)
    kit,kit_proto=kit_source()
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    controls=(ROOT/"apps/browser/controls.h").read_text().replace('#include "../kit/bird-kit.h"','#include "bird-kit.h"')
    controls_proto=replace_once(controls,"BIRD_DEVICE_FB_WIDTH < 720U","(BIRD_DEVICE_FB_WIDTH < 720U || BIRD_DEVICE_FB_HEIGHT > 480U)")
    assert controls_proto.count("84 + i * 32")==2
    controls_proto=controls_proto.replace("84 + i * 32","84 + (KIT_H - 480)/2 + i * 32")
    fixture=(HERE/"browser-controls-size-host.c").read_text()
    fixture=replace_once(fixture,'#include "../../../apps/browser/controls.h"','#include "browser-square.h"\n#include "screen-text-audit.h"')
    fixture=replace_once(fixture,"    show_buttons();","    screen_text_frame(\"browser controls\");show_buttons();screen_text_report(\"browser\",0);")
    fixture=replace_once(fixture,"if(KIT_W<720){","if(KIT_W<720 || (KIT_H>480 && CONTROL_X==24)){")
    fixture=replace_once(fixture,"int y=84+i*32;","int y=84+(KIT_H-480)/2+i*32;")
    (at/"browser-fixture.c").write_text(fixture)
    guide=(GUIDE/"guide.c").read_text()
    for old,new in (
        ('"../kit/bird-read.h"','"bird-read.h"'),
        ('"../kit/bird-write.h"','"bird-write.h"'),
        ('"../../tools/phone/bird-online.h"','"bird-online.h"'),
        ('"../scraper/match.h"','"match.h"'),
    ):
        guide=replace_once(guide,old,new)
    # The reader already derives row capacity and status from KIT_H.
    # Keep it unchanged: the native audit found no status overflow.
    guide_proto=guide
    find=(GUIDE/"guide-find.h").read_text()
    find_proto=replace_once(find,"kit_qr(50, 84, 280, link)","kit_qr(50, 84 + (KIT_H - 480)/2, 280, link)")
    find_proto=replace_once(find_proto,"kit_text_wrap(354, 84, KIT_W - 370, 2, KIT_TEXT, text)",
        "kit_text_wrap(354, 84 + (KIT_H - 480)/2, KIT_W - 370, 2, KIT_TEXT, text)")
    (at/"guide-fixture.c").write_text(r'''
#include "guide-square.c"
#include "screen-text-audit.h"
#include <assert.h>
static struct kit_event done(int ms,void *data){
    (void)ms;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static void capture(FILE *out){
    assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
}
int main(int argc,char **argv){
    assert(argc==2);
    kit_open_inside(done,NULL);
    FILE *out=fopen(argv[1],"wb");assert(out);
    const char *types[]={"text file","text, PDF or EPUB"};
    for(int i=0;i<2;i++){
        char text[400];
        snprintf(text,sizeof(text),"Scan to search on your phone. Save a %s as \"%.60s\" in MEDIA/Read/Guides, with File sharing or a computer.",types[i],"Original Fictional Game With an Extended Title for the Test");
        screen_text_frame("guide phone");
        phone_picture("Search on your phone","https://example.invalid/original",text);
        screen_text_report("guide",i);capture(out);
    }
    char lines[4096];int n=0;
    for(int i=0;i<60;i++)n+=snprintf(lines+n,sizeof(lines)-n,"Original guide line %02d, made for this test.\n",i+1);
    struct text view={.data=lines,.size=n};
    for(int big=0;big<=1;big++){
        assert(wrap(&view,big));
        assert(view.rows==(KIT_H-28)/(big?24:16));
        screen_text_frame("guide reader");
        draw_text(&view,"Original guide.txt",NULL,"B BACK");
        screen_text_report("guide",2+big);capture(out);
        printf("big=%d rows=%d columns=%d\n",big,view.rows,view.columns);
    }
    free(view.line);free(view.head);
    assert(!fclose(out));
}
''')
    executables={}
    for h,head in ((480,normal),(720,square)):
        for variant in ("baseline","proposal"):
            for name in ("browser","guide"):
                atkit=at/"kit-square.c";atkit.write_text(kit if variant=="baseline" else kit_proto)
                (at/"browser-square.h").write_text(controls if variant=="baseline" else controls_proto)
                (at/"guide-square.c").write_text(guide if variant=="baseline" else guide_proto)
                (at/"guide-find.h").write_text(find if variant=="baseline" else find_proto)
                exe=at/f"{name}-{h}-{variant}"
                subprocess.run([cc,"-std=gnu11","-O1","-DKIT_TEXT_AUDIT","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                    f'-DBIRD_CONTRACT_HEADER="{head}"',"-I",at,"-I",HERE,"-I",KIT,"-I",GUIDE,"-I",ROOT/"apps/scraper","-I",ROOT/"tools/phone",
                    at/f"{name}-fixture.c",HERE/"screen-text-audit.c",atkit,KIT/"qrcodegen.c","-lm","-o",exe],check=True)
                executables[name,h,variant]=exe
    for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
        captures={}
        for (name,h,variant),exe in executables.items():
            raw=at/"frames.raw"
            run=subprocess.run([exe,raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},
                capture_output=True,text=True,check=True,timeout=20)
            # Baseline uses the existing 720px columns and status. Record the
            # old Portuguese control overlap; candidate must have no findings.
            def cap(w,l,state):
                if name=="browser" and l=="pt" and (h==480 or variant=="baseline"):
                    return (0,0,2,0,0)
                return (0,0,0,0,0)
            check_text_audit(run,720,lang,name,1 if name=="browser" else 4,cap)
            a=array("I");a.frombytes(raw.read_bytes())
            assert len(a)==720*h*(1 if name=="browser" else 4)
            captures[name,h,variant]=(a,run.stdout)
        for name in ("browser","guide"):
            base,desc=captures[name,480,"baseline"]
            assert base==captures[name,480,"proposal"][0],(lang,name,"default changes")
            new,new_desc=captures[name,720,"proposal"]
            def part(a,h,f,y0,y1):
                return a[(f*h+y0)*720:(f*h+y1)*720]
            for f in range(1 if name=="browser" else 2):
                assert part(base,480,f,435,465)==part(new,720,f,675,705),(lang,f,"footer")
                if name=="guide":
                    assert part(base,480,f,80,425)==part(new,720,f,200,545),(lang,f,"phone QR and text")
            if name=="guide":
                assert "big=0 rows=28" in desc and "big=1 rows=18" in desc
                assert "big=0 rows=43" in new_desc and "big=1 rows=28" in new_desc
                for f,old_rows,height in ((2,28,16),(3,18,24)):
                    assert part(base,480,f,2,2+old_rows*height)==part(new,720,f,2,2+old_rows*height),(lang,f,"reader")
                    assert len(set(part(new,720,f,480,680)))>1,(lang,f,"more lines")
                    assert part(base,480,f,456,480)==part(new,720,f,696,720),(lang,f,"reader status")
    print("PASS 50 default frame pairs; 200 complete Browser control columns, 20 exact Guide QR/text pairs, 20 reader height checks")
