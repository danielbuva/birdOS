#!/usr/bin/env python3
"""Try many forms of one hot function and keep the few worth a handheld. Offline lab only.

    variants.py search SPEC.json --out DIR --plugin CYCLES.SO --qemu QEMU [--jobs N] [--keep N]
    variants.py pack DIR --why WHY --to KIT      all forms of a search for try_all.py on a handheld
    variants.py read DIR RUNS.jsonl [--unit B] [--save]    its answer beside the predictions
    variants.py history                          how far earlier predictions were off

The person or Claude who knows the code writes the forms: `#if K_COPY == 1` in the source, and
the values in SPEC. This tool builds them, throws out every one that gives a different result,
asks cycles.py what each would cost on our Cortex-A53, and climbs from the present form. The
handheld then runs them all, so the forms the estimate got wrong are found too. It
changes no recipe. The winner is written into the source by hand, without the knobs.

SPEC, paths relative to it:
  build   shell command. {out} is an empty folder, {knobs} the -D and compiler flags
  program what it leaves behind, for example "{out}/bench"
  run     its arguments. The program must check its own result and fail if it is wrong
  count   regular expression: the functions whose cycles count
  per     what to divide by, for example the bytes unpacked
  knobs   {name: [values]}, the first is the present form. Names in capitals become -DNAME=value,
          other values are compiler flags as they are
  blind   knobs that cycles.py can't judge (prefetches, other cores). They stay as they are in
          the search and come back as extra forms for the handheld
  files   what the run reads, for the kit
  confirm optional: arguments of a second, different run for the forms that are kept
"""
import argparse
import bisect
import concurrent.futures
import hashlib
import json
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import cycles

HISTORY = Path(__file__).with_name('predictions.jsonl')


class Lab:
    def __init__(self, spec, out, plugin, qemu, jobs):
        self.home, self.spec = spec.resolve().parent, json.loads(spec.read_text())
        self.out, self.plugin, self.qemu = out.resolve(), Path(plugin).resolve(), Path(qemu).resolve()
        self.pool = concurrent.futures.ThreadPoolExecutor(jobs)
        self.known, self.same, self.whole = {}, {}, {}
        self.names = [k for k in self.spec['knobs'] if k not in self.spec.get('blind', [])]
        self.start = tuple(v[0] for v in self.spec['knobs'].values())

    def words(self, form):
        flags = []
        for name, value in zip(self.spec['knobs'], form):
            flags += [f'-D{name}={value}'] if name.isupper() else [value] if value else []
        return ' '.join(flags)

    def text(self, form):
        changed = [f'{n}={v}' for n, v, first in zip(self.spec['knobs'], form, self.start) if v != first]
        return ' '.join(changed) or 'as it is'

    def folder(self, form):
        return self.out / hashlib.sha256(self.words(form).encode()).hexdigest()[:12]

    def cost(self, form, run='run'):
        """Predicted cycles, or None if the form doesn't build or gives another result."""
        out = self.folder(form)
        program = Path(self.spec['program'].format(out=out))
        if not program.exists():
            out.mkdir(parents=True, exist_ok=True)
            made = subprocess.run(self.spec['build'].format(out=out, knobs=self.words(form)), shell=True, cwd=self.home, capture_output=True, text=True)
            if made.returncode or not program.exists():
                print(f'  does not build: {self.text(form)}\n{made.stderr[-600:]}', file=sys.stderr)
                return None
        code = hashlib.sha256(program.read_bytes()).hexdigest(), run
        if code not in self.same:
            trace = out / run
            done = subprocess.run([self.qemu, '-plugin', f'{self.plugin},out={trace}', program, *self.spec[run]], cwd=self.home, capture_output=True, text=True)
            if done.returncode:
                print(f'  WRONG RESULT: {self.text(form)}: {(done.stdout + done.stderr)[-300:].strip()}', file=sys.stderr)
            self.same[code], self.whole[code] = (None, None) if done.returncode else counted(trace, self.spec['count'])
        return self.same[code]

    def costs(self, forms):
        fresh = [f for f in dict.fromkeys(forms) if f not in self.known]
        self.known.update(zip(fresh, self.pool.map(self.cost, fresh)))
        return {f: self.known[f] for f in forms if self.known[f] is not None}

    def beside(self, form):
        """Every form that differs in one knob."""
        for n, name in enumerate(self.spec['knobs']):
            if name in self.names:
                yield from (form[:n] + (v,) + form[n + 1:] for v in self.spec['knobs'][name] if v != form[n])

    def climb(self, form):
        while True:
            now = self.costs([form])[form]
            around = self.costs(list(self.beside(form)))
            better = sorted((c, f) for f, c in around.items() if c < now * 0.9995)
            if not better:
                return form
            # The best single steps, and all good steps at once: they often add up.
            joined = list(form)
            tries = []
            for c, f in better:
                n = next(i for i in range(len(f)) if f[i] != form[i])
                if joined[n] == form[n]:
                    joined[n] = f[n]
                    tries.append(tuple(joined))
            best = min((c, f) for f, c in {**self.costs(tries), **around}.items())
            print(f'  {100 * (best[0] / now - 1):+6.2f}%  {self.text(best[1])}', flush=True)
            form = best[1]


