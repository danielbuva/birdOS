#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CE: compare ASCII display-label bypass without changing production source.

Original mixed-name BF2 cards only, no damaged/security/save data or
normalization/moves/patch operations. Compare all source bytes and actual
catalog/inventory exact, separately time label function and first index.
Jan 2 cloud host: mixed 20k label-only 25.71 -> 18.36 ms, ASCII-only
10,003 paths 12.80 -> 12.91 ms. Full index old/new pairs in ms:
500 140/170,153/157; 2000 198/224,215/224; 5000 411/347,424/463;
20000 1337/1364,1487/1445. Every pair's catalog/inventory exact.
Rejected for now: call elimination is clear for ASCII but full-path and
small-library latency improvements not demonstrated under shared host
load. No production change. Run from anywhere; generated cards are removed.
"""
import sys,pathlib,shutil,importlib.util,statistics,timeit,tempfile,subprocess,time,os,hashlib
root=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'kernel/rocknix/tests/conformance/library-scale'));from fixture import plan,make_card,DEFAULT_SEED,files
with tempfile.TemporaryDirectory(prefix='bird-ce-ascii-') as tmp:
 base=pathlib.Path(tmp);old=base/'old';new=base/'new'
 for d in (old,new):
  d.mkdir()
  for p in ('bird-library-index.py','generate-launcher-catalog.py'):shutil.copyfile(root/p,d/p)
 p=new/'generate-launcher-catalog.py';s=p.read_text();before='    normalized = unicodedata.normalize("NFKD", path.stem)\n    ascii_name = normalized.encode("ascii", "ignore").decode("ascii").upper()';after='    stem = path.stem\n    if stem.isascii():\n        ascii_name = stem.upper()\n    else:\n        normalized = unicodedata.normalize("NFKD", stem)\n        ascii_name = normalized.encode("ascii", "ignore").decode("ascii").upper()';assert before in s;p.write_text(s.replace(before,after))
 def load(d,name):
  spec=importlib.util.spec_from_file_location(name,d/'generate-launcher-catalog.py');m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
 m,n=load(old,'old'),load(new,'new');entries=plan(20000,DEFAULT_SEED);paths=[pathlib.Path(e.relative) for e in entries];assert [m.display_name(x) for x in paths]==[n.display_name(x) for x in paths]
 for tag,ps in [('mixed',paths),('ascii',[x for x in paths if x.stem.isascii()]),('unicode',[x for x in paths if not x.stem.isascii()])]:
  result=[]
  for mod in (m,n):
   ts=timeit.repeat(lambda:[mod.display_name(x) for x in ps],number=10,repeat=7);result.append(statistics.median(ts)*1000/10)
  print('display_name',tag,len(ps),result,flush=True)
 # All generated original address-only input. Measure real first index and compare bytes.
 for size in (500,2000,5000,20000):
  es=plan(size,DEFAULT_SEED);row=[]; pairs=[]
  for trial in range(2):
   for label,d in ([('old',old),('new',new)] if trial==0 else [('new',new),('old',old)]):
    card=base/f'card-{size}-{trial}-{label}';make_card(card,es,DEFAULT_SEED);t=time.monotonic_ns();r=subprocess.run([sys.executable,'-B',str(d/'bird-library-index.py'),'--no-normalize','--no-patches',str(card)],capture_output=True,text=True,check=True,timeout=180);elapsed=(time.monotonic_ns()-t)/1e6
    inventory=(card/'Bird/library/inventory.tsv').read_bytes();catalog=(card/'Bird/state/library.catalog').read_bytes();row.append((label,elapsed));pairs.append((inventory,catalog));assert all((card/name).read_bytes()==b for name,b in files(es,DEFAULT_SEED));shutil.rmtree(card)
  assert all(x==pairs[0] for x in pairs);print('index',size,row,'catalog SHA',hashlib.sha256(pairs[0][1]).hexdigest(),flush=True)
