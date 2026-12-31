#!/usr/bin/env python3
"""Cut one finished card image into parts a browser can put back together.

The image holds the base and every pack, each pack in one piece. site/compose.js
joins the parts again. A pack nobody chose becomes zeros, and its directory
entry and allocation bits are cleared, so its space is ordinary free space.
Nothing moves and the browser needs no file system code (docs/CHOICES.md).

Usage: card_parts.py IMAGE OUT NAME PACK_DIRECTORY CHOICES_FILE TILES_FILE [APPS_DIRECTORY [LANGUAGES_DIRECTORY LANGUAGE_FILE]]
An APPS_DIRECTORY of - means none. LANGUAGES_DIRECTORY is Bird/languages with every
CODE.birdlang the page may offer, and LANGUAGE_FILE is Bird/state/language, 16 bytes of
spaces and a newline. A language is cut like a pack, and the browser writes its code into the file.
Paths are inside DATA: Bird/runtime/RELEASE/packs, Bird/choices.txt and
Bird/state/home-tiles. The browser fills the last two, so they must be there as
spaces and a newline, 4096 and 128 bytes. Beside home-tiles lie home-style, button-layout and
button-style, 16 such bytes for one word each, and testers, 512 for where a tester's card finds its
updates (nothing reads it yet). With apps, Bird/state/start-look is 32 such bytes
for the id of the look to start with, and the parts hold that look's first start (first_start.py). APPS_DIRECTORY is Bird/apps with every app the
page may offer as ID-NUMBER.birdapp and an installed.tsv of 8192 such bytes. An app is cut
like a pack, and the browser writes the list (docs/APPS.md). Reads regular files only. OUT must not exist.
"""
import gzip
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import struct
import sys
import tempfile

APP_TOOL = Path(__file__).resolve().parents[3]/"tools/apps/app.py"
SECTOR = 512
# Uncompressed bytes per part. Stays under the 100 MB file limit of the site.
CHUNK = 64 << 20
SUFFIX = ".birdpack"
FIRST = "first:"  # Where the chosen look's start archive goes.
# One word each, for what the menu shows. Blank is the same as no file.
WORDS = (("home", "home-style"), ("buttons", "button-layout"), ("letters", "button-style"))
TESTERS = ("testers", "testers")


def require(ok, why):
    if not ok:
        raise ValueError(why)


