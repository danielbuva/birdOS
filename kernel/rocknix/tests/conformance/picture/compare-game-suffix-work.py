#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CB Picture: matched ordinary read-only per-game navigation and scan work."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4] if len(HERE.parents)>4 else Path.cwd()
LANGUAGES=('en','de','es','fr','it','ja','ko','pt','ru','zh')
GEOMETRIES=((720,480,None),(640,480,'rg35xxsp'),(720,720,'rgcubexx'))
COUNT_FLAGS=['-Wl,--wrap=strlen,--wrap=strrchr,--wrap=strcasecmp']


def fixtures(card,n,with_cue):
    directory=card/'GB';directory.mkdir(parents=True)
    names=[];expected=[]
    def put(name,shown):
        names.append(name)
        if shown:expected.append(name)
    for i in range(n):
        stem=f'Original fictional chronicle {i:05d} '+('Lantern valley '*(i%8))
        put(stem+('.Gb' if i%3 else '.chapter.WithDot.gB'),True)
        if i%5==0:put(stem+'.PNg',False);put(stem+'.xml',False)
        if i%9==0:put(stem+('.txt' if i%18==0 else '.AUTO'),False);put(stem+('.bak' if i%18==0 else '.cfg'),False)
    for name,visible in [('NoExtension',True),('Several.Dots.Other',True),('A mixed extension.JpG',False),
                         ('Ordinary track.bin',not with_cue),('Hidden image.png',False)]:put(name,visible)
    if with_cue:put('Ordinary disc.cUe',True)
    for name in names:(directory/name).write_bytes(b'Original fictional address marker, never launched\n')
    return sorted(expected,key=str.lower)


def inventory(card):
    return {str(p.relative_to(card)):hashlib.sha256(p.read_bytes()).digest() for p in card.rglob('*') if p.is_file()}


def compile_bench(cc,root,source,out,counter):
    args=[cc,'-std=gnu11','-Os','-ffunction-sections','-fdata-sections','-Wl,--gc-sections',
          f'-DPICTURE_SOURCE="{source}"',HERE/'game-suffix-work-host.c']
    if counter:args+=['-DCOUNT',HERE/'game-suffix-count.c',*COUNT_FLAGS]
    subprocess.run([*args,'-o',out],check=True,timeout=60)


def scans(cc,root,work,sources):
    for v,source in sources.items():
        for counter in (False,True):compile_bench(cc,root,source,work/f'{v}-{int(counter)}',counter)
    for n,iterations in ((30,1000),(2500,100)):
        for cue in (False,True):
            card=work/f'card-{n}-{cue}';expected=fixtures(card,n,cue);before=inventory(card)
            def run(v,counter,it):
                p=subprocess.run([work/f'{v}-{int(counter)}',card,str(it)],check=True,capture_output=True,text=True,timeout=90,env={**os.environ,'LC_ALL':'C'})
                assert p.stdout.splitlines()==expected,(v,n,cue,p.stdout[:100],expected[:2])
                return p.stderr.splitlines()
            counters=[run(v,True,1)[0] for v in sources]
            print(f'COUNT {n} base names, cue={cue}: {len(expected)} visible sorted names exact: {counters}',flush=True)
            # Timing is descriptive evidence, never a flaky threshold. Interleave
            # trials and measure current process CPU; directory and OS cache shared.
            times={v:[] for v in sources}
            for i in range(9):
                for v in (tuple(sources) if i%2==0 else tuple(reversed(sources))):
                    times[v].append(int(run(v,False,iterations)[-1].split()[1]))
            print('CPU_NS_MEDIAN',iterations,{v:int(statistics.median(t)) for v,t in times.items()},flush=True)
            assert inventory(card)==before


def compile_ui(cc,root,source,out,device):
    kit=root/'apps/kit';flags=[] if not device else [f'-DBIRD_CONTRACT_HEADER="{root}/devices/{device}/bird-device-contract.h"']
    subprocess.run([cc,'-std=gnu11','-Os','-DKIT_PICTURE_LIST',*flags,source,kit/'bird-kit.c',kit/'qrcodegen.c','-lm','-ldl','-o',out],check=True,timeout=90)


