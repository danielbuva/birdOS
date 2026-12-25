#!/usr/bin/env python3
"""Count two matched ordinary test-film input intervals with existing plugin.
Source fixed d4211422; no physical or real startup claim. The interval includes
fake input queue creation/read, actual launcher processing/rendering, and end
at the next poll once the input is consumed; avoids film frame-output work.
Prefer exact 0->1 and 8->9; other observed cursor/page transitions are
reported with their own row ranges, not compared to dissimilar moves.
"""
import argparse
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('matrix',HERE/'theme-host-matrix.py')
matrix=importlib.util.module_from_spec(spec);spec.loader.exec_module(matrix)


def adapter(repo,work):
    source=matrix.film_source(repo,work).read_text()
    anchor='static long film_wait(struct pollfd *polls, u64 count, const struct timespec *timeout) {'
    press='        film_press();\n        film_button = 0;'
    if source.count(anchor)!=1 or source.count(press)!=1: raise RuntimeError('stale adapter')
    setup=r'''static unsigned measure_ordinal, measure_active;
__attribute__((used,noinline)) void measure_begin(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((used,noinline)) void measure_end(void) { __asm__ volatile("" ::: "memory"); }
'''
    source=source.replace(anchor, setup+anchor+'''
    if (measure_active && film_pad_at >= film_pad_count) {
        measure_end(); measure_active = 0;
    }
''')
    source=source.replace(press,r'''        if (strchr("udlrabxytmsLRCZD^", film_button)) {
            const char *text = getenv("FILM_MEASURE_KEY");
            ++measure_ordinal;
            if (text && measure_ordinal == strtoul(text, NULL, 10)) {
                measure_active = 1; measure_begin();
            }
        }
'''+press)
    # Write exact framebuffer bytes at read-only checkpoints, outside the
    # measured input interval; Python hashes the bytes after the run. This
    # avoids expensive per-byte guest hashing under QEMU instrumentation.
    anchor='active_system, catalog.entry_count, favorite_count, recent_count);'
    if source.count(anchor)!=1: raise RuntimeError('missing state print')
    source=source.replace(anchor,anchor+r'''
            const char *pixel_out = getenv("FILM_PIXEL_OUT");
            if (pixel_out) {
                FILE *fp = fopen(pixel_out, "ab");
                if (!fp || fwrite(film_screen, 1, sizeof(film_screen), fp) != sizeof(film_screen) || fclose(fp)) exit(3);
            }
''')
    path=work/'film-count.c';path.write_text('#include <stdint.h>\n'+source);return path


