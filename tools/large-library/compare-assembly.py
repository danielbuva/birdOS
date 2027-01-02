#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CE: compare one-buffer assembly of the generated catalogue (host analysis).

Reproduce with python3 -B tools/large-library/compare-assembly.py.
Nothing is written to a card; all games/media are original fictional
metadata in memory. Binary and C header output must match exactly.
Candidate reserves the zeroed aligned header and extends the existing
string-pool buffer without the extra full-body/header concatenation.
Identity algorithm, path checks, sorting, layout and limits stay unchanged.

Jan 2 cloud Python 3.12 x86-64 host CPU median (milliseconds, 7 alternating
samples; old -> candidate) for 500/2000/5000/20000 games plus media:
whole binary: 2.792->2.871, 7.277->7.146, 19.255->19.285, 88.163->83.637.
assembly after table construction: .069->.067, .258->.187, .535->.564,
2.212->2.097. Whole traced allocation peaks in bytes:
281592->253087, 1099525->988438, 2673376->2397125, 10872688->9770592.
Second independent replay reproduced all bytes and peaks; whole binary
CPU: 1.768->1.743, 7.747->7.636, 20.378->19.288, 82.666->84.176 ms.
The candidate removes one pool-sized copy and one body-sized copy.
Held: the smallest whole run and middle assembly run regressed first,
and 20k whole regressed on replay. Allocation improvement alone cannot
justify a change.
No device timing or complete card indexing claim.
"""
import importlib.util,sys,pathlib,statistics,time,tracemalloc,hashlib,gc,tempfile

ROOT=pathlib.Path(__file__).resolve().parents[2]
SOURCE=ROOT/'generate-launcher-catalog.py'
def load(name,p):
 spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def models(work):
    before=SOURCE.read_text()
    after=before
    replacements=[
        ('    body = bytearray()\n\n    def u32s',
         '    # Reserve the zeroed, aligned header in the final output buffer.\n    body = bytearray(CATALOG_BINARY_HEADER_BYTES)\n\n    def u32s'),
        ('    pool = bytes(tables.pool.data) or b"\\0"\n    body.extend(pool)\n\n    total = CATALOG_BINARY_HEADER_BYTES + len(body)',
         '    pool = tables.pool.data or b"\\0"\n    body.extend(pool)\n\n    total = len(body)'),
        ('    header += b"\\0" * (CATALOG_BINARY_HEADER_BYTES - len(header))\n    data = bytearray(header) + body\n    data[CATALOG_ORDERED_INITIALS_OFFSET] = int(tables.ordered_initials)\n    return data',
         '    body[:len(header)] = header\n    body[CATALOG_ORDERED_INITIALS_OFFSET] = int(tables.ordered_initials)\n    return body'),
    ]
    for a,b in replacements:
        assert after.count(a)==1,a
        after=after.replace(a,b)
    result=[]
    for name,source in (('current',before),('candidate',after)):
        p=work/(name+'.py');p.write_text(source);result.append(load(name,p))
    return result

def fixture(mod,n):
 # Three ordinary collections, original ASCII and UTF-8 names; mixed extensions.
 ss=[]
 for j,(folder,ext) in enumerate((('GB','.gb'),('GBA','.gba'),('GBC','.gbc'))):
  system=next(s for s in mod.SYSTEMS if s.directory==folder)
  es=[]
  for i in range(j,n,3):
   stem=f'Original {i:05}'+(' Café' if i%7==2 else ' 月' if i%11==2 else '')
   relative=f'{folder}/{stem}{ext}'
   es.append((mod.display_name(pathlib.Path(relative)),f'/storage/roms/{relative}',relative))
  ss.append((system,es))
 media=[]
 for j,(kind,ext) in enumerate(zip(mod.MEDIA_KINDS,('.wav','.epub','.mp4'))):
  entries=[]
  for i in range(max(1,n//100)):
   rel=f'{kind.directory}/Original item {j} {i:04}{ext}'
   entries.append(mod.MediaEntry(f'ORIGINAL ITEM {j} {i:04}',f'/storage/{rel}',rel))
  media.append(mod.MediaCategory(kind,f'Original {kind.directory}',tuple(entries)))
 return ss,media

def run(fn,num):
 gc.collect()
 a=time.process_time_ns()
 for _ in range(num):fn()
 return (time.process_time_ns()-a)/num/1e6
def peak(fn):
 gc.collect();tracemalloc.start();fn();p=tracemalloc.get_traced_memory()[1];tracemalloc.stop();return p
def compare(old,new,n):
 f=[fixture(m,n) for m in (old,new)]
 tables=[m.build_tables(*x) for m,x in zip((old,new),f)]
 a,b=[m.render_binary_tables(t) for m,t in zip((old,new),tables)]
 assert a==b
 assert old.render(*f[0])==new.render(*f[1])
 print('entries',n,'media',len(f[0][1]),sum(len(c.entries) for c in f[0][1]),'bytes',len(a),'sha256',hashlib.sha256(a).hexdigest(),flush=True)
 for tag,func in (('assembly',[lambda m=m,t=t:m.render_binary_tables(t) for m,t in zip((old,new),tables)]),('whole',[lambda m=m,x=x:m.render_binary(*x) for m,x in zip((old,new),f)])):
  loops=max(1,10000//n) if tag=='whole' else max(10,200000//n)
  measurements=[[],[]]
  for i in range(7):
   for j in ((0,1) if i%2==0 else (1,0)):
    measurements[j].append(run(func[j],loops))
  print(tag,'loops',loops,'cpu_ms',*[round(statistics.median(x),5) for x in measurements],
        'peaks',*[peak(x) for x in func],'all',[[round(y,4) for y in x] for x in measurements],flush=True)

def main():
    with tempfile.TemporaryDirectory(prefix='bird-ce-assembly-') as tmp:
        old,new=models(pathlib.Path(tmp))
        assert old.render_binary([],[])==new.render_binary([],[])
        for n in (500,2000,5000,20000):compare(old,new,n)

if __name__=='__main__':main()
