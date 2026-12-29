#!/usr/bin/env python3
"""Saves that aren't one file beside one game (docs/SYNC.md, "DS, PSP and
Dreamcast"): PSP's folders, and the memory card all Dreamcast games share.

Both are turned into the bytes of one ordinary file, so the rules in
sync_engine.py and every way to connect treat them like any other save.
"""
import calendar
import hashlib
import io
import lzma
import re
import struct
import time
import zipfile
import zlib

from relocate import check

MOST = 32 << 20                 # all files of one game's saves together
DISC = re.compile(r"[A-Z]{4}[0-9]{5}")


def md5(data):
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


# ---- PSP ----
def sfo(data):
    """{name: text or number} of a PARAM.SFO."""
    try:
        magic, _, names, values, count = struct.unpack_from("<4s4I", data)
        check(magic == b"\0PSF" and count < 256, "not a PARAM.SFO")
        out = {}
        for n in range(count):
            name, kind, size, _, at = struct.unpack_from("<HHIII", data, 20 + 16*n)
            key = data[names + name:data.index(b"\0", names + name)].decode()
            value = data[values + at:values + at + size]
            out[key] = value.split(b"\0")[0].decode("utf-8", "replace") if kind != 0x404 else int.from_bytes(value, "little")
        return out
    except (struct.error, UnicodeDecodeError):
        raise ValueError("not a PARAM.SFO") from None


def tree_digest(files):
    """The hash RomM and its clients give a packed save: names and contents,
    not dates or how it was packed. None without files."""
    lines = [f"{name}:{md5(data)}" for name, (data, _) in sorted(files.items())]
    return md5("\n".join(lines).encode()) if lines else None