def candidate(rows,kind):
    pairs=[(a,b) for a,b in zip(rows,rows[1:]) if a['view']==b['view']==3 and a['system']==b['system'] and a['selection']!=b['selection'] and a['catalog']==b['catalog']==10000 and re.fullmatch(r'key\d+',b['label']) and (a['first']==b['first'] if kind=='cursor' else a['first']!=b['first'])]
    wanted=(0,1) if kind=='cursor' else (8,9)
    if not pairs:raise RuntimeError(f'no observed {kind} transition')
    a,b=next(((a,b) for a,b in pairs if (a['selection'],b['selection'])==wanted),pairs[0])
    return (int(b['label'][3:])+1,a,b)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('repo',type=Path);p.add_argument('out',type=Path);p.add_argument('sdk',type=Path);p.add_argument('plugin',type=Path);p.add_argument('looks',nargs='+');p.add_argument('--clang-root',type=Path);p.add_argument('--expect-head',default='d4211422');a=p.parse_args()
    repo,out,D,plugin=(x.resolve() for x in (a.repo,a.out,a.sdk,a.plugin));S=D/'sdk'
    if repo==out or repo in out.parents:p.error('scratch outside checkout required')
    head=subprocess.check_output(['git','-C',repo,'rev-parse','HEAD'],text=True).strip()
    if not head.startswith(a.expect_head):p.error('review source identity')
    out.mkdir(parents=True,exist_ok=False)
    env={**os.environ,'PATH':str(D/'bin')+':'+str(S/'usr/bin')+':'+os.environ['PATH'],'LD_LIBRARY_PATH':str(S/'usr/lib/x86_64-linux-gnu')}
    compiler=[D/'cross-cc']
    if a.clang_root:
        R=a.clang_root.resolve()
        env['PATH']=str(R/'usr/lib/llvm-19/bin')+':'+env['PATH']
        env['LD_LIBRARY_PATH']=str(R/'usr/lib/x86_64-linux-gnu')+':'+str(R/'usr/lib/llvm-19/lib')+':'+env['LD_LIBRARY_PATH']
        compiler=[R/'usr/lib/llvm-19/bin/clang','--target=aarch64-linux-gnu',f'--sysroot={S}',f'--gcc-toolchain={S}/usr',f'-B{S}/usr/aarch64-linux-gnu/bin/',f'-I{S}/usr/include',f'-L{S}/usr/lib/aarch64-linux-gnu','-fuse-ld=lld']
    compiler_version=matrix.run([compiler[0],'--version'],env=env).stdout.splitlines()[0]
    qemu=[D/'qemu-build/qemu-aarch64','-L',S/'usr/aarch64-linux-gnu','-E',f'LD_LIBRARY_PATH={S}/usr/lib/aarch64-linux-gnu:{S}/usr/aarch64-linux-gnu/lib']
    results=[]
    with tempfile.TemporaryDirectory(prefix='count-',dir=out) as wd:
        wd=Path(wd); base=wd/'card';catalog=matrix.owner_card(repo,base,10000);source=adapter(repo,wd)
        for name in a.looks:
            row={'look':name};results.append(row)
            if name in ('cockatoo','wheelbird'):
                row['status']='NEEDS OWNER REVIEW';continue
            try:
                with tempfile.TemporaryDirectory(prefix=name+'-',dir=wd) as one:
                    one=Path(one);exe=one/'film';
                    matrix.run([*compiler,'-std=gnu11','-O2','-w','-static','-fno-pie','-no-pie',f'-DBIRD_LOOK="{name}/look.h"','-o',exe,source],env=env,timeout=120)
                    syms=matrix.run([S/'usr/bin/aarch64-linux-gnu-nm',exe],env=env).stdout
                    pc={n:int(v,16) for v,n in re.findall(r'^([0-9a-f]+) T (measure_begin|measure_end)$',syms,re.M)}
                    assert len(pc)==2 and pc['measure_begin']!=pc['measure_end']
                    # Consume exactly the same ordinary path from the previous
                    # measured primary matrix, not a synthetic state jump.
                    meta=[x['host'] for x in json.loads((HERE/'combined-results.json').read_text())['rows'] if x['name']==name][0]
                    plan=meta['plan']; script=one/'browse.plan';special={'lovebird','pigeonholes','tanager','dunnock'}
                    prefix=plan[:-2] if name=='pigeonholes' else plan[:-1]
                    matrix.buttons(script,prefix+('r'*12+'R' if name in special else 'd'*12)+'b')
                    def play(tag,key=None):
                        root=one/tag;matrix.clone_large(base,root)
                        options=[] if key is None else ['-plugin',f'{plugin},begin={pc["measure_begin"]:#x},end={pc["measure_end"]:#x}']
                        raw=one/(tag+'.raw')
                        extra={'FILM_PIXEL_OUT':str(raw)}
                        if key is not None:extra['FILM_MEASURE_KEY']=str(key)
                        proc=matrix.run([*qemu,*options,exe,root,script],stdout=subprocess.DEVNULL,env={**env,**extra},timeout=120)
                        (out/f'{name}.{tag}.log').write_text(proc.stderr)
                        observed=matrix.observations(proc.stderr)
                        if not observed or raw.stat().st_size!=len(observed)*720*480*4:
                            raise RuntimeError('checkpoint framebuffer export incomplete')
                        digest=hashlib.file_digest(raw.open('rb'),'sha256').hexdigest()
                        raw.unlink()
                        return proc.stderr,observed,digest
                    ordinary,obs,pixels=play('ordinary')
                    row['frame_sha256']=pixels
                    for label in ('cursor','page'):
                        try:
                            key,b,c=candidate(obs,label);trace,observed,digest=play(label,key)
                            if observed!=obs or digest!=pixels:
                                raise RuntimeError('marked vs ordinary checkpoint state/pixels differ')
                            counted=re.findall(r'^bird-action-dispatch: 1 1 (\d+) -$',trace,re.M)
                            if len(counted)!=1:raise RuntimeError('existing bounded plugin rejected interval; no count')
                            row[label]={'dispatches':int(counted[0]),'from':b['selection'],'to':c['selection'],'from_default_page':b['first'],'to_default_page':c['first'],'input_ordinal':key}
                        except (RuntimeError,OSError,subprocess.SubprocessError) as error:
                            row[label]={'unverified':str(error)}
                    row['status']='PASS' if all('dispatches' in row[k] for k in ('cursor','page')) else 'PARTIAL' if any('dispatches' in row[k] for k in ('cursor','page')) else 'UNVERIFIED'
            except (RuntimeError,OSError,subprocess.SubprocessError,AssertionError,IndexError) as e:
                row['status']='UNVERIFIED';row['detail']=str(e)
                if getattr(e,'stderr',None):row['stderr']=e.stderr[-4000:]
            print(name,row['status'],row.get('cursor'),row.get('page'),row.get('detail',''),flush=True)
            (out/'results.json').write_text(json.dumps({'source':head,'catalog_sha256':matrix.digest(catalog),'compiler':compiler_version,'scope':'ARM64 QEMU-user instruction dispatch between marked fake-input and next poll, identical observed state and complete checkpoint framebuffer bytes, no hardware','rows':results},indent=2)+'\n')

if __name__=='__main__':main()
