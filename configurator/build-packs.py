#!/usr/bin/env python3
"""Build birdOS packs (*.birdpack) and packs-manifest.json for one release.

A pack is a read-only SquashFS whose root mirrors SYSTEM paths, plus a
`pack.tsv` header (id, release, then path/bytes/sha256 per file). LZ4 is chosen
for decompression speed: packs are mounted on first use, never at boot.

Usage (on the Mac, after a release build):
  configurator/build-packs.py --system-root DIR --release ID --out DIR \
      [--portmaster-archive PortMaster.zip --portmaster-tools DIR64 DIR32] [--koreader-archive KOReader.zip] [--hdmi-dtb dtb.img]

--system-root is an unpacked SYSTEM tree (unsquashfs -d DIR SYSTEM).
The resulting directory is uploaded as release assets next to the base image;
the Pages workflow copies packs-manifest.json and *.birdpack to the site so the
configurator can fetch them same-origin.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("build_catalog", HERE / "build-catalog.py")
catalog = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(catalog)
_spec = importlib.util.spec_from_file_location("portmaster", HERE.parent / "generate-portmaster-provider-manifest.py")
provider = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(provider)

PROVIDER_MANIFEST = HERE.parent / "kernel/rocknix/stock-root/portmaster-provider.manifest.tsv"
BOOTSTRAP = "usr/config/PortMaster/release/PortMaster.zip"


def portmaster_bootstrap(source: pathlib.Path, target: pathlib.Path, manifest: pathlib.Path = PROVIDER_MANIFEST,
                         built: list[pathlib.Path] | None = None) -> int:
    """Build the exact one-unzip layout expected by prepare-ports.sh on an empty card."""
    rows = [line.split("\t") for line in manifest.read_text().splitlines()]
    revision = rows[1][1]
    archive = source.read_bytes()
    if (rows[0] != ["schema", provider.SCHEMA] or rows[1][0] != "revision" or
            not provider.REVISION_RE.fullmatch(revision) or
            rows[3][:3] != ["archive", str(len(archive)), provider.sha256(archive)]):
        raise ValueError(f"PortMaster.zip does not match the pinned {revision} archive")

    # birdOS's own builds of provider.BUILT, from the folders of one or two ABIs. Without
    # them the archive's stay and the manifest, which names ours, refuses the result.
    ours = provider.built_files(built) if built else {}
    expected = {row[1]: (int(row[2]), row[3]) for row in rows if row[0] == "file"}
    managed = {}
    seen = set()
    expanded = 0
    with zipfile.ZipFile(target, "x") as output:
        for name, data, mode in provider.provider_files(archive, revision):
            # Both font locations and the nested Python tree are already populated.
            # Leaving do_init would repeat the font copy on first use.
            # oga_controls is GPL without source, and preparing ports copies birdOS's over it.
            if (name in ("pylibs.zip", "resources/do_init", "oga_controls") or provider.other_cpu(name)
                    or name.startswith(provider.DROPPED_PREFIXES)):
                continue
            data = ours.get(name, data)
            if not provider.excluded(name):
                provider.add_file(managed, name, data)
            if name in seen:
                raise ValueError(f"duplicate PortMaster bootstrap path: {name}")
            seen.add(name)
            expanded += len(data)
            info = zipfile.ZipInfo("PortMaster/" + name)
            info.create_system = 3
            executable = mode & 0o111 or name in ("gptokeyb", "runtimes/love_11.5/love.aarch64")
            info.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
            output.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    if managed != expected:
        raise ValueError("expanded PortMaster files differ from the pinned provider manifest")
    return expanded


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pack_files(root: pathlib.Path, packs: dict[str, list[str]]) -> dict[str, list[str]]:
    """Inventory once, retaining the original traversal order and shared owners."""
    found = {pid: [] for pid in packs}
    if not any(packs.values()):
        return found

    def unreadable(error):
        raise error

    for dirpath, dirnames, filenames in os.walk(root, onerror=unreadable):
        parent = os.path.relpath(dirpath, root)
        # A match is below a declared directory or on the way to a prefix.
        candidates = packs if parent == "." else {
            pid: rules for pid, rules in packs.items()
            if any(p.startswith(parent + "/") or catalog.matches(parent, p) for p in rules)
        }
        if not candidates:
            dirnames.clear()
            continue
        dirnames.sort()
        for name in sorted(filenames):
            rel = name if parent == "." else os.path.join(parent, name)
            for pid, prefixes in candidates.items():
                if any(catalog.matches(rel, p) for p in prefixes):
                    found[pid].append(rel)
    return found


def build_pack(pid: str, files: list[str], root: pathlib.Path, extra: dict[str, pathlib.Path],
               release: str, out: pathlib.Path, mksquashfs: str, portmaster_archive: pathlib.Path | None = None,
               *, trees: tuple[str, ...] = (), compression: str = "lz4",
               portmaster_tools: list[pathlib.Path] | None = None) -> dict:
    options = {"lz4": ["-Xhc"], "zstd": ["-Xcompression-level", "19"]}
    if compression not in options:
        raise ValueError(f"unsupported pack compression: {compression}")
    with tempfile.TemporaryDirectory(prefix=f"birdpack-{pid}-") as tmp:
        stage = pathlib.Path(tmp) / "root"
        stage.mkdir()
        rows = []
        expanded = 0
        if trees:
            # Finalized source trees are already composed. Keep their empty
            # directories, relative links, modes, and shared hard links.
            if extra or portmaster_archive is not None:
                raise ValueError("cannot add or rebuild leaves inside finalized trees")
            inodes = {}

            def copy_linked(src, dst):
                st = os.stat(src)
                key = st.st_dev, st.st_ino
                if st.st_nlink > 1 and key in inodes:
                    os.link(inodes[key], dst)
                else:
                    shutil.copy2(src, dst)
                    if st.st_nlink > 1:
                        inodes[key] = dst

            for rel in trees:
                src, dst = root / rel, stage / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                if src.is_dir():
                    shutil.copytree(src, dst, symlinks=True, copy_function=copy_linked)
                else:
                    copy_linked(src, dst)
        sources = [(rel, root / rel) for rel in files] + sorted(extra.items())
        for rel, src in sources:
            dst = stage / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if trees:
                if src.is_symlink():
                    rows.append(f"{rel}\tlink\t{os.readlink(dst)}")
                    continue
            elif pid == "portmaster-runtime" and rel == BOOTSTRAP:
                if not portmaster_archive:
                    raise ValueError("missing pinned PortMaster archive")
                expanded = portmaster_bootstrap(portmaster_archive, dst, built=portmaster_tools)
                dst.chmod(0o644)
            elif src.is_symlink():
                os.symlink(os.readlink(src), dst)
                rows.append(f"{rel}\tlink\t{os.readlink(src)}")
                continue
            else:
                # Keep SYSTEM executable modes, not the builder's xattrs.
                shutil.copy(src, dst)
                if rel in extra:  # Standalone data archives and board trees.
                    dst.chmod(0o644)
            rows.append(f"{rel}\t{dst.stat().st_size}\t{sha256(dst)}")
        header = stage / "pack.tsv"
        header.write_text(f"birdpack\t1\nid\t{pid}\nrelease\t{release}\n" + "".join(r + "\n" for r in rows))
        # A private host umask must not make the root-owned pack inaccessible.
        header.chmod(0o644)
        for directory, _, _ in os.walk(stage):
            if not trees or pathlib.Path(directory) == stage or not any(
                    catalog.matches(pathlib.Path(directory).relative_to(stage).as_posix(), rel)
                    for rel in trees):
                os.chmod(directory, 0o755)
        target = out / f"{pid}.birdpack"
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        env = os.environ.copy()
        env.pop("SOURCE_DATE_EPOCH", None)  # Conflicts with explicit SquashFS timestamps.
        # An emulator's part is mounted for hours: a fragment cache would only hold memory.
        subprocess.run([mksquashfs, str(stage), str(target), "-comp", compression,
                        *options[compression], *(["-no-fragments"] if pid.startswith("core-") or pid in ("retroarch", "mpv", "openbor", "dsperate") else []),
                        "-noappend",
                        "-all-root", "-no-progress", "-quiet", "-mkfs-time", "0", "-all-time", "0"],
                       check=True, env=env)
    record = {"file": target.name, "bytes": target.stat().st_size, "sha256": sha256(target), "files": len(rows)}
    if expanded:
        record["expanded_bytes"] = expanded
    return record


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--system-root", type=pathlib.Path, required=True)
    ap.add_argument("--release", required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True, help="new or empty pack directory")
    ap.add_argument("--koreader-archive", type=pathlib.Path)
    ap.add_argument("--portmaster-archive", type=pathlib.Path, help="official PortMaster.zip pinned by birdOS")
    ap.add_argument("--portmaster-tools", type=pathlib.Path, nargs="+",
                    help="folders with birdOS's builds of PortMaster's helpers (tools/system/portmaster-tools.sh)")
    ap.add_argument("--hdmi-dtb", type=pathlib.Path, help="HDMI-on DTB for the dtb-hdmi-on add-on pack")
    ap.add_argument("--base-image", type=pathlib.Path, help="base card image to record in the manifest")
    ap.add_argument("--mksquashfs", default=shutil.which("mksquashfs") or "mksquashfs")
    ap.add_argument("--only", nargs="+", action="extend", help="require exactly these pack ids")
    args = ap.parse_args()

    packs = catalog.build_model()["packs"]
    selected = set(args.only or packs)
    unknown = selected - packs.keys()
    if unknown:
        ap.error("unknown pack: " + ", ".join(sorted(unknown)))
    for pid, flag, source in (
            ("portmaster-runtime", "--portmaster-archive", args.portmaster_archive),
            ("koreader", "--koreader-archive", args.koreader_archive),
            ("dtb-hdmi-on", "--hdmi-dtb", args.hdmi_dtb)):
        if pid not in selected:
            continue
        if source is None:
            if args.only:
                ap.error(f"{pid} requires {flag}")
            selected.remove(pid)
            print(f"skip {pid}: no {flag}", file=sys.stderr)
        elif source.is_symlink() or not source.is_file():
            ap.error(f"{flag} requires a regular file")
    if args.out.is_symlink() or (args.out.exists() and
                                 (not args.out.is_dir() or any(args.out.iterdir()))):
        ap.error("use a new or empty output directory")

    inventory = pack_files(args.system_root, {pid: packs[pid] for pid in sorted(selected)})
    for pid, files in inventory.items():
        if pid == "portmaster-runtime" and BOOTSTRAP not in files:
            ap.error(f"pack {pid}: missing SYSTEM bootstrap path {BOOTSTRAP}")
        if packs[pid] and not files:
            ap.error(f"pack {pid}: nothing in {args.system_root} matches {packs[pid]}")
        if pid.startswith("core-"):
            binary, = (p for p in packs[pid] if p.endswith(".so"))
            core = args.system_root / binary
            if binary not in files or core.is_symlink() or not core.is_file():
                ap.error(f"pack {pid}: missing regular core {binary}")

    manifest = {"schema": 1, "release": args.release, "packs": {}}
    if args.base_image:
        manifest["base"] = {"file": args.base_image.name, "bytes": args.base_image.stat().st_size,
                            "sha256": sha256(args.base_image)}
    # Do not expose a partial set or replace a prior pack beneath its manifest.
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        stage = pathlib.Path(tmp) / "packs"
        stage.mkdir()
        if args.out.exists():
            stage.chmod(stat.S_IMODE(args.out.stat().st_mode))
        for pid, files in inventory.items():
            extra: dict[str, pathlib.Path] = {}
            if pid == "koreader":
                extra["storage/bird-packs/koreader/" + args.koreader_archive.name] = args.koreader_archive
            if pid == "dtb-hdmi-on":
                extra["boot/dtb-hdmi-on.dtb"] = args.hdmi_dtb
            record = build_pack(pid, files, args.system_root, extra, args.release,
                                stage, args.mksquashfs, args.portmaster_archive,
                                portmaster_tools=args.portmaster_tools)
            manifest["packs"][pid] = record
            print(f"{pid}: {record['bytes']} bytes, {record['files']} files")
        (stage / "packs-manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
        stage.rename(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
