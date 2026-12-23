#!/usr/bin/env python3
"""Ordinary read-only proc snapshot/delta coverage."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

SCRIPT = Path(__file__).resolve().parents[3] / 'tools/cloud/idle-attribution.py'


def cmd(*a):
    return json.loads(subprocess.check_output([sys.executable, '-B', str(SCRIPT), *map(str,a)], text=True))


def write(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data)


def base(proc, up, irqs):
    write(proc/'sys/kernel/random/boot_id', 'fixture-boot\n')
    write(proc/'uptime', f'{up} 0\n')
    write(proc/'interrupts', irqs)


def task(proc, pid, tid, start, user, system, voluntary, involuntary, name='a ) tricky'):
    p = proc/str(pid)/'task'/str(tid)
    fields = ['S'] + ['0']*49
    fields[11:13] = map(str, (user, system))
    fields[19] = str(start)
    write(p/'stat', f'{tid} ({name}) '+ ' '.join(fields)+'\n')
    write(p/'status', f'Tgid:\t{pid}\nPid:\t{tid}\nvoluntary_ctxt_switches:\t{voluntary}\nnonvoluntary_ctxt_switches:\t{involuntary}\n')


with tempfile.TemporaryDirectory() as d:
    d = Path(d); a,b=d/'a', d/'b'
    base(a, 10, ' CPU0 CPU1\n 1: 20 10 GIC timer\n 2: 9 1 GIC old\n 3: 7 8 GIC falling\n ERR: 0\n')
    base(b, 70, ' CPU0 CPU1\n 1: 30 11 GIC timer\n 2: 11 2 GIC different\n 3: 6 8 GIC falling\n 4: 1 2 GIC new\n ERR: 0\n')
    task(a,10,10,1,3,5,20,6); task(b,10,10,1,8,7,23,7)
    task(a,10,11,2,1,1,2,3); task(b,10,11,3,0,0,0,0)
    task(a,20,20,5,2,3,4,5); task(b,30,30,6,1,1,1,1)
    task(a,40,40,7,10,1,1,1); task(b,40,40,7,9,1,1,1)
    write(b/'60/task/60/stat', 'broken')
    sa,sb=cmd('capture','--proc',a),cmd('capture','--proc',b)
    pa,pb=d/'a.json',d/'b.json'; write(pa,json.dumps(sa)); write(pb,json.dumps(sb))
    r=cmd('compare',pa,pb)
    assert r['elapsed_lower'] == r['elapsed_upper'] == 60
    assert r['matched'] == [dict(pid=10,tid=10,starttime=1,name='a ) tricky',user_ticks=5,system_ticks=2,voluntary_switches=3,involuntary_switches=1)]
    assert r['matched_totals'] == dict(user_ticks=5,system_ticks=2,voluntary_switches=3,involuntary_switches=1)
    assert [(t['tid'],t['starttime']) for t in r['newly_observed']] == [(11,3),(30,6)]
    assert [(t['tid'],t['starttime']) for t in r['no_longer_observed']] == [(11,2),(20,5)]
    assert r['invalid']==[[40,40,7]] and r['omitted_after'][0]['tid']==60
    irq=r['interrupts']; assert irq['rows']=={'1':{'label':'GIC timer','counts':[10,1]}}
    assert irq['invalid']==['2','3'] and irq['new']==['4'] and irq['omitted_before']==['ERR: 0']
    # Unknown/restricted interrupt source must not become zero, and reboot must refuse.
    write(b/'interrupts',''); write(pb,json.dumps(cmd('capture','--proc',b)))
    assert cmd('compare',pa,pb)['interrupts'] is None
    write(b/'interrupts',' CPU0\n 1: 99 GIC timer\n')
    write(pb,json.dumps(cmd('capture','--proc',b)))
    assert cmd('compare',pa,pb)['interrupts'] is None
    write(b/'sys/kernel/random/boot_id','new-boot\n'); write(pb,json.dumps(cmd('capture','--proc',b)))
    bad=subprocess.run([sys.executable,'-B',str(SCRIPT),'compare',str(pa),str(pb)],capture_output=True)
    assert bad.returncode != 0
    # Edited, overlapping or internally descending snapshot windows fail clearly.
    sb['uptime_begin'], sb['uptime_end'] = 5,4
    write(pb,json.dumps(sb))
    bad=subprocess.run([sys.executable,'-B',str(SCRIPT),'compare',str(pa),str(pb)],capture_output=True)
    assert bad.returncode != 0
print('ok - idle attribution identities, delta, races and IRQ separation')
