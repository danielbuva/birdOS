#!/usr/bin/env python3
"""Hosted ARM64 first input-ready frame, not installed boot or device latency.

Use the ordinary 10k card fixture and actual launcher film adapter. Start at
the call to application(), stop after the completed input-ready draw, before the
interactive-frame timestamp/marker. Snapshot exact pixels only after the
counter stops; continue ordinary input to prove identical behavior. Every
candidate must use the same source/profile, fixture, and measurement hook.
"""
import argparse, hashlib, importlib.util, json, os, pathlib, re, subprocess, tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('repo', type=pathlib.Path)
p.add_argument('out', type=pathlib.Path)
p.add_argument('sdk', type=pathlib.Path, help='root containing sdk and qemu-build')
p.add_argument('plugin', type=pathlib.Path)
p.add_argument('looks', nargs='*')
p.add_argument('--expect-head', required=True)
p.add_argument('--clang-root', type=pathlib.Path, required=True)
p.add_argument('--profile', choices=('early','later','both'), default='both')
a = p.parse_args()
repo, out, D, plugin, C = (x.resolve() for x in (a.repo,a.out,a.sdk,a.plugin,a.clang_root))
if repo == out or repo in out.parents: p.error('scratch outside checkout required')
head = subprocess.check_output(['git','-C',repo,'rev-parse','HEAD'],text=True).strip()
if not head.startswith(a.expect_head): p.error('review source identity')
diff = subprocess.check_output(['git','-C',repo,'diff','HEAD','--','launcher'])
spec = importlib.util.spec_from_file_location('matrix',repo/'tools/cloud/theme-host-matrix.py')
matrix = importlib.util.module_from_spec(spec); spec.loader.exec_module(matrix)
out.mkdir(exist_ok=False)
S = D/'sdk'
env = {**os.environ, 'PATH':str(C/'usr/lib/llvm-19/bin')+':'+str(S/'usr/bin')+':'+os.environ['PATH'],
       'LD_LIBRARY_PATH':str(C/'usr/lib/x86_64-linux-gnu')+':'+str(C/'usr/lib/llvm-19/lib')+':'+str(S/'usr/lib/x86_64-linux-gnu')}
compiler = [C/'usr/lib/llvm-19/bin/clang','--target=aarch64-linux-gnu',f'--sysroot={S}',f'--gcc-toolchain={S}/usr',
            f'-B{S}/usr/aarch64-linux-gnu/bin/',f'-I{S}/usr/include',f'-L{S}/usr/lib/aarch64-linux-gnu',
            '-fuse-ld=lld','-std=gnu11','-O2','-w','-static','-fno-pie','-no-pie','-I'+str(repo/'launcher')]
early = ['-DHANDOFF_ACTION_PATH="/run/bird/bird-launch-action"','-DSTORAGE_ANCHOR_MARKER="/run/bird/bird-storage-anchor-ready"',
         '-DSTORAGE_READY_SIGNAL="/run/bird/bird-storage-ready"','-DDEVICE_WAIT_MS=20000UL']
qemu = [D/'qemu-build/qemu-aarch64','-L',S/'usr/aarch64-linux-gnu',
        '-E',f'LD_LIBRARY_PATH={S}/usr/lib/aarch64-linux-gnu:{S}/usr/aarch64-linux-gnu/lib']
inventory = sorted(x.parent.name for x in (repo/'launcher').glob('*/look.h'))
if set(a.looks)-set(inventory): p.error('unknown look')
profiles = ('early','later') if a.profile=='both' else (a.profile,)

def source_for(w):
    ordinary = matrix.film_source(repo,w)
    launcher = repo/'launcher/bird-launcher.c'
    src = launcher.read_text()
    anchor='    startup_work.interactive_frame_ms = boot_ms();'
    assert src.count(anchor)==1
    src = src.replace(anchor,'    extern void first_frame_capture(void);\n    first_frame_capture();\n'+anchor)
    scratch = w/'bird-launcher.c'; scratch.write_text(src)
    film = ordinary.read_text().replace(str(launcher),str(scratch))
    marker = 'int main(int argc, char **argv) {'
    assert film.count(marker)==1
    hook = r'''
__attribute__((used,noinline)) void first_frame_begin(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((used,noinline)) void first_frame_capture(void) {
    /* Counting stops at this entry. No capture work precedes the boundary. */
    const char *name = getenv("FIRST_FRAME_FILE");
    if (!name || input_fd != PAD_FD || fb != film_screen || view != VIEW_MENU ||
        (STORAGE_READY_SIGNAL[0] && catalog.entry_count != catalog_embedded.entry_count)) {
        fprintf(stderr, "FIRST_FRAME unavailable input=%d view=%u menu=%u\n", input_fd, view, menu_page);
        exit(9);
    }
    FILE *f = fopen(name, "wb");
    if (!f || fwrite(film_screen, 1, sizeof(film_screen), f) != sizeof(film_screen) || fclose(f)) exit(9);
    fprintf(stderr, "FIRST_FRAME view=%u selection=%u menu=%u catalog=%u favorites=%u recent=%u\n",
            view, selection, menu_page, catalog.entry_count, favorite_count, recent_count);
}
'''
    film=film.replace(marker,hook+'\n'+marker)
    entry='    int action = application();'
    assert film.count(entry)==1
    film=film.replace(entry,'    first_frame_begin();\n'+entry)
    f=w/'film-first.c'; f.write_text(film); return ordinary, f

