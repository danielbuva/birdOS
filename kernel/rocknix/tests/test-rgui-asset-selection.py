#!/usr/bin/env python3
"""The app/client RGUI stage and final immutable asset selection agree.

Only original inert text fixtures are archived. No upstream asset, artwork,
audio, SYSTEM image, or user storage is read or written.
"""
import argparse
import io
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "tools/system"
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--baseline", action="store_true")
args = p.parse_args()
tar = shutil.which("tar")
if not tar or "GNU tar" not in subprocess.check_output([tar, "--version"], text=True):
    print("SKIP: the build recipe uses GNU tar")
    sys.exit(77)


def recipe(path):
    """Only extract the literal tar argv, not the production script."""
    lines = path.read_text().replace("\\\n", " ").splitlines()
    matches = [shlex.split(line.strip()) for line in lines
               if line.strip().startswith("tar ") and "/inputs/assets.tgz" in line]
    assert len(matches) == 1, path
    return matches[0]


app = recipe(SYSTEM / "apps.sh")
final = recipe(SYSTEM / "assets.sh")
prefix = "--exclude=*/rgui/wallpaper/"
app_excludes = [arg for arg in app if arg.startswith(prefix)]
final_excludes = [arg for arg in final if arg.startswith(prefix)]
assert "tree(b, apps / \"usr/share/retroarch-assets/rgui\", \"tmp/assets/rgui\")" in (SYSTEM / "clients.py").read_text()

# Names exercise the existing patterns; content is invented text, not artwork.
allowed = {
    "rgui/default.cfg", "rgui/font.txt", "rgui/wallpaper/original.txt",
    "rgui/wallpaper/another.txt", "rgui/icons/original.txt",
}
excluded = {
    "rgui/wallpaper/gadsby_fixture.txt",
    "rgui/wallpaper/c1902_fixture.txt",
    "rgui/wallpaper/jcpenny_fixture.txt",
}
other = {
    "COPYING", "README.md", "fonts/fixture.txt", "glui/fixture.txt",
    "ozone/fixture.txt", "sounds/fixture-metadata.txt", "xmb/monochrome/fixture.txt",
}
entries = {name: ("original fixture " + name + "\n").encode()
           for name in allowed | excluded | other}


def extract(command, archive, target):
    target.mkdir()
    argv = list(command)
    argv[0] = tar
    argv[argv.index("/inputs/assets.tgz")] = str(archive)
    argv[argv.index("-C") + 1] = str(target)
    subprocess.run(argv, check=True)


def files(folder):
    return {path.relative_to(folder).as_posix(): path.read_bytes()
            for path in folder.rglob("*") if path.is_file()}


with tempfile.TemporaryDirectory(prefix="bird-rgui-policy-") as tmp:
    work = Path(tmp)
    archive = work / "fixture.tgz"
    with tarfile.open(archive, "w:gz") as out:
        for name, body in sorted(entries.items()):
            member = tarfile.TarInfo("fixture/" + name)
            member.size = len(body)
            out.addfile(member, io.BytesIO(body))
    app_stage = work / "app-stage"
    extract(app, archive, app_stage)
    final_assets = work / "filtered-final"
    extract(final, archive, final_assets)
    # Model the actual final overlay onto the copied app-stage RGUI tree.
    final_stage = work / "final-stage"
    final_stage.mkdir()
    unrelated = final_stage / "unrelated.txt"
    unrelated.write_bytes(b"original staging fixture")
    shutil.copytree(app_stage, final_stage, dirs_exist_ok=True)
    shutil.copytree(final_assets, final_stage, dirs_exist_ok=True)
    expected = {name: entries[name] for name in allowed | other}
    assert files(final_assets) == expected
    assert unrelated.read_bytes() == b"original staging fixture"
    selected = files(app_stage)
    merged = files(final_stage)
    del merged["unrelated.txt"]
    if args.baseline:
        assert app_excludes != final_excludes
        assert selected == {name: entries[name] for name in allowed | excluded}
        assert merged == {name: entries[name] for name in allowed | excluded | other}
    else:
        assert app_excludes == final_excludes and final_excludes
        assert selected == {name: entries[name] for name in allowed}
        assert merged == expected
    print(f"{len(selected)} client RGUI entries; {len(merged)} final entries; "
          f"allowed files and unrelated staging file preserved")
