#!/usr/bin/env python3
"""Make catalog.tsv, the free games the app offers, from pinned collections
whose terms allow handing a game out. Nothing of them is stored here or hosted
by birdOS: the handheld fetches each file from its collection and checks it.

catalog.py FOLDER   FOLDER holds clones or unpacked trees named database,
chip8Archive and wasm4 at the pinned revisions, and freedoom-0.13.0.zip."""
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import quote

HUB = "d345ef2a03a97ede6977c7130e7055e065afa87d"
CHIP8 = "761e3ffc63f43e6a849e80714122feff2afca208"
WASM4 = "9d6c962785cfe3719d0245fd279ecbe98a4dbb63"
RAW = "https://raw.githubusercontent.com"
FREEDOOM = "https://github.com/freedoom/freedoom/releases/download/v0.13.0/freedoom-0.13.0.zip"
# Licenses a Homebrew Hub entry names under which anyone may pass the game on.
# An entry without one is left out.
LICENSES = {
    "0BSD", "Apache-2.0", "BSD-3-Clause", "CC-BY-NC-4.0", "CC-BY-NC-ND-4.0", "CC-BY-NC-SA",
    "CC-BY-NC-SA-4.0", "CC-BY-SA 4.0", "GPL-2.0-or-later", "GPL-3.0", "GPL-3.0-only",
    "GPL-3.0-or-later", "MIT", "MIT / CC-BY-4.0 (Assets)", "Unlicense", "WTFPL-2.0", "ZLib", "Zlib",
}


# Left out after the license check: each carries someone else's work, which the
# uploader's license can't cover.
LEFT_OUT = {("WASM4", "Nyancat"), ("WASM4", "Comic Sans"), ("WASM4", "Wasm4 Gbvgm Player"),
            ("GBC", "CatMario-GB")}
# The assets of these two are under another license than the code.
ASSETS = {("GB", "Bit Bang"), ("GB", "Game (Boy) of Life")}


def tidy(rows):
    """What the collections' own notes get wrong or leave out, over finished rows."""
    for r in rows:
        system, name, size, digest, license_, title, author, url, member = r
        if (system, title) in LEFT_OUT:
            continue
        license_ = {"ZLib": "Zlib", "CC-BY-SA 4.0": "CC-BY-SA-4.0"}.get(license_, license_)
        if (system, title) in ASSETS and "assets" not in license_:
            license_ += ", CC-BY-SA-4.0 assets"
        if author == "your name here":
            author = "-"
        # An author written as a record instead of a name, flattened by plain().
        record = re.match(r"'name' '([^']+)'", author)
        yield (system, name, size, digest, license_, title, record[1] if record else author, url, member)


def plain(text):
    """The menu's letters, and safe as a file name on the card."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^A-Za-z0-9 !&'(),.-]+", " ", text)
    return " ".join(text.split()).strip(". ")[:60]


def row(system, name, data, license_, title, author, url, member="-"):
    return (system, name, str(len(data)), hashlib.sha256(data).hexdigest(), license_,
            title, author or "-", url, member)


def hub(root):
    for entry in sorted((root/"entries").glob("*/game.json")):
        game = json.loads(entry.read_text())
        license_ = game.get("license") or game.get("gameLicense")
        if license_ not in LICENSES or game.get("typetag") not in ("game", "demo"):
            continue
        files = [f for f in game.get("files", []) if f.get("playable")]
        if not files:
            continue
        file = next((f for f in files if f.get("default")), files[0])["filename"]
        suffix = Path(file).suffix.lower()
        system = {".gb": "GB", ".gbc": "GBC"}.get(suffix)
        title = plain(game.get("title", ""))
        path = entry.parent/file
        if not system or not title or not path.is_file():
            continue
        author = game.get("developer")
        author = ", ".join(map(str, author)) if isinstance(author, list) else str(author or "")
        url = f"{RAW}/gbdev/database/{HUB}/entries/{quote(entry.parent.name)}/{quote(file)}"
        yield row(system, title + suffix, path.read_bytes(), license_, title, plain(author), url)


def chip8(root):
    programs = json.loads((root/"programs.json").read_text())
    for key, game in sorted(programs.items()):
        path = root/"roms"/(key + ".ch8")
        title = plain(game.get("title", ""))
        if path.is_file() and title:
            yield row("CHIP8", title + ".ch8", path.read_bytes(), "CC0-1.0", title,
                      plain(", ".join(game.get("authors", []))),
                      f"{RAW}/JohnEarnest/chip8Archive/{CHIP8}/roms/{quote(path.name)}")


def wasm4(root):
    folder = root/"site/static/carts"
    for path in sorted(folder.glob("*.wasm")):
        notes = path.with_suffix(".md")
        head = dict(re.findall(r"^(title|author|github):\s*(.+?)\s*$",
                               notes.read_text() if notes.is_file() else "", re.M))
        title = plain(head.get("title", path.stem.replace("-", " ").title()).strip("\"'"))
        author = plain(head.get("author", head.get("github", "")).strip("\"'"))
        yield row("WASM4", title + ".wasm", path.read_bytes(), "CC-BY-NC-SA-4.0", title, author,
                  f"{RAW}/aduros/wasm4/{WASM4}/site/static/carts/{quote(path.name)}")


def freedoom(archive):
    data = archive.read_bytes()
    for number in (1, 2):
        yield row("DOOM", f"Freedoom Phase {number}.wad", data, "BSD-3-Clause",
                  f"Freedoom Phase {number}", "Freedoom project", FREEDOOM,
                  f"freedoom-0.13.0/freedoom{number}.wad")


def main():
    root = Path(sys.argv[1])
    rows, names = [], set()
    for found in (*hub(root/"database"), *chip8(root/"chip8Archive"), *wasm4(root/"wasm4"),
                  *freedoom(root/"freedoom-0.13.0.zip")):
        key = (found[0], found[1].lower())
        if key not in names:
            names.add(key)
            rows.append(found)
    rows = sorted(tidy(rows), key=lambda r: (r[0], r[5].lower()))
    Path(__file__).with_name("catalog.tsv").write_text(
        "# Made by catalog.py. Do not edit.\n" + "".join("\t".join(r) + "\n" for r in rows))
    for system in sorted({r[0] for r in rows}):
        mine = [r for r in rows if r[0] == system]
        print(system, len(mine), sum(int(r[2]) for r in mine))


if __name__ == "__main__":
    main()
