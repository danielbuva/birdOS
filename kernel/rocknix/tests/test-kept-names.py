#!/usr/bin/env python3
"""A name that cards may have written down stays, or its line says what carries it.

A card keeps names of ours in its own files: roots in home-tiles, values of a
setting, hidden rows and parts in choices.txt, cores in play-choices. When a
build no longer knows one, that choice is silently gone after the update. What
people read (the label) can change freely; these names can't.

test-kept-names.py --update adds new names. It never takes one away."""
import importlib.util
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
TABLE = ROOT / "launcher/kept-names.tsv"


def current():
    spec = importlib.util.spec_from_file_location("menu", ROOT / "generate-launcher-menu.py")
    menu = sys.modules["menu"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(menu)
    home, settings, _ = menu.parse(menu.SOURCE.read_text())
    names = {("root", node.id) for node in home.children}
    names |= {("row", node.id.replace(".", "-")) for node in menu.live(home, settings) if "." in node.id}
    names |= {("setting", f"{s.name} {value}") for s in settings.values() if s.store == "word"
              for _, value, _ in s.choices if value}
    names |= {("part", line.split("\t")[0]) for line in (ROOT / "tools/system/parts.tsv").read_text().splitlines()
              if line and not line.startswith("#")}
    script = (ROOT / "kernel/rocknix/stock-root/run-content.sh").read_text()
    body = re.search(r"\nother_cores\(\).*?\n}\n", script, re.S)[0]
    names |= {("core", core) for line in re.findall(r"\becho '?([a-z0-9_ ]+)", body) for core in line.split()}
    return names


def gone(text, now):
    """Names the table holds, this source lacks, and no line explains."""
    rows = [line.split("\t") for line in text.splitlines() if line and not line.startswith("#")]
    assert all(len(row) in (2, 3) for row in rows), "kept-names.tsv: kind, name and, once gone, what carries it"
    table = {tuple(row[:2]): (row[2:] or [""])[0].strip() for row in rows}
    assert len(table) == len(rows), "a name twice"
    back = sorted(name for name, why in table.items() if why and name in now)
    assert not back, f"in use again, so its line must not say it is gone: {back}"
    return table, sorted(name for name, why in table.items() if not why and name not in now)


now = current()
for kind, least in {"root": 11, "row": 50, "setting": 30, "part": 20, "core": 4}.items():
    assert sum(k == kind for k, _ in now) >= least, f"this test no longer finds the names of kind {kind}"
text = TABLE.read_text()
table, lost = gone(text, now)

if sys.argv[1:] == ["--update"]:
    comments = [line for line in text.splitlines() if line.startswith("#")]
    rows = sorted({**dict.fromkeys(now, ""), **table}.items())
    TABLE.write_text("\n".join(comments + ["\t".join([*name, why]).rstrip("\t") for name, why in rows]) + "\n")
    raise SystemExit

assert not lost, (f"names that cards may hold are gone: {lost}. Keep the name and change only its label, or add a third "
                  "column in launcher/kept-names.tsv that says what carries an old card over (docs/ONE_BUILD_UPDATE.md)")
new = sorted(now - table.keys())
assert not new, f"new names, run this test with --update: {new}"

# It notices a rename, and a line that explains one settles it.
assert gone(text, now - {("root", "listen")})[1] == [("root", "listen")]
told = text.replace("root\tlisten\n", "root\tlisten\tread_home_tiles takes it for music\n")
assert told != text and gone(told, now - {("root", "listen")})[1] == []
try:
    gone(told, now)
except AssertionError:
    pass
else:
    raise SystemExit("a line for a name still in use went through")
print(f"PASS {len(table)} names that cards may hold are all known to this build")
