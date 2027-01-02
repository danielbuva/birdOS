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
             RECIPE/"providers.sources", RECIPE/"reader.sources", RECIPE/"dsperate.sources", RECIPE/"ports.sha256"):
    prefix = {"boot.sources": "boot/", "providers.sources": "providers/",
              "reader.sources": "providers/", "dsperate.sources": "providers/", "ports.sha256": "ports/"}.get(lock.name, "")
    for sha, filename, *_ in records(lock):
        expected[prefix+filename] = sha
for sha, owner, _, slot, *_ in records(RECIPE/"cores.lock"):
    suffix = "" if slot == "." else "-"+slot.rsplit("/", 1)[-1]
    expected[f"core/{owner}{suffix}.tgz"] = sha

audit = ns["audit"]
report = audit()
assert {r["file"]:r["sha256"] for r in report["locked_inputs"]} == expected
assert report["can_publish"] is False
experimental, = report["conditional_inputs"]
assert experimental["file"] not in expected
assert experimental["status"] == "needs-owner-review"
assert experimental["license"] == "GPL-2.0-or-later"
assert experimental["sha256"] == "3698da9aad40c26c10f6aa31f8366158914e0a351d31f1084c6b8032147f4616"
assert "deep sleep" in experimental["applies_if"]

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
                                   "core-source-review.json", "psp-source-review.json",
                                   "alpha-additional-source-review.json", "core-next-source-review.json",
                                   "kernel-source-review.json", "reader-next-source-review.json",
                                   "reader-system-source-review.json", "provider-next-source-review.json",
                                   "reader-final-source-review.json", "final-asset-source-review.json")]
merged = ns["load_reviews"](reviews)
psp = json.loads((RECIPE/"psp-source-review.json").read_text())
assert set(psp) == {key for key in expected if key.startswith("providers/ppsspp-")}
ppsspp = psp["providers/ppsspp-2.0.2.tar.xz"]
assert ppsspp["restriction"] == "unknown"  # the terms of aemu_postoffice's client code
additional = json.loads((RECIPE/"alpha-additional-source-review.json").read_text())
assert len(additional) == 34
assert additional["providers/box64.tgz"]["restriction"] == "unknown"
assert additional["providers/box86.tgz"]["restriction"] == "unknown"
assert additional["providers/PortMaster.zip"]["restriction"] == "unknown"
assert additional["providers/crengine.tgz"]["restriction"] == "unknown"
assert len(additional["boot/musl-1.2.6.tar.gz"]["patches"]) == 7
# Compare the ordered patch list with the actual PSP recipe. The final
# inventory entry records edits and headers copied beside those patches.
recipe = (RECIPE/"providers.sh").read_text().split("    cd ppsspp\n", 1)[1].split("\n)", 1)[0]
psp_patches = [line.strip().removeprefix("git apply ").strip('"')
               .replace("/recipe/", "tools/system/").replace("$CHEEVOS/", "apps/achievements/")
               for line in recipe.splitlines() if line.strip().startswith("git apply ")]
assert len(psp_patches) == 12
assert ppsspp["patches"][:-1] == psp_patches
assert ppsspp["patches"][-1].startswith("tools/system/providers.sh:")
rows = {r["file"]: r for r in audit(merged)["locked_inputs"]}
final_assets = json.loads((RECIPE/"final-asset-source-review.json").read_text())
assert set(final_assets) == {"providers/reader-mupdf.tar", "providers/koreader.zip"}
assert rows["providers/koreader.zip"]["restriction"] == "unknown"
assert rows["assets.tgz"]["restriction"] == "non-commercial"
reader_final = json.loads((RECIPE/"reader-final-source-review.json").read_text())
assert len(reader_final) == 3
assert rows["providers/reader-djvulibre.tar"]["restriction"] == "redistribution-limited"
provider_next = json.loads((RECIPE/"provider-next-source-review.json").read_text())
assert len(provider_next) == 5
assert all(rows[key]["status"] == "review-recorded" for key in provider_next)
for key in ("hiscore.dat", "providers/compat.tar.gz", "providers/koreader-fonts.tgz"):
    assert rows[key]["restriction"] == "unknown"
reader_system = json.loads((RECIPE/"reader-system-source-review.json").read_text())
assert len(reader_system) == 9
assert all(rows[k]["status"] == "review-recorded" for k in reader_system)
assert rows["providers/reader-libressl.tar"]["restriction"] == "redistribution-limited"
assert rows["providers/reader-glib.tar"]["restriction"] == "redistribution-limited"
assert any("normal patch replay with fuzz" in p for p in rows["providers/reader-glib.tar"]["patches"])
assert rows["providers/reader-sqlite.tar"]["license"].startswith("Public domain")
assert any("remove turbo/ca-certificates.crt" in p for p in rows["providers/reader-turbo.tar"]["patches"])
reader_next = json.loads((RECIPE/"reader-next-source-review.json").read_text())
assert len(reader_next) == 13
assert all(rows[k]["status"] == "review-recorded" for k in reader_next)
assert rows["providers/reader-libk2pdfopt.tar"]["restriction"] == "unknown"
assert rows["providers/reader-lua-rapidjson.tar"]["restriction"] == "redistribution-limited"
assert "iOS" in rows["providers/reader-lua-htmlparser.tar"]["license"]
assert len(rows["providers/reader-luasocket.tar"]["patches"]) == 5  # overlay and four patches
assert any("3dffb8313ea8afca8900dec6a913811c31c9df10c7ee44188d5afef649402d07" in item
           for item in rows["providers/reader-spore.rock"]["evidence"])
