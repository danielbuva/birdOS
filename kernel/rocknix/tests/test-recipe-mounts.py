#!/usr/bin/env python3
"""The recipes run in a container that sees only what build.sh hands it. A file they name
below /kit, /phone, /import or /recipe has to be there, or the build stops an hour in."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT/"tools/system"
build = (SYSTEM/"build.sh").read_text()
build = re.sub(r'for name in ([\w. -]+); do\n(.*?)\n\s*done', lambda m: "\n".join(
    m[2].replace("$name", name) for name in m[1].split()), build, flags=re.S)
mounts = {there: ROOT/here.strip("/") for here, there in re.findall(r'"\$repo/([^":]+):(/[^":]+):ro"', build)}
mounts["/recipe"] = SYSTEM
assert "/kit/apps/kit" in mounts and "/import/relocate.py" in mounts, sorted(mounts)

seen = 0
for recipe in ("console.sh", "alone.sh", "image.sh"):
    for name in sorted(set(re.findall(r"(?<![\w./$}])-?I?(/(?:kit|phone|import|recipe)/[\w./-]+)", (SYSTEM/recipe).read_text()))):
        found = [mounts[at]/name[len(at):].strip("/") for at in mounts if name == at or name.startswith(at+"/")]
        assert any(p.exists() for p in found), f"{recipe} uses {name}, which build.sh doesn't mount"
        seen += 1
assert seen > 40, seen

# Every start reads and hashes all of bird/ (docs/BIRD_PACK.md). What only a background job
# uses goes into SYSTEM.
assert "bird-patch.py" not in (SYSTEM/"card.py").read_text()
print("recipe mounts: PASS")
