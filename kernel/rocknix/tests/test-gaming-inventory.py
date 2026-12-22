"""Exercise inventory generation and readelf against small disposable fixtures."""
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / "tools/system"
sys.path.insert(0, str(TOOLS))
ns = runpy.run_path(str(TOOLS / "gaming-inventory.py"))
inputs = ns["inputs"]
locks, groups, owners = inputs.locks()
license_cores = (set(owners) | {"desmume", "gpsp"}) - {"fake08"}
with tempfile.TemporaryDirectory() as td:
    tmp = Path(td).resolve()
    archive = tmp / "info.tgz"
    with tarfile.open(archive, "w:gz") as out:
        for name in sorted(license_cores):
            data = b'license = "Fixture"\n'
            mem = tarfile.TarInfo(f"fixture/{ns['metadata_name'](name)}_libretro.info")
            mem.size = len(data)
            out.addfile(mem, io.BytesIO(data))
    with patch.object(inputs, "digest", return_value=locks["info.tgz"]["sha256"]):
        data = ns["inventory"](archive)
    rows = {r["id"]: r for r in data["rows"]}
    cores = [r for r in rows.values() if r["kind"] == "libretro core"]
    assert len(cores) == len(owners) + 3
    assert {r["id"] for r in cores if r["abi"] == inputs.ABI32} == {
        "gpsp", "desmume", "pcsx_rearmed32"
    }
    assert rows["pcsx_rearmed"]["source"] == rows["pcsx_rearmed32"]["source"]
    assert rows["beetle_pce_fast"]["license"]["file"].endswith("mednafen_pce_fast_libretro.info")
    assert rows["flycast2021"]["license"]["file"].endswith("flycast_libretro.info")
    assert rows["fake08"]["license"]["label"] == "MIT"
    assert rows["box86"]["abi"] == inputs.ABI32 and rows["box64"]["abi"] == inputs.ABI64
    assert rows["Godot"]["entry"] is None and rows["Godot"]["source"] is None
    assert all(r["recipe"] for r in rows.values())
    assert data["direct_library_counts"] == {} and all(r["elf"] is None for r in rows.values())
    assert "not a ranking of observed library imports" in ns["render"](data)
    assert "Fixture" in json.dumps(data)
    try:
        ns["licenses"](archive, locks["info.tgz"]["sha256"], license_cores)
    except ValueError as exc:
        assert "does not match" in str(exc)
    else:
        raise AssertionError("unverified metadata accepted")
    entry = tmp / rows["retroarch"]["entry"]
    assert ns["observe"](rows["retroarch"], tmp, "readelf") == {
        "status": "missing from supplied SYSTEM"
    }
    entry.parent.mkdir(parents=True)
    entry.symlink_to(ROOT / "CLAUDE.md")
    try:
        ns["observe"](rows["retroarch"], tmp, "readelf")
    except ValueError as exc:
        assert "outside" in str(exc)
    else:
        raise AssertionError("SYSTEM path escaped fixture")
    entry.unlink()

    if sys.platform.startswith("linux") and shutil.which("readelf"):
        cc = os.environ.get("CC", "cc")
        c = tmp / "main.c"
        c.write_text("extern int fixture(void); int main(void) { return fixture(); }\n")
        f = tmp / "fixture.c"
        f.write_text("int fixture(void) { return 0; }\n")
        subprocess.run([cc, "-fPIC", "-shared", str(f), "-Wl,-soname,libfixture.so.1",
                        "-o", str(tmp / "libfixture.so")], check=True)
        subprocess.run([cc, str(c), "-L", str(tmp), "-lfixture", "-o", str(entry)], check=True)
        actual = ns["elf"](entry, "readelf")
        assert "libfixture.so.1" in actual["needed"]
        wrong = inputs.ABI32 if actual["abi"] == inputs.ABI64 else inputs.ABI64
        try:
            ns["observe"]({**rows["retroarch"], "abi": wrong}, tmp, "readelf")
        except ValueError as exc:
            assert "does not match recipe ABI" in str(exc)
        else:
            raise AssertionError("wrong ABI accepted")
    else:
        print("skip - native ELF linkage assertion needs Linux GNU readelf")
print("ok - pinned provenance, aliases, routes, missing/wrong ABI and DT_NEEDED")
