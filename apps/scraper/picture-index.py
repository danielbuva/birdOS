#!/usr/bin/env python3
"""Make picture-index.bin: every picture libretro's collections hold, found by title,
by a game's checksum or by an arcade short name. docs/SCRAPER.md#the-index

  picture-index.py --work DIR --out picture-index.bin

Fetches names only, no pictures: the file list of each libretro-thumbnails
repository (a Git clone without contents, about 70 MB in DIR) and the name
lists of libretro-database (CC BY-SA 4.0).
"""
import argparse
import collections
import concurrent.futures
import pathlib
import re
import struct
import subprocess
import sys
import tarfile
import urllib.request
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
THUMBNAILS = "https://github.com/libretro-thumbnails/"
DATABASE = "https://codeload.github.com/libretro/libretro-database/tar.gz/refs/heads/master"
KINDS = (("Named_Boxarts/", "B"), ("Named_Snaps/", "S"), ("Named_Titles/", "T"))
ARCADE = ("FBNeo - Arcade Games", "MAME", "Atomiswave", "Sega - Naomi")
# Lists with short arcade names, for every arcade collection.
SHORT = ("metadat/fbneo-split/FBNeo - Arcade Games.dat", "metadat/mame/MAME.dat", "metadat/mame/MAME 2003-Plus XML.xml",
         "metadat/mame/MAME 2003 XML.xml", "dat/Atomiswave.dat", "metadat/redump/Sega - Naomi.dat", "dat/HBMAME.dat")
CRC_FOLDERS = ("metadat/no-intro", "metadat/redump", "metadat/tosec", "metadat/headered", "metadat/hacks",
               "metadat/homebrew", "metadat/libretro-dats", "dat")
HEADER = struct.Struct("<8sIIII8x")
SET = struct.Struct("<56s40s6I")


def collections_used():
    """The collections match.h asks for."""
    table = (HERE / "match.h").read_text().split("match_systems[] = {")[1].split("\n};")[0]
    return sorted({name for sets in re.findall(r'", \{(.*?)\}', table) for name in re.findall(r'"([^"]+)"', sets)})


def git(where, *args, **more):
    return subprocess.run(["git", "-c", "core.quotepath=off", "-C", str(where), *args],
                          check=True, stdout=subprocess.PIPE, **more).stdout


def pictures(name, work):
    """The commit and {picture name: (kind, name of the real file)} of one collection."""
    repository = name.replace(" ", "_")
    where = work / repository
    if not where.exists():
        subprocess.run(["git", "clone", "-q", "--bare", "--depth", "1", "--filter=blob:none",
                        THUMBNAILS + repository, str(where)], check=True)
    files, links = {}, {}
    for line in git(where, "ls-tree", "-r", "-z", "HEAD").decode("utf-8", "replace").split("\0"):
        if "\t" not in line:
            continue
        (mode, _, blob), path = line.split("\t")[0].split(), line.split("\t")[1]
        if path.endswith(".png") and "/" in path and "\ufffd" not in path:
            (links if mode == "120000" else files)[path] = blob
    wanted = sorted({b for p, b in links.items() if not p.startswith("Named_Logos/")})
    if wanted:
        git(where, "-c", "fetch.negotiationAlgorithm=noop", "fetch", "-q", "--no-tags", "--no-write-fetch-head", "--filter=blob:none", "--stdin", "origin",
            input="\n".join(wanted).encode())
        data, at, targets = git(where, "cat-file", "--batch", input="\n".join(wanted).encode()), 0, {}
        for blob in wanted:
            end = data.index(b"\n", at)
            size = int(data[at:end].split()[2])
            targets[blob] = data[end + 1:end + 1 + size].decode("utf-8", "replace").strip()
            at = end + size + 2
    found = {}
    for folder, kind in KINDS:
        for path in list(files) + list(links):
            if not path.startswith(folder):
                continue
            real, turns = path, 0
            while real in links and turns < 5:      # raw addresses answer a link with its text
                real, turns = folder + targets[links[real]].split("/")[-1], turns + 1
            if real in files:
                found.setdefault(path[len(folder):-4], (kind, real[len(folder):-4]))
    return git(where, "rev-parse", "HEAD").strip(), found


class Tool:
    """match.h, compiled for this computer."""

    def __init__(self, work):
        self.path = work / "picture-index-tool"
        subprocess.run(["cc", "-std=gnu11", "-O2", "-Wno-unused-function", "-o", str(self.path),
                        str(HERE / "picture-index.c"), "-lm"], check=True)

    def run(self, lines, *args):
        if not lines:
            return []
        out = subprocess.run([str(self.path), *map(str, args)], input="\n".join(lines) + "\n",
                             stdout=subprocess.PIPE, check=True, encoding="utf-8",
                             errors="surrogateescape").stdout.split("\n")[:-1]
        if len(out) != len(lines):
            sys.exit("picture-index: the tool lost a line")
        return out


def fnv(text):
    value = 2166136261
    for byte in text.encode("utf-8", "surrogateescape"):
        value = (value ^ byte) * 16777619 & 0xffffffff
    return value


ROM = re.compile(r'rom \( name (?:"([^"]*)"|(\S+)).*?\bcrc ([0-9A-Fa-f]{1,8})\b')


