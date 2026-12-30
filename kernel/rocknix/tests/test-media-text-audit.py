#!/usr/bin/env python3
"""E6: native positive display-only text audit, independent of network/media."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
KIT = ROOT / "apps/kit"
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: media text audit needs Linux and a compiler")
    sys.exit(77)

# Separate executables isolate each app's static state. Only drawing routines
# are retained; neither the app's main function nor any service is launched.
CASES = {
    "radio": ("radio/app.c", """
        net=NET_UP;
        strcpy(current.name,"Original Station With Extended Name");
        strcpy(current.url,"fictional");
        minutes=120; player.keeper="fictional";
        struct kit_list home_list={.label=home_label,.value=home_value};
        screen_text_frame("radio-home");
        home_picture(&home_list); screen_text_report("radio",0);
        count=2; strcpy(choices[0].name,"Original Genre A");
        strcpy(choices[1].name,"Original Genre B");
        struct kit_list choice={.label=choice_label};
        screen_text_frame("radio-genre");
        choice_picture("GENRE",&choice); screen_text_report("radio",1);
    """, 2),
    "tv": ("tv/app.c", """
        const char *titles[]={"Original Station","Original Fictional Channel Name Extra",
                              "Original station 東京 日本語 가나다 abc"};
        for(int i=0;i<3;i++){
            screen_text_frame("tv-title"); watch_picture(titles[i]); screen_text_report("tv",i);
        }
    """, 3),
    "moonlight": ("moonlight/app.c", """
        screen_text_frame("moonlight-help");
        help(); screen_text_report("moonlight",0);
    """, 1),
    "browser": ("browser/controls.h", """
        screen_text_frame("browser-controls");
        show_buttons(); screen_text_report("browser",0);
    """, 1),
    "guide": ("guide/guide.c", """
        char text[400];
        const char *types[]={"text file","text, PDF or EPUB"};
        for(int i=0;i<2;i++){
            snprintf(text,sizeof(text),"Scan to search on your phone. Save a %s as \\"%.60s\\" in MEDIA/Read/Guides, with File sharing or a computer.",types[i],"Original Fictional Game With an Extended Title for the Test");
            screen_text_frame("guide-phone");
            phone_picture("Search on your phone","https://example.invalid/original",text);
            screen_text_report("guide",i);
        }
    """, 2),
}

def ceiling(name, width, lang, state):
    # Existing marks on the pre-port-merge review tree. Improvements can pass;
    # the base's 720px pixels and production fonts have not been changed.
    if name == "radio" and state == 0:
        return (0, 0, 0, 0, 1)  # the long station name in the home row
    if name == "tv" and state == 2:
        # Mixed-script station name: the installed locale font does not contain
        # every other script. This is not a missing translated interface glyph.
        return (0, 0, 0, {"ja": 5, "ko": 5, "zh": 6}.get(lang, 8), 0)
    if name == "browser" and width == 720 and lang == "pt":
        return (0, 0, 2, 0, 0)  # stick labels overlap the descriptions
    return (0, 0, 0, 0, 0)


with tempfile.TemporaryDirectory(prefix="bird-media-text-audit-") as tmp:
    at = Path(tmp)
    words = at / "words"
    subprocess.run([sys.executable, "-B", ROOT/"generate-launcher-menu.py", "--languages", words], check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    count = 0
    findings = {}
    for name, (native, body, states) in CASES.items():
        source = at / (name+".c")
        source.write_text('#define _GNU_SOURCE\n#include <stdio.h>\n#include "screen-text-audit.h"\n'
                          '#define main app_program_main\n'
                          f'#include "{ROOT/"apps"/native}"\n'
                          '#undef main\n'
                          'static struct kit_event done(int ms,void *data){'
                          '(void)ms;(void)data;return (struct kit_event){KIT_PRESS,KIT_B};}\n'
                          'int main(void){kit_open_inside(done,NULL);\n'+body+'return 0;}\n')
        for width in (720,640):
            flags = [] if width==720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
            exe = at / (name+str(width))
            subprocess.run([cc,"-std=gnu11","-O1","-DKIT_TEXT_AUDIT",
                            "-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                            *flags,"-I",KIT,"-I",HERE,"-I",ROOT/"apps/radio","-I",ROOT/"tools/phone",
                            source,HERE/"screen-text-audit.c",KIT/"bird-kit.c",KIT/"qrcodegen.c",
                            "-lm","-o",exe],check=True)
            for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
                result = subprocess.run([exe],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                    "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},
                    capture_output=True,text=True,timeout=20,check=True)
                seen = set()
                for line in result.stdout.splitlines():
                    if not line.startswith("TEXT_AUDIT "):
                        continue
                    _, kind, state, runs, screen, box, overlap, missing, substitutes, cuts, allowed = line.split()
                    state = int(state)
                    assert kind==name and state not in seen and int(runs)>0,(name,width,lang,line)
                    seen.add(state)
                    values=tuple(map(int,(screen,box,overlap,missing,cuts)))
                    assert all(a<=b for a,b in zip(values,ceiling(name,width,lang,state))), (name,width,lang,line,result.stderr)
                    if any(values):
                        findings[(name,width,lang,state)]=values
                    count+=1
                assert seen==set(range(states)),(name,width,lang,seen,result.stderr)
    assert count == 180
    print(f"PASS {count} ordinary native displays; {len(findings)} existing findings, no increases")
