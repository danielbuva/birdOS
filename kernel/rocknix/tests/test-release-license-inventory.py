#!/usr/bin/env python3
"""Scope and fail-closed tests for the exact-source review inventory."""
import csv
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
RECIPE = ROOT/"tools/system"
sys.path.insert(0, str(RECIPE))
TOOL = RECIPE/"release-license-inventory.py"
ns = runpy.run_path(str(TOOL))

def records(lock):
    return [line.split() for line in lock.read_text().splitlines()
            if line.strip() and not line.lstrip().startswith("#")]

expected = {}
for lock in (RECIPE/"sources", RECIPE/"armhf.sources", RECIPE/"boot.sources",
             RECIPE/"providers.sources", RECIPE/"reader.sources", RECIPE/"ports.sha256"):
    prefix = {"boot.sources": "boot/", "providers.sources": "providers/",
              "reader.sources": "providers/", "ports.sha256": "ports/"}.get(lock.name, "")
    for sha, filename, *_ in records(lock):
        expected[prefix+filename] = sha
for sha, owner, _, slot, *_ in records(RECIPE/"cores.lock"):
    suffix = "" if slot == "." else "-"+slot.rsplit("/", 1)[-1]
    expected[f"core/{owner}{suffix}.tgz"] = sha

audit = ns["audit"]
report = audit()
assert {r["file"]:r["sha256"] for r in report["locked_inputs"]} == expected
assert report["can_publish"] is False

# The port review is a recipe-level record, not proof of the selected image.
port_review = json.loads((RECIPE/"port-source-review.json").read_text())
assert set(port_review) == {key for key in expected if key.startswith("ports/")}
buildroot = expected["buildroot.tar.xz"]
port_rows = [r for r in audit(port_review)["locked_inputs"] if r["file"] in port_review]
for row in port_rows:
    assert row["status"] == "review-recorded"
    assert row["origin"] == "https://sources.buildroot.net/" + row["file"].removeprefix("ports/")
    assert any(item.startswith(f"buildroot-{buildroot}:package/") for item in row["evidence"])
    assert any(", sha256:" in item for item in row["evidence"])
    assert all(p.startswith(f"buildroot-{buildroot}:package/") for p in row["patches"])
reviews = [RECIPE/name for name in ("port-source-review.json", "firmware-source-review.json",
                                   "media-source-review.json", "frontend-source-review.json",
                                   "core-source-review.json")]
merged = ns["load_reviews"](reviews)
rows = {r["file"]: r for r in audit(merged)["locked_inputs"]}
for key in ("rtl8761b_config.bin", "rtl8821cs_fw.bin", "rtw8821c_fw.bin", "LICENCE.rtlwifi_firmware.txt"):
    assert rows["boot/"+key]["restriction"] == "redistribution-limited"
    assert rows["boot/"+key]["patches"] == []
assert rows["boot/regdb.tar.xz"]["license"] == "ISC"
assert rows["fdk-aac.tgz"]["restriction"] == "redistribution-limited"
assert rows["libldac.tgz"]["restriction"] == "redistribution-unconfirmed"
assert rows["mpv.tgz"]["patches"][0] == "tools/system/bird-mpv.patch"
assert rows["mpv.tgz"]["license"].startswith("GPL-2.0-or-later")
assert rows["source.tgz"]["license"].startswith("GPL-3.0-or-later")
assert any("0004-drm-resolution.patch (DRM substitution" in p for p in rows["source.tgz"]["patches"])
assert rows["overlays.tgz"]["restriction"] == "unknown"
assert rows["patches.tgz"]["status"] == "needs-owner-review"
assert rows["core/genesis_plus_gx.tgz"]["restriction"] == "non-commercial"
for arcade in ("core/fbneo.tgz", "core/mame2003_plus.tgz"):
    assert rows[arcade]["restriction"] == "non-commercial"
assert rows["core/fbneo.tgz"]["patches"] == [
    "tools/system/cores.sh: drop -static-libstdc++ from src/burner/libretro/Makefile"]
assert rows["core/mame2003_plus.tgz"]["patches"] == []
assert rows["core/handy.tgz"]["restriction"] == "unknown"
assert rows["core/beetle_ngp.tgz"]["patches"] == ["tools/system/ngp-flash.patch", "tools/system/ngp-lineage.patch"]
try:
    ns["load_reviews"]([reviews[0], reviews[0]])
except ValueError:
    pass
else:
    raise AssertionError("accepted overlapping evidence reviews")

drastic = next(r for r in report["locked_inputs"] if r["file"] == "providers/drastic.tar.gz")
assert drastic["credit"] == "Exophase, author of DraStic"
assert drastic["restriction"] == "redistribution-unconfirmed"
assert drastic["status"] == "needs-owner-review"

item = next(r for r in report["locked_inputs"] if r["file"] != "providers/drastic.tar.gz")
review = {"sha256": item["sha256"], "license": "test-only license", "restriction": "unknown",
          "patches": [], "evidence": ["test-only exact source notice"]}
assert next(r for r in audit({item["file"]: review})["locked_inputs"]
            if r["file"] == item["file"])["status"] == "review-recorded"
for entries in ({"nonexistent-source": review}, {item["file"]: dict(review, sha256="0"*64)}):
    try:
        audit(entries)
    except ValueError:
        pass
    else:
        raise AssertionError("accepted missing or stale review identity")

with tempfile.TemporaryDirectory() as tmp:
    manifest = Path(tmp)/"manifest.csv"
    with manifest.open("w", newline="") as out:
        csv.writer(out).writerows([
            ["PACKAGE", "VERSION", "LICENSE", "LICENSE FILES", "SOURCE ARCHIVE", "SOURCE SITE"],
            ["fixture", "1", "fixture notice", "COPYING", "fixture.tgz", "https://example.invalid"],
            ["local", "1", "", "", "", "/private/not-for-export"],
        ])
    proc = subprocess.run([sys.executable, str(TOOL), "--legal-info", str(manifest), "--check-reviewed"],
                          text=True, capture_output=True)
    assert proc.returncode == 1 and "/private/" not in proc.stdout, proc.stderr
    data = json.loads(proc.stdout)
    assert len(data["buildroot_declared_packages"]) == 2
    assert data["buildroot_declared_packages"][0]["license"] == "fixture notice"
    assert data["buildroot_declared_packages"][1]["source_site"] is None
print("PASS exact lock coverage, stale and missing review, DraStic credit and Buildroot import")