for key in ("rtl8761b_config.bin", "rtl8821cs_fw.bin", "rtw8821c_fw.bin", "LICENCE.rtlwifi_firmware.txt"):
    assert rows["boot/"+key]["restriction"] == "redistribution-limited"
    assert rows["boot/"+key]["patches"] == []
assert rows["boot/regdb.tar.xz"]["license"] == "ISC"
assert rows["boot/linux.tar.xz"]["license"].startswith("GPL-2.0-only WITH Linux-syscall-note")
assert sum(p.startswith("patches.tgz:projects/ROCKNIX/") for p in rows["boot/linux.tar.xz"]["patches"]) == 23
assert "tools/system/h700-reclock.patch" in " ".join(rows["boot/linux.tar.xz"]["patches"])
assert rows["boot/uboot.tgz"]["license"].startswith("GPL-2.0")
assert "kernel/uboot-fast/optional/0105-headroom.patch (lz4_wrapper.c portion only)" in rows["boot/uboot.tgz"]["patches"]
assert rows["fdk-aac.tgz"]["restriction"] == "redistribution-limited"
assert rows["libldac.tgz"]["restriction"] == "redistribution-unconfirmed"
assert rows["mpv.tgz"]["patches"][0] == "tools/system/bird-mpv.patch"
assert rows["mpv.tgz"]["license"].startswith("GPL-2.0-or-later")
assert rows["source.tgz"]["license"].startswith("GPL-3.0-or-later")
assert any("0004-drm-resolution.patch (DRM substitution" in p for p in rows["source.tgz"]["patches"])
assert rows["overlays.tgz"]["restriction"] == "unknown"
assert rows["patches.tgz"]["status"] == "review-recorded"
assert rows["patches.tgz"]["restriction"] != "none-recorded"
assert rows["box86.tgz"]["sha256"] == rows["providers/box86.tgz"]["sha256"]
assert rows["core/genesis_plus_gx.tgz"]["restriction"] == "non-commercial"
assert rows["core/snes9x.tgz"]["restriction"] == "non-commercial"
assert rows["core/picodrive.tgz"]["restriction"] == "non-commercial"
assert rows["core/fmsx.tgz"]["restriction"] == "redistribution-unconfirmed"
assert rows["core/gearcoleco.tgz"]["license"].startswith("GPL-3.0-or-later")
assert rows["core/gearsystem.tgz"]["license"].startswith("GPL-3.0-or-later")
assert rows["core/picodrive-libpicofe.tgz"]["restriction"] == "unknown"
tic80 = {key for key in expected if key.startswith("core/tic80")}
assert len(tic80) == 14
assert all(rows[key]["status"] == "review-recorded" for key in tic80)
assert rows["core/tic80.tgz"]["restriction"] == "unknown"  # generated Fennel source
assert rows["core/tic80-blip-buf.tgz"]["license"].startswith("LGPL-2.1-or-later")
assert rows["core/tic80-blip-buf.tgz"]["restriction"] == "redistribution-limited"
assert any("lpeg.html" in item for item in rows["core/tic80-lpeg.tgz"]["evidence"])
assert rows["core/mgba.tgz"]["license"].startswith("MPL-2.0")
assert len(rows["core/pcsx_rearmed.tgz"]["patches"]) == 6
assert rows["core/nestopia.tgz"]["license"].startswith("GPL-2.0-or-later")
for arcade in ("core/fbneo.tgz", "core/mame2003_plus.tgz"):
    assert rows[arcade]["restriction"] == "non-commercial"
assert rows["core/fbneo.tgz"]["patches"] == [
    "tools/system/cores.sh: drop -static-libstdc++ from src/burner/libretro/Makefile",
    "tools/system/fbneo-names.py: add a number for each name to src/dep/generated/driverlist.h",
    "tools/system/fbneo-cv1k.patch",
    "tools/system/fbneo-pan.patch",
    "tools/system/fbneo-sh2.patch",
    "tools/system/fbneo-start.patch",
    "tools/system/fbneo-vram.patch",
    "tools/system/fbneo-z80.patch"]
assert rows["core/mame2003_plus.tgz"]["patches"] == ["tools/system/mame-start.patch"]
assert rows["core/handy.tgz"]["restriction"] == "unknown"
assert rows["core/beetle_ngp.tgz"]["patches"] == ["tools/system/ngp-flash.patch", "tools/system/ngp-lineage.patch"]
try:
    ns["load_reviews"]([reviews[0], reviews[0]])
except ValueError:
    pass
else:
    raise AssertionError("accepted overlapping evidence reviews")


item = next(r for r in report["locked_inputs"] if r["file"])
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
