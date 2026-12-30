#!/usr/bin/env python3
"""E follow-up: actual ordinary Backup/Cloud/ROMM/Syncthing menu producers.

Use only rows() and Screen.list's formatting; no constructors, sign-in,
credentials, daemon, service, card, state files or row action is invoked.
"""
import json
import sys
from native_text_fixture import ROOT, audit

sys.path.insert(0,str(ROOT/"tools/apps/sync"))
for name in ("backup","cloud","romm","syncthing"):
    sys.path.insert(0,str(ROOT/"apps"/name))

from sync_screen import Screen
from backup_app import Backup
from cloud_app import Cloud
from romm_app import Romm
from syncthing_app import Syncthing

# Capture the actual list protocol fields from the shared Python producer.
# The fake ask returns Back without opening any process or dispatching a row.
screen=object.__new__(Screen)
cases=[]

def ask(*fields):
    cases.append(fields)
    return "back"

screen.ask=ask
for cls in (Backup,Cloud,Romm,Syncthing):
    app=object.__new__(cls)
    for waiting,after in ((0,False),(12,True)):
        app.state={"after":after,"waiting":waiting}
        source=app.rows()
        cells=[row[:2] for row in source]
        assert cells and all(callable(row[2]) for row in source)
        for selected in range(len(cells)):
            assert screen.list(app.TITLE,cells,selected) is None

# Feed exactly the captured producer fields to the actual native renderer.
program=[]
for state,fields in enumerate(cases):
    program.append('screen_text_frame("ordinary sync menu");')
    for n,field in enumerate(fields):
        program.append(f"rows[{n}]=(char*){json.dumps(str(field))};")
    program.append(f"if(screen({len(fields)})!=1)return 3;")
    program.append(f'screen_text_report("sync-menu",{state});')
def ceiling(name,width,language,state):
    # Existing default French waiting label is unchanged. All narrow
    # ordinary values and labels must fit.
    return (0,0,0,0,int(width==720 and language=="fr" and 6<=state<=11))

count,findings=audit({"sync-menu":("kit/bird-ask.c","\n".join(program),len(cases))},ceiling)
assert count==800 and len(findings)<=6
print(f"PASS {count} ordinary Backup/Cloud/ROMM/Syncthing menu displays in ten languages at both widths; {len(findings)} existing default findings")
