#!/usr/bin/env python3
"""Cloud host/ARM64 guest-only held direction test using the film harness.
One Down value=1 and one release; no pretend autorepeat events. Counts actual
dispatches from poll return to each framebuffer barrier (or previous barrier
to the next), not 30hz captured frames or wall-clock hardware latency.
"""
import argparse, hashlib, importlib.util, json, os, pathlib, re, subprocess, tempfile
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('repo',type=pathlib.Path);p.add_argument('out',type=pathlib.Path)
p.add_argument('sdk',type=pathlib.Path,help='rootless SDK and qemu-build directories, as used by theme-count-review.py')
p.add_argument('plugin',type=pathlib.Path,help='launcher-action-dispatch plugin with bounded series mode')
p.add_argument('looks',nargs='*');p.add_argument('--expect-head',required=True)
p.add_argument('--clang-root',type=pathlib.Path,required=True);a=p.parse_args()
repo=a.repo.resolve();out=a.out.resolve();D=a.sdk.resolve();plugin=a.plugin.resolve()
if out==repo or repo in out.parents:p.error('scratch output outside checkout required')
head=subprocess.check_output(['git','-C',repo,'rev-parse','HEAD'],text=True).strip()
assert head.startswith(a.expect_head)
spec=importlib.util.spec_from_file_location('matrix',repo/'tools/cloud/theme-host-matrix.py');matrix=importlib.util.module_from_spec(spec);spec.loader.exec_module(matrix)
out.mkdir(exist_ok=False)
S=D/'sdk';C=a.clang_root.resolve();env={**os.environ,'PATH':str(C/'usr/lib/llvm-19/bin')+':'+str(S/'usr/bin')+':'+os.environ['PATH'],'LD_LIBRARY_PATH':str(C/'usr/lib/x86_64-linux-gnu')+':'+str(C/'usr/lib/llvm-19/lib')+':'+str(S/'usr/lib/x86_64-linux-gnu')}
compiler=[C/'usr/lib/llvm-19/bin/clang','--target=aarch64-linux-gnu',f'--sysroot={S}',f'--gcc-toolchain={S}/usr',f'-B{S}/usr/aarch64-linux-gnu/bin/',f'-I{S}/usr/include',f'-L{S}/usr/lib/aarch64-linux-gnu','-fuse-ld=lld','-std=gnu11','-O2','-w','-static','-fno-pie','-no-pie','-I'+str(repo/'launcher')]
qemu=[D/'qemu-build/qemu-aarch64','-L',S/'usr/aarch64-linux-gnu','-E',f'LD_LIBRARY_PATH={S}/usr/lib/aarch64-linux-gnu:{S}/usr/aarch64-linux-gnu/lib']
inventory=sorted(x.parent.name for x in (repo/'launcher').glob('*/look.h'))
if set(a.looks)-set(inventory):p.error('unknown look')
looks=a.looks or inventory
def source_for(work):
    ordinary=matrix.film_source(repo,work)
    launcher=repo/'launcher/bird-launcher.c';text=launcher.read_text()
    anchor='static void framebuffer_barrier(void) {'
    assert text.count(anchor)==1
    text=text.replace(anchor,'extern void held_frame_boundary(void);\n'+anchor+'\n    held_frame_boundary();')
    scratch=work/'bird-launcher.c';scratch.write_text(text)
    film=ordinary.read_text().replace(str(launcher),str(scratch))
    anchor='static long film_wait(struct pollfd *polls, u64 count, const struct timespec *timeout) {'
    assert film.count(anchor)==1
    film=film.replace(anchor,anchor.replace('film_wait','film_wait_inner'))
    anchor='extern int *__errno_location(void);'
    assert film.count(anchor)==1
    instrument=r'''
static unsigned held_active, held_ordinal, held_barriers, held_from_view, held_from_selection;
__attribute__((used,noinline)) void held_measure_begin(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((used,noinline)) void held_measure_end(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((used,noinline)) void held_measure_barrier(void) { __asm__ volatile("" ::: "memory"); }
void held_frame_boundary(void) {
    if (held_active) { held_measure_barrier(); ++held_barriers; }
}
static long film_wait(struct pollfd *polls, u64 count, const struct timespec *timeout) {
    if (held_active) {
        held_measure_end(); held_active = 0;
        fprintf(stderr, "HOLD_LOOP %u %u %u %u %u %u %llu\n",
                held_ordinal, held_barriers, held_from_view, held_from_selection,
                view, selection, (unsigned long long)film_ms);
    }
    long result = film_wait_inner(polls, count, timeout);
    if (film_held) {
        ++held_ordinal; held_from_view = view; held_from_selection = selection;
        held_barriers = 0; held_active = 1; held_measure_begin();
    }
    return result;
}
'''
    instrumented=work/'film-held.c';instrumented.write_text(film.replace(anchor,instrument+'\n'+anchor));return ordinary,instrumented

