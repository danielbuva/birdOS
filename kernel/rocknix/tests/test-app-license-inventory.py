#!/usr/bin/env python3
"""CJ: external, ordinary declaration coverage of the app license inventory."""
from pathlib import Path
import importlib.util
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
path = ROOT / "tools/apps/license-inventory.py"
spec = importlib.util.spec_from_file_location("app_license_inventory", path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

def main():
    report = mod.inventory()
    listing = {}
    for line in (ROOT / "tools/apps/list.tsv").read_text().splitlines():
        if line and not line.startswith("#"):
            state, app, *_ = line.split("\t")
            assert app not in listing
            listing[app] = state
    listing["guide"] = "embedded"
    assert {r["app"]: r["state"] for r in report["apps"]} == listing
    assert len(report["apps"]) == len(listing)
    assert report["can_publish"] is False
    assert len(report["revision"]) == 40
    assert all(r["source"].startswith("https://") and r["license"] and r["notice_paths"]
               and not r["notice_text_verified"] for r in report["apps"])
    for row in report["apps"]:
        assert len({r["name"] for r in row["upstream"]}) == len(row["upstream"])
        for src in row["upstream"]:
            assert src["url"].startswith("https://") and src["version"]
            assert len(src["pin"]) == (40 if src["kind"] == "git" else 64)
            if src["notice"]:
                assert src["status"] == "notice-declared"
                assert src["notice"]["file"] in row["notice_paths"], (row["app"], src)
            else:
                assert src["status"] == "needs-review"
                assert any(g["app"] == row["app"] and g["component"] == src["name"]
                           for g in report["gaps"])
        for dl in row["extra_downloads"]:
            assert len(dl["sha256"]) == 64 and dl["license"] is None and dl["notice"] is None
            assert any(g["app"] == row["app"] and g["component"] == dl["file"]
                       for g in report["gaps"])
    # Strict mode follows live declaration gaps rather than fixing a
    # historic count or requiring that a resolved gap remain forever.
    result = subprocess.run([sys.executable, "-B", str(path), "--check"],
                            capture_output=True, text=True, check=False)
    import json
    assert result.returncode == int(bool(report["gaps"]))
    assert json.loads(result.stdout) == json.loads(json.dumps(report))
    print("PASS", len(report["apps"]), "app declarations;",
          sum(len(r["upstream"]) for r in report["apps"]), "upstream pins;",
          sum(len(r["extra_downloads"]) for r in report["apps"]), "separate downloads;",
          len(report["gaps"]), "explicit unresolved items (no built notice verification)")

if __name__ == "__main__":
    main()
