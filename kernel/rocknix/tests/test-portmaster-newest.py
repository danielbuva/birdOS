#!/usr/bin/env python3
"""The release's question whether the pinned PortMaster is still the newest: it
answers and never fails."""
import json
import pathlib
import runpy
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
check = runpy.run_path(ROOT / "tools/system/portmaster-newest.py")
pinned = next(line.split("\t")[1] for line in check["MANIFEST"].read_text().splitlines()
              if line.startswith("revision\t"))
with tempfile.TemporaryDirectory() as tmp:
    answer = pathlib.Path(tmp) / "version.json"
    for version, said in ((pinned, "is the newest"), ("2099.01.01-0000", "is out and birdOS still ships")):
        answer.write_text(json.dumps({"beta": {"version": version}}))
        assert said in check["message"](answer.as_uri())
    for broken in ("", "[]", "{}", '{"beta": {"version": 7}}'):
        answer.write_text(broken)
        assert "could not be checked" in check["message"](answer.as_uri()), broken
    assert "could not be checked" in check["message"](answer.as_uri() + ".gone")
assert 'python3 -B "$here/portmaster-newest.py"' in (ROOT / "tools/system/release.sh").read_text()
print("ok: PortMaster's newest")
