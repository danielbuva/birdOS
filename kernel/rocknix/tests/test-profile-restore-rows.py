#!/usr/bin/env python3
"""Ordinary create/restore routes of the native profile UI on a disposable card."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from host_requirements import require_kit

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
sys.path.insert(0,str(KIT))
from try_app import App
p=argparse.ArgumentParser()
p.add_argument("--shots",type=Path)
args=p.parse_args()
if args.shots: args.shots.mkdir(parents=True,exist_ok=True)

def wait_for(what, timeout=3):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if what(): return True
        time.sleep(.03)
    return False

def frame(app, old=None):
    assert wait_for(lambda:any(app.pixels()[435*720*4:469*720*4]) and app.pixels()!=old)
    time.sleep(.12)
    return app.pixels()

def snapshot(root):
    return {str(f.relative_to(root)):f.read_bytes() for f in root.rglob("*") if f.is_file()}

require_kit(os.environ.get("CC", "cc"))
with tempfile.TemporaryDirectory(prefix="bird-profile-rows-") as tmp:
    work=Path(tmp); langs=work/"languages"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",langs],check=True)
    source=ROOT/"tools/system/bird-players.c"
    # The unchanged ordinary profile program, with only path constants
    # redirected to the test folder. No enter, mount, guest or play route.
    card=work/"card"; pr=work/"private"; ask=work/"ask"; now=work/"now"
    src=work/"players.c"
    text=source.read_text()
    for original,replacement in [('/run/bird-data/',str(card)+'/'),
                                  ('/storage/.config/bird-players/',str(pr)+'/'),
                                  ('/run/bird/players-ask',str(ask))]:
        assert original in text
        text=text.replace('"'+original+'"','"'+replacement+'"')
    src.write_text(text)
    fixture=work/"name.c"
    fixture.write_text(r'''
#include "bird-kit.h"
#include <stdio.h>
bool __wrap_kit_ask(const char *title,const char *hint,char *text,size_t size,int flags)
{
    (void)title;(void)hint;(void)flags;
    snprintf(text,size,"Sample C");
    return true;
}
''')
    exe=work/"players"
    subprocess.run([os.environ.get("CC","cc"),"-std=gnu11","-O1","-DKIT_PAGE","-Wall","-Wextra","-Werror",
                    '-DPLAYER_NOW="'+str(now)+'"',"-I",KIT,"-I",source.parent,"-o",exe,src,fixture,
                    KIT/"bird-kit.c",KIT/"qrcodegen.c","-Wl,--wrap=kit_ask","-lm"],check=True)
    people=card/"Bird/players";people.mkdir(parents=True)
    (people/"3/Saves").mkdir(parents=True)
    (people/"3/Saves/original").write_bytes(b"sample progress")
    (card/"Bird/state").mkdir()
    (card/"Bird/state/keep").write_bytes(b"sample preference")
    names=people/"names"
    initial=b"1\tSample A\tplayer\n3\tSample B\tremoved\n"
    names.write_bytes(initial)
    original=snapshot(card)
    def start(lang=""):
        return App([exe],env={"HOME":str(work),"KIT_WORDS":str(langs),"KIT_LANGUAGE":lang})
    def save(app,name):
        if args.shots: app.shot(args.shots/name)
    app=start()
    try:
        f=frame(app);save(app,"profiles-en.png")
        app.press("down");f=frame(app,f)
        app.press("down");f=frame(app,f)
        app.press("a")
        created=wait_for(lambda:b"4\tSample C\tplayer" in names.read_bytes(),1.5)
        if not created:
            save(app,"old-add-dialog.png")
            app.press("b")
        else:
            f=frame(app,f);save(app,"created.png")
        app.press("b")
    finally:
        assert app.end()==0
    if not created and args.shots:
        # Old ordinary preview with an already-active fictional profile.
        # Do not confirm the remove question.
        names.write_bytes(initial.replace(b"removed",b"player"))
        app=start()
        try:
            f=frame(app)
            app.press("down");f=frame(app,f)
            app.press("x");f=frame(app,f);save(app,"old-edit.png")
            app.press("down");f=frame(app,f)
            app.press("down");f=frame(app,f)
            app.press("a");f=frame(app,f);save(app,"old-remove-note.png")
            app.press("b");f=frame(app,f)
            app.press("b")
        finally:
            assert app.end()==0
    assert created,"CREATE must create, without opening a new/restore chooser"
    expected={**original,str(names.relative_to(card)):initial+b"4\tSample C\tplayer\n"}
    assert snapshot(card)==expected
    # Restore the kept identity explicitly, never activate that person.
    app=start()
    try:
        f=frame(app)
        # Active A and C, guest, create, then restore B.
        for _ in range(4): app.press("down");f=frame(app,f)
        save(app,"restore-selected.png")
        app.press("a")
        assert wait_for(lambda:b"3\tSample B\tplayer" in names.read_bytes())
        f=frame(app,f);save(app,"restored.png")
        app.press("b")
    finally:
        assert app.end()==0
    expected[str(names.relative_to(card))]=initial.replace(b"removed",b"player")+b"4\tSample C\tplayer\n"
    assert snapshot(card)==expected
    assert not now.exists() and not ask.exists()
    # A removed child comes back in Kid mode, and the file keeps that across a save.
    after=names.read_bytes()
    # Profiles 4 and 5 keep their folders from above.
    rest=b"4\tSample D\tplayer\n5\tSample C\tplayer\n"
    names.write_bytes(b"1\tSample A\tplayer\n3\tSample B\tremoved\tkid\n"+rest)
    app=start()
    try:
        f=frame(app)
        for _ in range(5): app.press("down");f=frame(app,f)
        app.press("a")
        assert wait_for(lambda:names.read_bytes()==b"1\tSample A\tplayer\n3\tSample B\tkid\n"+rest),names.read_bytes()
        f=frame(app,f)
        app.press("b")
    finally:
        assert app.end()==0
    assert not now.exists() and not ask.exists()
    names.write_bytes(after)
    # Every locale can preview both restore and edit/remove without a write.
    # Make one active and one removed non-first profile for the preview.
    names.write_bytes(b"1\tSample A\tplayer\n3\tSample B\tplayer\n4\tSample C\tremoved\n")
    expected=snapshot(card)
    for lang in ("","de","es","fr","it","ja","ko","pt","ru","zh"):
        app=start(lang)
        try:
            f=frame(app);save(app,f"profiles-{lang or 'en'}-preview.png")
            app.press("down");f=frame(app,f)
            app.press("x");f=frame(app,f);save(app,f"edit-{lang or 'en'}.png")
            app.press("down");f=frame(app,f)
            app.press("down");f=frame(app,f)
            app.press("a");f=frame(app,f);save(app,f"remove-note-{lang or 'en'}.png")
            bg=f[:4]
            assert any(f[i:i+4]!=bg for i in range(300*720*4,390*720*4,4)), "note missing below tiles"
            app.press("b");f=frame(app,f)
            app.press("b")
        finally:
            assert app.end()==0
        assert snapshot(card)==expected
    # A previously stored kid kind is displayed ON without changing it.
    names.write_bytes(names.read_bytes().replace(b"3\tSample B\tplayer",b"3\tSample B\tkid"))
    expected=snapshot(card)
    app=start()
    try:
        f=frame(app);app.press("down");f=frame(app,f)
        app.press("x");f=frame(app,f);save(app,"edit-kid-on.png")
        app.press("b");f=frame(app,f);app.press("b")
    finally:
        assert app.end()==0
    assert snapshot(card)==expected
    # The second page of removed profiles is reachable without omitting old IDs.
    many=b"1\tSample A\tplayer\n"+b"".join(
        f"{i}\tSample {i}\tremoved\n".encode() for i in range(2,35))
    names.write_bytes(many)
    expected=snapshot(card)
    app=start()
    try:
        f=frame(app)
        app.press("up");f=frame(app,f) # last row: More profiles
        app.press("a");f=frame(app,f);save(app,"more-profiles.png")
        app.press("a")
        assert wait_for(lambda:b"2\tSample 2\tplayer" in names.read_bytes())
        app.press("b")
    finally:
        assert app.end()==0
    expected[str(names.relative_to(card))]=many.replace(b"2\tSample 2\tremoved",b"2\tSample 2\tplayer")
    assert snapshot(card)==expected
    print("ordinary create, explicit restore, 33 removed-profile paging, ten native language previews; original progress/preferences exact")
