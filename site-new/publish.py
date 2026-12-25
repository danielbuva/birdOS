#!/usr/bin/env python3
"""Write the redesigned page to a folder of plain files.

    python3 -B site-new/publish.py OUT [--looks DIR]       OUT must be empty or not there yet

site/publish.py writes the data, pictures and download files as before, so a look marked "off" stays out.
The page's own files then take the place of the old ones.
The looks that run on the page are built by tools/look-web/build.py (clang, wasm-ld and Pillow, about a minute).
DIR keeps them: they are built again only when the commit is another one. The page links that commit as their source,
so what is published has to be committed and pushed.
"""
import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PAGE = ("index.html", "site.css", "app.js", "build.js", "screen.js", "live.js", "launcher.woff")


def git(*command):
    return subprocess.run(["git", "-C", ROOT, *command], check=True, capture_output=True, text=True).stdout.strip()


def live(out, built):
    """OUT/looks-live: one file for each look, what runs them, their licenses, and looks.json, the list of these."""
    commit, stamp = git("rev-parse", "HEAD"), built / "commit"
    changed = git("status", "--porcelain", "--", "launcher", "apps", "tools", "generate-launcher-catalog.py", "bird-library-index.py")
    if changed:
        print(f"Not committed, so the source the page links differs from what runs on it:\n{changed}", file=sys.stderr)
    if changed or not stamp.is_file() or stamp.read_text().strip() != commit:
        stamp.unlink(missing_ok=True)
        shutil.rmtree(built / "licenses", ignore_errors=True)
        subprocess.run([sys.executable, "-B", ROOT / "tools/look-web/build.py", built], check=True)
        stamp.write_text(commit + "\n")
    offered = json.loads((ROOT / "site/catalog.json").read_text(encoding="utf-8"))["offer"]["looks"]
    looks = {}
    (out / "licenses").mkdir(parents=True)
    shutil.copyfile(built / "look.mjs", out / "look.mjs")
    for look in sorted(look for look, about in offered.items() if not about.get("off")):
        shutil.copyfile(built / f"{look}.wasm", out / f"{look}.wasm")
        shutil.copytree(built / "licenses" / look, out / "licenses" / look)
        looks[look] = sorted(file.name for file in (out / "licenses" / look).iterdir())
        if not looks[look]:
            sys.exit(f"{look} has no license files")
    (out / "looks.json").write_text(json.dumps(dict(source=commit, looks=looks), separators=(",", ":")) + "\n", encoding="utf-8")


def main(out, built):
    spec = importlib.util.spec_from_file_location("site_publish", ROOT / "site/publish.py")
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    old.main(out)
    for name in PAGE:
        shutil.copyfile(HERE / name, out / name)
    with tempfile.TemporaryDirectory() as fresh:
        live(out / "looks-live", built or Path(fresh))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--looks", type=Path, metavar="DIR")
    given = parser.parse_args()
    main(given.out, given.looks)
