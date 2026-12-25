#!/usr/bin/env python3
"""Observed ARM64 hosted-film stack low-water, not device/production peak.
Same ordinary 10k held route (including an early simulated storage-ready edge);
compare complete untraced/traced raw pixels and observed states. The linked
early/later exact sections and static frame sizes are measured separately.
"""
import argparse,hashlib,importlib.util,json,os,pathlib,re,subprocess,tempfile
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('repo',type=pathlib.Path);p.add_argument('out',type=pathlib.Path)
p.add_argument('sdk',type=pathlib.Path);p.add_argument('plugin',type=pathlib.Path)
p.add_argument('routes',type=pathlib.Path,help='held matrix result JSON; only actual observed paths reused')
p.add_argument('looks',nargs='*');p.add_argument('--expect-head',required=True)
p.add_argument('--clang-root',type=pathlib.Path,required=True);a=p.parse_args()
repo,out,D,plugin,C=(x.resolve() for x in (a.repo,a.out,a.sdk,a.plugin,a.clang_root))
if repo==out or repo in out.parents:p.error('scratch outside checkout required')
head=subprocess.check_output(['git','-C',repo,'rev-parse','HEAD'],text=True).strip()
if not head.startswith(a.expect_head):p.error('review source identity')
routes=json.loads(a.routes.read_text());assert routes['source']==head
paths={x['look']:x['path'] for x in routes['rows'] if x['status']=='PASS'}
inventory=sorted(x.parent.name for x in (repo/'launcher').glob('*/look.h'))
if set(a.looks)-set(inventory):p.error('unknown look')
spec=importlib.util.spec_from_file_location('matrix',repo/'tools/cloud/theme-host-matrix.py');matrix=importlib.util.module_from_spec(spec);spec.loader.exec_module(matrix)
out.mkdir(exist_ok=False)
S=D/'sdk';env={**os.environ,'PATH':str(C/'usr/lib/llvm-19/bin')+':'+str(S/'usr/bin')+':'+os.environ['PATH'],'LD_LIBRARY_PATH':str(C/'usr/lib/x86_64-linux-gnu')+':'+str(C/'usr/lib/llvm-19/lib')+':'+str(S/'usr/lib/x86_64-linux-gnu')}
compiler=[C/'usr/lib/llvm-19/bin/clang','--target=aarch64-linux-gnu',f'--sysroot={S}',f'--gcc-toolchain={S}/usr',f'-B{S}/usr/aarch64-linux-gnu/bin/',f'-I{S}/usr/include',f'-L{S}/usr/lib/aarch64-linux-gnu','-fuse-ld=lld','-std=gnu11','-O2','-w','-static','-fno-pie','-no-pie']
early_flags=['-DHANDOFF_ACTION_PATH="/run/bird/bird-launch-action"','-DSTORAGE_ANCHOR_MARKER="/run/bird/bird-storage-anchor-ready"','-DSTORAGE_READY_SIGNAL="/run/bird/bird-storage-ready"','-DDEVICE_WAIT_MS=20000UL']
qemu=[D/'qemu-build/qemu-aarch64','-L',S/'usr/aarch64-linux-gnu','-E',f'LD_LIBRARY_PATH={S}/usr/lib/aarch64-linux-gnu:{S}/usr/aarch64-linux-gnu/lib']
def source_for(work):
    src=matrix.film_source(repo,work).read_text()
    anchor='static void film_advance(u64 to) {'
    assert src.count(anchor)==1
    src=src.replace(anchor,r'''__attribute__((used,noinline)) void stack_pause(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((used,noinline)) void stack_resume(void) { __asm__ volatile("" ::: "memory"); }
'''+anchor+'\n    stack_pause();')
    anchor='    film_ms = to;'
    assert src.count(anchor)==1
    src=src.replace(anchor,anchor+'\n    stack_resume();')
    anchor='static long film_wait(struct pollfd *polls, u64 count, const struct timespec *timeout) {'
    assert src.count(anchor)==1
    src=src.replace(anchor,r'''__attribute__((used,noinline)) void stack_begin(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((used,noinline)) void stack_end(void) { __asm__ volatile("" ::: "memory"); }
'''+anchor+r'''
    /* In the early film only, deliver one ordinary readable descriptor for
     * the private ready file. The actual launcher consumes the edge and
     * probes the invented card; no direct state assignment. */
    if (STORAGE_READY_SIGNAL[0] && storage_signal_fd >= 0 && !storage_handoff_signaled)
        for (u64 i=0; i<count; ++i)
            if (polls[i].fd == storage_signal_fd) { polls[i].revents = POLLIN; return 1; }
''')
    anchor='            exit(0);'
    assert src.count(anchor)==1
    src=src.replace(anchor,'            stack_end();\n'+anchor)
    anchor='    int action = application();'
    assert src.count(anchor)==1
    src=src.replace(anchor,'    stack_begin();\n'+anchor+'\n    stack_end();')
    f=work/'film-stack.c';f.write_text(src);return f
