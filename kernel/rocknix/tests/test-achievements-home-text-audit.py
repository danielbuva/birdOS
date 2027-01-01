#!/usr/bin/env python3
"""E follow-up: actual Achievements home display, with the pinned SDK headers.

Set BIRD_RCHEEVOS_ARCHIVE to the upstream.tsv source archive. Fictional display
state only; never start the app, read a card, sign in or run a service.
"""
import hashlib
import os
import sys
import tarfile
from native_text_fixture import ROOT, audit

archive = os.environ.get("BIRD_RCHEEVOS_ARCHIVE")
if not archive:
    print("SKIP: set BIRD_RCHEEVOS_ARCHIVE to the pinned source archive")
    sys.exit(77)
pin = next(line.split("\t")[-1] for line in
           (ROOT / "apps/achievements/upstream.tsv").read_text().splitlines()
           if line.startswith("file\trcheevos\t"))
with open(archive, "rb") as source:
    assert hashlib.sha256(source.read()).hexdigest() == pin, "rcheevos source pin differs"


def prepare(at):
    with tarfile.open(archive, "r:gz") as source:
        for member in source.getmembers():
            parts = member.name.split("/")
            if len(parts) == 3 and parts[1] == "include" and parts[2].endswith(".h") and member.isfile():
                (at / parts[2]).write_bytes(source.extractfile(member).read())


CASES = {"achievements-home": ("achievements/screen.c", """
    static const int counts[]={2,3,4,5};
    int state=0;
    for(int variant=0;variant<2;variant++)
        for(int mode=0;mode<4;mode++){
            memset(&me,0,sizeof me);
            me.on=(mode&2)!=0; me.account=(mode&1)!=0;
            if(me.on){
                if(variant)snprintf(me.user,sizeof me.user,"%s","Original Example Player With An Extra Long Fictional Display");
                else strcpy(me.user,"Example Player");
                strcpy(me.score,variant?"123456789012345":"120");
            }
            me.waiting=variant?123456:0; game_count=variant?123456:0;
            for(int row=0;row<counts[mode];row++){
                struct kit_list list={.label=home_label,.value=home_value,.y=160,.selected=row};
                screen_text_frame("ordinary achievements home");
                home_picture(&list);
                if(list.count!=counts[mode])return 1;
                screen_text_report("achievements-home",state++);
            }
        }
    """,28)}

# Preserve the original 720-wide pixels: only its existing German, Spanish
# and French long waiting-value label cuts are carried forward.
DEFAULT_CUTS = {("achievements-home", 720, lang, state): (0,0,0,0,1)
                for lang in ("de", "es", "fr")
                for state in (16,17,18,23,24,25,26,27)}
count, findings = audit(CASES, lambda n,w,l,s: DEFAULT_CUTS.get((n,w,l,s),(0,0,0,0,0)), prepare)
assert count == 560 and findings == DEFAULT_CUTS
print("PASS 560 ordinary Achievements home displays; no narrow findings, 24 unchanged default cuts")
