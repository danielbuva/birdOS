#!/usr/bin/env python3
"""Put downloaded files where the menu finds them, for apps/files/files.c.

  place.py ROOT FILES PATH...    paths below ROOT, asks on stdout, reads answers on stdin

The same rules as the transfer page's sort.js, and the same test cases
(test-file-transfer-page.py). It only decides: `FILES do put` changes the card.
Memory stays small: a ZIP is read entry by entry, never unpacked first."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata
import zipfile

JUNK = re.compile(r"(^|/)(__MACOSX/|\.|Thumbs\.db$|desktop\.ini$|(readme|license|changelog)[^/]*\.(md|txt)$)", re.I)
EXTRA = {".txt", ".nfo", ".jpg", ".jpeg", ".png", ".diz", ".url", ".md", ".html", ".xml", ".json", ".sfv", ".md5"}
BATTERY = {".srm", ".rtc", ".flash", ".eep", ".eeprom"}
STATE = re.compile(r"\.state([0-9]+|\.auto)?(\.png)?$", re.I)
DISC = {".cue", ".gdi", ".iso", ".chd", ".cdi", ".pbp", ".cso", ".m3u", ".ccd"}
TRACK = {".bin", ".img", ".iso", ".raw", ".wav", ".sub", ".ecm"}
ARCADE = ["FBNEO", "MAME", "NEOGEO", "CPS1", "CPS2", "CPS3", "NAOMI", "ATOMISWAVE", "HBMAME"]
BARE = {"GB", "GBC", "GBA", "SNES", "FC", "MD", "MS", "GG", "PS"}
# What an update of a port must leave alone.
KEPT_IN_PORT = re.compile(r"(^|/)(saves?|savedata|conf|config)/|\.(sav|save|cfg|ini)$", re.I)
WHY = {
    "state": "Save states only work in the emulator that made them.",
    "dsv": "DS saves can't be added here yet.",
    "packed": "Only ZIP files open here.",
    "locked": "This ZIP has a password or can't be read here.",
    "broken": "This ZIP is damaged or isn't one.",
    "nogame": "Its game isn't on the handheld.",
    "nosave": "This game keeps its saves in a way this handheld can't fill from here.",
    "size": "This doesn't look like a plain save file.",
    "old": "This card still uses the old save folders.",
    "name": "Its name is too long.",
}


def suffix(name):
    found = re.search(r"\.[^./]+$", name.lower())
    return found[0] if found else ""


def leaf(path):
    return path.rsplit("/", 1)[-1]


def folder(path):
    return path[:len(path) - len(leaf(path))]


def stem(path):
    return re.sub(r"\.[^.]+$", "", leaf(path))


def key(path):
    return unicodedata.normalize("NFC", stem(path)).lower()


def clean(path):
    parts = (re.sub(r'[\x00-\x1f\x7f\\:*?"<>|]', "_", p) for p in unicodedata.normalize("NFC", path).split("/") if p)
    return "/".join(re.sub(r"[. ]+$", "", p) or "_" for p in parts)


class Plain:
    def __init__(self, path):
        self.path = path
        info = path.stat()
        self.size, self.time = info.st_size, int(info.st_mtime)

    def open(self):
        return open(self.path, "rb")

    def first(self, count):
        try:
            with self.open() as data:
                return data.read(count)
        except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, zipfile.zlib.error):
            return b""


class Packed(Plain):
    def __init__(self, box, info, time):
        self.box, self.info, self.size, self.time = box, info, info.file_size, time

    def open(self):
        return self.box.open(self.info)


class Item:
    def __init__(self, path, source, box="", port=False, extra=False, origin=None):
        self.path, self.source, self.box, self.port, self.extra = path, source, box, port, extra
        self.origin = origin  # the ZIP it came in, or itself, below ROOT
        self.folder = self.choices = None


class Task:
    def __init__(self, item, kind, dest=None, **more):
        self.item, self.kind, self.dest = item, kind, dest and clean(dest)
        self.title, self.why, self.group, self.rest, self.system = stem(item.path), None, None, None, None
        self.choices, self.target = [], None
        self.__dict__.update(more)

    def settle(self, choice):
        if self.kind == "save":
            self.dest, self.system = clean(self.target(choice)), choice.split("/")[1]
        else:
            self.dest, self.system = clean(f"ROMS/{choice}/{self.rest}"), choice


class Sorter:
    def __init__(self, tables, card):
        self.t, self.card = tables, card
        self.systems = {s["folder"]: s for s in tables["systems"]}
        self.names = {n.lower(): "ROMS/" + s["folder"] for s in tables["systems"] for n in (s["folder"], *s["aliases"])}
        self.names |= {n.lower(): "MEDIA/" + f for f, names in tables["media"].items() for n in (f, *names)}
        self.names |= {"bios": "ROMS/bios", "roms": ""}

    def named(self, path):
        parts = path.split("/")
        for i in range(len(parts) - 2, -1, -1):
            place = self.names.get(parts[i].lower())
            if place:
                return place, "/".join(parts[i + 1:])
        return "", ""

    def accepts(self, ext):
        return [s["folder"] for s in self.t["systems"] if ext in s["extensions"]]

    @staticmethod
    def look(source, ext):
        """The system of a disc or cartridge without a telling name."""
        head = source.first(40000)
        if ext == ".chd":
            return "DREAMCAST" if head.startswith(b"MComprHD") and b"CHGD" in head[:4096] else None
        if ext == ".pbp":
            at = int.from_bytes(head[36:40], "little") if len(head) > 40 else 0
            if not at or at > 16 << 20:
                return None
            return "PS" if source.first(at + 10)[at:].startswith((b"PSISOIMG", b"PSTITLEIMG")) else "PSP"
        if head[0x100:0x104] == b"SEGA":
            return "MD"
        for at in (0, 16, 24):
            if head[at:at + 16].startswith((b"SEGADISCSYSTEM", b"SEGABOOTDISC")):
                return "SEGACD"
            if head[at:at + 16].startswith(b"SEGA SEGASATURN"):
                return "SATURN"
            if head[at:at + 16].startswith(b"SEGA SEGAKATANA"):
                return "DREAMCAST"
        for sector, skip in ((2048, 0), (2352, 16), (2352, 24), (2336, 8)):
            at = 16 * sector + skip
            if head[at + 1:at + 6] == b"CD001":
                name = head[at + 8:at + 40]
                return "PS" if name.startswith(b"PLAYSTATION") else "PSP" if name.startswith(b"PSP GAME") else None
        return "A2600" if ext == ".bin" and source.size in (2048, 4096, 8192, 12288, 16384, 32768) else None

    def open_zip(self, item):
        """(entries, port) to open it, or None with folder, choices or a reason set."""
        if leaf(item.path).lower() in self.t["bios"]:
            return None
        try:
            box = zipfile.ZipFile(item.source.path)
            entries = [Packed(box, i, item.source.time) for i in box.infolist() if not i.is_dir() and not JUNK.search(i.filename)]
        except (OSError, zipfile.BadZipFile, NotImplementedError, ValueError):
            return "broken"
        routes, bios = self.t["romRoutes"], self.t["bios"]
        useful = [e for e in entries if suffix(e.info.filename) not in EXTRA]
        kinds = [suffix(e.info.filename) for e in useful]
        opened = "locked" if any(e.info.flag_bits & 1 or e.info.compress_type not in (0, 8) for e in entries) else (entries, ".sh" in kinds)
        if ".sh" in kinds or any(k in DISC or k in BATTERY or k == ".sav" or k in self.t["mediaRoutes"] for k in kinds):
            return opened
        if len(useful) == 1:
            system = routes.get(kinds[0]) or (self.look(useful[0], kinds[0]) if self.accepts(kinds[0]) else None)
            if system and ".zip" in self.systems[system]["extensions"]:
                item.folder = system
                return None
            if system:
                return opened
        if self.named(item.path)[0].startswith("ROMS/"):
            return None
        if len(useful) > 1 and all(k in routes or leaf(e.info.filename).lower() in bios for k, e in zip(kinds, useful)):
            return opened
        if {".exe", ".com", ".bat"} & set(kinds):
            item.folder = "DOS"
        else:
            item.choices = ARCADE
        return None

    def sort(self, items):
        t, files, tasks = self.t, [], []

        def add(item, kind, dest=None, **more):
            if item.extra and not more.get("group"):
                return  # only there in case a chosen file needs it
            tasks.append(Task(item, kind, dest, **more))

        def refuse(item, why):
            add(item, "refused", why=WHY.get(why, why), title=leaf(item.path))

        for item in items:
            if JUNK.search(item.path):
                continue
            ext = suffix(item.path)
            if ext in (".7z", ".rar", ".gz", ".xz", ".tar"):
                refuse(item, "packed")
            elif ext != ".zip" or item.extra:
                files.append(item)
            else:
                opened = self.open_zip(item)
                if opened is None:
                    files.append(item)
                elif isinstance(opened, str):
                    refuse(item, opened)
                else:
                    box = folder(item.path) + stem(item.path) + "/"
                    files += [Item(box + e.info.filename, e, box, opened[1], origin=item.origin) for e in opened[0]]

        # Ports: a script, and beside it the folders it speaks of.
        ports, used = [], set()
        for script in sorted((f for f in files if suffix(f.path) == ".sh"), key=lambda f: f.path.count("/")):
            if id(script) in used or script.extra:
                continue
            base, members = folder(script.path), [script]
            words = script.source.first(65536).decode("utf-8", "replace").lower()
            for f in files:
                if f is script or f.box != script.box or not f.path.startswith(base) or id(f) in used:
                    continue
                rest = f.path[len(base):]
                top = rest.split("/")[0].lower()
                if script.port or ("/" in rest and re.search(rf"(?<!\w){re.escape(top)}(?!\w)", words, re.A)):
                    members.append(f)
            used |= {id(f) for f in members}
            ports.append((base, members, stem(script.path)))
        for base, members, title in ports:
            for f in members:
                add(f, "port", "ROMS/Ports/" + f.path[len(base):], group="port:" + title, title=title)
        files = [f for f in files if id(f) not in used]

        # Discs made of several files stay together.
        by_path, taken = {f.path.lower(): f for f in files}, set()
        for kind in (".m3u", ".cue", ".gdi", ".ccd"):
            for sheet in [f for f in files if suffix(f.path) == kind and not f.extra]:
                if id(sheet) in taken:
                    continue
                group, todo = [sheet], [sheet]
                while todo:
                    file = todo.pop()
                    for name in self.parts(file):
                        name = re.sub(r"^\./", "", name.replace("\\", "/"))
                        found = by_path.get((folder(file.path) + name).lower())
                        if found and found not in group:
                            group.append(found)
                            if suffix(found.path) in DISC:
                                todo.append(found)
                if kind == ".m3u" and len(group) == 1:
                    continue
                if any(t["mediaRoutes"].get(suffix(f.path)) == "LISTEN" and suffix(f.path) not in (".wav", ".m3u") for f in group):
                    continue
                taken |= {id(f) for f in group}
                place, fits = self.named(sheet.path)[0], self.accepts(".cue" if kind == ".ccd" else kind)
                system = place[5:] if place.startswith("ROMS/") and place != "ROMS/bios" else fits[0] if len(fits) == 1 else None
                for f in group:
                    if not system and suffix(f.path) in TRACK | {".chd"}:
                        system = self.look(f.source, suffix(f.path))
                title, base = stem(sheet.path), folder(sheet.path)
                for f in group:
                    rest, more = f"{title}/{f.path[len(base):]}", {"group": "disc:" + sheet.path, "title": title}
                    if system:
                        add(f, "game", f"ROMS/{system}/{rest}", system=system, **more)
                    else:
                        add(f, "game", rest=rest, choices=fits, **more)
        files = [f for f in files if id(f) not in taken]

        saves = []
        for f in files:
            ext, name, (place, rest) = suffix(f.path), leaf(f.path), self.named(f.path)
            system = place[5:] if place.startswith("ROMS/") and place != "ROMS/bios" else None
            route = f.folder or t["romRoutes"].get(ext)
            if STATE.search(name):
                refuse(f, "state")
            elif ext == ".dsv":
                refuse(f, "dsv")
            elif ext in BATTERY or ext in (".sav", ".mcr", ".mcd"):
                if not f.extra:
                    saves.append(f)
            elif name.lower() in t["bios"]:
                add(f, "bios", "ROMS/bios/" + t["bios"][name.lower()])
            elif place == "ROMS/bios":
                add(f, "bios", "ROMS/bios/" + rest)
            elif system and ext in self.systems[system]["extensions"]:
                add(f, "game", f"{place}/{rest}", system=system)
            elif place.startswith("MEDIA/") and t["mediaRoutes"].get(ext) == place[6:]:
                add(f, "media", f"{place}/{rest}")
            elif route:
                inside = f.path[len(f.box):] if f.box else name
                add(f, "game", f"ROMS/{route}/{leaf(inside)}", system=route)
            elif ext in t["mediaRoutes"]:
                parts = f.path.split("/")
                add(f, "media", f"MEDIA/{t['mediaRoutes'][ext]}/{parts[-2] + '/' if len(parts) > 1 else ''}{name}")
            elif f.choices or self.accepts(ext):
                found, fits = None if f.choices else self.look(f.source, ext), f.choices or self.accepts(ext)
                if found and found not in fits:
                    s = self.systems[found]
                    refuse(f, f"{s['name']} doesn't open {ext} files here. It opens {', '.join(s['extensions'])}.")
                elif found:
                    add(f, "game", f"ROMS/{found}/{name}", system=found)
                else:
                    add(f, "game", rest=name, choices=fits)
            elif not f.box or ext not in EXTRA:
                add(f, "other", title=name)
        self.saves(saves, tasks, refuse, add)
        for task in tasks:
            if task.dest and any(len(p.encode()) > 250 for p in task.dest.split("/")):
                task.kind, task.why = "refused", WHY["name"]
        return tasks

    @staticmethod
    def parts(file):
        ext, words = suffix(file.path), file.source.first(65536).decode("utf-8", "replace")
        # Line by line: a search over all of a damaged one, mostly empty lines, takes minutes.
        lines = [line.split(None, 1) for line in words.split("\n")]
        if ext == ".cue":
            named = [line[1].rsplit(None, 1) for line in lines if len(line) == 2 and line[0].upper() == "FILE"]
            return [at[0].removeprefix('"').removesuffix('"') for at in named if len(at) == 2 and re.fullmatch(r"\w+", at[1])]
        if ext == ".gdi":
            tracks = (re.match(r'\d+\s+\d+\s+\d+\s+(?:"([^"]+)"|(\S+))', line[1]) for line in lines
                      if len(line) == 2 and line[0].isdecimal())
            return [track[1] or track[2] for track in tracks if track]
        if ext == ".m3u":
            return [line.strip() for line in words.splitlines() if line.strip() and not line.strip().startswith("#")]
        return [stem(file.path) + e for e in (".img", ".sub")] if ext == ".ccd" else []

    def saves(self, saves, tasks, refuse, add):
        """A save belongs to a game with its name, on the card or in this very lot."""
        games = {}
        if saves:
            for path in [*self.card["games"](), *(t.dest for t in tasks if t.kind == "game" and t.dest)]:
                system = path.split("/")[1]
                if system in self.systems and suffix(path) in self.systems[system]["extensions"]:
                    games.setdefault(key(path), {})[path] = True
        cores = self.card["cores"]
        for f in saves:
            ext, place, fits = suffix(f.path), self.named(f.path)[0], list(games.get(key(f.path), ()))
            fits = [p for p in fits if place and p.startswith(place + "/")] or fits
            usable = [p for p in fits if p.split("/")[1] in cores]
            if not self.card["saves"]:
                refuse(f, "old")
                continue
            if not usable:
                refuse(f, "nosave" if fits else "nogame")
                continue
            kind = ext
            if ext not in BATTERY:
                usable = [p for p in usable if p.split("/")[1] in BARE and (ext == ".sav") != (p.split("/")[1] == "PS")]
                if not usable:
                    refuse(f, "nosave")
                    continue
                size = f.source.size
                if not 512 <= size <= 131072 or size & (size - 1):
                    refuse(f, "size")
                    continue
                kind = ".srm"

            def target(path, kind=kind):
                return f"Saves/{cores[path.split('/')[1]]}_p2/{path[5:]}/{stem(path)}{kind}"
            if len(usable) == 1:
                add(f, "save", target(usable[0]), system=usable[0].split("/")[1])
            else:
                add(f, "save", choices=usable, target=target)


def say(*words):
    print(*(re.sub(r"[\t\n]", " ", str(w)) for w in words), sep="\t", flush=True)


def ask(title, options):
    """The key of the picked option, or "" for B."""
    say("ask", title, *(word for option in options for word in option))
    return sys.stdin.readline().strip("\n")


def games(root):
    """Every file that could be a game. Only read when a save looks for its game."""
    for at, _, names in os.walk(root / "ROMS"):
        rel = os.path.relpath(at, root).replace(os.sep, "/")
        if rel.count("/"):
            yield from (f"{rel}/{n}" for n in names)


def cores(launcher):
    row = re.compile(r"^ */storage/roms/([A-Za-z0-9_-]+)/\*\) printf '%s %s %s\\n' .*retroarch ([A-Za-z0-9_]+) ;;")
    try:
        return dict(m.groups() for m in map(row.match, Path(launcher).read_text().splitlines()) if m)
    except OSError:
        return {}


def collect(root, paths):
    """The chosen files. A disc's sheet or a port's script brings what lies beside it."""
    items, seen = [], set()

    def add(path, extra):
        if path in seen or path.is_symlink() or not path.is_file():
            return
        seen.add(path)
        below = path.relative_to(root).as_posix()
        items.append(Item(below.split("/", 1)[1], Plain(path), extra=extra, origin=below))

    def walk(path, extra):
        for at, _, names in os.walk(path):
            for name in sorted(names):
                add(Path(at) / name, extra)
    for path in paths:
        full = root / path
        walk(full, False) if full.is_dir() else add(full, False)
    for item in list(items):
        if suffix(item.path) in (".cue", ".m3u", ".gdi", ".ccd", ".sh"):
            walk((root / item.origin).parent, True)
    return items


def group_of(task):
    return task.group or task.item.path


def main():
    root, program = Path(sys.argv[1]), sys.argv[2]
    tables = json.loads((Path(__file__).resolve().parent / "tables.json").read_text())
    say("step", 0, 0, "Looking...")
    sorter = Sorter(tables, {"games": lambda: games(root), "cores": cores(os.environ.get("BIRD_CORES", "/flash/bird/run-content.sh")),
                             "saves": (root / "Bird/state/save-profile").exists()})
    tasks = sorter.sort(collect(root, sys.argv[3:]))
    left = [t for t in tasks if t.kind in ("other", "refused")]
    answers = {}
    for task in tasks:
        if task.dest or not task.choices:
            continue
        where = group_of(task)
        if where not in answers:
            if task.kind == "save":
                options = [(p, f"{stem(p)} ({p.split('/')[1]})") for p in task.choices]
                answers[where] = ask(f"{task.title}: which game?", options)
            else:
                answers[where] = ask(f"{task.title}: which system?", [(s, sorter.systems[s]["name"]) for s in task.choices])
        if not answers[where]:
            return
        task.settle(answers[where])
    go, replace, skipped = [], {}, set()
    ready = [t for t in tasks if t not in left and t.dest]
    for task in ready:
        where = task.dest if task.kind == "save" else group_of(task)
        if where in replace or not taken(root, task):
            continue
        if task.kind == "save":
            options = [("yes", "Use the new one, keep the old as a copy"), ("no", "Leave it as it is")]
            replace[where] = ask(f"{task.title} has a save already", options)
        elif task.kind == "port":
            replace[where] = ask(f"{task.title} is there already", [("no", "Leave it"), ("yes", "Update it, its saves stay")])
        else:
            replace[where] = ask(f"{task.title} is there already", [("no", "Keep the one that's there"), ("yes", "Replace it")])
        if not replace[where]:
            return
    for task in ready:
        if replace.get(task.dest if task.kind == "save" else group_of(task)) == "no":
            skipped.add(task.item.origin)
        elif task.kind != "port" or not taken(root, task) or not KEPT_IN_PORT.search(task.dest):
            go.append(task)
    if not go:
        why = f"{left[0].title}: {left[0].why or 'This handheld has no place for it.'}" if left else "It stays where it is." if skipped else "Nothing here for the menu."
        say("end", why[:240])
        return
    keep = skipped | {t.item.origin for t in left}
    carry(root, program, go, keep)
    places = sorted({sorter.systems[t.system]["name"] if t.system else {"port": "Ports", "bios": "BIOS"}.get(t.kind) or t.dest.split("/")[1].capitalize() for t in go})
    things = list(dict.fromkeys(t.title for t in go))
    text = f"{things[0] if len(things) == 1 else str(len(things)) + ' things'}: now in {', '.join(places[:3])}{' and more' if len(places) > 3 else ''}."
    if left:
        text += f" {len(left)} {'file stays' if len(left) == 1 else 'files stay'} here."
    say("end", text[:240])


def taken(root, task):
    there = root / task.dest
    return there.exists() and there != root / task.item.origin


def carry(root, program, go, keep):
    """Hand it to the one program that may change the card. Its trouble ends this one."""
    moves = [t for t in go if not isinstance(t.item.source, Packed) and t.kind != "save" and not (root / t.dest).exists()]
    writes = [t for t in go if t not in moves]
    job = subprocess.Popen([program, "do", "put"], stdin=subprocess.PIPE)
    try:
        out = job.stdin
        out.write(f"s\t{sum(t.item.source.size for t in writes)}\n".encode())
        for t in moves:
            out.write(f"m\t{t.item.origin}\t{t.dest}\n".encode())
        for t in writes:
            source, left = t.item.source, t.item.source.size
            out.write(f"f\t{t.dest}\t{left}\t{source.time}\t1\n".encode())
            with source.open() as data:
                while left:
                    piece = data.read(min(left, 1 << 18))
                    left -= len(piece)
                    # The last piece waits until a ZIP has checked its sum.
                    if not piece or (not left and data.read(1)):
                        raise EOFError
                    out.write(piece)
        for origin in dict.fromkeys(t.item.origin for t in writes):
            if origin not in keep:
                out.write(f"d\t{origin}\n".encode())
        for path in sys.argv[3:]:
            for at, _, _ in os.walk(root / path, topdown=False):
                out.write(f"e\t{Path(at).relative_to(root).as_posix()}\n".encode())
        out.close()
    except BrokenPipeError:
        pass  # it has said why
    except (OSError, EOFError, zipfile.BadZipFile, zipfile.zlib.error):
        # The end of the input in the middle of a file: it drops that one.
        job.stdin.close()
        job.wait()
        say("end", "A file couldn't be read. It may be damaged. The download is still here.")
        sys.exit(1)
    if job.wait():
        sys.exit(1)


if __name__ == "__main__":
    main()