def dat_games(path):
    """(name, parent, [(file, crc)]) of a clrmamepro or MAME list."""
    if path.suffix == ".xml":
        for _, node in ET.iterparse(path):
            if node.tag in ("game", "machine"):
                yield node.findtext("description") or "", node.get("cloneof"), [(node.get("name") + ".zip", 0)]
                node.clear()
        return
    name, roms = None, []
    for line in path.read_text("utf-8", "replace").split("\n"):
        line = line.strip()
        if line.startswith("game ("):
            name, roms = None, []
        elif line.startswith("name ") and name is None:
            name = line[5:].strip().strip('"')
        elif line.startswith("rom ("):
            rom = ROM.search(line)
            if rom:
                roms.append((rom[1] or rom[2], int(rom[3], 16)))
        elif line == ")" and name:
            yield name, None, roms
            name = None


def table(rows):
    return b"".join(struct.pack("<II", *row) for row in sorted(rows))


def build(sets, commits, database, tool):
    """The file, from {collection: pictures()}. Made in two passes: the lists are
    matched to pictures with a first index that has titles only."""
    def write(references):
        text, body, heads = bytearray(), bytearray(), []
        start = HEADER.size + SET.size * len(sets)
        for name in sorted(sets):
            at = {}
            for picture, (kind, real) in kept[name].items():
                at[picture] = len(text)
                # A link's own name is matched, its target is fetched.
                text += kind.encode() + picture.encode() + b"\0"
                if real != picture:
                    text += b"=" + real.encode() + b"\0"
            parts = [[(fnv(key), at[p]) for p, keys in titles[name].items() if p in at for key in keys if key]]
            crcs, files = references.get(name, ({}, {}))
            parts += [[(v, at[p]) for v, p in crcs.items()], [(fnv(f), at[p]) for f, p in files.items()]]
            numbers = []
            for rows in parts:
                numbers += [start + len(body), len(rows)]
                body.extend(table(rows))
            heads.append(SET.pack(name.encode(), commits[name], *numbers))
        size = start + len(body) + len(text)
        return HEADER.pack(b"BIRDPIX1", size, len(sets), HEADER.size, start + len(body)) + b"".join(heads) + body + text

    kept, titles = {}, {}
    for name, found in sets.items():
        names = sorted(found)
        keys = dict(zip(names, (line.split("\t") for line in tool.run(names, "keys"))))
        boxed = {key for p in names if found[p][0] == "B" for key in keys[p]}
        kept[name], titles[name] = {}, keys
        spare = {}
        for p in names:
            if found[p][0] == "B":
                kept[name][p] = found[p]
            elif name in ARCADE or not set(keys[p]) & boxed:
                # One screenshot is enough where no release has a box.
                old = spare.get(keys[p][0])
                if name in ARCADE or old is None or (len(p), p) < (len(old), old):
                    spare[p if name in ARCADE else keys[p][0]] = p
        for p in spare.values():
            kept[name][p] = found[p]

    first = tool.path.with_name("first-index.bin")
    first.write_bytes(write({}))
    systems = {}
    for directory, names in re.findall(r'\{ "(\w+)", \{(.*?)\}', (HERE / "match.h").read_text()):
        for name in re.findall(r'"([^"]+)"', names):
            systems.setdefault(name, directory)

    def match(name, wanted):
        """{wanted name: picture} by title, and only inside this collection."""
        wanted = [w for w in wanted if "\n" not in w]
        out = {}
        for w, line in zip(wanted, tool.run(wanted, "match", first, systems[name])):
            how = line.split("\t")
            if how[0] == "n" and how[1] == name:
                out[w] = how[3]
        return out

    short = collections.defaultdict(dict)       # file: (title, parent)
    for path in SHORT:
        if (database / path).exists():
            for title, parent, roms in dat_games(database / path):
                for file, _ in roms:
                    if file.lower().endswith(".zip"):
                        short[file[:-4].lower()].setdefault((title, parent))
    references = {}
    for name in sets:
        if name in ARCADE:
            answers = match(name, sorted({t for games in short.values() for t, _ in games}))
            files = {}
            for turn in range(2):               # a clone without a picture shows its parent's
                for file, games in short.items():
                    for title, parent in games:
                        picture = title if title in kept[name] else answers.get(title)
                        if picture and file not in files:
                            files[file] = picture
                        elif turn and parent in files:
                            files.setdefault(file, files[parent])
            references[name] = {}, files
            continue
        crcs = {}
        for folder in CRC_FOLDERS:
            path = database / folder / (name + ".dat")
            if not path.exists():
                continue
            games = [(g, roms) for g, _, roms in dat_games(path)]
            answers = match(name, sorted({g for g, _ in games}))
            for game, roms in games:
                picture = game if game in kept[name] else answers.get(game)
                for _, crc in roms if picture and len(roms) == 1 else ():
                    crcs.setdefault(crc, picture)
        crcs.pop(0, None)
        references[name] = crcs, {}
    return write(references)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--work", type=pathlib.Path, required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    args = ap.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    database = args.work / "database"
    if not database.exists():
        partial = args.work / "database.part"
        with urllib.request.urlopen(DATABASE) as answer, tarfile.open(fileobj=answer, mode="r|gz") as tar:
            for member in tar:
                path = member.name.split("/", 1)[-1]
                if member.isfile() and path.endswith((".dat", ".xml")) and path.startswith(("dat/", "metadat/")):
                    member.name = path
                    tar.extract(member, partial, filter="data")
        partial.rename(database)
    names = collections_used()
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        sets = dict(zip(names, pool.map(lambda n: pictures(n, args.work), names)))
    commits = {name: commit for name, (commit, _) in sets.items()}
    sets = {name: found for name, (_, found) in sets.items()}
    data = build(sets, commits, database, Tool(args.work))
    args.out.write_bytes(data)
    print(f"{args.out}: {len(data)} bytes, {sum(map(len, sets.values()))} pictures known")


if __name__ == "__main__":
    main()
