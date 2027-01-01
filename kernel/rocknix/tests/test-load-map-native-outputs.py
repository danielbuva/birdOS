#!/usr/bin/env python3
"""AE2: literal native composition outputs have exact ownership, source only."""
from pathlib import Path
import re
import runpy

ROOT=Path(__file__).resolve().parents[3]
SYSTEM=ROOT/"tools/system"
lm=runpy.run_path(str(SYSTEM/"load-map.py"))
known=lm["rules"]()
outputs=set()
for line in (SYSTEM/"console.sh").read_text().splitlines():
    if line.lstrip().startswith("#"):
        continue
    outputs.update(re.findall(r"(?:^|\s)(?:-o\s+|[^\s]*/build\.sh\s+)(usr/bin/bird-[a-z0-9-]+)(?=\s|$)",line))
    if line.lstrip().startswith("install "):
        outputs.update(re.findall(r"\s(usr/bin/bird-[a-z0-9-]+)\s*$",line))
assert len(outputs)>=26, "native literal recipe coverage unexpectedly shrank"
recipe=(SYSTEM/"console.sh").read_text()
assert re.search(r"/kit/apps/guide/page\.sh\s+usr/share/bird/guide\s+",recipe)
assert '-o "$out/bird-page"' in (ROOT/"apps/guide/page.sh").read_text()
assert re.search(r"install\s+[^\n]*usr/share/bird/guide/get\.py$",recipe,re.M)
outputs.update(("usr/share/bird/guide/bird-page","usr/share/bird/guide/get.py"))
missing=[]
for path in sorted(outputs):
    owner=lm["claim"](path,known)
    if owner is None or owner.verdict!="ours" or path not in owner.paths:
        missing.append(path)
assert not missing, ("unmapped literal native recipe outputs",missing)
packages=lm["coverage"](known)
doc=lm["DOC"].read_text()
assert lm["document"](doc,lm["render"](known,lm["sizes"](known)))==doc
print(f"PASS {len(outputs)} literal native and guide outputs; exact ownership; {packages} selected packages")
