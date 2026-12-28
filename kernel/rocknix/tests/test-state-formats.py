#!/usr/bin/env python3
"""A core with other sources needs a decision about its older save states.

test-state-formats.py --update records the reviewed inputs again."""
import hashlib
from pathlib import Path
import re
import sys

SYSTEM = Path(__file__).resolve().parents[3] / "tools/system"
TABLE = SYSTEM / "state-formats.tsv"


def inputs(core, patches):
    """The pinned sources and our own patches. Compiler flags are not covered."""
    lines = [x for x in (SYSTEM / "cores.lock").read_text().splitlines() if x.split()[1] == core]
    assert lines, core
    h = hashlib.sha256("\n".join(sorted(lines)).encode())
    for name in patches:
        h.update((SYSTEM / name).read_bytes())
    return h.hexdigest()


text = TABLE.read_text()
rows, used, stale = [], set(), []
for line in text.splitlines():
    if line.startswith("#"):
        rows.append(line)
        continue
    core, number, patches, digest = line.split("\t")
    names = [] if patches == "-" else patches.split(",")
    used.update(names)
    assert re.fullmatch("[1-9][0-9]*", number)
    now = inputs(core, names)
    if now != digest:
        stale.append(core)
    rows.append("\t".join((core, number, patches, now)))
if sys.argv[1:] == ["--update"]:
    TABLE.write_text("\n".join(rows) + "\n")
    print("updated:", " ".join(stale) or "nothing")
    raise SystemExit
assert not stale, (f"sources changed for {' '.join(stale)}. Check that the new core loads or refuses states "
                   "from the old one, and the old core states from the new one. If either can misread them, "
                   "raise the number here and in run-content.sh. Then run this test with --update.")
listed = {x.split("\t")[0] for x in rows if not x.startswith("#")}
built = {x.split()[1] for x in (SYSTEM / "cores.lock").read_text().splitlines()}
assert listed == built, listed ^ built
build_recipe = (SYSTEM / "cores.sh").read_text()
assert 'cores_prepare_source /inputs /recipe "$work" "$core" "$arch"' in build_recipe
recipe = (SYSTEM / "cores.sh").read_text()
patched = set(re.findall(r"\$recipe/([a-z0-9-]+\.patch)", recipe))
patched |= {f"{c}-battery.patch" for c in ("pokemini", "handy")} | {f"{c}-state.patch" for c in ("stella", "fuse", "gearsystem")}
patched |= {f"{name}.patch" for name in re.findall(r"^ +light ([a-z0-9-]+)(?: ;;)?$", recipe, re.M)}
saturn = re.search(r'^saturn_changes="([^"]*)"$', recipe, re.M)
patched |= {f"saturn-{name}.patch" for name in saturn[1].replace("\\\n", " ").split()}
assert used == patched, used ^ patched
print("PASS every core's state format was reviewed for its current sources")
