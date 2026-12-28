#!/usr/bin/env python3
"""Build/check a Pages-compatible pack set; optionally upload to an existing draft."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
REPO = "danielbuva/birdOS"
MANIFEST = "packs-manifest.json"
PAGES_CAP = 100_000_000
PACK_ID = re.compile(r"[a-z0-9][a-z0-9-]*")
TAG = re.compile(r"v[0-9][A-Za-z0-9._-]*")


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate manifest key: {key}")
        obj[key] = value
    return obj


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def checked_assets(directory, tag, approved):
    """Return only the approved, release-matched assets, with manifest last."""
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("expected a real pack directory")
    manifest = directory / MANIFEST
    if manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size > (1 << 20):
        raise ValueError("expected a regular pack manifest, at most 1 MiB")
    data = json.loads(manifest.read_bytes(), object_pairs_hook=unique_object)
    if not isinstance(data, dict) or type(data.get("schema")) is not int or data["schema"] != 1:
        raise ValueError("expected pack manifest schema 1")
    if data.get("release") != tag:
        raise ValueError("manifest release does not match requested tag")
    packs = data.get("packs")
    if not isinstance(packs, dict) or set(packs) != set(approved) or not approved:
        raise ValueError("manifest pack IDs do not match the approved set")

    assets = []
    for pid in sorted(packs):
        if not PACK_ID.fullmatch(pid):
            raise ValueError(f"invalid pack ID: {pid}")
        info = packs[pid]
        name = pid + ".birdpack"
        path = directory / name
        if not isinstance(info, dict) or info.get("file") != name:
            raise ValueError(f"{pid}: unexpected asset name")
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"{pid}: expected regular asset")
        size = path.stat().st_size
        if not 0 < size < PAGES_CAP or type(info.get("bytes")) is not int or info["bytes"] != size:
            raise ValueError(f"{pid}: invalid size or exceeds Pages cap")
        if info.get("sha256") != sha256(path):
            raise ValueError(f"{pid}: SHA-256 mismatch")
        assets.append(path)
    if {p.name for p in directory.iterdir()} != {MANIFEST, *(p.name for p in assets)}:
        raise ValueError("unexpected files in pack directory")
    return [*assets, manifest]


def upload_draft(tag, assets, run=subprocess.run):
    """Upload only to a matching existing draft. Never overwrite or publish."""
    def draft():
        result = run(["gh", "release", "view", tag, "--repo", REPO, "--json",
                      "isDraft,tagName,assets"], check=True, capture_output=True, text=True)
        data = json.loads(result.stdout)
        if data.get("isDraft") is not True or data.get("tagName") != tag:
            raise ValueError("upload requires the named existing draft release")
        rows = data.get("assets")
        if not isinstance(rows, list):
            raise ValueError("draft response has no asset inventory")
        by_name = {}
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("name"), str) or row["name"] in by_name:
                raise ValueError("invalid draft asset inventory")
            by_name[row["name"]] = row
        return by_name

    def verify_uploaded(actual, expected):
        for name, (size, digest) in expected.items():
            row = actual.get(name, {})
            if (row.get("state") != "uploaded" or type(row.get("size")) is not int
                    or row["size"] != size or row.get("digest") != digest):
                raise ValueError(f"{name}: GitHub asset state, size or SHA-256 does not match")

    def pages_assets(rows):
        # Match the filenames downloaded by the Pages workflow. Ordinary
        # release artifacts (OS images, checksums, etc.) are independent.
        return {name for name in rows if name == MANIFEST or name.endswith(".birdpack")}

    expected = {p.name: (p.stat().st_size, "sha256:"+sha256(p)) for p in assets}
    names = set(expected)
    if pages_assets(draft()):
        raise ValueError("draft already contains Pages pack assets; no overwrite attempted")
    prefix = ["gh", "release", "upload", tag, "--repo", REPO]
    run(prefix + [str(p.resolve()) for p in assets[:-1]], check=True)
    present = draft()
    if pages_assets(present) != names - {MANIFEST}:
        raise ValueError("draft pack inventory changed; manifest was not uploaded")
    verify_uploaded(present, {p.name:expected[p.name] for p in assets[:-1]})
    run(prefix + [str(assets[-1].resolve())], check=True)
    final = draft()
    if pages_assets(final) != names:
        raise ValueError("final draft Pages pack inventory does not match approved assets")
    verify_uploaded(final, expected)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tag", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--only", nargs="+", required=True, metavar="PACK")
    p.add_argument("--system-root", type=Path, help="build first from this unpacked, approved SYSTEM")
    for key in ("base-image", "koreader-archive", "portmaster-archive", "hdmi-dtb", "mksquashfs"):
        p.add_argument("--"+key)
    p.add_argument("--portmaster-tools", nargs="+")
    p.add_argument("--upload", action="store_true", help="upload to the named existing draft")
    args = p.parse_args()
    if not TAG.fullmatch(args.tag):
        p.error("expected an explicit version tag starting with v and a digit")
    if len(set(args.only)) != len(args.only) or not all(PACK_ID.fullmatch(x) for x in args.only):
        p.error("expected unique approved pack IDs")
    flags = ("base_image", "koreader_archive", "portmaster_archive", "hdmi_dtb", "mksquashfs")
    from sys import executable
    try:
        if args.system_root:
            command = [executable, str(ROOT / "configurator/build-packs.py"),
                       "--system-root", str(args.system_root), "--release", args.tag,
                       "--out", str(args.out), "--only", *args.only]
            for key in flags:
                if value := getattr(args, key):
                    command.extend(("--"+key.replace("_", "-"), value))
            if args.portmaster_tools:
                command.extend(("--portmaster-tools", *args.portmaster_tools))
            subprocess.run(command, check=True)
        elif any(getattr(args, key) for key in flags):
            p.error("builder options require --system-root")
        assets = checked_assets(args.out, args.tag, args.only)
        if args.upload:
            upload_draft(args.tag, assets)
            print(f"Checked and uploaded {len(assets)} assets to draft {args.tag}")
        else:
            print(f"Checked {len(assets)} assets for {args.tag}; no upload")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError) as err:
        p.exit(2, f"release-pack-assets: {err}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
