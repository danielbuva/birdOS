# Summary of a glwait table: last full 5 s block per run, calls above 4 ms/s or with submits.
import re,sys,json
p=sys.argv[1]; info={}
for l in open(p.replace('.txt','.jsonl')):
    if l[0]=='{': d=json.loads(l); info.setdefault((d['game'],d['label']),[]).append(d)
runs=[]
for l in open(p):
    if l.startswith('=='): runs.append([l.strip(),[]])
    elif 'eglSwap' in l and runs: runs[-1][1].append(l)
for k,(n,b) in enumerate(runs):
    print(n)
    if not b: print('   none'); continue
    b=b[2:-1] or b; T={}
    for l in b:
        for r in re.findall(r'([\w-]+) n/s=([\d.]+) wall=([\d.]+) cpu=([\d.]+) max=([\d.]+) waitbo=([\d.]+)/s ([\d.]+)ms submits=([\d.]+)/s frag=([\d.]+)/s',l):
            t=T.setdefault(r[0],[0]*7)
            for i,v in enumerate((r[1],r[2],r[3],r[5],r[6],r[7],r[8])): t[i]+=float(v)/len(b)
    f=T['eglSwapBuffers'][0]; print('   pictures/s %.1f  submits/pic %.1f frag/pic %.1f'%(f,sum(t[5] for t in T.values())/f,sum(t[6] for t in T.values())/f))
    for c,t in sorted(T.items(),key=lambda x:-x[1][1]):
        if t[1]>8 or t[5]>f*.4: print('   %-22s n/pic %.1f ms/pic %.2f cpu %.2f gpuwait %.2f submits %.2f frag %.2f'%(c,t[0]/f,t[1]/f,t[2]/f,t[4]/f,t[5]/f,t[6]/f))
for (g,l),v in info.items():
    for d in v: print(g,l,d['gpu']['fragment'],d['gpu']['mhz'],d.get('gpugov'),[t[0] for t in d['threads2'][:3]],[x[:6] for x in d['loaded'].values()])
