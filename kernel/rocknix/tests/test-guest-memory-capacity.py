#!/usr/bin/env python3
"""AA6/AC4: matched in-RAM 1/2 GiB guest observation, not a V4 budget."""
from pathlib import Path
import re
import subprocess
import tempfile
from guest_memory_runner import ROOT, HERE, KIT, guest_tools, prepare_guest, run_cases

tools = guest_tools()
cc, _, _, busybox, _, _ = tools
with tempfile.TemporaryDirectory(prefix="bird-capacity-") as tmp:
    work = Path(tmp)
    root = work / "root"
    prepare_guest(root, busybox)
    flags = ["-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
             "-I",KIT,"-static","-fno-pie","-no-pie","-DBIRD_FIRST_PICTURE"]
    sources = [HERE/"calculator-first-picture-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c"]
    for name, extra in (("plain", []), ("observed", ["-DBIRD_GUEST_PEAK_RSS","-DBIRD_GUEST_CAPACITY"])):
        subprocess.run([*cc,*flags,*extra,*sources,"-o",root/"bin"/f"calculator-720x480-{name}"],check=True)
    cases = [("calculator","720x480","calculator-720x480",720*480*4,[])]
    reports = []
    for mib in (1024,2048):
        rows, log = run_cases(work,root,cases,tools,capacity_mib=mib)
        fields = {}
        for scope, key, value in re.findall(r"^capacity (before|after|process|system) (\w+) (\d+)\r?$",log,re.M):
            fields.setdefault((scope,key),[]).append(int(value))
        system = {"MemTotal","MemAvailable","Cached","Shmem","SReclaimable","Slab"}
        process = {"Rss","Pss","Pss_Anon","Pss_File","Pss_Shmem","Private_Clean","Private_Dirty","Swap"}
        for scope, keys, count in (("before",system,1),("after",system,1),("system",system,3),("process",process,3)):
            assert all(len(fields.get((scope,key),[]))==count for key in keys),(scope,fields)
        assert fields["before","MemTotal"] == fields["after","MemTotal"]
        assert all(n>0 for n in fields["process","Pss"])
        assert fields["process","Swap"] == [0,0,0]
        reports.append((rows,fields))
    lo,hi = reports
    assert lo[0]["calculator","720x480"][0][2] == hi[0]["calculator","720x480"][0][2]
    d = hi[1]["before","MemTotal"][0] - lo[1]["before","MemTotal"][0]
    assert 1_000_000 < d <= 1_048_576
    print("PASS matched binaries, exact 720x480 raster, three process/system samples per RAM size")
