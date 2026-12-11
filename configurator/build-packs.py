#!/usr/bin/env python3
"""Build birdOS packs (*.birdpack) and packs-manifest.json for one release.

A pack is a read-only LZ4 squashfs whose root mirrors SYSTEM paths, plus a
`pack.tsv` header (id, release, then path/bytes/sha256 per file). LZ4 is chosen
for decompression speed: packs are mounted on first use, never at boot.

Usage (on the Mac, after a release build):
  configurator/build-packs.py --system-root DIR --release ID --out DIR \
      [--koreader-archive KOReader.zip] [--hdmi-dtb dtb.img]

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
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("build_catalog", HERE / "build-catalog.py")
catalog = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(catalog)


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
               release: str, out: pathlib.Path, mksquashfs: str) -> dict:
    with tempfile.TemporaryDirectory(prefix=f"birdpack-{pid}-") as tmp:
        stage = pathlib.Path(tmp) / "root"
        stage.mkdir()
        rows = []
        sources = [(rel, root / rel) for rel in files] + sorted(extra.items())
        for rel, src in sources:
            dst = stage / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_symlink():
                os.symlink(os.readlink(src), dst)
                rows.append(f"{rel}\tlink\t{os.readlink(src)}")
                continue
            shutil.copy2(src, dst)
            rows.append(f"{rel}\t{dst.stat().st_size}\t{sha256(dst)}")
        (stage / "pack.tsv").write_text(f"birdpack\t1\nid\t{pid}\nrelease\t{release}\n" + "".join(r + "\n" for r in rows))
        target = out / f"{pid}.birdpack"
        target.unlink(missing_ok=True)
        subprocess.run([mksquashfs, str(stage), str(target), "-comp", "lz4", "-Xhc", "-noappend",
                        "-all-root", "-no-progress", "-quiet", "-mkfs-time", "0", "-all-time", "0"],
                       check=True)
    return {"file": target.name, "bytes": target.stat().st_size, "sha256": sha256(target), "files": len(rows)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--system-root", type=pathlib.Path, required=True)
    ap.add_argument("--release", required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--koreader-archive", type=pathlib.Path)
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
        if prefixes and not files:
            raise SystemExit(f"pack {pid}: nothing in {args.system_root} matches {prefixes}")
        manifest["packs"][pid] = build_pack(pid, files, args.system_root, extra, args.release,
                                            args.out, args.mksquashfs)
        print(f"{pid}: {manifest['packs'][pid]['bytes']} bytes, {manifest['packs'][pid]['files']} files")
    (args.out / "packs-manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
