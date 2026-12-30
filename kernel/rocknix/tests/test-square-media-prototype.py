#!/usr/bin/env python3
"""K6: square Radio, TV and Moonlight display-only experiments.

Invented stations, title labels, help and a fictional pairing picture.
No audio/video, actual pairing, network, player, service, card or device.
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
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: square media displays need Linux and a compiler")
    sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-square-media-") as tmp:
    at=Path(tmp);normal,square=contract(at)
    kit,kit_proto=kit_source()
    kit_proto=replace_once(kit_proto,"#if KIT_NARROW\nint kit_text_height",
                          "#if KIT_NARROW || BIRD_DEVICE_FB_HEIGHT > 480U\nint kit_text_height")
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    tv=(ROOT/"apps/tv/app.c").read_text()
    tv_proto=replace_once(tv,"#if KIT_NARROW\n    if (kit_text_width(title, 3)",
        "#if KIT_NARROW || BIRD_DEVICE_FB_HEIGHT > 480U\n"
        "    extern int kit_text_height(int,int,const char *);\n    if (kit_text_width(title, 3)")
    tv_proto=replace_once(tv_proto,"kit_text_center(220, 3, KIT_TEXT, title)",
        "kit_text_center(220 + (KIT_H-480)/2, 3, KIT_TEXT, title)")
    moon=(ROOT/"apps/moonlight/app.c").read_text()
    moon_proto=replace_once(moon,"int y = 70, margin = KIT_W < 720 ? 12 : 50;",
        "int y = 70 + (KIT_H-480)/2, margin = KIT_W < 720 ? 12 : 50;")
    # Extract exactly the normal pairing screen's draw block, not pairing.
    def pair_picture(source):
        pair=source[source.index('    kit_page("PAIR");'):source.index('    kit_help("B STOP");')+len('    kit_help("B STOP");')]
        pair=pair[:pair.index("    char local[")]+pair[pair.index("\n",pair.index("    snprintf(local,")):]
        return "static void pair_picture(const char *pin,const char *link,const char *local){\n"+pair+"\n}\n"
    pair=pair_picture(moon)
    pair_proto=pair
    for old,new in (
        ("kit_text_wrap(left, 72, wide", "kit_text_wrap(left, 72 + (KIT_H-480)/2, wide"),
        ("kit_qr(qr, 80, 200", "kit_qr(qr, 80 + (KIT_H-480)/2, 200"),
        ("kit_text_wrap(qr, 290, 220", "kit_text_wrap(qr, 290 + (KIT_H-480)/2, 220"),
    ):
        pair_proto=replace_once(pair_proto,old,new)
    moon=moon.replace('#include "../../tools/phone/bird-wifi-ask.h"','#include "bird-wifi-ask.h"')
    moon_proto=moon_proto.replace('#include "../../tools/phone/bird-wifi-ask.h"','#include "bird-wifi-ask.h"')
    common=r'''
#include "screen-text-audit.h"
#include <assert.h>
static struct kit_event done(int ms,void *data){
    (void)ms;(void)data;return (struct kit_event){KIT_PRESS,KIT_B};
}
static void capture(FILE *out){
    assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
}
'''
    (at/"radio-fixture.c").write_text('#define main radio_main\n#include "'+str(ROOT/"apps/radio/app.c")+'"\n#undef main\n'+common+r'''
static const char *marker(void *data,int row){(void)data;return row==1?"*":NULL;}
int main(int argc,char **argv){
    assert(argc==2);
    kit_open_inside(done,NULL);
    FILE *out=fopen(argv[1],"wb");assert(out);
    net=NET_UP;note="Original stations";minutes=15;
    strcpy(current.name,"Original station");strcpy(current.url,"fictional");
    struct kit_list home_list={.label=home_label,.value=home_value};
    screen_text_frame("radio home");home_picture(&home_list);screen_text_report("radio",0);capture(out);
    count=24;
    for(int i=0;i<count;i++)snprintf(stations[i].name,sizeof(stations[i].name),"Original station %02d",i+1);
    struct kit_list list={.count=count,.label=station_label,.value=marker};
    screen_text_frame("original stations");
    kit_page("FAVORITES");kit_list_draw(&list);station_footer();
    screen_text_report("radio",1);capture(out);
    printf("station rows=%d\n",list.rows);
    assert(!fclose(out));
}
''')
    (at/"tv-fixture.c").write_text('#define main tv_main\n#include "tv-square.c"\n#undef main\n'+common+r'''
static unsigned ink(int y,int end){
    unsigned pixels=0;
    for(int i=y*KIT_W;i<end*KIT_W;i++)pixels+=kit_canvas()[i]==KIT_TEXT;
    return pixels;
}
int main(int argc,char **argv){
    assert(argc==2);
    kit_open_inside(done,NULL);
    FILE *out=fopen(argv[1],"wb");assert(out);
    const char *titles[]={"Original Station","Original Channel Name With a Longer Descriptive Title for the Display"};
    for(int i=0;i<2;i++){
        screen_text_frame("TV title");watch_picture(titles[i]);screen_text_report("tv",i);capture(out);
        unsigned actual=ink(80,KIT_H);
        kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
        kit_text_wrap(24,100,KIT_W-48,3,KIT_TEXT,titles[i]);
        unsigned expected=ink(80,KIT_H);
        printf("TV %d full=%u actual=%u\n",i,expected,actual);
    }
    assert(!fclose(out));
}
''')
    (at/"moonlight-fixture.c").write_text('#define main moonlight_main\n#include "moonlight-square.c"\n#undef main\n#include "pair-square.h"\n'+common+r'''
int main(int argc,char **argv){
    assert(argc==2);
    kit_open_inside(done,NULL);
    FILE *out=fopen(argv[1],"wb");assert(out);
    screen_text_frame("moonlight help");help();screen_text_report("moonlight",0);capture(out);
    screen_text_frame("fictional pairing picture");
    pair_picture("1234","https://example.invalid/pin","https://example.invalid/pin");
    screen_text_report("moonlight",1);capture(out);
    assert(!fclose(out));
}
''')
    executables={}
    for h,head in ((480,normal),(720,square)):
        for variant in ("baseline","proposal"):
            for name in ("radio","tv","moonlight"):
                atkit=at/"kit-square.c";atkit.write_text(kit if variant=="baseline" else kit_proto)
                (at/"tv-square.c").write_text(tv if variant=="baseline" else tv_proto)
                (at/"moonlight-square.c").write_text(moon if variant=="baseline" else moon_proto)
                (at/"pair-square.h").write_text(pair if variant=="baseline" else pair_proto)
                exe=at/f"{name}-{h}-{variant}"
                subprocess.run([cc,"-std=gnu11","-O1","-DKIT_TEXT_AUDIT","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                    f'-DBIRD_CONTRACT_HEADER="{head}"',"-I",at,"-I",HERE,"-I",KIT,"-I",ROOT/"apps/radio","-I",ROOT/"apps/tv","-I",ROOT/"apps/moonlight","-I",ROOT/"tools/phone",
                    at/f"{name}-fixture.c",HERE/"screen-text-audit.c",atkit,KIT/"qrcodegen.c","-lm","-o",exe],check=True)
                executables[name,h,variant]=exe
    for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
        captures={}
        for (name,h,variant),exe in executables.items():
            raw=at/"frames.raw"
            result=subprocess.run([exe,raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},
                capture_output=True,text=True,check=True,timeout=20)
            def cap(w,l,state):
                if name=="tv" and state==1 and (h==480 or variant=="baseline"):
                    return (1,1,0,0,0)
                return (0,0,0,0,0)
            check_text_audit(result,720,lang,name,2,cap)
            a=array("I");a.frombytes(raw.read_bytes());assert len(a)==2*720*h
            captures[name,h,variant]=(a,result.stdout)
        for name in ("radio","tv","moonlight"):
            base,desc=captures[name,480,"baseline"]
            assert base==captures[name,480,"proposal"][0],(lang,name,"default changes")
            old,old_desc=captures[name,720,"baseline"]
            new,new_desc=captures[name,720,"proposal"]
            def part(a,h,f,y0,y1):
                return a[(f*h+y0)*720:(f*h+y1)*720]
            if name=="radio":
                assert "station rows=7" in old_desc and "station rows=12" in new_desc
                for y in range(80,388):
                    assert part(base,480,1,y,y+1)[50:670]==part(new,720,1,y,y+1)[50:670],(lang,y)
                assert len(set(part(old,720,1,480,608)))==1 and len(set(part(new,720,1,480,608)))>1
                for f in range(2):
                    assert part(base,480,f,435,465)==part(new,720,f,675,705),(lang,f)
            elif name=="tv":
                assert part(base,480,0,200,260)==part(new,720,0,320,380),lang
                for line in new_desc.splitlines():
                    if not line.startswith("TV "):continue
                    fields=line.split();full=int(fields[2].split("=")[1]);actual=int(fields[3].split("=")[1])
                    assert full==actual,(lang,line)
            else:
                for f in range(2):
                    assert part(base,480,f,68,400)==part(new,720,f,188,520),(lang,f,"body")
                    assert part(base,480,f,435,465)==part(new,720,f,675,705),(lang,f,"footer")
    print("PASS 60 default frame pairs, 10 Radio row capacities, 20 full TV title ink checks, 20 Moonlight body/footer pairs")
