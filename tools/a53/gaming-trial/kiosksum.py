import json,sys
for l in open(sys.argv[1]):
    if l[0]!='{': continue
    d=json.loads(l)
    if 'out' not in d: print(d); continue
    try: x=json.loads(d['out'][d['out'].index('{'):])
    except ValueError: print(d); continue
    c=x['commit_to_presented_ms']; print('load',d['load'],'lead',d['lead'],'work',d['work'],'r',d['round'],'repeats',x['refreshes_without_new_frame'],'disc',x['discarded'],'p50',c['p50'],'p95',c['p95'],'max',c['max'],'bar' if d['bar'] else '',[max(h[k] for h in d['heat']) if k!='khz' else min(h[k] for h in d['heat']) for k in d['heat'][0]] if d.get('heat') else d.get('mC'))
