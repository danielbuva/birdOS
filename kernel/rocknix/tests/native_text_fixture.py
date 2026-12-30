"""Shared native text fixture driver for isolated ordinary display states."""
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
    print("SKIP: native text audit needs Linux and a compiler")
    sys.exit(77)

def audit(cases, ceiling, prepare=None, extra=(), narrow_extra=None):
    with tempfile.TemporaryDirectory(prefix="bird-native-text-audit-") as tmp:
        at = Path(tmp)
        if prepare is not None:
            prepare(at)
        words = at / "words"
        subprocess.run([sys.executable, "-B", ROOT/"generate-launcher-menu.py", "--languages", words], check=True)
        (at/"layout").write_text("normal\n")
        (at/"style").write_text("colour\n")
        count = 0
        findings = {}
        for name, (native, body, states) in cases.items():
            source = at / (name+".c")
            include = f'#include "{ROOT/"apps"/native}"\n'
            source.write_text('#define _GNU_SOURCE\n#include <stdio.h>\n#include "screen-text-audit.h"\n'
                              '#define main app_program_main\n'
                              +include+
                              '#undef main\n'
                              'static struct kit_event done(int ms,void *data){'
                              '(void)ms;(void)data;return (struct kit_event){KIT_PRESS,KIT_B};}\n'
                              'int main(void){kit_open_inside(done,NULL);\n'+body+'return 0;}\n')
            for width in (720,640):
                flags = [] if width==720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
                if width != 720 and narrow_extra:
                    flags.extend(narrow_extra.get(name, ()))
                exe = at / (name+str(width))
                subprocess.run([cc,"-std=gnu11","-O1","-DKIT_TEXT_AUDIT",
                                "-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                                *flags,*extra,"-I",at,"-I",KIT,"-I",HERE,"-I",ROOT/"apps/radio","-I",ROOT/"tools/phone",
                                source,HERE/"screen-text-audit.c",KIT/"bird-kit.c",KIT/"qrcodegen.c",
                                "-lm","-o",exe],check=True)
                for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
                    result = subprocess.run([exe],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                        "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},
                        capture_output=True,text=True,errors="replace",timeout=20,check=True)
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
        assert count == sum(case[2] for case in cases.values())*20
        return count, findings