def play(exe,root,plan,tag,opts=()):
    log=out/(tag+'.log');hash=hashlib.sha256();size=0
    with log.open('wb') as err:
        proc=subprocess.Popen([str(x) for x in ['timeout','120',*qemu,*opts,exe,root,plan]],stdout=subprocess.PIPE,stderr=err,env=env)
        for b in iter(lambda:proc.stdout.read(1024*1024),b''):hash.update(b);size+=len(b)
        rc=proc.wait()
    if rc or size%(720*480*4):raise RuntimeError(f'film rc={rc}, pixel bytes={size}')
    text=log.read_text();rows=matrix.observations(text)
    points={x['label']:x for x in rows}
    if not ('before' in points and points['before']['view']==3 and points['before']['catalog']==10000 and 'released' in points):
        raise RuntimeError('ordinary 10k route not reached')
    return rows,hash.hexdigest(),size//(720*480*4),text
rows=[]
with tempfile.TemporaryDirectory(prefix='stack-',dir=out) as tmp:
    w=pathlib.Path(tmp);base=w/'base';catalog=matrix.owner_card(repo,base,10000)
    assert matrix.digest(catalog)==routes['catalog_sha256']
    src=source_for(w)
    for look in a.looks or inventory:
        row={'look':look};rows.append(row)
        if look not in paths:row.update(status='UNAVAILABLE',detail='no verified ordinary 10k path')
        else:
            for profile in ('later','early'):
                try:
                    with tempfile.TemporaryDirectory(prefix=look+'-',dir=w) as td:
                        td=pathlib.Path(td);exe=td/'film';plan=td/'browse.plan';flags=early_flags if profile=='early' else []
                        matrix.run([*compiler,*flags,f'-DBIRD_LOOK="{look}/look.h"','-o',exe,src],env=env,timeout=120)
                        syms=matrix.run([S/'usr/bin/aarch64-linux-gnu-nm',exe],env=env).stdout
                        pc={n:int(v,16) for v,n in re.findall(r'^([0-9a-f]+) T (stack_begin|stack_end|stack_pause|stack_resume)$',syms,re.M)}
                        assert len(pc)==4 and len(set(pc.values()))==4
                        keys=paths[look];plan.write_text('1000 p initial\n'+''.join(f'500 {key}\n300 p key{i:02d}\n' for i,key in enumerate(keys))+'300 p before\n0 D\n1200 p held\n0 ^\n300 p released\n')
                        def run(tag,opts=()):
                            root=td/tag;matrix.clone_large(base,root)
                            if profile=='early':
                                (root/'run/bird/bird-storage-ready').write_text('ready\n')
                            return play(exe,root,plan,look+'.'+profile+'.'+tag,opts)
                        c=run('ordinary')
                        t=run('sampled',['-plugin',f'{plugin},begin={pc["stack_begin"]:#x},end={pc["stack_end"]:#x},pause={pc["stack_pause"]:#x},resume={pc["stack_resume"]:#x}'])
                        if c[:3]!=t[:3]:raise RuntimeError('stack sampling changed framebuffer/state')
                        if profile=='early' and 'storage_signal_received' not in t[3]:raise RuntimeError('early descriptor edge not consumed')
                        m=re.findall(r'^bird-stack: (\d+) (\d+)$',t[3],re.M)
                        if len(m)!=1:raise RuntimeError('stack samples invalid')
                        row[profile]={'status':'MEASURED','observed_low_water_bytes':int(m[0][0]),'sp_samples':int(m[0][1]),'capture_frames':c[2],'sha256':c[1]}
                except (RuntimeError,OSError,subprocess.SubprocessError,AssertionError) as e:
                    row[profile]={'status':'UNVERIFIED','detail':str(e)}
                    if getattr(e,'stderr',None):row[profile]['stderr']=e.stderr[-1000:]
            row['status']='MEASURED' if all(row[p]['status']=='MEASURED' for p in ('later','early')) else 'PARTIAL'
        print(row,flush=True)
        (out/'results.json').write_text(json.dumps({'source':head,'scope':'hosted ARM64 film observed SP low-water during one legitimate held route excluding raw film capture work; early build flags with a simulated ready edge; lower bound, not actual production stack peak','rows':rows},indent=2)+'\n')
