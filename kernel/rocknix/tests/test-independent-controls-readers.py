#!/usr/bin/env python3
"""The app kit, SDL map and auxiliary input reader on the same fictional card."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from host_requirements import kit_requirement

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
sys.path.insert(0,str(KIT))
from try_app import App
p=argparse.ArgumentParser()
p.add_argument("--shots",type=Path)
a=p.parse_args()
if a.shots:a.shots.mkdir(parents=True,exist_ok=True)

APP=r"""
#include "bird-kit.h"
#include <stdio.h>
int main(void){
    if(!kit_open(0))return 2;
    kit_page("BUTTON MAPPING");kit_help("A SELECT   B BACK   X OPEN   Y EDIT");kit_show();
    for(int i=0;i<4;i++){
        struct kit_event e=kit_wait_press(-1);
        if(e.type!=KIT_PRESS||e.code<KIT_A||e.code>KIT_Y)return 3;
        putchar("ABXY"[e.code-KIT_A]);fflush(stdout);
    }
    kit_close();return 0;
}
"""
def function(path,name):
    s=path.read_text()
    found=re.search(r"^static void "+name+r"\([^\n]*\n\{.*?^\}",s,re.M|re.S)
    if not found:found=re.search(r"^static void "+name+r"\([^\n]*\) \{\n.*?^\}",s,re.M|re.S)
    assert found,name
    return found.group()

with tempfile.TemporaryDirectory(prefix="bird-controls-readers-") as tmp:
    work=Path(tmp)
    pad=work/"button-layout";style=work/"button-style";record=work/"button-controls"
    pad.write_text("gamecube\n");style.write_text("colour\n")
    cc=os.environ.get("CC","clang")
    source=work/"app.c";source.write_text(APP)
    appbin=work/"app"
    missing = kit_requirement(cc)
    if missing:
        print(f"skip - app kit {missing}")
    else:
        subprocess.run([cc,"-std=gnu11","-O1","-Wall","-Wextra","-Werror","-I",KIT,
                        "-o",appbin,source,KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"],check=True)
    # The real two function bodies, linked solely to libc file reads of the
    # named synthetic fixture. Count normal opens; no device/SDL launch.
    src=work/"readers.c";exe=work/"readers"
    prefix=r'''#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
#include "bird-layout.h"
static unsigned opens,press_layout;
static int counted_open(const char *name,int flags){opens++;return open(name,flags);}
#define open counted_open
#define sys_open counted_open
#define sys_read read
#define sys_close close
#undef LAYOUT_SETTING
#undef LAYOUT_STYLE_SETTING
#undef LAYOUT_CONTROLS_SETTING
'''
    for name,at in (("LAYOUT_SETTING",pad),("LAYOUT_STYLE_SETTING",style),("LAYOUT_CONTROLS_SETTING",record)):
        prefix+="#define "+name+" "+json.dumps(str(at))+"\n"
    src.write_text(prefix+function(ROOT/"tools/system/bird-app-run.h","pad_mapping")+"\n"+
                   function(ROOT/"launcher/bird-input-tester.c","read_press_layout")+r'''
int main(void){
    char mapping[512];pad_mapping(mapping,sizeof(mapping));
    printf("%u %s\n",opens,mapping);
    opens=0;read_press_layout();
    printf("%u ",opens);
    int code[]={305,304,308,307};
    for(int at=0;at<4;at++)printf("%d ",layout_code(press_layout,code[at]));
    puts("");return 0;
}
''')
    subprocess.run([cc,"-std=gnu11","-Wall","-Wextra","-Werror","-I",ROOT/"launcher","-o",exe,src],check=True)
    cases=[
        ("legacy",None,"YAXB"),
        ("custom-style","1 legacy-cube nes purple\n","YAXB"),
        ("normal-style","1 normal gamecube colour\n","ABXY"),
        ("swap-ab","1 swap-ab nintendo plain\n","BAXY"),
        ("swap-xy","1 swap-xy playstation colour\n","ABYX"),
        ("swap-both","1 swap-both famicom colour\n","BAYX"),
        ("dots","1 normal no-letters plain\n","ABXY"),
    ]
    for name,rec,jobs in cases:
        if rec is not None:record.write_text(rec)
        original={x.name:x.read_bytes() for x in (pad,style)}
        out=subprocess.check_output([exe],text=True).splitlines()
        opens,mapping=out[0].split(" ",1)
        mapped={k:int(v) for k,v in re.findall(r"([abxy]):b(\d)",mapping)}
        physical=[1,0,3,2]
        assert mapped=={job.lower():physical[jobs.index(job)] for job in "ABXY"},(name,mapping)
        fields=list(map(int,out[1].split()))
        assert int(opens)==(1 if rec else 2) and fields[0]==(1 if rec else 3), (name,out)
        assert fields[1:]==[dict(zip("ABXY",[305,304,308,307]))[j] for j in jobs],(name,out)
        assert {x.name:x.read_bytes() for x in (pad,style)}==original
        if missing:
            continue
        app=App([appbin],env={"KIT_LAYOUT":str(pad),"KIT_LAYOUT_STYLE":str(style),
                            "KIT_CONTROLS":str(record),"HOME":str(work)},stdout=subprocess.PIPE)
        try:
            end=time.monotonic()+3
            while time.monotonic()<end and not any(app.pixels()[435*720*4:469*720*4]):time.sleep(.03)
            time.sleep(.13)
            if a.shots:app.shot(a.shots/(name+".png"))
            for button in "abxy":app.press(button,settle=.08)
        finally:
            assert app.end()==0,name
        assert app.process.stdout.read().decode()==jobs,name
        assert {x.name:x.read_bytes() for x in (pad,style)}==original
    if not missing:
        print("seven ordinary layouts agree in native kit, SDL and auxiliary input; 2/3 old opens, 1 new")
