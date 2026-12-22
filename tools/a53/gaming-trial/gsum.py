import json,sys
for l in open(sys.argv[1]):
    if l[0]!='{': continue
    d=json.loads(l); print('\n##',d['label'],d.get('error') or '', 'PSS game MB',round(sum(v for k,v in d['mem'][0]['pss'].items() if k.split(':')[0] in('retroarch','ppsspp','drastic','bird-kiosk'))/1024,1) if d.get('mem') else '', 'all',round(max(sum(m['pss'].values()) for m in d['mem'])/1024,1) if d.get('mem') else '')
    if d.get('dry'):
        try: q=json.loads(d['dry']); print('  sound: xrun',q['card_xrun_ms'],'least left',q['least_left_ms'],'quantum',q['quantum'],'cycle max',q['cycle_ms_max'])
        except ValueError: print('  sound',d['dry'][:200])
    for t in d['trace']:
        try: t=json.loads(t)
        except ValueError: print('  bad',t[:200]); continue
        p=t['pictures']; c=t['cpu']; g=[x for x in t['threads'] if x['process'] in('retroarch','ppsspp','drastic','bird-kiosk')]
        ck=c['clock_pct']; per=p['shown']/t['seconds']
        core=sum(x['cpu_pct'] for x in t['threads'] if x['process'] in('retroarch','ppsspp','drastic','PPSSPPSDL'))
        print('  ',t['arm'],ck,'pics/s',round(per,1),'stays',p['stays'],'late',p['late'],'longest',p['longest_stay'],'unseen',p['refreshes_not_looked_at'],'| busy',c['busy_pct'],'| game core %.1f%% = %.2f ms/pic, busiest %.1f%%'%(core,core*10/max(per,1e-9),max([x['cpu_pct'] for x in g] or [0])),'| wakes/s idle',c['all_idle_exits_per_s'],'switches',c['switches_per_s'])
