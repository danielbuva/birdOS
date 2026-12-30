#!/usr/bin/env python3
"""K10: validate the source review's square-pixel reference table, not a renderer."""
import ast
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
tree = ast.parse((ROOT / "generate-launcher-catalog.py").read_text())
systems, = [n.value for n in tree.body if isinstance(n, ast.Assign)
            and any(isinstance(x, ast.Name) and x.id == "SYSTEMS" for x in n.targets)]
expected = {n.args[0].value for n in systems.elts}
seen, fixed, unknown = set(), 0, set()
for line in (ROOT / "docs/SQUARE_GAME_FIT.md").read_text().splitlines():
    if not line.startswith("| `"):
        continue
    name, mode, source, scale, output, shape = (v.strip() for v in line.strip("|").split("|"))
    folder = name.strip("`")
    assert folder in expected and shape
    seen.add(folder)
    if source == "—":
        assert scale == output == "—" and mode == "runtime / unverified"
        unknown.add(folder)
        continue
    w, h = map(int, source.split("×"))
    k = int(scale)
    ow, oh = map(int, output.split("×"))
    assert w>0 and h>0 and k>0
    assert ow==w*k and oh==h*k and ow<=720 and oh<=720
    assert (k+1)*w>720 or (k+1)*h>720
    left, top = (720-ow)//2, (720-oh)//2
    assert left>=0 and top>=0 and abs(left-(720-ow-left))<=1 and abs(top-(720-oh-top))<=1
    assert min(720//h, 720//w)==k
    fixed += 1
assert seen==expected,(expected-seen,seen-expected)
assert fixed>0 and unknown
print(f"{len(seen)} catalogue folders, {fixed} numeric mode examples exact, {len(unknown)} unresolved/runtime folders")
