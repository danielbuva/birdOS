#!/usr/bin/env python3
"""Ordinary direct UI source wording review; not a translation quality gate."""
from pathlib import Path
import runpy
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
tool = runpy.run_path(str(ROOT/"tools/wording-audit.py"))
literals = tool["literals"]
# Original positive snippets: direct text, adjacent C strings, multiple
# arguments, nested ordinary arithmetic and escaped quotes. Dynamic text and
# comments are intentionally outside the scope of the literal inventory.
sample = '''// kit_help("COMMENT");
kit_help("A OPEN " " B BACK");
kit_message("GUIDE", "Choose a \\"page\\".");
kit_text_center(height / (2 + extra), 2, KIT_QUIET, "No channels here");
kit_help(dynamic_text);
kit_confirm("REMOVE?", label, "REMOVE", "KEEP");
'''
assert list(literals(sample)) == [
    (2, "kit_help", 0, "A OPEN  B BACK"),
    (3, "kit_message", 0, "GUIDE"),
    (3, "kit_message", 1, 'Choose a "page".'),
    (4, "kit_text_center", 3, "No channels here"),
    (6, "kit_confirm", 0, "REMOVE?"),
    (6, "kit_confirm", 2, "REMOVE"),
    (6, "kit_confirm", 3, "KEEP"),
]

report = tool["audit"](ROOT)
assert report == tool["audit"](ROOT)
assert report["distinct_direct_keys"] > 0
assert report["apps"]["tv"] > 0
assert len(report["languages"]) == 9
for language, row in report["languages"].items():
    keys = [key["english"] for key in row["missing"]]
    assert keys == sorted(set(keys))
    assert all(x["locations"] for x in row["missing"])
    assert all(x["columns"] > 51 for x in row["help_width_candidates"])
    assert all(x["locations"] and x["menu"] for x in row["different_short_menu_labels"])
    assert all(v <= report["apps"][app] for app, v in row["missing_by_app"].items())
# Exact English policy pairs are source-rooted. The audit keeps context
# exceptions and reports rather than rewrites source strings.
assert tool["obsolete_terms"](ROOT)["NEXT SONG"] == "NEXT TRACK"
print("PASS ordinary literal extraction, nine-language deterministic review, policy terms, per-app totals")
print(f"{report['distinct_direct_keys']} direct UI keys; findings available via tools/wording-audit.py --json")

# The machine-readable stream includes non-ASCII catalog text. A host's
# default stdout encoding must not change its bytes.
streams = [subprocess.check_output(
    [sys.executable, "-B", ROOT / "tools/wording-audit.py", "--json"],
    env={**os.environ, "LC_ALL": "C", "PYTHONUTF8": mode,
         "PYTHONCOERCECLOCALE": "0"}, timeout=30) for mode in ("0", "1")]
assert streams[0] == streams[1]
assert json.loads(streams[0].decode("utf-8")) == report
print(f"PASS locale-independent UTF-8 wording JSON: {len(streams[0])} bytes")
