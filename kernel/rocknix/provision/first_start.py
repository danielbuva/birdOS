"""The chosen theme in a new card's very first start (docs/CHOICES.md).

On a handheld themes.py writes a second start archive to BIRD and names it in
the selector. This works out the same files for every theme of a card image, so
that the page can write them: the pieces of the archive, and the few bytes of
FAT32 that a file more takes. Reads the image only. Every archive begins with
the build's own parts and ends with the kernel's late part, so those are kept
once, and a theme adds about 200 KB.

BIRD of a new card has nothing removed yet: everything behind its last file is
free and zero. The new folders and the archive go there, in one piece.
"""
import math
from pathlib import Path
import struct
import subprocess
import tempfile

import offline as u
import themes

SECTOR = 512
END = 0x0fffffff


def require(ok, why):
    if not ok:
        raise ValueError(why)


class Boot:
    """The FAT32 volume BIRD of a card image, read only. Offsets are the image's."""
    def __init__(self, f):
        self.f = f
        table = self.read(0, SECTOR)
        start = [struct.unpack_from("<I", table, 454+16*i)[0] for i in range(4) if table[450+16*i] in (0x0b, 0x0c)]
        require(len(start) == 1, "expected one BIRD partition")
        self.base = start[0]*SECTOR
        boot = self.read(self.base, SECTOR)
        size, per, reserved, copies = struct.unpack_from("<HBHB", boot, 11)
        total, each = struct.unpack_from("<II", boot, 32)
        self.root, info = struct.unpack_from("<IH", boot, 44)
        require(size == SECTOR and copies == 2 and boot[82:90] == b"FAT32   ", "expected FAT32 on BIRD")
        self.info = self.base + info*SECTOR
        self.fats = [self.base + (reserved + i*each)*SECTOR for i in range(2)]
        self.cluster, self.heap = per*SECTOR, self.base + (reserved + 2*each)*SECTOR
        self.count = (total - reserved - 2*each)//per
        self.table = self.read(self.fats[0], 4*(self.count+2))
        require(self.read(self.fats[1], len(self.table)) == self.table, "the two tables of BIRD differ")
        used = len(self.table.rstrip(b"\0"))
        self.free = (used + 3)//4  # The first cluster behind everything.
        head = self.read(self.info, SECTOR)
        require(head[:4] == b"RRaA" and head[484:488] == b"rrAa", "no free count on BIRD")

    def read(self, at, size):
        self.f.seek(at)
        block = self.f.read(size)
        require(len(block) == size, "image is too short")
        return block

    def at(self, cluster):
        require(2 <= cluster < self.count+2, "bad cluster")
        return self.heap + (cluster-2)*self.cluster

    def chain(self, first):
        out = []
        while first < 0x0ffffff8:
            self.at(first)
            require(len(out) <= self.count, "a chain on BIRD is a ring")
            out.append(first)
            first = struct.unpack_from("<I", self.table, 4*first)[0] & END
        return out

    def listing(self, first):
        """name: (offset of its short entry, first cluster, size); and where the next entry goes."""
        out, long, clusters = {}, {}, self.chain(first)
        for c in clusters:
            block = self.read(self.at(c), self.cluster)
            for i in range(0, self.cluster, 32):
                e = block[i:i+32]
                if not e[0]:
                    return out, (self.at(c)+i, self.cluster-i)
                if e[0] == 0xe5 or e[11] == 0x08:
                    long = {}
                elif e[11] == 0x0f:
                    long[e[0] & 31] = e[1:11] + e[14:26] + e[28:32]
                else:
                    text = b"".join(long[n] for n in sorted(long)).decode("utf-16le").split("\0")[0]
                    base, extra = e[:8].decode("ascii").strip(), e[8:11].decode("ascii").strip()
                    # Without a long name two bits say which half is in small letters.
                    base, extra = base.lower() if e[12] & 8 else base, extra.lower() if e[12] & 16 else extra
                    name = text or base + ("." + extra if extra else "")
                    high, low = struct.unpack_from("<H4xH", e, 20)
                    out[name] = (self.at(c)+i, high << 16 | low, struct.unpack_from("<I", e, 28)[0])
                    long = {}
        return out, (0, 0)

    def find(self, path):
        row = (0, self.root, 0)
        for name in Path(path).parts:
            rows = self.listing(row[1])[0]
            require(name in rows, f"{path} is not on BIRD")
            row = rows[name]
        return row

    def body(self, path):
        _, first, size = self.find(path)
        return b"".join(self.read(self.at(c), self.cluster) for c in self.chain(first))[:size]