class Data:
    """The exFAT DATA volume of a card image, read only. Offsets are the image's."""
    def __init__(self, f):
        self.f = f
        table = self.read(0, SECTOR)
        require(table[510:] == b"\x55\xaa", "no partition table")
        entries = [table[446+16*i:462+16*i] for i in range(4)]
        start = [struct.unpack_from("<I", e, 8)[0] for e in entries if e[4] == 7]
        require(len(start) == 1, "expected one DATA partition")
        self.base = start[0]*SECTOR
        boot = self.read(self.base, SECTOR)
        require(boot[3:11] == b"EXFAT   " and boot[108] == 9 and boot[110] == 1, "expected exFAT DATA")
        fat, _, heap, self.count, self.root = struct.unpack_from("<5I", boot, 80)
        self.fat, self.heap = self.base + fat*SECTOR, self.base + heap*SECTOR
        self.cluster = SECTOR << boot[109]

    def read(self, at, size):
        self.f.seek(at)
        block = self.f.read(size)
        require(len(block) == size, "image is too short")
        return block

    def at(self, cluster):
        require(2 <= cluster < self.count+2, "bad cluster")
        return self.heap + (cluster-2)*self.cluster

    def chain(self, first, size, contiguous):
        n = math.ceil(size/self.cluster)
        if contiguous:
            return list(range(first, first+n))
        out = [first]
        while len(out) < n:
            out.append(struct.unpack("<I", self.read(self.fat + 4*out[-1], 4))[0])
        return out

    def entries(self, clusters):
        """Yield (image offset, 32 bytes) of a directory up to its end."""
        for c in clusters:
            block = self.read(self.at(c), self.cluster)
            for i in range(0, self.cluster, 32):
                if not block[i]:
                    return
                yield self.at(c)+i, block[i:i+32]

    def root_clusters(self):
        out = [self.root]
        while (n := struct.unpack("<I", self.read(self.fat + 4*out[-1], 4))[0]) < 0xfffffff7:
            out.append(n)
        return out

    def bitmap(self):
        for _, e in self.entries(self.root_clusters()):
            if e[0] == 0x81:
                first, size = struct.unpack_from("<IQ", e, 20)
                n = math.ceil(size/self.cluster)
                require(self.chain(first, size, False) == list(range(first, first+n)),
                        "the allocation bitmap is in pieces")
                return self.at(first), size
        raise ValueError("no allocation bitmap")

    def listing(self, clusters):
        """name: (entry offsets, attributes, first cluster, size, contiguous flag)"""
        out, rows = {}, []
        for at, e in self.entries(clusters):
            if e[0] == 0x85:
                rows, need = [(at, e)], e[1]
            elif rows and e[0] in (0xc0, 0xc1):
                rows.append((at, e))
                if len(rows) == need+1:
                    stream = rows[1][1]
                    name = b"".join(r[1][2:] for r in rows[2:]).decode("utf-16le")[:stream[3]]
                    first, size = struct.unpack_from("<IQ", stream, 20)
                    out[name] = ([r[0] for r in rows], struct.unpack_from("<H", rows[0][1], 4)[0],
                                 first, size, bool(stream[1] & 2))
                    rows = []
        return out

    def find(self, path):
        clusters = self.root_clusters()
        for name in Path(path).parts:
            found = self.listing(clusters)
            require(name in found, f"{path} is not on DATA")
            _, _, first, size, flat = found[name]
            clusters = self.chain(first, size, flat)
        return found[name], clusters


def image_model(data, release, device, *, unsigned_fixture=False):
    """Read the model in the build description already verified by image.py."""
    import device_model
    import offline
    directory = "Bird/runtime"
    files = data.listing(data.find(directory)[1])
    description, signature = (f"{offline.release_id(release)}.{suffix}" for suffix in offline.BUILD_MEMBERS)
    if description not in files:
        # Small unsigned test images have no build metadata.
        require(not any(file.endswith((".build.json", ".build.sig")) for file in files),
                "the image has no description for this build")
        require(unsigned_fixture and not device, "the card needs a build description")
        return None
    require(signature in files, "incomplete build description")
    _, attributes, first, size, flat = files[description]
    require(not attributes & 0x10 and 0 < size <= 1 << 20, "invalid build description")
    raw = b"".join(data.read(data.at(c), data.cluster) for c in data.chain(first, size, flat))
    build = json.loads(raw[:size])
    require(build["schema"] == offline.BUILD_SCHEMA and build["release"] == release,
            "the description is for another build")
    model = build["contract"]["model"]
    require(model == device_model.model(device), "the card is for another handheld")
    return model


def about(data, clusters, length, file):
    """What the page needs to know about one app, from the package itself."""
    spec = importlib.util.spec_from_file_location("app", APP_TOOL)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    with tempfile.NamedTemporaryFile() as f:
        for c in clusters:
            f.write(data.read(data.at(c), data.cluster))
        f.truncate(length)
        f.flush()
        app = tool.read(Path(f.name))
    require(file == f"{app['id']}-{app['number']}.birdapp", f"unexpected {file}")
    wait = {}
    for group, _, _, size, *_ in app["get"]:
        wait[group] = min(wait.get(group, int(size)), int(size))
    return app["id"], dict(name=app["name"], about=app["about"], place=app["row"][0][0], license=app["license"],
                           source=app["source"], needs=[n[0] for n in app["needs"]], later=sum(wait.values()),
                           job=app.get("job"), pick=app.get("pick"), lines=tool.installed(app, length),
                           # A theme says so, and the page lists it apart.
                           **({"menu": app["menu"]} if app.get("menu") else {}))


