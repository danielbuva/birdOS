#!/usr/bin/env python3
"""Ordinary local civil bedtime schedule across spring and autumn DST changes."""
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT=Path(__file__).resolve().parents[3]
if not sys.platform.startswith("linux"):
    print("SKIP: needs Linux clocks and headers")
    sys.exit(77)
try:
    ZoneInfo("Europe/Berlin")
except ZoneInfoNotFoundError:
    print("SKIP: needs Europe/Berlin zoneinfo")
    sys.exit(77)
# All observed instants are real, increasing UTC epochs; no host clock changes.
cases=[
    ("2026-03-28T19:59:59",1,0),("2026-03-28T20:00:00",0,10),
    ("2026-03-29T00:59:59",0,10),("2026-03-29T01:00:00",0,10),
    ("2026-03-29T04:59:59",0,10),("2026-03-29T05:00:00",50400,0),
    ("2026-10-24T18:59:59",1,0),("2026-10-24T19:00:00",0,10),
    ("2026-10-25T00:30:00",0,10),("2026-10-25T01:30:00",0,10),
    ("2026-10-25T05:59:59",0,10),("2026-10-25T06:00:00",50400,0),
]
with tempfile.TemporaryDirectory(prefix="bird-bedtime-dst-") as folder:
    work=Path(folder);state=work/"state";state.mkdir();binary=work/"playtime"
    subprocess.run([os.environ.get("CC","cc"),"-std=c11","-Wall","-Wextra","-Werror","-O1",
                    "-o",str(binary),str(ROOT/"apps/playtime/playtime.c")],check=True)
    config=state/"play-limit";original=b"bedtime=2100\nmorning=0700\n";config.write_bytes(original)
    for when,left,rc in cases:
        epoch=int(datetime.fromisoformat(when).replace(tzinfo=timezone.utc).timestamp())
        env=dict(os.environ,TZ="Europe/Berlin",BIRD_PLAYTIME_STATE=str(state),BIRD_HOME=str(state),
                 BIRD_PLAYTIME_BOOT="ffffffff",BIRD_PLAYTIME_UPTIME="0",BIRD_PLAYTIME_EPOCH=str(epoch))
        result=subprocess.run([binary,"left"],env=env,text=True,capture_output=True,timeout=10)
        assert result.returncode==rc and result.stdout.strip()==str(left),(when,result.returncode,result.stdout,result.stderr)
        assert config.read_bytes()==original
        assert {path.name for path in state.iterdir()} <= {"play-limit","playtime.lock"}
    print("PASS: 12 ordinary spring/fall civil bedtime observations; schedule bytes unchanged")
