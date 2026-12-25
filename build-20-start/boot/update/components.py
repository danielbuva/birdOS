"""Resolve existing configurator IDs once during offline installation."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
SPLIT_SHA = "b2590024a1e64019493e3cb1ec14f871d1342eaa23af7fb965a03d2d23c2e2ee"
CATALOG = HERE / "catalog.json"
if not CATALOG.is_file():
    CATALOG = HERE.parent.parent.parent / "site/catalog.json"


def valid_release(name):
    """A build name such as v0.1.0-alpha.1-iabd7fa4. Older builds are v6.23-iabd7fa4."""
    return (len(name) < 64 and ".." not in name and not name.endswith(".")
            and re.fullmatch(r"v[0-9]+(\.[0-9]+)+-[A-Za-z0-9.-]+", name) is not None)


def resolve(options, *, catalog=None):
    if catalog is None:
        catalog = json.loads(CATALOG.read_text())
    if type(catalog["schema"]) is not int or catalog["schema"] != 1:
        raise ValueError("unknown catalog schema")
    known = {o["id"]: o for o in catalog["options"]}
    pending = list(options)
    if not all(isinstance(name, str) for name in pending):
        raise ValueError("invalid option ID")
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


def provider_route(option):
    """Use one route definition for the source projection and installed script."""
    name = option["id"]
    if name in ("music", "movies"):
        folder = "LISTEN" if name == "music" else "WATCH"
        core, leaf = "mpv", "usr/bin/mpv"
    elif option.get("core"):
        folder, core = option["folder"], option["core"]
        leaf = "usr/lib/libretro/"+core+"_libretro.so"
    else:
        raise ValueError(f"unsupported split provider {name}")
    pack, = option["packs"]
    if not all(re.fullmatch("[a-zA-Z0-9_-]+", token) for token in (folder, core, pack)):
        raise ValueError("invalid provider routing data")
    return f"{folder}:{core}", pack, leaf


def routes(options, hashes):
    """Emit only constant arguments from the fixed catalog, never user filenames."""
    catalog = json.loads(CATALOG.read_bytes())
    selected, packs = resolve(options, catalog=catalog)
    if selected != options or set(packs) != set(hashes):
        raise ValueError("noncanonical selection")
    rows = []
    for option in catalog["options"]:
        name = option["id"]
        if name not in selected:
            continue
        selector, pack, leaf = provider_route(option)
        sha = hashes[pack]
        if not re.fullmatch("[a-f0-9]{64}", sha):
            raise ValueError("invalid provider routing data")
        rows.append(f"\t\t{selector}) bird_mount_provider {pack} {sha} {leaf} ;;")
    return "\n".join(sorted(rows))


def render(release, options, hashes):
    if not valid_release(release):
        raise ValueError("unexpected trial ID")
    template = (HERE/"pack-mount.sh").read_text()
    return template.replace("@RELEASE@", release).replace("# @ROUTES@", routes(options, hashes))


def render_native(release, options, hashes, core_facts):
    """Project verified pack leaves into the native launch contract."""
    if not valid_release(release):
        raise ValueError("unexpected native route release ID")
    routes(options, hashes)
    catalog = json.loads(CATALOG.read_bytes())
    table = {}
    for option in catalog["options"]:
        if option["id"] not in options or not option.get("core"):
            continue
        selector, pack, leaf = provider_route(option)
        folder, core = selector.split(":")
        binary = core_facts[pack][leaf]
        info = core_facts[pack][leaf.removesuffix(".so") + ".info"]
        if (len(pack) >= 64 or pack != "core-" + core.replace("_", "-")
                or (folder, core) in table
                or any(not re.fullmatch(r"[a-f0-9]{64}", sha) for sha in (binary, info))):
            raise ValueError("invalid native provider routing data")
        table[folder, core] = "\t".join((folder, core, pack, hashes[pack], binary, info))
    result = f"bird-core-routes\t1\t{release}\n" + "".join(
        table[key] + "\n" for key in sorted(table))
    if len(result) >= 16384:
        raise ValueError("native route table exceeds reader limit")
    return result


def read_core_pack(target, name):
    """Check the copied SquashFS itself: -cat can follow an alias to another leaf."""
    stem = name.removeprefix("core-").replace("-", "_")
    pair = {f"usr/lib/libretro/{stem}_libretro.{ext}" for ext in ("so", "info")}
    return read_provider_pack(target, name, pair)


def read_provider_pack(target, name, leaves, *, measure=None):
    """Read a fixed producer-defined leaf set, optionally measuring its ABI."""
    kind = "core" if name.startswith("core-") else "provider"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)/"readback"
        subprocess.run(["unsquashfs", "-quiet", "-no-progress", "-no-xattrs", "-strict-errors",
                        "-processors", "1", "-d", root, target], check=True)
        # A retained core_info.cache can supersede .info by basename. It must
        # not appear in the managed view, even if omitted from pack.tsv.
        folders = {p.as_posix() for path in leaves for p in Path(path).parents if p.as_posix() != "."}
        if ({p.relative_to(root).as_posix() for p in root.rglob("*")} != folders | leaves | {"pack.tsv"}
                or any(not (root/p).is_dir() or (root/p).is_symlink() for p in folders)):
            raise ValueError(f"unexpected {kind} contents in {name}")
        checked = {}
        for path in leaves | {"pack.tsv"}:
            leaf = root/path
            info = leaf.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not info.st_size:
                raise ValueError(f"expected distinct nonempty {kind} files: {path}")
            if path in leaves:
                if measure is not None:
                    digest = measure(path, leaf)
                else:
                    with leaf.open("rb") as src:
                        digest = hashlib.file_digest(src, "sha256").hexdigest()
                checked[path] = (str(info.st_size), digest)
        return (root/"pack.tsv").read_text().splitlines(), checked


def assemble(source, output, release, options, *, with_hashes=False, core_facts=None):
    """Build a new immutable selection from a trusted local builder manifest."""
    manifest = json.loads((source/"packs-manifest.json").read_bytes())
    if (type(manifest["schema"]) is not int or manifest["schema"] != 1
            or manifest["release"] != release or not isinstance(manifest["packs"], dict)):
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
        owners, hashes, measured = {}, {}, {}
        for name in packs:
            entry = manifest["packs"][name]
            filename = name+".birdpack"
            file = source/filename
            if (entry["file"] != filename or file.is_symlink() or not file.is_file()
                    or type(entry["files"]) is not int or entry["files"] < 1
                    or type(entry["bytes"]) is not int or file.stat().st_size != entry["bytes"]):
                raise ValueError(f"missing or truncated {name}")
            target = tree/"packs"/filename
            shutil.copyfile(file, target)
            h = hashlib.sha256()
            with target.open("rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
            hashes[name] = h.hexdigest()
            if hashes[name] != entry["sha256"]:
                raise ValueError(f"damaged pack {name}")
            checked = None
            if name.startswith("core-"):
                rows, checked = read_core_pack(target, name)
            else:
                rows = subprocess.check_output(["unsquashfs", "-cat", target, "pack.tsv"],
                                               text=True).splitlines()
            if (rows[:3] != ["birdpack\t1", "id\t"+name, "release\t"+release]
                    or len(rows) != 3 + entry["files"]):
                raise ValueError("incompatible pack header")
            seen = set()
            for row in rows[3:]:
                path, size, digest = row.split("\t")
                valid = bool(digest) if size == "link" else (
                    re.fullmatch(r"0|[1-9][0-9]*", size) and re.fullmatch("[0-9a-f]{64}", digest))
                if path in seen or set(path.split("/")) & {"", ".", ".."} or not valid:
                    raise ValueError("invalid component inventory")
                seen.add(path)
                if owners.setdefault(path, (size, digest)) != (size, digest):
                    raise ValueError(f"conflicting providers for {path}")
            if checked is not None and (seen != checked.keys() or
                                        any(owners[path] != value for path, value in checked.items())):
                raise ValueError(f"core readback mismatch in {name}")
            if checked is not None:
                measured[name] = {path: sha for path, (_, sha) in checked.items()}
        plan = dict(schema=1, release=release, options=selected, packs=packs)
        (tree/"components.json").write_text(json.dumps(plan, sort_keys=True)+"\n")
        tree.rename(output)
        if core_facts is not None:
            core_facts.update(measured)
        return (plan, hashes) if with_hashes else plan


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("release")
    parser.add_argument("options", nargs="*")
    parser.add_argument("--selection", type=Path, help="saved bird-selection-v1 split plan")
    args = parser.parse_args()
    if args.selection is not None:
        import selection
        if args.options:
            parser.error("choose options or a selection, not both")
        args.options = selection.split_options(selection.read(args.selection))
    print(json.dumps(assemble(args.source, args.output, args.release, args.options)))