def first_look(f, data, release, facts, packs, tiles, welcome=None):
    """The start of every look among the apps (first_start.py), if BIRD holds a build."""
    import first_start
    looks = [name for name, fact in facts.items() if fact.get("menu")]
    if not looks and not welcome or not first_start.holds(f, release):
        return None, {}, []
    with tempfile.TemporaryDirectory(prefix="bird-first-") as name:
        work, state = Path(name), Path(tiles).parent
        (work/state).mkdir(parents=True)
        rows = data.listing(data.find(state.as_posix())[1])
        for file, (_, attributes, start, size, flat) in rows.items():
            if file.startswith(("home-", "welcome")) and not attributes & 0x10 and 0 < size <= 4096:
                (work/state/file).write_bytes(data.read(data.at(start), size))
        def package(name, pack, fact):
            (work/name).write_bytes(data.read(pack["at"], pack["bytes"]))
            return work/name, dict(id=name, number=next(line.split("\t")[2] for line in fact["lines"]
                                                        if line.startswith("app\t")))
        found = [package(look, packs["app:" + look], facts[look]) for look in looks]
        # Only a card that carries the welcome's mark greets anyone (image.py).
        greets = welcome and (work/state/"welcome").is_file()
        return first_start.first_starts(f, release, found, work, package("welcome", *welcome) if greets else None)


