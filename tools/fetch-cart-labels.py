#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fetch cartridge shelf labels on the host with the card in card mode.

    python3 tools/fetch-cart-labels.py --data /Volumes/BIRD-DATA
    python3 tools/fetch-cart-labels.py --data /Volumes/BIRD-DATA --only NES --limit 5 --by-name

The first run caches a pinned slot-nes-snes checkout. Its GPL-3 fetcher runs
as a separate process and inherits your ScreenScraper environment variables.
Upstream reads ScreenScraper credentials from SS_DEVID/SS_DEVPASSWORD (optional SS_SSID/SS_SSPASSWORD).
PNGs go to Bird/labels and the shelf pack and inventory determine cart.birdlabels.
"""

from __future__ import annotations

import argparse
import ast
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

FIRMWARE = Path(__file__).resolve().parents[1] / "firmware"
sys.path.insert(0, str(FIRMWARE))
import cart_labels  # noqa: E402

URL = "https://github.com/felipecpaiva/slot-nes-snes"
PIN = "698929787fac68cef8c20be0ef760f76ab39e1ef"


def cached_upstream() -> Path:
    if sys.platform == "darwin":
        cache = Path.home() / "Library/Caches"
    else:
        cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    repo = cache / "birdOS/slot-nes-snes"
    if repo.exists():
        git = ["git", "-C", repo]
        if not (repo / ".git").exists() or subprocess.check_output(
                [*git, "rev-parse", "HEAD"], text=True).strip() != PIN:
            raise ValueError(f"{repo}: expected checkout at {PIN}, refusing to replace it")
        if subprocess.check_output([*git, "status", "--porcelain", "--untracked-files=all"]):
            raise ValueError(f"{repo}: dirty checkout, save your changes and clean it first")
        return repo

    # Fetch only the pinned revision and publish the checkout once complete.
    repo.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=repo.parent) as tmp:
        clone = Path(tmp) / repo.name
        subprocess.run(["git", "init", "-q", clone], check=True)
        git = ["git", "-C", clone]
        subprocess.run([*git, "remote", "add", "origin", URL], check=True)
        subprocess.run([*git, "fetch", "--depth=1", "origin", PIN], check=True)
        subprocess.run([*git, "checkout", "--detach", PIN], check=True)
        clone.rename(repo)
    return repo


def read_systems(script: Path) -> set[str]:
    # Only the keys are literals. The values include expressions using globals.
    try:
        module = ast.parse(script.read_bytes(), filename=str(script))
    except SyntaxError as exc:
        raise ValueError(f"{script}: cannot parse SYSTEMS: {exc}") from exc
    for node in module.body:
        if (isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict)
                and any(isinstance(t, ast.Name) and t.id == "SYSTEMS" for t in node.targets)):
            keys = node.value.keys
            if keys and all(isinstance(k, ast.Constant) and isinstance(k.value, str) for k in keys):
                return {k.value for k in keys}
    raise ValueError(f"{script}: expected a SYSTEMS dictionary with literal string keys")


def link_games(roms: Path, games: Path, systems: set[str]) -> dict[str, str]:
    """Mirror the pinned fetcher's flat card scan and remember each source folder."""
    folders = {}
    games.mkdir()
    if not roms.is_dir():
        return folders
    for folder in roms.iterdir():
        system = cart_labels.UPSTREAM_FOLDERS.get(folder.name, folder.name)
        if folder.name.startswith(".") or system not in systems or not folder.is_dir():
            continue
        if system in folders:
            raise ValueError(f"both {folders[system]} and {folder.name} map to {system}")
        folders[system] = folder.name
        target = games / system
        target.mkdir()
        for rom in folder.iterdir():
            if not rom.name.startswith(".") and rom.is_file():
                (target / rom.name).symlink_to(rom)
    return folders


def data_root(path: Path) -> Path:
    data = path.expanduser().resolve()
    # On a case-insensitive Mac, /Volumes/Bird can be the BIRD mount itself.
    # Check the names returned by the directory, including their actual case.
    if path.name.upper() != "BIRD" and data.name.upper() != "BIRD" and data.is_dir():
        markers = {p.name for p in data.iterdir() if p.name in ("ROMS", "Bird", "BIRD") and p.is_dir()}
        if markers and "BIRD" not in markers:
            return data
    raise ValueError("--data must be the BIRD-DATA root containing ROMS/ or Bird/, never BIRD")


def check_destination(data: Path, directory: Path) -> None:
    if data not in directory.resolve().parents:
        raise ValueError(f"{directory}: refusing to write outside BIRD-DATA")


def copy_labels(card: Path, data: Path, folders: dict[str, str], force: bool) -> None:
    copied = skipped = 0
    for system, folder in folders.items():
        source = card / "Labels" / system
        for png in source.glob("*.png"):
            if png.name.startswith(".") or not png.is_file():
                continue
            dest = data / "Bird/labels" / folder / png.name
            check_destination(data, dest.parent)
            if not force and os.path.lexists(dest):
                skipped += 1
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = tempfile.NamedTemporaryFile(dir=dest.parent, delete=False)
            try:
                with tmp, png.open("rb") as src:
                    shutil.copyfileobj(src, tmp)
                os.replace(tmp.name, dest)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
            copied += 1
    print(f"Labels: {copied} copied, {skipped} skipped", flush=True)


def build_labels(data: Path) -> None:
    bird = data / "Bird"
    pack = bird / "themes/cart.birdtheme"
    inventory = bird / "library/inventory.tsv"
    if not pack.is_file():
        print(f"Skipping build: missing {pack}. Deploy a cart theme and rerun.")
    elif not inventory.is_file():
        print(f"Skipping build: missing {inventory}. Let the library index run and rerun.")
    else:
        check_destination(data, pack.parent)
        subprocess.run([sys.executable, FIRMWARE / "generate-cart-labels.py",
                        "--pack", pack, "--inventory", inventory, "--labels", bird / "labels",
                        "-o", pack.with_suffix(".birdlabels")], check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, type=Path, help="mounted BIRD-DATA root")
    ap.add_argument("--upstream", type=Path, help="use a trusted local slot-nes-snes checkout without Git")
    ap.add_argument("--by-name", action="store_true", help="also search by name")
    ap.add_argument("--limit", type=int, help="limit matches per system")
    ap.add_argument("--only", help="one upstream system (e.g. NES) or ROM stem")
    ap.add_argument("--dry-run", action="store_true", help="preview without copying or building")
    ap.add_argument("--force", action="store_true", help="replace existing label PNGs")
    ap.add_argument("--no-build", action="store_true", help="skip generating cart.birdlabels")
    args = ap.parse_args()
    data = data_root(args.data)
    script = (args.upstream or cached_upstream()) / "tools/fetch-labels.py"
    systems = read_systems(script)
    flags = []
    if args.by_name:
        flags.append("--by-name")
    if args.limit is not None:
        flags.extend(["--limit", str(args.limit)])
    if args.only is not None:
        flags.extend(["--only", args.only])
    if args.dry_run:
        flags.append("--dry-run")
    with tempfile.TemporaryDirectory(prefix="bird-labels-") as tmp:
        card = Path(tmp)
        folders = link_games(data / "ROMS", card / "Games", systems)
        subprocess.run([sys.executable, script, "--card", card, *flags], check=True)
        if not args.dry_run:
            copy_labels(card, data, folders, args.force)
    if not args.dry_run and not args.no_build:
        build_labels(data)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"fetch-cart-labels: {exc}")
