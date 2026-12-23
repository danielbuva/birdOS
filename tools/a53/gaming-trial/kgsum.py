import json,sys,statistics as S
for l in open(sys.argv[1]):
    if l[0]!='{': continue
    d=json.loads(l)
    if 'error' in d: print(d); continue
    q={};v={};disc=[];K=[];o=[x.split() for x in d['trace']]
    for x in o:
        if x[0]=='Q': q[int(x[2])]=int(x[1])
        elif x[0]=='V':
            if x[1]=='0': disc.append(int(x[2]))
            else: v[int(x[2])]=(int(x[1]),int(x[3]))
        elif x[0] in 'KJC': K.append((int(x[1]),x[0]+x[2]))
    a,b=d['window'];qa,qb=d['quiet']; f=[n for n in sorted(v) if a<v[n][0]<b]; lat=[(v[n][0]-q[n])/1e6 for n in f if n in q]
    s=[v[n] for n in f if qa<v[n][0]<qb]; stay={}
    for x,y in zip(s,s[1:]): stay[y[1]-x[1]]=stay.get(y[1]-x[1],0)+1
    pp=[]; miss=0; Q=sorted(q.items(),key=lambda t:t[1])
    for t in d['presses']:
        e=[k for k,_ in K if t<=k<t+2e8]
        if e:
            n=next((n for n,x in Q if x>e[0] and n in v),None)
            if n: pp.append((v[n][0]-t)/1e6)
            else: miss+=1
        else: miss+=1
    try: y=json.loads(d['dry']); y={k:y[k] for k in('card_xrun_ms','least_left_ms','cycle_ms_max')}
    except ValueError: y=d['dry'][:100]
    print(d['game'][:4],'arm',d['arm'],d['lead_env'],d['prio'],'| hand-over to screen p50 %.1f p95 %.1f'%(S.median(lat),sorted(lat)[int(len(lat)*.95)]) if lat else 'NO TRACE','| press p50 %.1f p90 %.1f max %.1f n%d unanswered %d'%(S.median(pp),sorted(pp)[int(len(pp)*.9)],max(pp),len(pp),miss) if pp else '| no presses %s'%len(K),'| stays 30 s',dict(sorted(stay.items())),'disc',sum(a<q.get(n,0)<b for n in disc),'|',y,'idle %.2f'%d['idle'],d['khz'],'leave %.0f'%d['leave_ms'],d['menu'],max(d['heat'].values()))
