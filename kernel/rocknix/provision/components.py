"""Resolve existing configurator IDs once during offline installation."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
SPLIT_SHA = "b2590024a1e64019493e3cb1ec14f871d1342eaa23af7fb965a03d2d23c2e2ee"
CATALOG = HERE / "catalog.json"
if not CATALOG.is_file():
    CATALOG = HERE.parent.parent.parent / "site/catalog.json"


def resolve(options):
    catalog = json.loads(CATALOG.read_text())
    if catalog["schema"] != 1:
        raise ValueError("unknown catalog schema")
    known = {o["id"]: o for o in catalog["options"]}
    pending = list(options)
    selected = set()
    packs = set()
    while pending:
        name = pending.pop()
        if name in selected:
            continue
        item = known.get(name)
        if not item or item["status"] != "supported":
            raise ValueError(f"unsupported option {name}")
        selected.add(name)
        pending.extend(item.get("requires", []))
        packs.update(item["packs"])
    if "portmaster" in selected and "wifi" not in selected:
        raise ValueError("PortMaster requires Wi-Fi")
    if not packs <= catalog["packs"].keys():
        raise ValueError("unknown component")
    return sorted(selected), sorted(packs)


def routes(options, hashes):
    """Emit only constant arguments from the fixed catalog, never user filenames."""
    selected, packs = resolve(options)
    if selected != options or set(packs) != set(hashes):
        raise ValueError("noncanonical selection")
    rows = []
    for option in json.loads(CATALOG.read_bytes())["options"]:
        name = option["id"]
        if name not in selected:
            continue
        if name in ("music", "movies"):
            folder = "LISTEN" if name == "music" else "WATCH"
            core, leaf = "mpv", "usr/bin/mpv"
        elif option.get("core"):
            folder, core = option["folder"], option["core"]
            leaf = "usr/lib/libretro/"+core+"_libretro.so"
        else:
            raise ValueError(f"unsupported split provider {name}")
        pack, = option["packs"]
        sha = hashes[pack]
        if not (all(re.fullmatch("[a-zA-Z0-9_-]+", token) for token in (folder, core, pack))
                and re.fullmatch("[a-f0-9]{64}", sha)):
            raise ValueError("invalid provider routing data")
        rows.append(f"\t\t{folder}:{core}) bird_mount_provider {pack} {sha} {leaf} ;;")
    return "\n".join(sorted(rows))


def render(release, options, hashes):
    if not re.fullmatch(r"v6\.23-[A-Za-z0-9-]+", release):
        raise ValueError("unexpected trial ID")
    template = (HERE/"pack-mount.sh").read_text()
    return template.replace("@RELEASE@", release).replace("# @ROUTES@", routes(options, hashes))


def assemble(source, output, release, options):
    """Build a new immutable selection from a trusted local builder manifest."""
    manifest = json.loads((source/"packs-manifest.json").read_bytes())
    if manifest["schema"] != 1 or manifest["release"] != release:
        raise ValueError("pack build does not match release")
    selected, packs = resolve(options)
    missing = set(packs) - manifest["packs"].keys()
    if missing:
        raise ValueError(f"missing packs: {sorted(missing)}")
    if output.exists() or output.is_symlink():
        raise ValueError("use a new selection directory")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        tree = Path(tmp)/"selection"
        (tree/"packs").mkdir(parents=True)
        owners = {}
        for name in packs:
            entry = manifest["packs"][name]
            filename = name+".birdpack"
            file = source/filename
            if (entry["file"] != filename or file.is_symlink() or not file.is_file()
                    or file.stat().st_size != entry["bytes"]):
                raise ValueError(f"missing or truncated {name}")
            target = tree/"packs"/filename
            shutil.copyfile(file, target)
            h = hashlib.sha256()
            with target.open("rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
            if h.hexdigest() != entry["sha256"]:
                raise ValueError(f"damaged pack {name}")
            rows = subprocess.check_output(["unsquashfs", "-cat", target, "pack.tsv"],
                                           text=True).splitlines()
            if (rows[:3] != ["birdpack\t1", "id\t"+name, "release\t"+release]
                    or len(rows) != 3 + entry["files"]):
                raise ValueError("incompatible pack header")
            for row in rows[3:]:
                path, size, digest = row.split("\t")
                if path.startswith("/") or set(path.split("/")) & {"", ".", ".."}:
                    raise ValueError("invalid component path")
                if owners.setdefault(path, (size, digest)) != (size, digest):
                    raise ValueError(f"conflicting providers for {path}")
        plan = dict(schema=1, release=release, options=selected, packs=packs)
        (tree/"components.json").write_text(json.dumps(plan, sort_keys=True)+"\n")
        tree.rename(output)
        return plan


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("release")
    parser.add_argument("options", nargs="*")
    args = parser.parse_args()
    print(json.dumps(assemble(args.source, args.output, args.release, args.options)))
