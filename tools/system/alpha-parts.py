#!/usr/bin/env python3
"""Plan the six alpha parts from an intact, independently built SYSTEM tree."""
import argparse
import json
import os
from pathlib import Path
import posixpath
import re
import runpy
import stat
import tempfile

# id: (packed, mount prerequisites, immutable roots).
# Change 'True' to 'False' on one row to keep that whole part in SYSTEM.
# A new top-level owner needs an explicit root; descendants share that owner.
PARTS = {
    "koreader": (True, (), ("usr/lib/koreader",)),
    "compat32": (True, ("portmaster-runtime",), ("usr/bin/box86", "usr/bin/bash-x86", "usr/share/box86", "usr/bin/box64", "usr/bin/bash-x64", "usr/share/box64")),
    "portmaster-runtime": (True, (), ("usr/config/PortMaster",)),
    "ppsspp": (True, (), ("usr/bin/ppsspp", "usr/config/ppsspp", "usr/share/ppsspp-defaults")),
    "arcade": (True, (), ("usr/lib/libretro/fbneo_libretro.so", "usr/lib/libretro/mame2003_plus_libretro.so")),
    "drastic": (True, (), ("usr/config/drastic", "usr/lib/libdrastouch.so")),
}
MOUNT_ROOT = "/run/bird/packs"


def claim(path, roots):
    return next((owner for prefix, owner in roots.items()
                 if path == prefix or path.startswith(prefix + "/")), None)


def descendants(folders, part, visiting=()):
    """Return declared transitive prerequisites; cycles stop composition."""
    if part in visiting:
        raise ValueError(f"circular part prerequisite: {part}")
    result = set()
    for child in folders[part][1]:
        if child not in folders:
            raise ValueError(f"unknown part prerequisite: {child}")
        result.add(child)
        result.update(descendants(folders, child, (*visiting, part)))
    return result


def plan(root, parts=PARTS):
    """Read only the declared trees. Base is the same tree minus packed roots."""
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("expected an intact SYSTEM directory")
    roots = {}
    for part, (_, _, paths) in parts.items():
        for path in paths:
            if (path.startswith("/") or not path.startswith("usr/") or
                    any(p in ("", ".", "..") for p in path.split("/"))):
                raise ValueError(f"invalid SYSTEM path: {path}")
            if claim(path, roots) or any(old.startswith(path + "/") for old in roots):
                raise ValueError(f"overlapping part roots: {path}")
            roots[path] = part

    deps = {part: descendants(parts, part) for part in parts}
    result = {}
    for part, (packed, _, paths) in parts.items():
        files = []
        for path in paths:
            # Do not accidentally traverse symlinked package directories.
            leaf = root/path
            if any((root/parent).is_symlink() for parent in Path(path).parents if parent != Path(".")):
                raise ValueError(f"indirect part root: {path}")
            if leaf.is_symlink() or not leaf.exists():
                raise ValueError(f"missing or indirect part root: {path}")
            for entry in _tree(leaf):
                relative = entry.relative_to(root).as_posix()
                mode = entry.lstat().st_mode
                if stat.S_ISLNK(mode):
                    target = os.readlink(entry)
                    target_path = posixpath.normpath(posixpath.join("/", posixpath.dirname(relative), target))
                    owner = claim(target_path.lstrip("/"), roots)
                    if owner and owner != part and parts[owner][0] and owner not in deps[part]:
                        raise ValueError(f"undeclared part prerequisite: {part}: {relative} -> {owner}")
                    # A relative link is now resolved from the mounted tree.
                    # It is safe only if its target remains inside that pack.
                    if packed and not target.startswith("/") and owner != part:
                        raise ValueError(f"relative link leaves part: {relative}")
                elif not stat.S_ISDIR(mode) and not stat.S_ISREG(mode):
                    raise ValueError(f"unsupported part file: {relative}")
                files.append(relative)
        result[part] = dict(
            packed=packed, requires=sorted(dep for dep in deps[part] if parts[dep][0]),
            roots=list(paths), entries=sorted(files),
            links={p: f"{MOUNT_ROOT}/{part}/{p}" for p in paths} if packed else {},
        )
    return dict(schema=1, parts=result)


def _tree(root):
    yield root
    if not root.is_symlink() and root.is_dir():
        for entry in sorted(root.iterdir()):
            yield from _tree(entry)


def split(root, destination, release, build_pack, *, parts=PARTS):
    """Split a disposable fakeroot staging tree; never take a mounted card."""
    root, destination = Path(root), Path(destination)
    if not re.fullmatch(r"v?[0-9][0-9A-Za-z.-]{0,62}", release):
        raise ValueError("invalid build label")
    if destination.exists() or destination.is_symlink() or root.resolve() in destination.resolve().parents:
        raise ValueError("expected a new output beside, not inside, SYSTEM")
    layout = plan(root, parts)
    # Archive first, without changing the source. Stage evacuation separately
    # on the root's filesystem so each rename is local even if output is not.
    with (tempfile.TemporaryDirectory(dir=destination.parent) as tmp,
          tempfile.TemporaryDirectory(dir=root.parent) as save):
        output = Path(tmp)/"parts"
        output.mkdir()
        records = {}
        for name, row in layout["parts"].items():
            if not row["packed"]:
                continue
            files = [path for path in row["entries"]
                     if (root/path).is_symlink() or not (root/path).is_dir()]
            records[name] = build_pack(name, files, root, {}, release, output, "mksquashfs",
                                       trees=tuple(row["roots"]))
            records[name]["requires"] = row["requires"]
        layout.update(release=release, archives=records)
        (output/"alpha-layout.json").write_text(json.dumps(layout, sort_keys=True) + "\n")
        moved = []
        try:
            for row in layout["parts"].values():
                for name, target in row["links"].items():
                    leaf, original = root/name, Path(save)/str(len(moved))
                    leaf.rename(original)
                    moved.append((leaf, original))
                    leaf.symlink_to(target)
            output.rename(destination)
        except BaseException:
            for leaf, original in reversed(moved):
                if leaf.is_symlink():
                    leaf.unlink()
                original.rename(leaf)
            raise
    return layout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("system", type=Path, help="full source-built SYSTEM, unpacked")
    parser.add_argument("--split-to", type=Path, help="mutate a disposable SYSTEM tree and emit packs here")
    parser.add_argument("--release", help="build label (required with --split-to)")
    parser.add_argument("--writer", type=Path, default=Path(__file__).resolve().parent.parent.parent/"configurator/build-packs.py")
    args = parser.parse_args()
    if args.split_to is not None:
        if not args.release:
            parser.error("--split-to requires --release")
        writer = runpy.run_path(str(args.writer))["build_pack"]
        result = split(args.system, args.split_to, args.release, writer)
        print(f"Composed {len(result['archives'])} unsigned private alpha parts")
    else:
        print(json.dumps(plan(args.system), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
