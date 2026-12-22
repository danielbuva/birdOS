#!/usr/bin/env python3
"""Plan the six alpha parts from an intact, independently built SYSTEM tree."""
import argparse
import json
import os
from pathlib import Path
import posixpath
import stat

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("system", type=Path, help="full source-built SYSTEM, unpacked")
    print(json.dumps(plan(parser.parse_args().system), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