def split(image, out, name, pack_directory, choices, tiles, apps=None, languages=None, language=None, *,
          unsigned_fixture=False):
    out.mkdir()
    with open(image, "rb") as f:
        total = f.seek(0, 2)
        data = Data(f)
        model = image_model(data, name, os.environ.get("BIRD_DEVICE"), unsigned_fixture=unsigned_fixture)
        bitmap, bitmap_size = data.bitmap()
        _, folder = data.find(pack_directory)
        rooms, room, folders = {}, [], [(folder, SUFFIX)]
        if apps:
            _, shelf = data.find(apps)
            folders.append((shelf, ".birdapp"))
            folder = folder + shelf
        if languages:
            _, tongues = data.find(languages)
            folders.append((tongues, ".birdlang"))
            folder = folder + tongues
        for key, path in (("choices", choices), ("tiles", tiles),
                          *((key, f"{Path(tiles).parent.as_posix()}/{file}") for key, file in (*WORDS, TESTERS)), *([("list", f"{apps}/installed.tsv"),
                             ("look", f"{Path(apps).parent.as_posix()}/state/start-look")] if apps else ()),
                          *([("language", language)] if languages else ())):
            (_, _, _, size, _), clusters = data.find(path)
            require(len(clusters) == 1 and 0 < size <= 65536, f"{path} must fit one cluster")
            rooms[key] = [data.at(clusters[0]), size]
            room += clusters
        # Clusters the browser edits. Everything else is copied as it is.
        edited = {data.at(c) for c in folder + room}
        edited |= {bitmap + i*data.cluster for i in range(math.ceil(bitmap_size/data.cluster))}
        packs, facts = {}, {}
        for entry, (offsets, attributes, start, length, flat), suffix in sorted(
                (entry, row, suffix) for where, suffix in folders for entry, row in data.listing(where).items()
                if suffix == SUFFIX or entry != "installed.tsv"):
            require(entry.endswith(suffix) and not attributes & 0x10 and length, f"unexpected {entry}")
            clusters = data.chain(start, length, flat)
            require(clusters == list(range(start, start+len(clusters))), f"{entry} is in pieces")
            begin = data.at(start)
            key = entry[:-len(suffix)]
            if suffix == ".birdlang":
                require(1 < len(key) < 16 and key.isascii() and key.isalpha(), f"unexpected {entry}")
                key = "lang:" + key
            elif suffix != SUFFIX:
                key, fact = about(data, clusters, length, entry)
                require(key not in facts, f"{key} is there twice")
                facts[key] = fact
                key = "app:" + key
            packs[key] = dict(
                bytes=length, at=begin, span=len(clusters)*data.cluster, entries=offsets,
                bits=[bitmap, start-2, len(clusters)])
        require(any(":" not in p for p in packs), "no packs")

        # The program a new card starts with (apps/welcome/start) is no theme to
        # offer and no app to add. Its package only makes the first start here, so
        # no card gets it: it is left out as a pack nobody chose is.
        welcome = None
        if "welcome" in facts:
            welcome = packs["app:welcome"], facts.pop("welcome")
        first, pieces, ranges = first_look(f, data, name, facts, packs, tiles, welcome) if apps else (None, {}, [])
        # The word for the memory card's fast mode, where the build has both speeds.
        import first_start
        speed, sectors = first_start.usual_start(f) if first_start.holds(f, name) else ({}, [])
        ranges = sorted(ranges + [[at, at+SECTOR] for at in sectors
                                  if not any(begin <= at < end for begin, end in ranges)])

        # Fixed points: every edited cluster and every pack stands alone.
        spans = {at: (at+data.cluster, None) for at in edited} | {at: (end, None) for at, end in ranges}
        if first:
            spans[first["at"]] = (first["at"]+first["span"], FIRST)
        spans |= {p["at"]: (p["at"]+p["span"], pack) for pack, p in packs.items()}
        parts, at = [], 0

        def add(begin, end, pack=None, edit=False):
            while begin < end:
                stop = min(end, begin+CHUNK)
                raw = data.read(begin, stop-begin)
                # Edited parts are sent plain. The browser compresses them.
                body = raw if edit else gzip.compress(raw, 9, mtime=0)
                file = f"{len(parts):03}" + (".bin" if edit else ".gz")
                (out/file).write_bytes(body)
                part = dict(file=file, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                            raw=stop-begin)
                if edit:
                    part["at"] = begin
                if pack:
                    part["pack"] = pack
                parts.append(part)
                begin = stop

        for begin in sorted(spans):
            end, pack = spans[begin]
            require(begin >= at, "overlapping files")
            add(at, begin)
            if pack == FIRST:  # Zeros, or the archive of the chosen look: no file of its own.
                parts.append(dict(file="", bytes=0, raw=end-begin, first=True))
            else:
                add(begin, end, pack, pack is None)
            at = end
        add(at, total)
        if first:
            first["files"] = {}
            for key, raw in pieces.items():
                body = gzip.compress(raw, 9, mtime=0)
                (out/f"first-{key}.gz").write_bytes(body)
                first["files"][key] = dict(file=f"first-{key}.gz", bytes=len(body), raw=len(raw),
                                           sha256=hashlib.sha256(body).hexdigest())
    places = {k: dict(bytes=p["bytes"], entries=p["entries"], bits=p["bits"]) for k, p in packs.items()}
    unused = {"app:welcome": places.pop("app:welcome")} if welcome else {}
    plan = dict(schema=1, name=name, raw=total, **rooms, **speed, parts=parts,
                packs={k: p for k, p in places.items() if ":" not in k})
    if model is not None:
        plan["model"] = model
    if apps:
        plan["apps"] = {k: places["app:" + k] | fact for k, fact in facts.items()}
    if first:
        plan["first"] = first
    if unused:
        plan["unused"] = unused
    if languages:
        plan["languages"] = {k[5:]: v for k, v in places.items() if k.startswith("lang:")}
    (out/"card.json").write_text(json.dumps(plan, separators=(",", ":"))+"\n")
    return plan


if __name__ == "__main__":
    if len(sys.argv) not in (7, 8, 10):
        sys.exit(__doc__)
    result = split(sys.argv[1], Path(sys.argv[2]), *[None if a == "-" else a for a in sys.argv[3:]])
    print(f"{len(result['parts'])} parts, {sum(p['bytes'] for p in result['parts'])} bytes, "
          f"{len(result['packs'])} packs")
