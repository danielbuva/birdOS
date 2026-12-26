#!/usr/bin/env python3
"""Plan the alpha parts from an intact, independently built SYSTEM tree."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import runpy
import stat
import tempfile

# id: (packed, compression, mount prerequisites, immutable roots).
# "zstd" is what SYSTEM uses, so a start from that part reads and unpacks what
# a start from the base does. Set one word to "lz4" (LZ4 HC) to compare.
# Change 'True' to 'False' on one row to keep that whole part in SYSTEM.
# A new top-level owner needs an explicit root; descendants share that owner.
PARTS = {
    "koreader": (True, "zstd", (), ("usr/lib/koreader",)),
    "compat32": (True, "zstd", ("portmaster-runtime",), ("usr/lib32", "usr/bin/box86", "usr/bin/bash-x86", "usr/share/box86",
                                                     "usr/bin/box64", "usr/bin/bash-x64", "usr/share/box64")),
    "portmaster-runtime": (True, "zstd", (), ("usr/config/PortMaster",)),
    "ppsspp": (True, "zstd", (), ("usr/bin/ppsspp", "usr/config/ppsspp", "usr/share/ppsspp-defaults")),
    # RetroArch's program. No choice of its own: it comes with the first emulator
    # that needs it. Its data folders stay in SYSTEM, under bird-init's views.
    "retroarch": (True, "zstd", (), ("usr/bin/retroarch", "usr/lib/libretroarch-media.so",
                                     "usr/share/retroarch/filters")),
    # The music and video player.
    "mpv": (True, "zstd", (), ("usr/bin/mpv",)),
    "openbor": (True, "zstd", (), ("usr/bin/OpenBOR",)),
    "arcade": (True, "zstd", ("retroarch",), ("usr/lib/libretro/fbneo_libretro.so", "usr/lib/libretro/mame2003_plus_libretro.so")),
    "scummvm": (True, "zstd", ("retroarch",), ("usr/lib/libretro/scummvm_libretro.so", "usr/share/scummvm-core")),
    # Japanese, Chinese and Korean fonts, and the data of Ultima I, IV and VI.
    # No prerequisite: an update adds a new part to every card with what it
    # needs, which would bring ScummVM back to a card that left it out.
    "scummvm-cjk": (True, "zstd", (), ("usr/share/scummvm-cjk",)),
    "scummvm-ultima": (True, "zstd", (), ("usr/share/scummvm-ultima",)),
    "ds": (True, "zstd", (), ("usr/config/drastic", "usr/lib/libdrastouch.so")),
    # DS games without a copy of DraStic, or beside one. Only offered: whoever wants it adds it.
    "dsperate": (True, "zstd", (), ("usr/bin/dsperate", "usr/share/dsperate")),
    "save-import": (True, "lz4", (), ("usr/lib/bird-import",)),
}
# Every other core this build compiles is a part of its own, core-NAME.
for _line in Path(__file__).with_name("cores.lock").read_text().splitlines():
    _core, _source = _line.split()[1:4:2]
    # arq_gba is the second GBA emulator, part of SYSTEM with no part of its own: no card goes without it.
    if _source == "." and _core not in ("fbneo", "mame2003_plus", "scummvm", "arq_gba"):
        PARTS["core-" + _core.replace("_", "-")] = (True, "zstd", ("retroarch",),
                                                    (f"usr/lib/libretro/{_core}_libretro.so",))
# Which emulators leave SYSTEM (docs/CHOICES.md). dani chose: the small ones,
# one program or core each, always stay with RetroArch; the big
# ones (PSP, DS, arcade, ScummVM) are parts that can be deleted.
LAYOUT = "in-system"


# The cores added after that are a choice each, small as they are (the owner, 2026-12-25).
CHOSEN = {"core-" + name for name in (
    "quasi88", "x1", "np2kai", "opera", "nano-j2me", "vice-xvic", "vice-xplus4", "vice-x128", "vice-xpet", "ecwolf", "cannonball", "onscripter", "applewin", "hypseushw")}
# Parts an update only offers: no card gets one that did not ask. No build before
# had them. The row says "extra" in alpha-layout.json, so the signed description
# lists it in "extras".
OFFERED = CHOSEN | {"dsperate"}


def lay_out(parts, layout):
    keeps = {
        "parts": lambda name: False,
        "retroarch-in-system": lambda name: name == "retroarch",
        "in-system": lambda name: name in ("retroarch", "mpv", "openbor") or name.startswith("core-") and name not in CHOSEN,
    }[layout]
    return {name: (False, *row[1:]) if keeps(name) else row for name, row in parts.items()}


EVERY = PARTS
PARTS = lay_out(EVERY, LAYOUT)
# A part may link into these and do without them: the link then leads nowhere.
MAY_LACK = {"scummvm": ("scummvm-cjk", "scummvm-ultima")}
MOUNT_ROOT = "/run/bird/packs"


def claim(path, roots):
    return next((owner for prefix, owner in roots.items()
                 if path == prefix or path.startswith(prefix + "/")), None)


def descendants(folders, part, visiting=()):
    """Return declared transitive prerequisites; cycles stop composition."""
    if part in visiting:
        raise ValueError(f"circular part prerequisite: {part}")
    result = set()
    for child in folders[part][2]:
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
    for part, (_, compression, _, paths) in parts.items():
        if compression not in ("lz4", "zstd"):
            raise ValueError(f"unsupported part compression: {part}: {compression}")
        for path in paths:
            if (path.startswith("/") or not path.startswith("usr/") or
                    any(p in ("", ".", "..") for p in path.split("/"))):
                raise ValueError(f"invalid SYSTEM path: {path}")
            if claim(path, roots) or any(old.startswith(path + "/") for old in roots):
                raise ValueError(f"overlapping part roots: {path}")
            roots[path] = part

    deps = {part: descendants(parts, part) for part in parts}
    result = {}
    for part, (packed, compression, _, paths) in parts.items():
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
                    if (owner and owner != part and parts[owner][0] and owner not in deps[part]
                            and owner not in MAY_LACK.get(part, ())):
                        raise ValueError(f"undeclared part prerequisite: {part}: {relative} -> {owner}")
                    # A relative link is now resolved from the mounted tree.
                    # It is safe only if its target remains inside that pack.
                    if packed and not target.startswith("/") and owner != part:
                        raise ValueError(f"relative link leaves part: {relative}")
                elif not stat.S_ISDIR(mode) and not stat.S_ISREG(mode):
                    raise ValueError(f"unsupported part file: {relative}")
                files.append(relative)
        result[part] = dict(
            packed=packed, compression=compression,
            requires=sorted(dep for dep in deps[part] if parts[dep][0]),
            roots=list(paths), entries=sorted(files),
            links={p: f"{MOUNT_ROOT}/{part}/{p}" for p in paths} if packed else {},
        )
        if packed and part in OFFERED:
            result[part]["extra"] = True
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
                                       trees=tuple(row["roots"]), compression=row["compression"])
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


# Compiled with -DBIRD_PARTS only in a build split into parts (console.sh), so
# its bytes differ from the whole tree's. Its mode and owner do not.
COMPILED_FOR_PARTS = ("usr/lib/systemd/systemd",)


def verify(full, base, unpacked, parts=PARTS, *, release=None):
    """Compare a full tree with extracted base and extracted named packs."""
    full, base, unpacked = map(Path, (full, base, unpacked))
    layout = plan(full, parts)["parts"]
    if any(path.is_symlink() or not path.is_dir() for path in (base, unpacked)):
        raise ValueError("expected real base and pack directories")

    def inventory(tree):
        return {path.relative_to(tree).as_posix(): path for path in _tree(tree) if path != tree}

    def contents(path):
        with path.open("rb") as f:
            return hashlib.file_digest(f, "sha256").digest()

    def same(left, right, name):
        a, b = left.lstat(), right.lstat()
        if (a.st_mode, a.st_uid, a.st_gid, a.st_rdev) != (b.st_mode, b.st_uid, b.st_gid, b.st_rdev):
            raise ValueError(f"changed file metadata: {name}")
        if left.is_symlink():
            if os.readlink(left) != os.readlink(right):
                raise ValueError(f"changed existing link: {name}")
        elif stat.S_ISREG(a.st_mode):
            if name in COMPILED_FOR_PARTS:
                if not a.st_size or not b.st_size:
                    raise ValueError(f"changed file bytes: {name}")
                if contents(left) != contents(right):
                    by_design.append(name)
                return None
            if a.st_size != b.st_size:
                raise ValueError(f"changed file bytes: {name}")
            digest = contents(left)
            if digest != contents(right):
                raise ValueError(f"changed file bytes: {name}")
            return a.st_size, digest.hex()

    original, kept = inventory(full), inventory(base)
    required_packs = {name for name, row in layout.items() if row["packed"]}
    if {node.name for node in unpacked.iterdir()} != required_packs:
        raise ValueError("missing or unexpected extracted part")
    if release is not None and not re.fullmatch(r"v?[0-9][0-9A-Za-z.-]{0,62}", release):
        raise ValueError("invalid build label")
    moved = {}
    by_design = []  # Compiled for parts: other bytes, said rather than passed over.
    links = {}
    owners = {}
    manifests = {}
    for name in sorted(required_packs):
        row = layout[name]
        tree = unpacked/name
        if not tree.is_dir() or tree.is_symlink():
            raise ValueError(f"not an extracted part directory: {name}")
        actual = inventory(tree)
        header = actual.pop("pack.tsv", None)
        if header is None or header.is_symlink() or not header.is_file():
            raise ValueError(f"missing pack header: {name}")
        # The launcher needs the same identity in every pack from one build.
        # Check the generated records here, outside the launch hot path.
        with header.open("rb") as f:
            version, part_id, build = (f.readline(128) for _ in range(3))
        if version != b"birdpack\t1\n" or part_id != f"id\t{name}\n".encode():
            raise ValueError(f"wrong pack identity: {name}")
        try:
            label = build.decode("ascii").removeprefix("release\t").removesuffix("\n")
        except UnicodeDecodeError as exc:
            raise ValueError(f"invalid pack build label: {name}") from exc
        if (not re.fullmatch(r"v?[0-9][0-9A-Za-z.-]{0,62}", label)
                or build != f"release\t{label}\n".encode()):
            raise ValueError(f"invalid pack build label: {name}")
        if release is None:
            release = label
        if label != release:
            raise ValueError(f"wrong pack build label: {name}")
        ancestors = {parent.as_posix() for root in row["roots"] for parent in Path(root).parents
                     if parent != Path(".")}
        for ancestor in ancestors:
            candidate = actual.pop(ancestor, None)
            if candidate is None or candidate.is_symlink() or not candidate.is_dir():
                raise ValueError(f"missing pack ancestor: {name}: {ancestor}")
        if set(row["entries"]) != set(actual):
            raise ValueError(f"pack file inventory differs: {name}")
        moved.update(actual)
        owners.update((path, name) for path in actual)
        manifests[name] = (header, [])
        links.update(row["links"])
    if set(kept) != (set(original) - moved.keys()) | links.keys():
        raise ValueError("base file inventory differs")
    for name, left in original.items():
        if name in links:
            if not kept[name].is_symlink() or os.readlink(kept[name]) != links[name]:
                raise ValueError(f"wrong canonical mount link: {name}")
        right = moved[name] if name in moved else kept[name]
        regular = same(left, right, name)
        if name in owners:
            _, rows = manifests[owners[name]]
            if left.is_symlink():
                rows.append((name, f"link\t{os.readlink(left)}"))
            elif regular is not None:
                size, digest = regular
                rows.append((name, f"{size}\t{digest}"))
    # Reconstruct the exact writer inventory from the already compared
    # source bytes, without a second payload-hashing pass. A pack header
    # that describes different bytes must fail build-time readback as well.
    for part, (header, rows) in manifests.items():
        expected = f"birdpack\t1\nid\t{part}\nrelease\t{release}\n" + "".join(
            path + "\t" + row + "\n" for path, row in sorted(rows))
        expected = expected.encode()
        if header.stat().st_size != len(expected) or header.read_bytes() != expected:
            raise ValueError(f"wrong pack file manifest: {part}")
    return {"entries": len(original), "packed_entries": len(moved), "packs": len(required_packs),
            "compiled_for_parts": sorted(by_design)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("system", type=Path, help="full source-built SYSTEM, unpacked")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--split-to", type=Path, help="mutate a disposable SYSTEM tree and emit packs here")
    action.add_argument("--verify", nargs=2, metavar=("BASE", "UNPACKED_PARTS"),
                        help="compare the extracted base and named unpacked packs to SYSTEM")
    parser.add_argument("--release", help="build label (required with --split-to; optional expected label with --verify)")
    parser.add_argument("--writer", type=Path, default=Path(__file__).resolve().parent.parent.parent/"configurator/build-packs.py")
    args = parser.parse_args()
    if args.split_to is not None:
        if not args.release:
            parser.error("--split-to requires --release")
        writer = runpy.run_path(str(args.writer))["build_pack"]
        result = split(args.system, args.split_to, args.release, writer)
        print(f"Composed {len(result['archives'])} unsigned private alpha parts")
    elif args.verify:
        print(json.dumps(verify(args.system, *args.verify, release=args.release), sort_keys=True))
    else:
        print(json.dumps(plan(args.system), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