def pack(files):
    """{"ULUS10064DATA00/PARAM.SFO": (bytes, date)} as a zip, as Grout and Argosy make it."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as pack_:
        for name, (data, when) in sorted(files.items()):
            date = time.localtime(when)[:6]
            entry = zipfile.ZipInfo(name, date if 1980 <= date[0] < 2100 else (1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            pack_.writestr(entry, data)
    return out.getvalue()


def unpack(data, when=0.0):
    """The way back. Only folder/file, nothing that leaves the folder."""
    files, room = {}, MOST
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as pack_:
            check(len(pack_.infolist()) < 4096, "too many files in the save")
            for entry in pack_.infolist():
                name = entry.filename
                if entry.is_dir():
                    continue
                check(name.count("/") == 1 and "\\" not in name and all(p.strip(". ") for p in name.split("/")),
                      "not a PSP save")
                check(entry.file_size <= room and name not in files, "the save is too big")
                with pack_.open(entry) as part:
                    content = part.read(entry.file_size + 1)    # its size may be a lie
                check(len(content) == entry.file_size, "the save arrived damaged")
                room -= len(content)
                date = time.mktime((*entry.date_time, 0, 0, -1)) if entry.date_time[0] > 1980 else when
                files[name] = (content, date)
    except (zipfile.BadZipFile, zlib.error, lzma.LZMAError, OSError, EOFError, RuntimeError, ArithmeticError, LookupError,
            struct.error):                  # bz2 says OSError
        raise ValueError("the save arrived damaged") from None
    return files


class Disc:
    """Reads at any place of an ISO or CSO."""

    def __init__(self, file):
        self.file, self.index = file, None
        head = file.read(24)
        if head[:4] == b"CISO":
            _, _, size, self.block, version, self.shift = struct.unpack("<4sIQIBBxx", head)
            check(version < 2 and self.shift <= 16 and 512 <= self.block <= 1 << 20, "this kind of CSO is not read")
            self.index = 24

    def read(self, at, size):
        if self.index is None:
            self.file.seek(at)
            return self.file.read(size)
        out = b""
        for block in range(at // self.block, (at + size - 1) // self.block + 1):
            self.file.seek(self.index + 4*block)
            here, after = struct.unpack("<II", self.file.read(8))
            start = (here & 0x7fffffff) << self.shift
            packed = ((after & 0x7fffffff) << self.shift) - start
            check(0 <= packed <= 2*self.block + (1 << self.shift), "the CSO is damaged")
            self.file.seek(start)
            data = self.file.read(packed)
            out += data[:self.block] if here >> 31 else zlib.decompressobj(-15).decompress(data, self.block)
        return out[at % self.block:][:size]


def disc_id(path):
    """"ULUS10064" of a PSP game file, the name its saves begin with, or None."""
    try:
        with open(path, "rb") as file:
            if file.read(4) == b"\0PBP":
                file.seek(8)
                start, end = struct.unpack("<II", file.read(8))
                check(start <= end, "the PBP is damaged")
                file.seek(start)
                name = sfo(file.read(min(end - start, 1 << 16))).get("DISC_ID", "")
            else:
                file.seek(0)
                disc = Disc(file)
                root = disc.read(16*2048 + 156, 34)
                at, size = struct.unpack_from("<I4xI", root, 2)
                table, name = disc.read(at*2048, min(size, 1 << 16)), ""
                found = table.find(b"\x0cUMD_DATA.BIN")
                if found >= 32:
                    at, = struct.unpack_from("<I", table, found - 32 + 2)
                    name = disc.read(at*2048, 10).decode("ascii", "replace")
    except (OSError, struct.error, ValueError, zlib.error):
        return None
    name = str(name).replace("-", "")[:9]
    return name if DISC.fullmatch(name) else None


# ---- Dreamcast ----
BLOCK, BLOCKS = 512, 256
FREE, LAST = 0xfffc, 0xfffa
SAVED, MINIGAME = 0x33, 0xcc


class Vmu:
    """A memory card, 128 KiB: 200 blocks for saves, a list of them, a map of
    which block follows which. Anything unexpected stops: a card holds the
    progress of every game, so it is never repaired or written on a guess."""

    def __init__(self, data):
        self.data = bytearray(data)
        check(len(data) == BLOCK*BLOCKS and data[-BLOCK:][:16] == b"\x55"*16, "the memory card isn't one birdOS knows")
        at, size, top, length, _, self.user = struct.unpack_from("<6H", data, 255*BLOCK + 0x46)
        check((at, size, top, length, self.user) == (254, 1, 253, 13, 200), "the memory card isn't one birdOS knows")
        self.map = list(struct.unpack_from("<256H", data, 254*BLOCK))
        self.files, seen = {}, set()            # {name: place of its entry}
        for place in self.places():
            entry = self.data[place:place + 32]
            if entry[0] == 0:
                continue
            check(entry[0] in (SAVED, MINIGAME) and bytes(entry[4:16]) not in self.files, "the memory card is damaged")
            chain = self.chain(entry)
            check(not seen & set(chain), "the memory card is damaged")
            seen.update(chain)
            self.files[bytes(entry[4:16])] = place

    @staticmethod
    def places():
        """Entries of the list: 16 in a block, its first block is the last one."""
        return (block*BLOCK + n*32 for block in range(253, 240, -1) for n in range(16))

    def chain(self, entry):
        block, size = struct.unpack_from("<H", entry, 2)[0], struct.unpack_from("<H", entry, 24)[0]
        out = []
        while block != LAST:
            check(block < self.user and len(out) < size and block not in out, "the memory card is damaged")
            out.append(block)
            block = self.map[block]
        check(out and len(out) == size, "the memory card is damaged")
        return out

    def get(self, name):
        """A save as a .DCI file, which other tools read too: its entry, then
        its blocks with every four bytes turned around."""
        place = self.files[name]
        entry = bytearray(self.data[place:place + 32])
        body = b"".join(self.data[b*BLOCK:(b + 1)*BLOCK] for b in self.chain(entry))
        entry[2:4] = b"\0\0"                    # where it lay is not part of it
        return bytes(entry) + turned(body)

    def put(self, dci):
        """Add a save or replace the one with its name. Everything else stays."""
        entry, body, size = opened(dci)
        name = bytes(entry[4:16])
        place = self.files.get(name)
        chain = []
        if place is not None:
            chain = self.chain(self.data[place:place + 32])
            old = self.data[place]
            check(old == entry[0], "another kind of save has this name")
        if len(chain) != size:
            check(entry[0] == SAVED, "a VMU game has to be copied by its own game")
            for block in chain:
                self.map[block] = FREE
            # As the console does: saves from the top down, games need the start.
            free = [b for b in range(self.user - 1, -1, -1) if self.map[b] == FREE]
            check(len(free) >= size, f"the memory card is full: it needs {size} blocks, {len(free)} are free")
            chain = free[:size]
            for block, after in zip(chain, chain[1:] + [LAST]):
                self.map[block] = after
        if place is None:
            place = next((p for p in self.places() if self.data[p] == 0), None)
            check(place is not None, "the memory card is full")
        struct.pack_into("<H", entry, 2, chain[0])
        self.data[place:place + 32] = entry
        for n, block in enumerate(chain):
            self.data[block*BLOCK:(block + 1)*BLOCK] = body[n*BLOCK:(n + 1)*BLOCK]
        struct.pack_into("<256H", self.data, 254*BLOCK, *self.map)
        return bytes(self.data)


def turned(data):
    words = len(data)//4
    return struct.pack(f">{words}I", *struct.unpack(f"<{words}I", data))


def opened(dci):
    """(entry, blocks, how many) of a .DCI file."""
    size = struct.unpack_from("<H", dci, 24)[0] if len(dci) > 32 else 0
    check(0 < size <= 200 and len(dci) == 32 + size*BLOCK and dci[0] in (SAVED, MINIGAME) and any(dci[4:16]),
          "not a Dreamcast save")
    return bytearray(dci[:32]), turned(dci[32:]), size


def with_save(card, dci):
    """The card with this save in it, checked: the save reads back the same
    and no other save has changed by a byte."""
    before = Vmu(card)
    others = {n: before.get(n) for n in before.files}
    new = before.put(dci)
    after = Vmu(new)
    name = bytes(dci[4:16])
    now = {n: after.get(n) for n in after.files}
    others[name] = bytes(dci[:2]) + b"\0\0" + dci[4:]
    check(now == others, "the memory card could not be changed safely")
    return new


def vmu_blank():
    """A formatted card, with the values of the one Flycast makes itself."""
    card = bytearray(BLOCK*BLOCKS)
    root = 255*BLOCK
    card[root:root + 0x15] = b"\x55"*16 + b"\x01\xff\xff\xff\x64"
    card[root + 0x30:root + 0x38] = bytes.fromhex("1998112700005904")
    struct.pack_into("<9H", card, root + 0x40, 255, 0, 255, 254, 1, 253, 13, 5, 200)
    struct.pack_into("<3H", card, root + 0x52, 31, 0, 128)
    blocks = [FREE]*241 + [LAST] + list(range(241, 253)) + [LAST, LAST]
    struct.pack_into("<256H", card, 254*BLOCK, *blocks)
    return bytes(card)


def vmu_name(raw):
    """SONICADV_SYS as part of a file name. Odd bytes become %2F and the like."""
    raw = raw.rstrip(b"\0")
    text = "".join(chr(b) if 32 < b < 127 and chr(b) not in '<>:"/\\|?*%' else f"%{b:02X}" for b in raw)
    return text[:-1] + "%2E" if text.endswith(".") else text


def vmu_raw(text):
    """The way back, or None."""
    try:
        raw = re.sub(rb"%([0-9A-F]{2})", lambda m: bytes([int(m[1], 16)]), text.encode("ascii"))
    except UnicodeEncodeError:
        return None
    raw = raw.ljust(12, b"\0")
    return raw if len(raw) == 12 and any(raw) and vmu_name(raw) == text else None


def vmu_title(dci):
    """What the game calls the save, for a person to read, or "" ."""
    try:
        _, body, _ = opened(dci)
        at = struct.unpack_from("<H", dci, 26)[0]*BLOCK
        text = body[at + 16:at + 48].split(b"\0")[0].decode("shift_jis")
    except (ValueError, UnicodeDecodeError):
        return ""
    text = " ".join(text.split())
    return text if text.isascii() and text.isprintable() else ""


def vmu_when(dci):
    """The date in a save's entry. It is the console's own clock."""
    try:
        century, *rest = (int(f"{b:02x}") for b in dci[16:23])
        return float(calendar.timegm((century*100 + rest[0], *rest[1:6])))
    except (ValueError, OverflowError):
        return 0.0