def holds(f, release):
    """Is there a build on BIRD? The small images of some tests have none."""
    b = Boot(f)
    return "bird-releases" in b.listing(b.root)[0] and release in b.listing(b.find("bird-releases")[1])[0]


def entry(name, short, first, size, folder, like):
    """The directory entries of one new file: its long name, then the short one."""
    alias = short.encode("ascii")
    require(len(alias) == 11, "bad short name")
    total = 0
    for c in alias:
        total = ((total & 1) << 7) + (total >> 1) + c & 255
    text = name.encode("utf-16le")
    n = math.ceil(len(name)/13)
    if len(name) % 13:
        text = (text + b"\0\0").ljust(26*n, b"\xff")
    out = b""
    for i in range(n, 0, -1):
        part = text[26*(i-1):26*i]
        out += bytes([i | (0x40 if i == n else 0)]) + part[:10] + bytes([0x0f, 0, total]) + part[10:22] + b"\0\0" + part[22:]
    return out + dotted(alias, first, size, folder, like)


def dotted(alias, first, size, folder, like):
    # The times of the build's own selector: a card made twice is the same twice.
    return (alias + bytes([0x10 if folder else 0x20, 0]) + like[13:20] + struct.pack("<H", first >> 16) +
            like[22:26] + struct.pack("<HI", first & 0xffff, size))


def early_files(package, app, keys):
    with tempfile.TemporaryDirectory(prefix="birdtheme-") as tmp:
        folder = Path(tmp)/"app"
        subprocess.run(["unsquashfs", "-quiet", "-no-progress", "-d", folder, package],
                       check=True, stdout=subprocess.DEVNULL)
        return themes.early(folder, app["id"], app["number"], keys)


