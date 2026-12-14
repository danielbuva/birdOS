"""Generate lab packs from the source staging tree before root compression."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "kernel/rocknix/provision"))
import components
import split


def build(root, output, release):
    files = split.providers()
    writer = runpy.run_path(str(PROJECT / "configurator/build-packs.py"))["build_pack"]
    output.mkdir()
    records = {}
    # The configurator sets all pack timestamps explicitly.
    os.environ.pop("SOURCE_DATE_EPOCH", None)
    for pack in sorted(set(files.values())):
        paths = sorted(p for p, owner in files.items() if owner == pack)
        for path in paths:
            if (root / path).is_symlink() or not (root / path).is_file():
                raise ValueError(f"missing source leaf {path}")
        records[pack] = writer(pack, paths, root, {}, release, output, "mksquashfs")
        for path in paths:
            payload = subprocess.check_output(["unsquashfs", "-cat", output / (pack + ".birdpack"), path])
            leaf = root / path
            if payload != leaf.read_bytes():
                raise ValueError(f"damaged pack leaf {path}")
            leaf.unlink()
            leaf.symlink_to(f"/run/bird/packs/{pack}/{path}")
    (output / "packs-manifest.json").write_text(json.dumps(
        dict(schema=1, release=release, packs=records), sort_keys=True) + "\n")
    print(f"Checked {len(records)} packs and {len(files)} provider links")


def select(source, dest, release, options):
    selected, packs = components.resolve(options)
    hashes = json.loads((source / "packs-manifest.json").read_text())["packs"]
    if not set(packs) <= hashes.keys():
        raise ValueError("selection needs providers outside the core and MPV set")
    route = components.render(release, selected, {p: hashes[p]["sha256"] for p in packs})
    dest.mkdir()
    components.assemble(source, dest / "selection", release, selected)
    (dest / "route.sh").write_text(route)
    subprocess.run(["bash", "-n", dest / "route.sh"], check=True)


if __name__ == "__main__":
    profile = Path("/work/console-packs")
    release = "v6.23-source"
    if len(sys.argv) == 1:
        build(Path.cwd(), profile / "packs", release)
        select(profile / "packs", profile / "lab", release, ["sys-gb", "music"])
    else:
        import re
        if not re.fullmatch("[a-z][a-z0-9-]{0,31}", sys.argv[1]):
            raise ValueError("expected a new local selection name")
        select(profile / "packs", profile / sys.argv[1], release, sys.argv[2:])
