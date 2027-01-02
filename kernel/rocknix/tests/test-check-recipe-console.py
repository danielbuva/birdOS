#!/usr/bin/env python3
"""Tiny trusted console source fixture; no vendor or game script execution."""
import difflib
import io
import os
from pathlib import Path
import re
import runpy
import shutil
import stat
import subprocess
import tarfile
import tempfile
import sys

ROOT = Path(__file__).resolve().parents[3]
STAGE = runpy.run_path(str(ROOT / "tools/cloud/check-recipe.py"))["stage_console"]
HELPER = ROOT / "tools/system/console.sh"


def diff(name, old, new):
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                        fromfile="a/" + name, tofile="b/" + name))


# The real console recipe uses GNU tar, patch and in-place sed.
for tool in ("tar", "patch", "sed"):
    if not shutil.which(tool):
        print(f"SKIP: needs GNU {tool}")
        sys.exit(77)
    version = subprocess.run([tool, "--version"], text=True, capture_output=True)
    if version.returncode or "GNU" not in version.stdout:
        print(f"SKIP: needs GNU {tool}")
        sys.exit(77)

with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    recipe = work / "recipe"
    recipe.mkdir()
    runner = work / "runner"
    runner.write_text("read-only fixture\n")
    manifest = subprocess.check_output(["bash", "-ec",
                                        'source "$1"; console_script_hashes',
                                        "fixture", HELPER], text=True)
    assert len(manifest.splitlines()) == 2
    assert re.fullmatch(r"[0-9a-f]{64}  usr/bin/setsettings.sh\n"
                        r"[0-9a-f]{64}  etc/profile.d/001-functions\n", manifest)

    stripped = "function lookup() {\n    echo old\n}\n"
    original = "".join(f"function {name}() {{\n    :\n}}\n" for name in
                       ("wait_lock", "del_setting", "sort_settings", "set_setting")) + stripped
    patched = stripped.replace("old", "patched")
    settings = "#!/bin/bash\necho old-settings\n"
    patched_settings = settings.replace("old-settings", "new-settings")
    runemu = "#!/bin/bash\necho original-runner\n"

    # Normal tiny archive, same layout and modes that the checker expects.
    prefix = "distribution-test/projects/ROCKNIX/packages/rocknix/"
    with tarfile.open(work / "patches.tgz", "w:gz") as archive:
        for path, text in (("profile.d/001-functions", original),
                           ("sources/scripts/runemu.sh", runemu),
                           ("sources/scripts/setsettings.sh", settings),
                           ("sources/scripts/not-used", "unused\n")):
            data = text.encode()
            member = tarfile.TarInfo(prefix + path)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))

    # The real checker must refuse this fixture's nonproduction digest,
    # without requiring a Linux archive for console-only scope.
    never = work / "never-extracted"
    refused = subprocess.run(["python3", "-B", ROOT / "tools/cloud/check-recipe.py",
                              "--scope", "console", "--inputs", work,
                              "--work-parent", never], text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15)
    assert refused.returncode != 0 and "patches.tgz: mismatch" in refused.stdout, refused.stdout
    assert "boot/linux.tar.xz" not in refused.stdout and not never.exists()

    netplay_path = recipe / "netplay.patch"
    netplay = diff("001-functions", stripped, patched)
    netplay_path.write_text(netplay)
    (recipe / "retroarch-settings.sh").write_text("# appended shim\n")
    (recipe / "settings.patch").write_text(diff("setsettings.sh", settings, patched_settings))
    # Stand-in for the checked-in builder transform, not for a runtime app.
    (recipe / "wrapper.py").write_text("""
from pathlib import Path
import sys
target, runner, settings = map(Path, sys.argv[1:])
assert runner.read_text() == 'read-only fixture\\n'
assert settings.read_text() == '#!/bin/bash\\necho new-settings\\n'
assert Path('etc/profile.d/001-functions').read_text() == 'function lookup() {\\n    echo patched\\n}\\n# appended shim\\n'
target.write_text('#!/bin/bash\\necho wrapped\\n')
""")

    def run(case, panel=""):
        folder = work / case
        folder.mkdir()
        target = STAGE(work, folder, os.environ)
        profile = target / "etc/profile.d/001-functions"
        run_file = target / "usr/bin/runemu.sh"
        setting_file = target / "usr/bin/setsettings.sh"
        assert profile.read_text() == original and stat.S_IMODE(profile.stat().st_mode) == 0o644
        assert run_file.read_text() == runemu and stat.S_IMODE(run_file.stat().st_mode) == 0o755
        assert setting_file.read_text() == settings and stat.S_IMODE(setting_file.stat().st_mode) == 0o755
        assert not (folder / "vendor/rocknix/sources/scripts/not-used").exists()
        out = subprocess.run(["bash", "-euo", "pipefail", "-c",
                              'source "$1"; console_prepare_scripts "$2" "$3" "$4"',
                              "fixture", HELPER, recipe, runner, panel],
                             cwd=target, text=True, capture_output=True, timeout=15)
        return out, target

    out, target = run("ordered")
    assert out.returncode == 0, (out.stdout, out.stderr)
    assert (target / "usr/bin/runemu.sh").read_text() == "#!/bin/bash\necho wrapped\n"
    assert (target / "etc/profile.d/002-autostart").read_text() == "export QUIRK_DEVICE='Anbernic RG34XX-SP'\n"
    assert out.stderr.index("netplay.patch") < out.stderr.index("settings.patch"), out.stderr
    assert runner.read_text() == "read-only fixture\n"

    for device, model in (("rg35xxsp", "RG35XX SP"), ("rg35xxh", "RG35XX H"),
                          ("rgcubexx", "RG CubeXX"), ("rg28xx", "RG28XX")):
        panel = ROOT / "devices" / device / "bird-device-contract.h"
        out, target = run(device, panel)
        assert out.returncode == 0, (out.stdout, out.stderr)
        assert (target / "etc/profile.d/002-autostart").read_text() == f"export QUIRK_DEVICE='Anbernic {model}'\n"

    netplay_path.write_text(netplay.replace(" function lookup()", " function absent()"))
    out, target = run("wrong-context")
    assert out.returncode != 0 and "netplay.patch" in out.stderr, (out.stdout, out.stderr)
    assert "settings.patch" not in out.stderr
    assert (target / "usr/bin/setsettings.sh").read_text() == settings
    assert (target / "usr/bin/runemu.sh").read_text() == runemu
    assert runner.read_text() == "read-only fixture\n"

print("PASS console script selection, modes, patch and transform order, strict failure")
