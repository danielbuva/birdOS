#!/usr/bin/env python3
"""Ordinary Notes read-only route: native external executable, pad + whole panel."""
import argparse, concurrent.futures, hashlib, os, pathlib, re, shutil, subprocess, tempfile, sys, time
ROOT=pathlib.Path(__file__).resolve().parents[3]
REPLACE=("apps/notes/notes.c", "apps/kit/bird-kit-layout.h", "apps/kit/bird-kit.c")
LANGS=('en','de','es','fr','it','ja','ko','pt','ru','zh')
SHAPES=((640,480,'rg35xxsp'),(720,480,None),(720,720,'rgcubexx'))
NOTES=("A short original note.", ' '.join(['ABCDEFGHIJKLMNOP']*14), ' '.join(['ABCDEFGHIJKLMNOPQRSTUVWXY']*18), '夕空の道を歩きます。風の音を聞きます。'*8, 'CALCULATOR')
assert all(len(n.encode()) <= 480 for n in NOTES)
RAW=('\n'.join(NOTES)+'\n').encode()


def build(work,source,device,measure):
 src=source;kit=src/'apps/kit';notes=src/'apps/notes';out=work/f'{source.name}-{device}-{measure}'
 cc=['cc','-std=gnu11','-O2','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-I',str(kit),'-I',str(ROOT/'tools/phone')]
 if device:cc+=[f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
 subprocess.run([*cc,*map(str,(notes/'notes-main.c',notes/'notes.c',kit/'bird-kit.c',kit/'qrcodegen.c')),'-o',str(out)],check=True,timeout=90)
 return out

def stable(a,old=None):
 deadline=time.monotonic()+4;prev=None
 while time.monotonic()<deadline:
  if a.process.poll() is not None:raise RuntimeError('app exited')
  frame=a.pixels()
  if any(frame) and frame!=old and prev==frame:return frame
  prev=frame;time.sleep(.012)
 raise RuntimeError('no new stable frame')

def observe(exe,lang,locked,words,measure):
 with tempfile.TemporaryDirectory(prefix='cb-notes-view-') as td:
  home=pathlib.Path(td);notes=home/'notes/GB';notes.mkdir(parents=True);file=notes/'Original.txt';file.write_bytes(RAW)
  lock=home/'lock'
  if locked:lock.touch()
  env={'HOME':str(home),'BIRD_NOTES':str(notes.parent),'BIRD_LOCK':str(lock),'BIRD_PHONE':'/bin/false','KIT_LANGUAGE':lang,'KIT_WORDS':str(words),'KIT_DIM_AFTER':'300000'}
  a=appkit.App([str(exe),'/storage/roms/GB/Original.gb'],env=env,stderr=subprocess.PIPE,stdout=subprocess.DEVNULL)
  frames=[];gone=False
  def frame(old=None):
   x=stable(a,old);frames.append(hashlib.sha256(x).hexdigest());return x
  def go(button,last):
   a.send(1,appkit.KEYS[button],1);time.sleep(.014);a.send(1,appkit.KEYS[button],0)
   return frame(last)
  try:
   last=frame()
   if not locked:
    for _ in range(2):last=go('down',last)
   for i in range(len(NOTES)):
    last=go('a',last)
    last=go('b',last)
    if i+1<len(NOTES):last=go('down',last)
   a.send(1,appkit.KEYS['b'],1);time.sleep(.014);a.send(1,appkit.KEYS['b'],0)
   assert a.process.wait(4)==0
   log=a.process.stderr.read().decode();a.end(0);gone=True
   assert file.read_bytes()==RAW and [p.name for p in notes.iterdir()]==['Original.txt']
   counter=re.search(r'WRAP (\d+) (\d+)',log)
   if measure:assert counter,log
   return frames,tuple(map(int,counter.groups())) if counter else (0,0)
  finally:
   if not gone:a.end(.1)

def prepare(work, source, name, against, measure, repo):
    dest=work/name
    (dest/'apps').mkdir(parents=True)
    for leaf in ('kit','notes'):
        shutil.copytree(source/'apps'/leaf,dest/'apps'/leaf)
    for leaf in ('launcher','devices'):
        (dest/leaf).symlink_to(repo/leaf, target_is_directory=True)
    (dest/'tools').mkdir()
    (dest/'tools/phone').symlink_to(repo/'tools/phone', target_is_directory=True)
    if against:
        for path in REPLACE:
            payload=subprocess.check_output(['git','show',f'{against}:{path}'],cwd=repo)
            (dest/path).write_bytes(payload)
    if measure:
        # Measurement mode only: count actual calls and decoded bytes on both
        # independently built copies. The normal external gate doesn't edit
        # either copy; it observes whole pixels and the unchanged card fixture.
        f=dest/'apps/kit/bird-kit.c';s=f.read_text();entry='static int line_end(const char *text, int room, int *shown)\n{';decode='u32 c = words_decode(&at);\n        int one = words_columns(c);'
        assert s.count(entry)==1 and s.count(decode)==1
        s=s.replace(entry,'unsigned long cb_lines, cb_bytes;\n'+entry+'\n    cb_lines++;',1).replace(decode,'u32 c = words_decode(&at);\n        cb_bytes += (unsigned long)(at - before);\n        int one = words_columns(c);',1)
        f.write_text(s)
        f=dest/'apps/notes/notes-main.c';s=f.read_text();assert s.count('    kit_close();')==1
        f.write_text(s.replace('    kit_close();','    extern unsigned long cb_lines, cb_bytes;\n    fprintf(stderr, "WRAP %lu %lu\\n", cb_lines, cb_bytes);\n    kit_close();',1))
    return dest


def main():
 global ROOT, appkit
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--repo',type=pathlib.Path,default=ROOT)
 parser.add_argument('--source',type=pathlib.Path,help='optional candidate source copy for review')
 parser.add_argument('--against',help='optional earlier commit for the three wrapping sources')
 parser.add_argument('--measure',action='store_true',help='also count layout calls/scanned bytes in temporary builds')
 parser.add_argument('--all-languages',action='store_true')
 parser.add_argument('--shape',choices=('all','narrow'),default='all')
 args=parser.parse_args()
 if sys.platform!='linux' or not shutil.which('cc'):
  print('SKIP: Linux native C compiler required');return 77
 if args.measure and not args.against:parser.error('--measure requires --against')
 ROOT=args.repo.resolve();source=(args.source or ROOT).resolve();sys.path.insert(0,str(ROOT/'apps/kit'));import try_app as appkit
 with tempfile.TemporaryDirectory(prefix='bird-notes-wrap-fit-') as td:
  work=pathlib.Path(td);words=work/'words'
  subprocess.run([sys.executable,'-B',str(ROOT/'generate-launcher-menu.py'),'--languages',str(words)],check=True,timeout=90)
  copies=[prepare(work,source,'baseline',args.against,args.measure,ROOT),prepare(work,source,'candidate',None,args.measure,ROOT)]
  plain=[prepare(work,source,'baseline-plain',args.against,False,ROOT),prepare(work,source,'candidate-plain',None,False,ROOT)] if args.measure else copies
  langs=LANGS if args.all_languages else ('en','ja')
  for w,h,dev in SHAPES if args.shape=='all' else SHAPES[:1]:
   appkit.W,appkit.H=w,h
   bins=[build(work,p,dev,args.measure) for p in copies]
   ordinary=[build(work,p,dev,False) for p in plain] if args.measure else bins
   def trial(arg):
    lang,locked=arg
    a,b=observe(bins[0],lang,locked,words,args.measure),observe(bins[1],lang,locked,words,args.measure)
    assert a[0]==b[0],(w,h,lang,locked)
    if args.measure:assert all(y<=x for x,y in zip(a[1],b[1])),(w,h,lang,locked,a[1],b[1])
    return lang,locked,len(a[0]),a[1],b[1]
   with concurrent.futures.ThreadPoolExecutor(5) as pool:results=list(pool.map(trial,[(l,locked) for locked in (False,True) for l in langs]))
   for row in results:print(w,h,*row,flush=True)
   print('TOTAL',w,h,'frames',sum(r[2] for r in results),'counts',tuple(sum(r[3][i] for r in results) for i in range(2)),tuple(sum(r[4][i] for r in results) for i in range(2)),'binary',*(x.stat().st_size for x in ordinary),flush=True)
   if args.measure:
    for lang in ('en','ja'):
     a,b=observe(ordinary[0],lang,False,words,False),observe(ordinary[1],lang,False,words,False)
     assert a[0]==b[0],(w,h,lang,'uninstrumented')
  print('PASS: whole pixel snapshots and files exact'+('; counts never increase' if args.measure else ''))
 return 0
if __name__=='__main__':raise SystemExit(main())
