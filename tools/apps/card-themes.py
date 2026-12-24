#!/usr/bin/env python3
"""Build and sign every theme the card image offers (docs/CHOICES.md).

usage: card-themes.py OUT APPS_KEY BUILD_KEY [ID ...]

A theme is an app in apps/ with a menu line in its app.tsv. Without an ID, all of
them. APPS_KEY is the private half of the build's apps.pub and BUILD_KEY the
build's own key, as for app.py pack. OUT is new and gets ID-NUMBER.birdapp
files, which image.py --apps puts into Bird/apps."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as tool

APPS = Path(__file__).resolve().parents[2]/"apps"


def themes(ids=()):
    found = {p.parent.name: tool.parse(p.read_text()) for p in sorted(APPS.glob("*/app.tsv"))}
    found = {name: a for name, a in found.items() if "menu" in a}
    missing = set(ids) - set(found)
    if missing:
        raise ValueError(f"not a theme: {', '.join(sorted(missing))}")
    return {name: a for name, a in found.items() if not ids or name in ids}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("apps_key", type=Path)
    parser.add_argument("build_key", type=Path)
    parser.add_argument("id", nargs="*")
    args = parser.parse_args()
    wanted = themes(args.id)
    args.out.mkdir(parents=True)
    for name, a in wanted.items():
        with tempfile.TemporaryDirectory(prefix="birdtheme-") as tmp:
            folder = Path(tmp)/name
            subprocess.run(["sh", APPS/name/"build.sh", folder], check=True)
            target = args.out/f"{name}-{a['number']}.birdapp"
            tool.pack(folder, args.apps_key.resolve(), target.resolve(), args.build_key.resolve())
            print(f"{target.name}: {target.stat().st_size} bytes")


if __name__ == "__main__":
    main()