def frame(app,w,h,previous=None):
    end=time.monotonic()+7;last=None;since=None
    while time.monotonic()<end:
        assert app.process.poll() is None
        pixels=app.pixels();assert len(pixels)==w*h*4
        if any(pixels) and pixels!=previous:
            if pixels!=last:since=time.monotonic()
            elif since is not None and time.monotonic()-since>=.04:return pixels
        last=pixels;time.sleep(.02)
    raise AssertionError('Picture panel did not change and settle')


def panels(cc,root,work,sources,languages):
    sys.path.insert(0,str(root/'apps/kit'));import try_app
    words=work/'words'
    subprocess.run([sys.executable,'-B',root/'generate-launcher-menu.py','--languages',words],cwd=root,check=True,timeout=90)
    card=work/'panel-figures';fixtures(card,30,True)
    for i in range(25):(card/'GB'/f'A Short Original {i:02}.gb').write_bytes(b'Original address marker only\n')
    cfg=card/'system.cfg';cfg.write_text('gb.ratio=core\ngb.integerscale=0\ngb.smooth=0\n');usual=card/'usual.cfg';usual.write_bytes(cfg.read_bytes());look=card/'picture-look';look.write_bytes(b'')
    before=inventory(card);total=pixels=0
    routes=('down','a','down','down','down','down','down','a','down','down','down','up','b','b')
    for w,h,device in GEOMETRIES:
        try_app.W,try_app.H=w,h
        exes={}
        for v,source in sources.items():
            exe=work/f'{v}-{w}-{h}';compile_ui(cc,root,source,exe,device);exes[v]=exe
        for lang in languages:
            frames={}
            for v,exe in exes.items():
                home=work/f'{v}-{w}-{h}-{lang}';home.mkdir()
                env={'HOME':str(home),'TZ':'UTC','LC_ALL':'C','KIT_W':str(w),'KIT_H':str(h),'KIT_LANGUAGE':lang,'KIT_WORDS':str(words),'KIT_LAYOUT':str(home/'layout'),'KIT_LAYOUT_STYLE':str(home/'style'),'KIT_LOOK':str(home/'look'),'KIT_VOLUME':str(home/'volume'),'KIT_CONTROLS':str(home/'controls'),'KIT_DIM_AFTER':'300000','BIRD_ROMS':str(card),'BIRD_CONFIG':str(cfg),'BIRD_CONFIG_USUAL':str(usual),'BIRD_LOOK':str(look)}
                app=try_app.App([exe],env=env)
                try:
                    p=frame(app,w,h);out=[p]
                    for route in routes:
                        app.send(1,try_app.KEYS[route],1);app.send(1,try_app.KEYS[route],0)
                        p=frame(app,w,h,p);out.append(p)
                    # Back from SYSTEMS leaves normally. No value-changing or
                    # per-game option actions were requested.
                    app.send(1,try_app.KEYS['b'],1);app.send(1,try_app.KEYS['b'],0)
                    assert app.process.wait(timeout=5)==0
                    frames[v]=out
                finally:app.end(0)
            assert frames['before']==frames['after'],(w,h,lang)
            total+=len(frames['before']);pixels+=len(frames['before'])*w*h
            print('PANELS',w,h,lang,len(frames['before']),'exact',flush=True)
    assert inventory(card)==before
    print('PASS',total,'matched actual read-only panels;',pixels,'exact pixels',flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--repo',type=Path,default=ROOT);ap.add_argument('--before',type=Path,required=True);ap.add_argument('--after',type=Path);ap.add_argument('--count-only',action='store_true');ap.add_argument('--panels-only',action='store_true');ap.add_argument('--language',choices=LANGUAGES,action='append');args=ap.parse_args()
    cc=shutil.which('gcc')
    if sys.platform!='linux' or not cc:print('SKIP: native Linux GCC needed');return 77
    root=args.repo.resolve();after=(args.after or root/'apps/picture/picture.c').resolve()
    with tempfile.TemporaryDirectory(prefix='bird-picture-suffix-') as d:
        work=Path(d);sources={}
        for v,file in (('before',args.before.resolve()),('after',after)):
            part=work/v/'apps/picture';part.mkdir(parents=True);shutil.copyfile(file,part/'picture.c');(part.parent/'kit').symlink_to(root/'apps/kit',target_is_directory=True);sources[v]=part/'picture.c'
        if not args.panels_only:scans(cc,root,work,sources)
        if not args.count_only:panels(cc,root,work,sources,args.language or LANGUAGES)
    return 0
if __name__=='__main__':raise SystemExit(main())