def play(exe, root, plan, tag, options=(), snapshot=True):
    log, snap = out/(tag+'.log'), out/(tag+'.raw')
    digest=hashlib.sha256(); count=0
    with log.open('wb') as err:
        proc=subprocess.Popen([str(x) for x in ['timeout','120',*qemu,*options,exe,root,plan]],
          stdout=subprocess.PIPE,stderr=err,env={**env,'FIRST_FRAME_FILE':str(snap)})
        for chunk in iter(lambda:proc.stdout.read(1024*1024),b''):
            digest.update(chunk);count+=len(chunk)
        rc=proc.wait()
    text=log.read_text()
    if rc or count%(720*480*4) or (snapshot and (not snap.is_file() or snap.stat().st_size!=720*480*4)):
        raise RuntimeError(f'film rc={rc}, raw byte count={count}, first snapshot unavailable')
    states=re.findall(r'^FIRST_FRAME (.+)$',text,re.M)
    state=None
    if snapshot:
        if len(states)!=1: raise RuntimeError('first frame boundary missing or repeated')
        state=dict((k,int(v)) for k,v in (x.split('=') for x in states[0].split()))
    observations=matrix.observations(text)
    points={x['label']:x for x in observations}
    if 'home' not in points or 'after' not in points: raise RuntimeError('ordinary subsequent input checkpoints unavailable')
    raw=snap.read_bytes() if snapshot else b''
    if snapshot:snap.unlink()
    return {'first_sha256':hashlib.sha256(raw).hexdigest(),'first_bytes':len(raw),'first_state':state,
            'film_sha256':digest.hexdigest(),'film_frames':count//(720*480*4),'observations':observations,'text':text}

def signature(x):
    return tuple(x[k] for k in ('first_sha256','first_bytes','first_state','film_sha256','film_frames','observations'))

rows=[]
with tempfile.TemporaryDirectory(prefix='first-',dir=out) as tmp:
    w=pathlib.Path(tmp);base=w/'base';catalog=matrix.owner_card(repo,base,10000);ordinary,src=source_for(w)
    plan=w/'first.plan';plan.write_text('500 p home\n500 a\n500 p after\n')
    for name in a.looks or inventory:
        row={'look':name};rows.append(row)
        if name=='plumage':
            row.update(status='UNAVAILABLE',detail='compiled art pack not provided')
        else:
            for profile in profiles:
                try:
                    with tempfile.TemporaryDirectory(prefix=name+'-',dir=w) as td:
                        td=pathlib.Path(td);exe=td/'film';normal=td/'normal'
                        flags=[*compiler,*(early if profile=='early' else []),f'-DBIRD_LOOK="{name}/look.h"']
                        matrix.run([*flags,'-o',normal,ordinary],env=env,timeout=120)
                        matrix.run([*flags,'-o',exe,src],env=env,timeout=120)
                        syms=matrix.run([S/'usr/bin/aarch64-linux-gnu-nm',exe],env=env).stdout
                        pc={n:int(v,16) for v,n in re.findall(r'^([0-9a-f]+) [tT] (first_frame_begin|first_frame_capture)$',syms,re.M)}
                        if len(pc)!=2 or len(set(pc.values()))!=2: raise RuntimeError('entry/boundary symbols unavailable')
                        def run(tag,opts=(),snapshot=True):
                            r=td/tag;matrix.clone_large(base,r)
                            return play(exe if snapshot else normal,r,plan,f'{name}.{profile}.{tag}',opts,snapshot)
                        raw_control=run('uninstrumented',snapshot=False)
                        control=run('ordinary')
                        second=run('repeat')
                        traced=run('traced',['-plugin',f'{plugin},begin={pc["first_frame_begin"]:#x},end={pc["first_frame_capture"]:#x},series=1'])
                        if tuple(raw_control[k] for k in ('film_sha256','film_frames','observations')) != tuple(control[k] for k in ('film_sha256','film_frames','observations')) or signature(control)!=signature(second) or signature(control)!=signature(traced):
                            raise RuntimeError('first-frame pixels, state or subsequent ordinary film differs')
                        state=control['first_state']
                        if profile=='later' and state['catalog']!=10000:
                            raise RuntimeError('unexpected catalog startup state')
                        counts=[list(map(int,m.split())) for m in re.findall(r'^bird-held-loop: (.+)$',traced['text'],re.M)]
                        if len(counts)!=1 or counts[0][:2]!=[1,0]:
                            raise RuntimeError('single bounded count unavailable')
                        _,_,count,overflow=counts[0]
                        row[profile]={**{k:v for k,v in control.items() if k!='text'},'status':'CENSORED' if overflow else 'MEASURED',
                                      'dispatches':None if overflow else count}
                except (RuntimeError,OSError,subprocess.SubprocessError,AssertionError,KeyError) as e:
                    row[profile]={'status':'UNVERIFIED','detail':str(e)}
                    if getattr(e,'stderr',None): row[profile]['stderr']=e.stderr[-1400:]
            row['status']='MEASURED' if all(row[p]['status']=='MEASURED' for p in profiles) else 'PARTIAL'
        print(row,flush=True)
        (out/'results.json').write_text(json.dumps({'source':head,'launcher_diff_sha256':hashlib.sha256(diff).hexdigest(),
            'catalog_sha256':matrix.digest(catalog),'scope':'Hosted ARM64 from test begin marker before application() to completed input-ready draw; marker entry excluded, constant call overhead included; not device time or freestanding boot.','rows':rows},indent=2)+'\n')
