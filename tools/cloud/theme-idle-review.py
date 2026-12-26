#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host film idle timeout/presentation counts (no hardware timing or energy claims).

Ordinary Down press/release on Home, or A presses into the game list, then 70
simulated seconds to settle and ten
minutes without input. Lit and real dim policy fixtures are separate. Changed post-rest presentations are counted by full raw byte comparison; optional
--capture-changes streams those bytes for SHA-256, not the duplicate 30Hz film.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HELPER = Path(__file__).with_name('theme-host-matrix.py')
spec = importlib.util.spec_from_file_location('matrix', HELPER)
matrix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(matrix)
BEGIN = 73000
END = BEGIN + 600000
FRAME = 720 * 480 * 4


def replace_once(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError('source anchor changed: ' + old)
    return s.replace(old, new)


def probe_source(repo, work):
    ordinary = matrix.film_source(repo, work)
    launch = repo/'launcher/bird-launcher.c'
    source = launch.read_text()
    source = replace_once(source, 'static void framebuffer_store_barrier(void) {',
        'extern void idle_present(void);\nextern void idle_poll_before(u64);\n'
        'extern void idle_poll_after(u64);\nextern void idle_look_service(int);\n'
        'static void framebuffer_store_barrier(void) {\n    idle_present();')
    source = replace_once(source, '            LOOK(timeout_ms = look_poll_timeout(timeout_ms);)',
        '            idle_poll_before(timeout_ms);\n'
        '            LOOK(timeout_ms = look_poll_timeout(timeout_ms);)\n'
        '            idle_poll_after(timeout_ms);')
    source = replace_once(source, '        LOOK(look_service();)',
        '        idle_look_service(1);\n        LOOK(look_service();)\n        idle_look_service(0);')
    copy = work/'bird-launcher.c'
    copy.write_text(source)
    film = replace_once(ordinary.read_text(), str(launch), str(copy))
    instrumentation = r'''
static u64 idle_base = (u64)-1, idle_final = (u64)-1;
static u64 timeout_wakes, look_wakes, other_wakes, zero_loops, consecutive_zero;
static u64 draws, same, changed, look_draws, look_same, look_changed;
static unsigned idle_look;
static u8 idle_previous[RG34XX_FB_BYTES];
static int idle_previous_valid;
void idle_poll_before(u64 due) { idle_base = due; }
void idle_poll_after(u64 due) { idle_final = due; }
void idle_look_service(int active) { idle_look = active; }
void idle_present(void) {
    int differs = !idle_previous_valid ||
        memcmp(idle_previous, film_screen, sizeof(film_screen)) != 0;
    memcpy(idle_previous, film_screen, sizeof(film_screen));
    idle_previous_valid = 1;
    if (film_ms < IDLE_BEGIN || film_ms >= IDLE_END) return;
    draws++; look_draws += idle_look;
    if (differs) {
        changed++; look_changed += idle_look;
#ifdef IDLE_CAPTURE
        if (fwrite(film_screen, 1, sizeof(film_screen), film_video) != sizeof(film_screen)) exit(1);
#endif
        fprintf(stderr, "IDLE_CHANGE %llu %u\n", (unsigned long long)film_ms, idle_look);
    } else { same++; look_same += idle_look; }
}
static void idle_report(void) {
    fprintf(stderr,"IDLE %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu %u %u %u %u %u %llu\n",
        (unsigned long long)timeout_wakes, (unsigned long long)look_wakes,
        (unsigned long long)other_wakes, (unsigned long long)zero_loops,
        (unsigned long long)draws, (unsigned long long)same, (unsigned long long)changed,
        (unsigned long long)look_draws, (unsigned long long)look_same,
        (unsigned long long)look_changed, menu_dim_level, saver, view, catalog.entry_count, menu_lock,
        (unsigned long long)film_ms);
}
'''
    film = replace_once(film, 'static void film_advance(u64 to) {',
                        instrumentation+'\nstatic void film_advance(u64 to) {')
    film = replace_once(film,
        '        if (fwrite(film_screen, 1, sizeof(film_screen), film_video) != sizeof(film_screen)) exit(1);\n        film_frames++;',
        '        film_frames++;')
    film = replace_once(film, '        if (film_due > end) {\n            film_advance(end);',
        '        if (film_due > end) {\n'
        '            if (end == film_ms) {\n'
        '                if (++consecutive_zero > 10000) { idle_report(); exit(3); }\n'
        '                if (end >= IDLE_BEGIN && end < IDLE_END) zero_loops++;\n'
        '            } else {\n'
        '                consecutive_zero = 0;\n'
        '                if (end >= IDLE_BEGIN && end < IDLE_END) {\n'
        '                    timeout_wakes++;\n'
        '                    if (idle_final < idle_base) look_wakes++; else other_wakes++;\n'
        '                }\n'
        '            }\n'
        '            film_advance(end);')
    film = replace_once(film, '        if (film_button == \'q\') {',
        '        if (film_button == \'q\') {\n            idle_report();')
    output = work/'idle.c'
    output.write_text(film)
    return output


def fixture(base, root, mode, route):
    state = matrix.clone_large(base, root)
    light = root/'sys/class/backlight/backlight'
    light.mkdir(parents=True)
    (light/'brightness').write_text('99\n')
    if route == 'duckling-kids':
        (state/'lock').write_text('kids\n')
        (state/'favorites.txt').write_text(matrix.PATH(matrix.TARGET)+'\n'+matrix.PATH(matrix.PRIOR)+'\n')
    if mode == 'lit':
        (state/'menu-dim').write_text('D10')
    return root


def measure(binary, root, plan, capture):
    h = hashlib.sha256()
    count = 0
    log = root.parent / (root.name+'.log')
    with log.open('wb') as err:
        proc = subprocess.Popen(['timeout','90',str(binary),str(root),str(plan)],stdout=subprocess.PIPE,stderr=err)
        try:
            while chunk := proc.stdout.read(1024*1024):
                h.update(chunk); count += len(chunk)
            rc = proc.wait(timeout=10)
        finally:
            if proc.poll() is None:
                proc.kill(); proc.wait()
    s = log.read_text()
    found = re.findall(r'^IDLE (.*)$',s,re.M)
    if not found:
        return dict(status='UNVERIFIED',exit=rc,detail=s[-1000:])
    names = 'timeout_wakes look_only_wakes common_or_tied_wakes zero_loops draws same changed look_draws look_same look_changed dim_level saver view catalog menu_lock end_ms'.split()
    row = dict(zip(names,map(int,found[-1].split())))
    times = [[int(t),int(k)] for t,k in re.findall(r'^IDLE_CHANGE (\d+) (\d+)$',s,re.M)]
    row.update(checkpoints=matrix.observations(s),exit=rc,hash=h.hexdigest() if capture else None,changed_bytes=count,
               changed_times_sha256=hashlib.sha256(json.dumps(times,separators=(',',':')).encode()).hexdigest(),
               first_change=times[0] if times else None,last_change=times[-1] if times else None,
               no_game_request=not (root/'run/bird/bird-launch-request').exists(),
               brightness=(root/'sys/class/backlight/backlight/brightness').read_text().strip())
    row['status'] = 'PASS' if rc==0 and row['end_ms']==END and row['no_game_request'] and row['draws']==row['same']+row['changed'] and row['look_draws']==row['look_same']+row['look_changed'] and row['timeout_wakes']==row['look_only_wakes']+row['common_or_tied_wakes'] and row['changed']==len(times) and count==(FRAME*len(times) if capture else 0) else 'REVIEW'
    return row


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('repo',type=Path);p.add_argument('out',type=Path)
    p.add_argument('looks',nargs='*');p.add_argument('--cc',default='clang')
    p.add_argument('--expect-head',required=True)
    p.add_argument('--route',choices=('home','games','duckling-kids'),default='home')
    p.add_argument('--capture-changes',action='store_true',help='SHA256 of exact changed framebuffer stream; default counts only')
    a=p.parse_args()
    repo=a.repo.resolve();out=a.out.resolve()
    head=matrix.run(['git','-C',repo,'rev-parse','HEAD']).stdout.strip()
    if not head.startswith(a.expect_head): p.error('source identity mismatch')
    if repo==out or repo in out.parents: p.error('use scratch output')
    inventory=sorted(x.parent.name for x in (repo/'launcher').glob('*/look.h'))
    if set(a.looks)-set(inventory): p.error('unknown look')
    if a.route=='duckling-kids' and a.looks not in ([],['duckling']): p.error('kids fixture is only for Duckling')
    if a.route=='duckling-kids': a.looks=['duckling']
    out.mkdir(exist_ok=False)
    meta=dict(source=head,compiler=matrix.run([a.cc,'--version']).stdout.splitlines()[0],
              begin_ms=BEGIN,end_ms=END,route=a.route,capture_changes=a.capture_changes,rows=[])
    with tempfile.TemporaryDirectory(dir=out) as temp:
        work=Path(temp);base=work/'base'
        matrix.owner_card(repo,base,10000)
        source=probe_source(repo,work)
        plan=work/'plan.txt'
        for look in a.looks or inventory:
            row=dict(look=look);meta['rows'].append(row)
            if look=='plumage':
                row.update(status='UNAVAILABLE',detail=matrix.EXTERNAL[look])
            else:
                try:
                    with tempfile.TemporaryDirectory(dir=work) as d:
                        d=Path(d);binary=d/'idle'
                        matrix.run([a.cc,'-std=gnu11','-O2','-w','-I'+str(repo/'launcher'),
                                    f'-DBIRD_LOOK="{look}/look.h"',f'-DIDLE_BEGIN={BEGIN}',
                                    f'-DIDLE_END={END}',*(['-DIDLE_CAPTURE'] if a.capture_changes else []),'-o',binary,source],timeout=240)
                        plans = [('r','1000 p before\n1000 r\n1000 p after\n')] if a.route=='duckling-kids' else [('d','2000 d\n')] if a.route=='home' else [('aa','1250 a\n750 a\n'),('aaa','500 a\n750 a\n750 a\n')]
                        for keys, schedule in plans:
                            plan.write_text(schedule+('669000' if a.route=='duckling-kids' else '670000')+' q\n')
                            row['keys']=keys
                            row['lit']=measure(binary,fixture(base,d/('lit-'+keys),'lit',a.route),plan,a.capture_changes)
                            if a.route!='games' or row['lit'].get('view')==3:
                                row['dim']=measure(binary,fixture(base,d/('dim-'+keys),'dim',a.route),plan,a.capture_changes)
                                break
                            # Never add a press to a completed action or an unverified route.
                            if row['lit'].get('exit')!=0 or not row['lit'].get('no_game_request') or row['lit'].get('view')!=2:
                                break
                        for mode in ('lit','dim'):
                            r=row.get(mode)
                            if not r: continue
                            expected=(0,'99') if mode=='lit' else (99,'25')
                            expected_view=3 if a.route=='games' else 4 if a.route=='duckling-kids' else 0
                            expected_lock=2 if a.route=='duckling-kids' else 0
                            if ((r.get('dim_level'),r.get('brightness'))!=expected or r.get('saver')!=0
                                or r.get('view')!=expected_view or r.get('menu_lock')!=expected_lock or r.get('catalog')!=10000):
                                r['status']='REVIEW'
                                r['fixture_mismatch']=True
                            if a.route=='duckling-kids':
                                before,after=(r.get('checkpoints',[])+[{},{}])[:2]
                                if not (before.get('label')=='before' and after.get('label')=='after'
                                        and before.get('view')==after.get('view')==4
                                        and before.get('selection')!=after.get('selection')):
                                    r['status']='REVIEW'; r['navigation_mismatch']=True
                        if look=='artbook': row['scope']='plain fallback only; external artwork unavailable'
                        if look=='duckling': row['scope']='locked child pond' if a.route=='duckling-kids' else 'unlocked grown-up plain-menu fallback'
                except (RuntimeError,OSError,subprocess.SubprocessError,ValueError) as exc:
                    row.update(status='UNVERIFIED',detail=str(exc),stderr=(getattr(exc,'stderr','') or '')[-2000:])
            print(json.dumps(row),flush=True)
            (out/'results.json').write_text(json.dumps(meta,indent=2)+'\n')
    return int(any(row.get('status')!='UNAVAILABLE' and
                   any(row.get(mode,{}).get('status')!='PASS' for mode in ('lit','dim'))
                   for row in meta['rows']))


if __name__=='__main__':
    sys.exit(main())
