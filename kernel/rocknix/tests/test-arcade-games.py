#!/usr/bin/env python3
"""arcade-games.py finds the games that a newer arcade core would stop."""
from pathlib import Path
import subprocess
import sys
import tempfile

TOOL = Path(__file__).resolve().parents[3] / "tools/system/arcade-games.py"


def listed(**games):
    rows = []
    for name, (under, files) in games.items():
        roms = "".join(f'<rom name="{n}" size="1" {f}/>' for n, f in files.items())
        rows.append(f'<game name="{name}"{f" romof={chr(34)}{under}{chr(34)}" if under else ""}>'
                    f"<description>The {name}</description>{roms}</game>")
    return "<?xml version='1.0'?><datafile>" + "".join(rows) + "</datafile>"


crc = 'crc="{}"'.format
with tempfile.TemporaryDirectory() as temp:
    old, new = Path(temp, "old"), Path(temp, "new")

    def compare(before, after):
        old.write_text(before)
        new.write_text(after)
        done = subprocess.run([sys.executable, "-B", TOOL, old, new], capture_output=True, text=True)
        return done.returncode, [line.split("\t")[0] for line in done.stdout.splitlines()], done.stdout

    base = dict(bios=(None, {"b": crc("0000000b")}), parent=("bios", {"p": crc("AA"), "s": crc("55")}),
                clone=("parent", {"c": crc("cc")}))
    assert compare(listed(**base), listed(**base)) == (0, [], "")
    # Another name, a file that the parent or the BIOS has, a chip nobody has read, and a new game are no loss.
    kind = dict(base, parent=("bios", {"renamed": crc("000000aa")}), new=(None, {"n": crc("1")}),
                clone=("parent", {"c": crc("CC"), "s": crc("55"), "b": crc("b"), "x": 'status="nodump"'}))
    assert compare(listed(**base), listed(**kind))[:2] == (0, [])
    # A better dump, and a game that is gone.
    worse = dict(bios=base["bios"], clone=("parent", {"c": crc("cd"), "d": crc("dd")}))
    status, names, text = compare(listed(**base), listed(**worse))
    assert (status, names) == (1, ["clone", "parent"]), text
    assert "The clone\tasks for c, d\n" in text and "The parent\tno longer in the core\n" in text, text
    assert compare(listed(**base), "<datafile/>")[0] == 1
    assert compare(listed(**base).removesuffix("</datafile>"), listed(**base))[:2] == (1, [])  # Half a list.
print("PASS games that a newer arcade core stops are named")
