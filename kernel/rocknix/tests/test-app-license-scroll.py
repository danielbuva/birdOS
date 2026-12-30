#!/usr/bin/env python3
"""Ordinary multi-page Licenses navigation using only original fictional notices."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
cc=shutil.which(os.environ.get("CC","cc"))
if sys.platform!="linux" or not cc:
    print("SKIP: Licenses navigation needs Linux and a native C compiler")
    sys.exit(77)

from host_wait import process_read, process_wait

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"apps/kit"))
import try_app

with tempfile.TemporaryDirectory(prefix="bird-license-scroll-") as scratch:
    work=Path(scratch)
    notices=work/"notices";notices.mkdir()
    text="".join(f"Fictional notice line {i:02d} - original test text.\n" for i in range(1,46))
    notice=notices/"Original.txt";notice.write_text(text)
    before=notice.read_bytes()
    c=work/"fixture.c"
    c.write_text(r'''
#define main original_licenses_main
#include "bird-licenses.c"
#undef main
#include <assert.h>
static void shown(void){fputs("frame\n",stderr);fflush(stderr);}
int main(int argc,char **argv){
    assert(argc==2||argc==3);assert(kit_open(0));kit_on_show(shown);
    if(argc==3){
        long n=0;char *text=load(argv[1],"Original.txt",&n);
        int lines=0;long *start=wrap(text,n,&lines);
        assert(lines==45&&ROWS==15);
        page("Original",text,start,lines,atoi(argv[2]));
        kit_wait_press(-1);
        free(start);free(text);
    }else licenses(argv[1]);
    kit_close();return 0;
}
''')
    kit=ROOT/"apps/kit";exe=work/"licenses"
    subprocess.run([cc,"-std=gnu11","-Wall","-Wextra","-Werror",
                    "-I",str(kit),"-I",str(ROOT/"launcher"),"-I",str(ROOT/"tools/system"),
                    "-o",str(exe),str(c),str(kit/"bird-kit.c"),str(kit/"qrcodegen.c"),
                    "-lm","-ldl","-lpthread"],check=True)
    env={"KIT_WORDS":str(work),"KIT_LANGUAGE":"","KIT_LOOK":str(work/"no-look"),
         "KIT_LAYOUT":str(work/"layout"),"KIT_LAYOUT_STYLE":str(work/"style"),"KIT_CONTROLS":str(work/"controls")}
    def app_for(*arguments):
        return try_app.App([str(exe),str(notices),*map(str,arguments)],env=env,stderr=subprocess.PIPE)
    def frame(app,what,button=None):
        if button:app.press(button,settle=0)
        line=process_read(app.process,app.process.stderr.readline,what,seconds=10)
        assert line==b"frame\n" and app.process.poll() is None,(what,line)
        return app.pixels()
    def finish(app):
        app.press("b",settle=0)
        assert process_wait(app.process,"Back exits",seconds=10)==0
        assert app.end()==0
    # Render independent direct-page pixel references with the same native kit.
    expected={}
    for top in (0,1,15,30):
        app=app_for(top)
        expected[top]=frame(app,f"reference {top}")
        finish(app)
    assert len(set(expected.values()))==4
    app=app_for()
    listing=frame(app,"license list")
    assert frame(app,"first page","a")==expected[0]
    assert frame(app,"next page","right")==expected[15]
    assert frame(app,"previous page","left")==expected[0]
    assert frame(app,"next line","down")==expected[1]
    assert frame(app,"previous line","up")==expected[0]
    assert frame(app,"next page again","right")==expected[15]
    assert frame(app,"last page","right")==expected[30]
    assert frame(app,"last page remains","right")==expected[30]
    assert frame(app,"back to list","b")==listing
    assert frame(app,"reopen notice","a")==expected[0]
    assert frame(app,"back to list again","b")==listing
    finish(app)
    assert notice.read_bytes()==before and list(notices.iterdir())==[notice]
    print("PASS: 45 invented lines, 11 exact native navigation frames, unchanged notice")
