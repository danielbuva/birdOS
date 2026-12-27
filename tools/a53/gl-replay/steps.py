# SPDX-License-Identifier: GPL-2.0-or-later
# On the unit. python3 -B steps.py TRACE OUT FIRST   Which patch changes the pictures of a recording? steps/NN-name holds the driver of the build before with the patches of the new one
# added one after the other, without counts. Each plays the first FIRST pictures. was = installed, new = the build in question.
import json, os, re, subprocess as sp, sys, time
L = os.path.dirname(os.path.abspath(__file__)) + '/'; trace, out, first = sys.argv[1], sys.argv[2], int(sys.argv[3]); said = open(out + '/steps.txt', 'a')
def say(*x): x = ' '.join(map(str, x)); print(x, flush=True); print(x, file=said, flush=True)
def heat(): return max([int(open(f'/sys/class/thermal/thermal_zone{i}/temp').read()) for i in range(9) if os.path.exists(f'/sys/class/thermal/thermal_zone{i}/temp')], default=0)
def sums(d):
    while heat() > 70000: time.sleep(5)
    p = sp.Popen([L + 'eglretrace', '--headless', '--snapshot-format=MD5', '-s', '-', trace], env=dict(os.environ, LIBGL_DRIVERS_PATH=L + d, MESA_SHADER_CACHE_DISABLE='true'), stdout=sp.PIPE, stderr=sp.DEVNULL); s = []
    for x in p.stdout:
        if re.fullmatch(rb'[0-9A-F]{32}\n', x): s.append(x.decode().strip())
        if len(s) >= first: break
    p.kill(); p.wait(); return s
all_ = {}; steps = ['was', 'new'] + ['steps/' + x for x in sorted(os.listdir(L + 'steps'))]; before = None
for d in steps:
    s = all_[d] = sums(d); w, n = all_['was'], all_.get('new', []); off = [i for i in range(min(len(s), len(w))) if s[i] != w[i]]; on = sum(a != b for a, b in zip(s, n)); step = sum(a != b for a, b in zip(s, before)) if before else '-'
    say(f'{os.path.basename(d):10} {len(s)} pictures, not as installed {len(off)} {off[:4]}, not as new {on}, changed by this step {step}'); before = s if d.startswith('steps') else None
json.dump(all_, open(out + '/steps.json', 'w')); say('RESULT steps done')
