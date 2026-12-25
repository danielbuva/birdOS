#!/usr/bin/env python3
"""Make picture-index.bin: every picture libretro's collections hold, found by title,
by a game's checksum or by an arcade short name, and what is known about each title.
docs/SCRAPER.md#the-index

  picture-index.py --work DIR --out picture-index.bin

Fetches names only, no pictures: the file list of each libretro-thumbnails
repository (a Git clone without contents, about 70 MB in DIR) and the name
lists of libretro-database (CC BY-SA 4.0). What those don't say about a game
comes from Wikidata (CC0), asked once for each system and kept in DIR.
"""
import argparse
import collections
import concurrent.futures
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import tarfile
import time
import unicodedata
import urllib.error
import urllib.parse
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
SET = struct.Struct("<56s40s8I")
FACT = struct.Struct("<IHBxIII")
# Wikidata's name for the systems libretro's lists say little or nothing about.
WIKIDATA = {
    "Amstrad - CPC": "Q478829", "Commodore - 64": "Q99775", "Commodore - Amiga": "Q100047",
    "DOS": "Q170434 Q47604",
    "MAME": "Q192851 Q1054350 Q3338058",
    "NEC - PC Engine CD - TurboGrafx-CD": "Q1057377", "Nintendo - Nintendo DS": "Q170323",
    "Nintendo - Pokemon Mini": "Q1759168", "SNK - Neo Geo CD": "Q2703883", "Sega - Dreamcast": "Q184198",
    "Sega - Mega-CD - Sega CD": "Q1047516", "Sega - Saturn": "Q200912",
    "Sinclair - ZX Spectrum": "Q23882", "Sony - PlayStation": "Q10677", "Sony - PlayStation Portable": "Q170325"}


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
        got = subprocess.run(["git", "clone", "-q", "--bare", "--depth", "1", "--filter=blob:none",
                              THUMBNAILS + repository, str(where)], stderr=subprocess.PIPE, text=True,
                             env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        # GitHub asks for a name where there is no such project. Our list names a few
        # systems (CHIP-8, Uzebox, Mega Duck) that have no pictures yet.
        if got.returncode and re.search("could not read Username|Repository not found", got.stderr):
            print(f"no collection: {name}", file=sys.stderr)
            return b"none", {}
        if got.returncode:
            sys.exit(f"picture-index: {name}: {got.stderr.strip()}")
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


# ---- what is known about a title ----

FIELD = re.compile(r'(name|comment|genre|developer|publisher|manufacturer|releaseyear|year|users)\s+(?:"([^"]*)"|(\S+))')
GENRES = {
    "role-playing": "Role-playing", "role-playing (rpg)": "Role-playing", "action role-playing": "Action role-playing",
    "platform": "Platform", "platformer": "Platform", "shoot 'em up": "Shoot'em Up", "beat 'em up": "Beat'em Up",
    "racing": "Racing", "sports": "Sports", "simulation": "Simulation", "miscellaneous": "", "various": "", "n/a": "",
    "video": "", "arcade": "", "single-player": "", "multiplayer": "", "indie": ""}


def plain(text, most):
    """ASCII, the first of several values, and never cut inside a word."""
    text = unicodedata.normalize("NFKD", text.split(" / ")[0]).replace("\u2019", "'")
    text = " ".join("".join(c for c in text if not unicodedata.combining(c)).split())
    if not text.isascii() or not text.isprintable():
        return ""
    return text if len(text) < most else text[:most].rsplit(" ", 1)[0][:most - 1].rstrip(" ,-")


def genre(text):
    text = re.sub(r"( video)? games?$", "", text.strip(), flags=re.I)
    text = GENRES.get(text.lower(), text)
    return plain(text[:1].upper() + text[1:], 28)


def maker(text):
    """"Konami (Sega license)" and "[Namco] (Midway license)" are by the first."""
    text = re.sub(r"\s*\(.*", "", text).replace("[", "").replace("]", "").strip(" ?")
    return "" if text.lower() in ("", "<unknown>", "unknown", "bootleg", "hack", "homebrew") else plain(text, 40)


def clean(raw):
    """A fact from a list's own words, without what isn't known."""
    fact = {"genre": genre(raw.get("genre", "")), "publisher": maker(raw.get("publisher", "")),
            "developer": maker(raw.get("developer") or raw.get("manufacturer", ""))}
    year, users = raw.get("releaseyear") or raw.get("year", ""), raw.get("users", "")
    fact["year"] = int(year) if re.fullmatch("(19[5-9]|20[0-4])[0-9]", year) else 0
    fact["players"] = int(users) if users.isdigit() and 0 < int(users) < 100 else 0
    return {k: v for k, v in fact.items() if v}


def list_facts(path):
    """[(title, short name or None, fact)] of one of libretro's lists."""
    found = []
    if path.suffix == ".xml":
        for _, node in ET.iterparse(path):
            if node.tag in ("game", "machine"):
                found.append((node.findtext("description") or "", node.get("name"),
                              clean({k: node.findtext(k) or "" for k in ("year", "manufacturer")})))
                node.clear()
        return found
    for block in re.split(r"(?m)^game \(", path.read_text("utf-8", "replace"))[1:]:
        raw, file = {}, re.search(r'rom \( name "?(\w+)\.zip\b', block)
        for line in block.split("\n"):
            field = FIELD.match(line.strip())
            if field:
                raw.setdefault(field[1], field[2] if field[2] is not None else field[3])
        found.append((raw.get("name") or raw.get("comment", ""), file and file[1], clean(raw)))
    return found


def wikidata(platforms, work):
    """[(names, fact)] of every game Wikidata has for a system."""
    kept = work / f"wikidata-{platforms.replace(' ', '-')}.json"
    if kept.exists():
        return json.loads(kept.read_text())
    on = "VALUES ?on { " + " ".join("wd:" + p for p in platforms.split()) + " } ?i wdt:P400 ?on"

    def ask(query):
        request = urllib.request.Request(
            "https://query.wikidata.org/sparql", urllib.parse.urlencode({"query": query}).encode(),
            {"User-Agent": "picture-index/1", "Accept": "application/sparql-results+json"})
        for turn in range(5):
            try:
                with urllib.request.urlopen(request, timeout=90) as answer:
                    return [{k: v["value"].rsplit("/entity/", 1)[-1] for k, v in row.items()}
                            for row in json.load(answer)["results"]["bindings"]]
            except urllib.error.HTTPError as error:
                if turn == 4 or error.code not in (429, 500, 502, 503, 504):
                    raise
                time.sleep(int(error.headers.get("Retry-After") or 10) if error.code == 429 else 10)

    english = 'FILTER(LANG(?n) IN ("en", "mul"))'
    names, facts = collections.defaultdict(list), collections.defaultdict(dict)
    for row in ask(f"SELECT DISTINCT ?i ?n ?own WHERE {{ {on}. {{ ?i rdfs:label ?n BIND(1 AS ?own) }} UNION "
                   f"{{ ?i skos:altLabel ?n BIND(0 AS ?own) }} {english} }}"):
        names[row["i"]].append((row["own"] != "1", row["n"]))
    # A date for another system says nothing about this one.
    for row in ask(f"SELECT ?i (MIN(YEAR(?d)) AS ?y) WHERE {{ {on}. ?i p:P577 ?s. ?s ps:P577 ?d. "
                   "OPTIONAL { ?s pq:P400 ?q } FILTER(!BOUND(?q) || ?q = ?on) } GROUP BY ?i"):
        facts[row["i"]]["year"] = row.get("y", "")
    for row in ask(f"SELECT ?i (MAX(?n) AS ?p) WHERE {{ {on}; wdt:P1873 ?n }} GROUP BY ?i"):
        facts[row["i"]]["users"] = row["p"].split(".")[0]
    several = collections.defaultdict(lambda: collections.defaultdict(set))
    for word, prop in (("developer", "P178"), ("publisher", "P123"), ("genre", "P136")):
        for row in ask(f"SELECT DISTINCT ?i ?n WHERE {{ {on}; wdt:{prop} ?v. ?v rdfs:label ?n {english} }}"):
            several[word][row["i"]].add(row["n"])
    for word, games in several.items():
        common = collections.Counter(n for values in games.values() for n in values)
        for game, values in games.items():  # of several, the one most games here have
            good = [v for v in values if (genre if word == "genre" else maker)(v)]
            if good:
                facts[game][word] = min(good, key=lambda v: (-common[v], v))
    found = [([n for _, n in sorted(names[i])], clean(fact)) for i, fact in sorted(facts.items()) if names[i]]
    kept.with_suffix(".part").write_text(json.dumps(found))
    kept.with_suffix(".part").rename(kept)
    return found


def facts_of(name, database, tool, extra):
    """{hash of a title or short name: fact} for one collection."""
    region = lambda title: 0 if re.search(r"\((USA|World)|USA[,)]", title) else 1 if "Europe" in title else 2
    rows, best = [], {}
    paths = [p for p in sorted((database).glob(f"**/{name}.dat"))]
    if name in ARCADE:
        paths = [database / p for p in SHORT if (database / p).exists()]
    for path in paths:
        for title, short, fact in list_facts(path):
            if fact and title and "\n" not in title and "\t" not in title:
                early = 5 if re.search(r"\((Beta|Proto|Demo|Sample)", title) else 0
                rows.append((region(title) + early, title, short if name in ARCADE else None, fact))
    keys = [line.split("\t") for line in tool.run([row[1] for row in rows], "keys")]
    texts = {}                                  # two titles with one hash: neither

    def put(rank, key, fact):
        if not key or texts.setdefault(fnv(key), key) != key:
            return
        for field, value in fact.items():
            old = best.setdefault(key, {}).get(field)
            if old is None or rank < old[0] or (field == "year" and rank == old[0] and value < old[1]):
                best[key][field] = rank, value
    for (rank, _, short, fact), titles in zip(rows, keys):
        for key in titles:
            put(rank, key, fact)
        if short:
            put(-1, short.lower(), fact)
    # Wikidata fills gaps, and only where one game has the name.
    owners = collections.defaultdict(set)
    named = [(first, n, i) for i, (names, _) in enumerate(extra) for first, n in enumerate(names) if "\n" not in n]
    for (first, _, i), titles in zip(named, tool.run([n for _, n, _ in named], "keys")):
        for key in titles.split("\t"):
            owners[key].add((first > 0, i))
    for key, games in owners.items():
        first = min(games)[0]
        games = {i for alias, i in games if alias == first}
        if len(games) == 1:
            put(9, key, extra[games.pop()][1])
    # A short name knows its year and maker; the genre is known by title.
    for (_, _, short, _), titles in zip(rows, keys):
        for key in titles if short else ():
            for field, value in best.get(key, {}).items():
                best.get(short.lower(), {}).setdefault(field, value)
    return {fnv(key): {field: value for field, (_, value) in fact.items()} for key, fact in best.items()}


def table(rows):
    return b"".join(struct.pack("<II", *row) for row in sorted(rows))


def build(sets, commits, database, tool, extra={}):
    """The file, from {collection: pictures()}. Made in two passes: the lists are
    matched to pictures with a first index that has titles only."""
    def write(references, facts={}):
        text, body, heads, words, shared = bytearray(b"\0"), bytearray(), [], {"": 0}, None

        def word(value):
            if value not in words:
                words[value] = len(text)
                text.extend(value.encode() + b"\0")
            return words[value]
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
            if name in ARCADE and shared:           # one table for all of them
                numbers += shared
                heads.append(SET.pack(name.encode(), commits[name], *numbers))
                continue
            numbers += [start + len(body), len(facts.get(name, ()))]
            shared = numbers[-2:] if name in ARCADE else shared
            for value, fact in sorted(facts.get(name, {}).items()):
                developer = fact.get("developer") or fact.get("publisher", "")
                publisher = fact.get("publisher", "")
                body.extend(FACT.pack(value, fact.get("year", 0), fact.get("players", 0), word(fact.get("genre", "")),
                                      word(developer), word(publisher if publisher != developer else "")))
            heads.append(SET.pack(name.encode(), commits[name], *numbers))
        size = start + len(body) + len(text)
        return HEADER.pack(b"BIRDPIX2", size, len(sets), HEADER.size, start + len(body)) + b"".join(heads) + body + text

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
    facts = {name: facts_of(name, database, tool, extra.get(name, [])) for name in sets if name not in ARCADE}
    facts.update(dict.fromkeys(set(ARCADE) & set(sets), facts_of("MAME", database, tool, extra.get("MAME", []))))
    return write(references, facts)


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
    with concurrent.futures.ThreadPoolExecutor(2) as pool:      # it asks for few at once
        asked = sorted(set(WIKIDATA.values()))
        answers = dict(zip(asked, pool.map(lambda p: wikidata(p, args.work), asked)))
    extra = {name: answers[platforms] for name, platforms in WIKIDATA.items()}
    data = build(sets, commits, database, Tool(args.work), extra)
    args.out.write_bytes(data)
    print(f"{args.out}: {len(data)} bytes, {sum(map(len, sets.values()))} pictures known")


if __name__ == "__main__":
    main()