def run_film(exe,root,plan,tag,opts=()):
    log=out/(tag+'.log');h=hashlib.sha256();n=0
    with log.open('wb') as f:
        proc=subprocess.Popen([str(x) for x in ['timeout','120',*qemu,*opts,exe,root,plan]],stdout=subprocess.PIPE,stderr=f,env=env)
        for chunk in iter(lambda:proc.stdout.read(1024*1024),b''):h.update(chunk);n+=len(chunk)
        rc=proc.wait()
    text=log.read_text()
    if rc or n%(720*480*4):raise RuntimeError(f'film exit {rc}, raw byte count {n}')
    return {'state':matrix.observations(text),'digest':h.hexdigest(),'capture_frames':n//(720*480*4),
            'loops':[list(map(int,m.split())) for m in re.findall(r'^HOLD_LOOP (.+)$',text,re.M)],
            'text':text}
def valid_before(run):
    rows={x['label']:x for x in run['state']}
    return 'before' in rows and rows['before']['view']==3 and rows['before']['catalog']==10000 and 'released' in rows and rows['released']['view']==3

def signature(run):return (run['state'],run['digest'],run['capture_frames'])
results=[]
with tempfile.TemporaryDirectory(prefix='held-',dir=out) as tmp:
    work=pathlib.Path(tmp);base=work/'card';catalog=matrix.owner_card(repo,base,10000);ordinary,source=source_for(work)
    for name in looks:
        row={'look':name,'scope':'ordinary 10k fixture, no external art pack'};results.append(row)
        if name=='plumage':
            row.update(status='UNAVAILABLE',detail='compiled art pack not provided')
        else:
            try:
                with tempfile.TemporaryDirectory(prefix=name+'-',dir=work) as w:
                    w=pathlib.Path(w);normal=w/'normal';exe=w/'film';flag=f'-DBIRD_LOOK="{name}/look.h"'
                    matrix.run([*compiler,flag,'-o',normal,ordinary],env=env,timeout=120)
                    matrix.run([*compiler,flag,'-o',exe,source],env=env,timeout=120)
                    syms=matrix.run([S/'usr/bin/aarch64-linux-gnu-nm',exe],env=env).stdout
                    pc={n:int(v,16) for v,n in re.findall(r'^([0-9a-f]+) T (held_measure_(?:begin|end|barrier))$',syms,re.M)}
                    assert len(pc)==3 and len(set(pc.values()))==3
                    options=['-plugin',f'{plugin},begin={pc["held_measure_begin"]:#x},end={pc["held_measure_end"]:#x},barrier={pc["held_measure_barrier"]:#x},series=1']
                    plan=w/'hold.plan'
                    # The ordinary control confirms a real list; no internal state jump.
                    for keys in ('aaa','aa'):
                        plan.write_text('1000 p initial\n'+''.join(f'500 {key}\n300 p key{i:02d}\n' for i,key in enumerate(keys))+'300 p before\n0 D\n1200 p held\n0 ^\n300 p released\n')
                        r=w/('control-'+keys);matrix.clone_large(base,r);control=run_film(normal,r,plan,name+'.control-'+keys)
                        if valid_before(control):break
                    else:raise RuntimeError('ordinary route did not reach and retain a 10k games view')
                    r=w/'ordinary';matrix.clone_large(base,r);untraced=run_film(exe,r,plan,name+'.untraced')
                    r=w/'traced';matrix.clone_large(base,r);traced=run_film(exe,r,plan,name+'.traced',options)
                    if signature(control)!=signature(untraced) or signature(control)!=signature(traced) or traced['loops']!=untraced['loops']:
                        raise RuntimeError('ordinary/instrumented/traced framebuffer or state differs')
                    loops=[list(map(int,m.split())) for m in re.findall(r'^bird-held-loop: (.+)$',traced['text'],re.M)]
                    frames=[list(map(int,m.split())) for m in re.findall(r'^bird-held-frame: (.+)$',traced['text'],re.M)]
                    if len(loops)!=len(traced['loops']) or not loops or sum(x[1] for x in loops)!=len(frames):raise RuntimeError('loop/barrier trace missing')
                    assert all(l[0]==t[0] and l[1]==t[1] for l,t in zip(loops,traced['loops']))
                    rows={x['label']:x for x in control['state']}
                    moves=sum(t[3]!=t[5] for t in traced['loops'] if t[2]==t[4]==3)
                    overflow=[l[0] for l in loops if l[3]]
                    valid=[f[2] for f in frames if f[0] not in overflow]
                    row.update(status='PASS' if not overflow and frames else 'CENSORED' if overflow else 'NO_BARRIER',
                               path=keys,before=rows['before']['selection'],held=rows['held']['selection'],released=rows['released']['selection'],
                               view=rows['before']['view'],selection_changes=moves,loops=len(loops),barriers=len(frames),multi_barrier_loops=sum(l[1]>1 for l in loops),
                               max_between_barriers=max(valid,default=None),overflow_loops=overflow,raw_sha256=control['digest'],capture_frames=control['capture_frames'])
            except (RuntimeError,OSError,subprocess.SubprocessError,AssertionError,KeyError) as e:
                row.update(status='UNVERIFIED',detail=str(e))
                if getattr(e,'stderr',None):row['stderr']=e.stderr[-1500:]
        print(row,flush=True)
        (out/'results.json').write_text(json.dumps({'source':head,'catalog_sha256':matrix.digest(catalog),'hold_ms':1200,
                                                  'scope':'Actual ARM64 guest poll-return or previous barrier through next interactive framebuffer barrier; raw frames control matched. Not real time or retirement.',
                                                  'rows':results},indent=2)+'\n')
