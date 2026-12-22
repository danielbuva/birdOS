import sys,json,glob,re,struct
from pathlib import Path
from statistics import median
R='/Users/dani/birdOS/kernel/uboot-fast/jump/'; sys.argv=['x']; 
import runpy; M=runpy.run_path(R+'report.py')
S=Path('/private/tmp/claude-501/s/450336337023/scratchpad/z'); rows={}
for d in sorted(S.glob('run-*'),key=lambda p:int(p.name.split('-')[1])):
    f=d/'boot.jsonl'
    if not f.exists(): print(d.name,'no sample'); continue
    row=json.loads(f.read_text().splitlines()[-1]); st=(d/'state.txt').read_text(); k=d.name[-1]
    try: b=M['boot'](row)
    except Exception as e: print(d.name,'ERR',repr(e)); print(list(row)[:40]); continue
    b=b[0] if isinstance(b,tuple) else b
    rows.setdefault(k,[]).append(b); print(d.name,{a:round(v,1) for a,v in b.items() if isinstance(v,(int,float)) and a in('kernel','decompress','total','entry→linux','entry→menu','menu') }, 'ok' if 'contract-ready' in st and 'bird-launcher' in st and st.startswith('7.0.11 #1 SMP PREEMPT 2026-07-01') else 'STATE?')
for a in rows.get('z',[{}])[0]:
    try: print('%-24s'%a,*('%s %8.1f [%.1f-%.1f] n%d'%(k,median(r[a] for r in rows[k]),min(r[a] for r in rows[k]),max(r[a] for r in rows[k]),len(rows[k])) for k in rows))
    except Exception as e: print(a,repr(e))