def counted(trace, wanted):
    """The cycles of the wanted functions, and of the whole program."""
    total, whole, wanted = 0, 0, re.compile(wanted)
    for path, lines in cycles.read(trace).items():
        names = cycles.functions(path)
        starts = [a for a, _ in names]
        for address, (_, some, _, _) in lines.items():
            whole += some
            n = bisect.bisect(starts, address) - 1
            if n >= 0 and wanted.search(names[n][1]):
                total += some
    return total, whole


def history():
    return [json.loads(line) for line in HISTORY.read_text().splitlines()] if HISTORY.exists() else []


def off(rows):
    """Points by which earlier predictions of a change were wrong: (middle, largest)."""
    wrong = sorted(abs(r['measured'] - r['predicted']) for r in rows if not r.get('blind') and 'model' not in r)
    return (wrong[len(wrong) // 2], wrong[-1]) if wrong else (0, 0)


def search(a):
    lab = Lab(a.spec, a.out, a.plugin, a.qemu, a.jobs)
    first = lab.costs([lab.start]).get(lab.start)
    if not first:
        sys.exit('the present form does not work')
    per = lab.spec.get('per', 1)
    print(f'as it is: {first / per:.3f} (estimate)')
    luck, best = random.Random(a.seed), lab.climb(lab.start)
    for _ in range(a.restarts):     # leave the hill: change three knobs, climb again
        form = list(best)
        for n in luck.sample([n for n, k in enumerate(lab.spec['knobs']) if k in lab.names], min(3, len(lab.names))):
            form[n] = luck.choice(list(lab.spec['knobs'].values())[n])
        if lab.costs([tuple(form)]):
            best = min(best, lab.climb(tuple(form)), key=lambda f: lab.known[f])
    # Keep forms whose code really differs: the best, then the next ones two knobs away.
    kept = []
    for form in sorted((f for f, c in lab.known.items() if c), key=lambda f: lab.known[f]):
        if len(kept) < a.keep and lab.known[form] < first and all(sum(x != y for x, y in zip(form, k)) > 1 for k in kept):
            kept.append(form)
    extra = [form[:n] + (v,) + form[n + 1:] for form in (lab.start, best) for n, k in enumerate(lab.spec['knobs']) if k in lab.spec.get('blind', [])
             for v in lab.spec['knobs'][k] if v != form[n]]
    lab.costs(extra)
    usual, most = off(history())
    base = {'run': first, **({'confirm': lab.cost(lab.start, 'confirm')} if 'confirm' in lab.spec else {})}
    print(f'{len(lab.known)} forms, {len({v[0] for v in lab.same})} different programs, {sum(c is None for c in lab.known.values())} thrown out')
    for form in [lab.start, *kept, *(f for f in extra if lab.known[f])]:
        change = {run: round(100 * ((lab.known[form] if run == 'run' else lab.cost(form, run)) / cost - 1), 2) for run, cost in base.items()}
        print(f"{'?' if form in extra else ' '} " + '  '.join(f'{k} {v:+.2f}%' for k, v in change.items()) + f'  {lab.text(form)}')
    print(f'Earlier predictions were {usual:.1f} points off in the middle, {most:.1f} at most. "?" is a form the model can\'t judge.')
    # Every program that differs, the present form first. A handheld runs them all.
    # It measures all of a program, so `read` compares with the whole and not with the functions alone.
    def whole(form):
        program = Path(lab.spec['program'].format(out=lab.folder(form)))
        return lab.whole[hashlib.sha256(program.read_bytes()).hexdigest(), 'run']
    every, all_of_it = {}, whole(lab.start)
    for form in [lab.start, *extra, *lab.known]:
        if lab.known[form]:
            program = Path(lab.spec['program'].format(out=lab.folder(form)))
            every.setdefault(hashlib.sha256(program.read_bytes()).hexdigest()[:12], {
                'form': dict(zip(lab.spec['knobs'], form)), 'text': lab.text(form), 'program': str(program),
                'change': round(100 * (lab.known[form] / first - 1), 2), 'whole': round(100 * (whole(form) / all_of_it - 1), 2), 'blind': form in extra})
    (lab.out / 'result.json').write_text(json.dumps({
        'name': lab.spec['name'], 'knobs': lab.spec['knobs'], 'run': [Path(x).name for x in lab.spec['run']],
        'files': [str(lab.home / x) for x in lab.spec.get('files', [])], 'all': [{'id': k, **v} for k, v in every.items()]}, indent=1) + '\n')


def pack(a):
    """A folder for a handheld: one stripped program per form that differs, the inputs, why and try_all.py."""
    result, to = json.loads((a.out / 'result.json').read_text()), a.to
    to.mkdir(parents=True)
    forms = [{'id': f['id'], 'run': result['run']} for f in result['all']]
    for form in result['all']:
        subprocess.run([cycles.tool('strip'), '-o', to / form['id'], form['program']], check=True)
    for name in result['files']:
        shutil.copy(name, to)
    shutil.copy(a.why, to / 'why')
    shutil.copy(Path(__file__).with_name('try_all.py'), to)
    (to / 'kit.json').write_text(json.dumps({'name': result['name'], 'forms': forms}))
    print(f'{len(forms)} programs, {sum(f.stat().st_size for f in to.iterdir()) >> 20} MB')


def middle(values):
    values = sorted(values)
    return (values[(len(values) - 1) // 2] + values[len(values) // 2]) / 2


def measured(lines, first):
    """{id: [change against the present form in the same round, in percent]}, and the rows"""
    rows = []
    for line in lines:
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass                # a stop cut it in half
    rounds = {}
    for row in rows:
        if 'cycles' in row:
            rounds.setdefault(row['round'], {}).setdefault(row['id'], []).append(row['cycles'])
    changes = {}
    for runs in rounds.values():
        if first in runs:
            for name, values in runs.items():
                changes.setdefault(name, []).extend(100 * (v / middle(runs[first]) - 1) for v in values)
    return changes, rows


def effects(forms, value, knobs):
    """What each value of a knob changes, from pairs of forms that differ in nothing else."""
    at = {tuple(f['form'].items()): value(f) for f in forms}
    found = {}
    for form, here in at.items():
        for n, (name, now) in enumerate(form):
            if now == knobs[name][0]:
                for other in knobs[name][1:]:
                    there = at.get(form[:n] + ((name, other),) + form[n + 1:])
                    if there is not None:
                        found.setdefault((name, other), []).append(there - here)
    return found


def read(a):
    result = json.loads((a.out / 'result.json').read_text())
    forms = {f['id']: f for f in result['all']}
    for f in result['all']:
        f.setdefault('whole', f['change'])       # a search before 2026-12-24
    changes, rows = measured(a.runs.read_text().splitlines(), result['all'][0]['id'])
    for row in rows:
        if 'failed' in row:
            print(f"FAILED on the unit: {forms[row['id']]['text']}: {row['failed']}")
    seen = [f for f in result['all'] if changes.get(f['id'])]
    for f in seen:
        f['measured'], f['spread'] = middle(changes[f['id']]), middle([abs(c - middle(changes[f['id']])) for c in changes[f['id']]])
        f['n'] = len(changes[f['id']])
    print(f"{len(seen)} of {len(forms)} forms, {max(f['n'] for f in seen[1:])} runs each. The present form varies by {seen[0]['spread']:.2f}% (middle)\n")
    print('measured  estimate')
    for f in sorted(seen, key=lambda f: f['measured'])[:a.top]:
        print(f"{f['measured']:+7.2f}%  {f['whole']:+7.2f}%{'?' if f['blind'] else ' '} {f['text']}")
    judged = [f for f in seen[1:] if not f['blind']]
    wrong = sorted(abs(f['measured'] - f['whole']) for f in judged)
    if wrong:
        best = min(judged, key=lambda f: f['measured'])
        place = 1 + sum(f['whole'] < best['whole'] for f in judged)
        print(f'\nEstimates were {middle(wrong):.2f} points off in the middle, {wrong[-1]:.2f} at most. Of the forms it could judge, the best on the unit was number {place} for it.')
    print('\nEach choice alone, in points (middle of the pairs that differ in nothing else):\nmeasured  estimate  pairs')
    real, thought = effects(seen, lambda f: f['measured'], result['knobs']), effects(seen, lambda f: f['whole'], result['knobs'])
    for key in sorted(real, key=lambda k: middle(real[k])):
        print(f'{middle(real[key]):+8.2f}  {middle(thought[key]):+8.2f}  {len(real[key]):5}  {key[0]}={key[1]}')
    if a.save:
        kept = sorted(seen[1:], key=lambda f: f['measured'])[:1] + sorted(judged, key=lambda f: f['whole'])[:1]
        with HISTORY.open('a') as log:
            for f in {f['id']: f for f in kept}.values():
                log.write(json.dumps({'what': f"{result['name']}: {f['text']}", 'unit': a.unit, 'predicted': f['whole'], 'measured': round(f['measured'], 2),
                                      **({'blind': True} if f['blind'] else {})}) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    one = commands.add_parser('search')
    one.add_argument('spec', type=Path)
    one.add_argument('--out', type=Path, required=True)
    one.add_argument('--plugin', required=True)
    one.add_argument('--qemu', default='qemu-aarch64')
    one.add_argument('--jobs', type=int, default=4)
    one.add_argument('--keep', type=int, default=3)
    one.add_argument('--restarts', type=int, default=4)
    one.add_argument('--seed', type=int, default=1)
    one = commands.add_parser('pack')
    one.add_argument('out', type=Path)
    one.add_argument('--why', type=Path, required=True)
    one.add_argument('--to', type=Path, required=True)
    one = commands.add_parser('read')
    one.add_argument('out', type=Path)
    one.add_argument('runs', type=Path)
    one.add_argument('--unit', default='B')
    one.add_argument('--top', type=int, default=12)
    one.add_argument('--save', action='store_true')
    commands.add_parser('history')
    a = parser.parse_args()
    if a.command == 'search':
        search(a)
    elif a.command == 'pack':
        pack(a)
    elif a.command == 'read':
        read(a)
    else:
        for row in history():
            print(f"predicted {row['predicted']:+6.1f}%  measured {row['measured']:+6.1f}%  {'(model blind) ' if row.get('blind') else '(fitted) ' if row.get('fitted') else ''}{row['what']}" if 'measured' in row
                  else f"predicted {row['predicted']:+6.1f}%  not measured yet  {row['what']}")
        print('%.1f points off in the middle, %.1f at most' % off(history()))


if __name__ == '__main__':
    main()
