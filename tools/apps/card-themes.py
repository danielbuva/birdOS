#!/usr/bin/env python3
"""Build and sign every theme the card image offers (docs/CHOICES.md).

usage: card-themes.py [--number N] OUT APPS_KEY BUILD_KEY [ID ...]

A theme is an app in apps/ with a menu line in its app.tsv. Without an ID, all of
them but the ones HELD says why not, and the program a new card starts with in place
of its theme (apps/welcome/start), which is packed as a theme is. A look is made for one build's menu, so a
release gives all of them its own number: then the ones in an update are always
newer than the ones on a card. APPS_KEY is the private half of the build's apps.pub and BUILD_KEY the
build's own key, as for app.py pack. OUT is new and gets ID-NUMBER.birdapp
files, which image.py --apps puts into Bird/apps."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as tool
import names as check

HELD = {"artbook": "its art may not be passed on (apps/artbook/README.md)",
        "phoebe": "waits for dani and the painter (apps/phoebe/README.md)"}
APPS = Path(__file__).resolve().parents[2]/"apps"
# Where a package is built from, when not apps/ID.
FOLDERS = {"welcome": APPS/"welcome/start"}


def themes(ids=()):
    found = {p.parent.name: tool.parse(p.read_text()) for p in sorted(APPS.glob("*/app.tsv"))}
    found.update({name: tool.parse((folder/"app.tsv").read_text()) for name, folder in FOLDERS.items()})
    found = {name: a for name, a in found.items() if "menu" in a}
    missing = set(ids) - set(found)
    if missing:
        raise ValueError(f"not a theme: {', '.join(sorted(missing))}")
    return {name: a for name, a in found.items() if (name in ids if ids else name not in HELD)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--number", type=int)
    parser.add_argument("out", type=Path)
    parser.add_argument("apps_key", type=Path)
    parser.add_argument("build_key", type=Path)
    parser.add_argument("id", nargs="*")
    args = parser.parse_args()
    wanted = themes(args.id)
    args.out.mkdir(parents=True)
    def make(name):
        with tempfile.TemporaryDirectory(prefix="birdtheme-") as tmp:
            folder = Path(tmp)/name
            subprocess.run(["sh", FOLDERS.get(name, APPS/name)/"build.sh", folder], check=True)
            number = args.number or wanted[name]["number"]
            listed = folder/"app.tsv"
            listed.write_text(re.sub(r"(?m)^number\t.*$", f"number\t{number}", listed.read_text()))
            target = args.out/f"{name}-{number}.birdapp"
            tool.pack(folder, args.apps_key.resolve(), target.resolve(), args.build_key.resolve())
        # From the finished file: nobody's list of games may be in it.
        check.empty(target)
        return target

    # Each compiles in its own folder, and the same source gives the same file.
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for target in pool.map(make, wanted):
            print(f"{target.name}: {target.stat().st_size} bytes", flush=True)


if __name__ == "__main__":
    main()
