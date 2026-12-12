#!/usr/bin/env python3
"""Build birdOS packs (*.birdpack) and packs-manifest.json for one release.

A pack is a read-only LZ4 squashfs whose root mirrors SYSTEM paths, plus a
`pack.tsv` header (id, release, then path/bytes/sha256 per file). LZ4 is chosen
for decompression speed: packs are mounted on first use, never at boot.

Usage (on the Mac, after a release build):
  configurator/build-packs.py --system-root DIR --release ID --out DIR \
      [--portmaster-archive PortMaster.zip] [--koreader-archive KOReader.zip] [--hdmi-dtb dtb.img]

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


def portmaster_bootstrap(source: pathlib.Path, target: pathlib.Path, manifest: pathlib.Path = PROVIDER_MANIFEST) -> int:
    """Build the exact one-unzip layout expected by prepare-ports.sh on an empty card."""
    rows = [line.split("\t") for line in manifest.read_text().splitlines()]
    revision = rows[1][1]
    archive = source.read_bytes()
    if (rows[0] != ["schema", provider.SCHEMA] or rows[1][0] != "revision" or
            not provider.REVISION_RE.fullmatch(revision) or
            rows[3][:3] != ["archive", str(len(archive)), provider.sha256(archive)]):
        raise ValueError(f"PortMaster.zip does not match the pinned {revision} archive")

    expected = {row[1]: (int(row[2]), row[3]) for row in rows if row[0] == "file"}
    managed = {}
    seen = set()
    expanded = 0
    with zipfile.ZipFile(target, "x") as output:
        for name, data, mode in provider.provider_files(archive, revision):
            # Both font locations and the nested Python tree are already populated.
            # Leaving do_init would repeat the font copy on first use.
            if name in ("pylibs.zip", "resources/do_init"):
                continue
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


def pack_files(root: pathlib.Path, prefixes: list[str]) -> list[str]:
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            rel = os.path.relpath(os.path.join(dirpath, name), root)
            if any(catalog.matches(rel, p) for p in prefixes):
                found.append(rel)
    return found


def build_pack(pid: str, files: list[str], root: pathlib.Path, extra: dict[str, pathlib.Path],
               release: str, out: pathlib.Path, mksquashfs: str, portmaster_archive: pathlib.Path | None = None) -> dict:
    with tempfile.TemporaryDirectory(prefix=f"birdpack-{pid}-") as tmp:
        stage = pathlib.Path(tmp) / "root"
        stage.mkdir()
        rows = []
        expanded = 0
        sources = [(rel, root / rel) for rel in files] + sorted(extra.items())
        for rel, src in sources:
            dst = stage / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if pid == "portmaster-runtime" and rel == BOOTSTRAP:
                if not portmaster_archive:
                    raise ValueError("missing pinned PortMaster archive")
                expanded = portmaster_bootstrap(portmaster_archive, dst)
            elif src.is_symlink():
                os.symlink(os.readlink(src), dst)
                rows.append(f"{rel}\tlink\t{os.readlink(src)}")
                continue
            else:
                shutil.copy2(src, dst)
            rows.append(f"{rel}\t{dst.stat().st_size}\t{sha256(dst)}")
        (stage / "pack.tsv").write_text(f"birdpack\t1\nid\t{pid}\nrelease\t{release}\n" + "".join(r + "\n" for r in rows))
        target = out / f"{pid}.birdpack"
        target.unlink(missing_ok=True)
        subprocess.run([mksquashfs, str(stage), str(target), "-comp", "lz4", "-Xhc", "-noappend",
                        "-all-root", "-no-progress", "-quiet", "-mkfs-time", "0", "-all-time", "0"],
                       check=True)
    record = {"file": target.name, "bytes": target.stat().st_size, "sha256": sha256(target), "files": len(rows)}
    if expanded:
        record["expanded_bytes"] = expanded
    return record


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--system-root", type=pathlib.Path, required=True)
    ap.add_argument("--release", required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--koreader-archive", type=pathlib.Path)
    ap.add_argument("--portmaster-archive", type=pathlib.Path, help="official PortMaster.zip pinned by birdOS")
    ap.add_argument("--hdmi-dtb", type=pathlib.Path, help="HDMI-on DTB for the dtb-hdmi-on add-on pack")
    ap.add_argument("--base-image", type=pathlib.Path, help="base card image to record in the manifest")
    ap.add_argument("--mksquashfs", default=shutil.which("mksquashfs") or "mksquashfs")
    ap.add_argument("--only", nargs="*", help="build only these pack ids")
    args = ap.parse_args()

    model = catalog.build_model()
    args.out.mkdir(parents=True, exist_ok=True)
    manifest = {"schema": 1, "release": args.release, "packs": {}}
    if args.base_image:
        manifest["base"] = {"file": args.base_image.name, "bytes": args.base_image.stat().st_size,
                            "sha256": sha256(args.base_image)}
    for pid, prefixes in sorted(model["packs"].items()):
        if args.only and pid not in args.only:
            continue
        extra: dict[str, pathlib.Path] = {}
        if pid == "portmaster-runtime" and not args.portmaster_archive:
            if args.only:
                ap.error("portmaster-runtime requires --portmaster-archive")
            print("skip portmaster-runtime: no --portmaster-archive", file=sys.stderr)
            continue
        if pid == "koreader":
            if not args.koreader_archive:
                print("skip koreader: no --koreader-archive", file=sys.stderr)
                continue
            extra["storage/bird-packs/koreader/" + args.koreader_archive.name] = args.koreader_archive
        if pid == "dtb-hdmi-on":
            if not args.hdmi_dtb:
                print("skip dtb-hdmi-on: no --hdmi-dtb", file=sys.stderr)
                continue
            extra["boot/dtb-hdmi-on.dtb"] = args.hdmi_dtb
        files = pack_files(args.system_root, prefixes) if prefixes else []
        if pid == "portmaster-runtime" and BOOTSTRAP not in files:
            raise SystemExit(f"pack {pid}: missing SYSTEM bootstrap path {BOOTSTRAP}")
        if prefixes and not files:
            raise SystemExit(f"pack {pid}: nothing in {args.system_root} matches {prefixes}")
        manifest["packs"][pid] = build_pack(pid, files, args.system_root, extra, args.release,
                                            args.out, args.mksquashfs, args.portmaster_archive)
        print(f"{pid}: {manifest['packs'][pid]['bytes']} bytes, {manifest['packs'][pid]['files']} files")
    (args.out / "packs-manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
