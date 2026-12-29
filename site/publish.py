#!/usr/bin/env python3
"""Write the public site to a folder of plain files, ready for any static server or GitHub Pages.

    python3 -B site/publish.py OUT [--looks DIR]     OUT must be empty or not there yet

DIR is what tools/look-web/build.py wrote: the looks that run on the page. A look that is not in it is a clip there.
The page links the checked out commit as the source of these programs, so build and publish what is committed and pushed.
Every app and every look is in OUT, with their pictures, but no file of a look marked "off" in the catalog.
.github/workflows/pages.yml runs this and puts OUT online. A new page file has to be added to PAGE.
"""
import argparse
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BACKDROP = ROOT / "firmware/assets/bird-launcher-backdrop.png"
APP_PICTURES = ROOT / "configurator/held/apps"
PAGE = ("index.html", "site.css", "app.js", "build.js", "screen.js", "live.js", "menu.js", "plans.js", "compose.js", "code.js", "codes.json", "catalog.json",
        "launcher.woff", "menu.png", "icon.svg", "favicon.png", "logo.svg", "social.png",
        "tangi.svg", "pad.js", "create.html", "create.js", "create.css")
# The theme maker (create.html): its parts, and what it takes from tools/ to make a theme's files in the page.
MAKER = {"create/model.js": "site/create/model.js", "create/templates.js": "site/create/templates.js",
         "create-lib/Nunito.ttf": "tools/pigeonholes/Nunito.ttf", "create-lib/Nunito-OFL.txt": "tools/pigeonholes/Nunito-OFL.txt",
         **{f"create-lib/es-theme/{n}.js": f"tools/es-theme/{n}.js" for n in ("convert", "theme", "xml", "layout", "systems", "pack")},
         **{f"create-lib/theme-script/{n}.js": f"tools/theme-script/{n}.js" for n in ("build", "compile")}}
# Released birdOS has these. The menu still calls them "later" (CLAIMS.md).
OPENED = {"manage.applications.store": "store"}


def apps(looks):
    out = {}
    for path in sorted(ROOT.glob("apps/*/app.tsv")):
        row, needs, rows = {}, [], []
        for line in path.read_text(encoding="utf-8").splitlines():
            key, *rest = line.split("\t")
            if key == "needs":
                needs += rest[:1]
            elif key == "row":
                rows.append(rest[:2])
            else:
                row[key] = rest[0] if rest else ""
        if row.get("menu") and (row["id"] not in looks or looks[row["id"]].get("off")):
            continue
        entry = dict(name=row["name"], about=row["about"], needs=needs, rows=rows,
                     roots=sorted({r[0].split(".")[0] for r in rows}))
        entry.update({k: row[k] for k in ("menu", "job", "pick") if row.get(k)})
        out[row["id"]] = entry
    return out


def menu():
    """What the menu on the page needs to be drawn as the launcher draws it."""
    nodes, settings, words = [], {}, {}
    for line in (ROOT / "launcher/menu.tsv").read_text(encoding="utf-8").splitlines():
        cells = line.split("\t")
        if not line or line.startswith("#"):
            continue
        if cells[1] in ("word", "code", "battery", "tiles"):
            settings.setdefault(cells[0], []).append([cells[2], cells[4]])
        elif len(cells) == 2:
            words[cells[0]] = cells[1]
        else:
            name, label, kind, target, part, _, page, *_ = cells + [""] * 5
            if name in OPENED:
                kind, target = "open", OPENED[name]
            if kind != "later":
                nodes.append([name, label, kind, target, part, page])
    source = (ROOT / "launcher/bird-launcher.c").read_text(encoding="utf-8")
    table = source[source.index("static const struct glyph font["):]
    table = table[:table.index("\n};")]
    font = {c.replace("\\", ""): [int(n) for n in rows.split(",")]
            for c, rows in re.findall(r"\['(\\?.)' - ' '\] = \{\{([0-9, ]+)\}\}", table)}
    marks = re.search(r"font_mark\[\] = \{([^}]+)\}", source).group(1)
    accented = re.search(r'^ACCENTED = "([^"]+)"', (ROOT / "generate-launcher-menu.py").read_text(encoding="utf-8"), re.M).group(1)
    letters = {c: font[c] for c in font if not c.islower()}
    # An accented letter is its own rows, and one more row above them.
    for i, c in enumerate(accented):
        letters[c] = font[chr(ord("a") + i)] + [int(marks.split(",")[i])]
    spec = importlib.util.spec_from_file_location("launcher_catalog", ROOT / "generate-launcher-catalog.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    languages = {}
    for code in json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))["menu"]["languages"]:
        rows = (ROOT / f"launcher/menu-text/{code}.tsv").read_text(encoding="utf-8").splitlines()
        said = dict(r.split("\t")[:2] for r in rows if r and not r.startswith("#"))
        # The preview's font has no Russian, Chinese, Japanese or Korean letters: it stays in English.
        if all(c in letters or c == " " for text in said.values() for c in text if ord(c) > 0x7F):
            languages[code] = said
    return dict(comment="Generated by site/publish.py from launcher/. Do not edit.", nodes=nodes, settings=settings,
                words=words, font=letters, systems=[[s.directory, s.name] for s in module.SYSTEMS if s.directory != "Ports"],
                languages=languages, card=demo_card())