def first_starts(f, release, packages, state, welcome=None):
    """What the page needs to write one of these themes into the first start.

    packages: (path, app) of every theme. welcome: (path, app) of the program a new
    card starts with in place of its theme, if there is one (apps/welcome/start), made
    and checked as a theme's early part is; it is looks[themes.WELCOME_START]. state: a folder that holds Bird/state as
    the image has it, for the note of Home. Returns the plan and the files' bodies:
    at, span: the free room of the image that the archive fills; its pieces follow
        each other there, zeros between and behind them.
    parts: name: bytes, once unpacked. looks: id: pieces, as (part or None, bytes);
        write, as [offset, bytes in hex]; chain, as [offset, first cluster, clusters];
        fast, as write, after both and only for the memory card's fast mode.
    An id "" is the build's own menu, there only if its first picture needs a note.
    Last come the ranges of the image that `write` and `chain` touch."""
    b = Boot(f)
    folder = f"bird-releases/{release}"
    whole = b.body(f"{folder}/{themes.ARCHIVE}")
    archive, late = u.apart(whole)
    selector = b.body(u.SELECTOR)
    u.check_panel(selector, release, lambda: b.body(f"{folder}/dtb.img"))
    ours = f"/{folder}/{themes.ARCHIVE}".encode()
    require(selector.count(ours) == 1, "damaged selector")
    where, cluster, old = b.find(u.SELECTOR)
    require(old == len(selector) and len(b.chain(cluster)) == 1, "the selector does not fit one block")
    like = b.read(where, 32)
    root, (end, room) = b.listing(b.root)
    require(u.THEMES not in root and end and room >= 5*32, "no room for a folder on BIRD")
    require(b.read(b.info+488, 4) != b"\xff"*4, "no free count on BIRD")
    note = themes.home_note(state, release)
    with tempfile.NamedTemporaryFile() as keys:
        keys.write(b.body(f"{folder}/update/trust.pubs"))
        keys.flush()
        made = [(app["id"], app["number"], early_files(path, app, Path(keys.name)))
                for path, app in [*packages, *([welcome] if welcome else [])]]
    contents = {}
    if note:
        contents[""] = f"{themes.HOME}-{themes.number_of(note)}", themes.with_home(archive, note)
    for name, number, files in made:
        if note:
            files[themes.HOME_FILE] = note
        contents[name] = f"{name}-{number}", themes.with_theme(archive, files)

    first, parts, looks, longest = b.free + 2, {}, {}, 0
    if late:
        parts["late"] = late
    for name, (title, content) in contents.items():
        *_, last = themes.pieces(content)
        tail = last[0]
        require(content.endswith(tail), "unexpected end of a start archive")
        head = content[:-len(tail)]
        key = "head" if name else "whole"
        require(parts.setdefault(key, head) == head, "the themes' archives differ in the build's own part")
        parts[f"look-{name}"] = tail
        joined = u.together(content, late)
        gap = len(joined) - len(content) - len(late or b"")
        size = len(joined)
        n = math.ceil(size/b.cluster)
        longest = max(longest, n)
        left = struct.unpack("<I", b.read(b.info+488, 4))[0] - n - 2
        require(first + n < b.count+2 and left*b.cluster > u.MARGIN, "no room on BIRD")
        text = selector.replace(ours, f"/{u.THEMES}/{release}/{title}.cpio.gz".encode())
        require(len(text) <= b.cluster, "the selector does not fit one block")
        dots = [dotted(dot.ljust(11).encode(), up, 0, True, like) for dot, up in ((".", b.free), ("..", 0))]
        dots += [dotted(dot.ljust(11).encode(), up, 0, True, like) for dot, up in ((".", b.free+1), ("..", b.free))]
        write = [
            (end, entry(u.THEMES, "BIRD-M~1   ", b.free, 0, True, like)),
            (b.at(b.free), dots[0] + dots[1] + entry(release, "V~1        ", b.free+1, 0, True, like)),
            (b.at(b.free+1), dots[2] + dots[3] + entry(f"{title}.cpio.gz", "START~1 GZ ", first, size, False, like)),
            (b.at(cluster), text.ljust(b.cluster, b"\0")),
            (where+28, struct.pack("<I", len(text))),
            (b.info+488, struct.pack("<II", left, first+n-1)),
            *((fat + 4*b.free, struct.pack("<II", END, END)) for fat in b.fats)]
        looks[name] = dict(
            **fast_card(text, b.at(cluster)),
            pieces=[(key, len(head)), (f"look-{name}", len(tail)), (None, gap), *([("late", len(late))] if late else [])],
            write=[[at, data.hex()] for at, data in write],
            chain=[[fat + 4*first, first, n] for fat in b.fats])
    span = longest*b.cluster
    at = b.at(first)
    # Free means zero here: what the page leaves alone must hold nothing old.
    for begin in range(0, span, 1 << 20):
        require(not b.read(at+begin, min(1 << 20, span-begin)).strip(b"\0"), "the free room of BIRD is not empty")
    # What some theme changes, in whole sectors. The page edits those plain.
    edited = set()
    for look in looks.values():
        for begin, size in [(w[0], len(w[1])//2) for w in look["write"]] + [(c[0], 4*c[2]) for c in look["chain"]]:
            edited |= set(range(begin//SECTOR, (begin+size-1)//SECTOR + 1))
    require(not any(at <= SECTOR*sector < at+span for sector in edited), "BIRD is laid out unexpectedly")
    ranges = []
    for sector in sorted(edited):
        if ranges and ranges[-1][1] == SECTOR*sector:
            ranges[-1][1] += SECTOR
        else:
            ranges.append([SECTOR*sector, SECTOR*(sector+1)])
    return dict(at=at, span=span, looks=looks), parts, ranges


def fast_card(text, at):
    """What makes a start file at this offset the one for the memory card's fast
    mode (docs/CARD_1V8.md): as [offset, bytes in hex]. Nothing for a build with one speed."""
    if u.CARD_USUAL not in text.split():
        return {}
    other = u.faster(text)
    place = text.index(u.CARD_USUAL) + len(u.CARD_USUAL) - 3
    require(len(other) == len(text) and text[:place] + other[place:place+3] + text[place+3:] == other,
            "the two card speeds differ in more than one word")
    return dict(fast=[[at + place, other[place:place+3].hex()]])


def usual_start(f):
    """The same for the image as it is, and the sector that the page edits."""
    b = Boot(f)
    where, cluster, _ = b.find(u.SELECTOR)
    more = fast_card(b.body(u.SELECTOR), b.at(cluster))
    first = [at//SECTOR*SECTOR for at, _ in more.get("fast", [])]
    require(not first or more["fast"][0][0] + 3 <= first[0] + SECTOR, "the word for the card's speed lies in two sectors")
    return more, first