def demo_card():
    """What the page's own menu lists: the card every demo uses (tools/look/demo.py)."""
    spec = importlib.util.spec_from_file_location("demo_card", ROOT / "tools/look/demo.py")
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    name = lambda path: path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    media = {kind: [[folder.split("/", 1)[1], [name(f) for f in files]] for folder, files in demo.MEDIA.items()
                    if folder.startswith(kind.upper() + "/")] for kind in ("listen", "read", "watch")}
    return dict(media, systems={"PS" if folder == "PSX" else folder: names for folder, names in demo.GAMES.items()},
                recent=[name(p) for p in reversed(demo.RECENT)], favorites=sorted(map(name, demo.FAVORITES), key=str.lower),
                collections=[[title, sorted(map(name, paths), key=str.lower)] for title, paths in sorted(demo.COLLECTIONS.items())])


def dump(path, value, indent=None):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=indent, separators=None if indent else (",", ":")) + "\n", encoding="utf-8")


def git(*command):
    return subprocess.run(["git", "-C", ROOT, *command], check=True, capture_output=True, text=True).stdout.strip()


def live(out, built, offered):
    """OUT/looks-live: a file for each look, what runs them, their licenses, and looks.json, the list live.js reads."""
    out.mkdir()
    looks, source = {}, ""
    if built:
        source = git("rev-parse", "HEAD")
        changed = git("status", "--porcelain", "--", "launcher", "apps", "tools", "bird-library-index.py")
        if changed:
            print(f"Not committed, so the source the page links differs from what runs on it:\n{changed}", file=sys.stderr)
        shutil.copyfile(built / "look.mjs", out / "look.mjs")
        if (built / "covers.bin").is_file():
            shutil.copyfile(built / "covers.bin", out / "covers.bin")
        for look in offered:
            if not (built / f"{look}.wasm").is_file():
                continue
            shutil.copyfile(built / f"{look}.wasm", out / f"{look}.wasm")
            shutil.copytree(built / "licenses" / look, out / "licenses" / look)
            looks[look] = sorted(file.name for file in (out / "licenses" / look).iterdir())
            if not looks[look]:
                sys.exit(f"{look} has no license files")
    clips = [look for look in offered if look not in looks]
    if clips:
        print(f"{len(looks)} looks run on the page. Clips: {' '.join(clips)}", file=sys.stderr)
    dump(out / "looks.json", dict(source=source, looks=looks))


def main(out, built=None):
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        sys.exit(f"{out} is not an empty folder")
    offer = json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))["offer"]
    out.mkdir(parents=True, exist_ok=True)
    for name in PAGE:
        shutil.copyfile(HERE / name, out / name)
    shutil.copyfile(BACKDROP, out / "backdrop.png")
    for look in offer["looks"].values():
        for key in ("picture", "clip"):
            if look.get(key) and not look.get("off"):
                to = out / look[key]
                to.parent.mkdir(exist_ok=True)
                shutil.copyfile(HERE / look[key], to)
    live(out / "looks-live", built, sorted(look for look, about in offer["looks"].items() if not about.get("off")))
    for name, source in MAKER.items():
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / source, out / name)
    # The menu the theme maker runs. It is not one of the looks to pick, so looks.json does not list it.
    if built and (built / "plumage.wasm").is_file():
        shutil.copyfile(built / "plumage.wasm", out / "looks-live/plumage.wasm")
        shutil.copytree(built / "licenses/plumage", out / "looks-live/licenses/plumage")
    listed = apps(offer["looks"])
    (out / "apps").mkdir()
    for name, app in listed.items():
        picture = APP_PICTURES / f"{name}.png"
        if picture.is_file():
            app["picture"] = f"apps/{name}.png"
            shutil.copyfile(picture, out / app["picture"])
    dump(out / "apps.json", listed)
    dump(out / "menu-data.json", menu())
    # A part that is off (configurator/options.json) leaves no file here.
    if offer["parts"]["background"]:
        shutil.copyfile(BACKDROP, out / "default-background.png")
        for name in ("themes.json", "menu-colors.js"):
            shutil.copyfile(HERE / name, out / name)
    # A testers' build, encrypted (configurator/testers.py). Nothing here can be read without their link.
    if (HERE / "testers").is_dir():
        shutil.copytree(HERE / "testers", out / "testers")
    if offer["download"]:
        shutil.copyfile(ROOT / "tools/system/credits.txt", out / "credits.txt")
        # pages.yml fetches and checks these first. A release without them is not a site to put online.
        for name in ("card", "update"):
            shutil.copytree(HERE / name, out / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--looks", type=Path, metavar="DIR")
    given = parser.parse_args()
    main(given.out, given.looks)
