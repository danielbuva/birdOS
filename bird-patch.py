#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fan translations and hacks: a patch beside a game becomes a game of its own.

Drop an IPS, BPS, UPS, xdelta or PPF file into a game's folder. The library
indexer (bird-library-index.py) calls ``folder()`` when it lists that folder:
the patched copy is written beside the original under its own name, so it has
its own saves, and the patch moves into ``patches/``. The original is only read.
A patch that does not fit stays where it is, with a sentence that says why in
``Bird/library/patches.tsv`` (docs/PATCHES.md).

It can be run by hand: ``bird-patch.py PATCH GAME OUT``.
"""

from __future__ import annotations

import contextlib
import errno
import filecmp
import lzma
import mmap
import os
import pathlib
import re
import shutil
import struct
import sys
import zipfile
import zlib

try:
    import fcntl
except ImportError:                         # Windows: one program at a time there
    fcntl = None

SUFFIXES = (".ips", ".bps", ".ups", ".xdelta", ".vcdiff", ".ppf")
DONE_FOLDER = "patches"
# Folders whose games are single files or a disc list. Arcade sets, ports and
# folder games are many files that only fit together.
NOT_PATCHED = frozenset(("Ports", "OPENBOR", "SCUMMVM", "EASYRPG", "DOS", "MAME", "FBNEO",
                         "CPS1", "CPS2", "CPS3", "NEOGEO", "HBMAME", "NAOMI", "ATOMISWAVE"))
PACKED_DISCS = (".chd", ".pbp", ".cso", ".rvz")
SPARE_BYTES = 64 << 20
LARGEST = 4 << 30
STEP = 1 << 20


class Refused(Exception):
    """The sentence a person reads."""


# What a damaged file makes the libraries that read it raise.
BROKEN = (zipfile.BadZipFile, zlib.error, lzma.LZMAError, EOFError, RuntimeError, ArithmeticError, LookupError, ValueError,
          struct.error, MemoryError)
OTHER_VERSION = "This patch is for another version of the game."
DAMAGED = "This patch file is damaged."


def nothing() -> None:
    pass


class Out:
    """The file being made. Grows like a file, reads like bytes."""

    def __init__(self, file) -> None:
        self.file = file

    def size(self) -> int:
        return self.file.seek(0, os.SEEK_END)

    def write(self, offset: int, data) -> None:
        if offset + len(data) > LARGEST:
            raise Refused(DAMAGED)
        self.file.seek(offset)
        self.file.write(data)

    def read(self, offset: int, count: int) -> bytes:
        self.file.seek(offset)
        return self.file.read(count)


def crc_of(data, start: int = 0, pause=nothing) -> int:
    crc = 0
    with memoryview(data) as view:
        for at in range(start, len(view), STEP):
            pause()
            crc = zlib.crc32(view[at:at + STEP], crc)
    return crc


def file_crc(file, pause=nothing) -> int:
    file.seek(0)
    crc = 0
    while block := file.read(STEP):
        pause()
        crc = zlib.crc32(block, crc)
    return crc


def copy_into(source, file, pause) -> None:
    with memoryview(source) as view:
        for at in range(0, len(view), STEP):
            pause()
            file.write(view[at:at + STEP])


# ---- the formats ----

def ips(patch, source, file, pause) -> bool:
    if patch[:5] != b"PATCH":
        raise Refused(DAMAGED)
    copy_into(source, file, pause)
    out, at, count = Out(file), 5, 0
    while True:
        record = patch[at:at + 3]
        at += 3
        if record == b"EOF":
            break
        if len(record) < 3 or at + 2 > len(patch):
            raise Refused(DAMAGED)
        offset = int.from_bytes(record, "big")
        size = int.from_bytes(patch[at:at + 2], "big")
        at += 2
        if size:
            data = patch[at:at + size]
            at += size
        else:
            size = int.from_bytes(patch[at:at + 2], "big")
            data = patch[at + 2:at + 3] * size
            at += 3
        if len(data) != size:
            raise Refused(DAMAGED)
        out.write(offset, data)
        count += 1
        if not count % 4096:
            pause()
    if len(patch) - at == 3:        # the cut that shortens a game
        file.truncate(int.from_bytes(patch[at:at + 3], "big"))
    return False                    # IPS says nothing about its game


def beat_number(patch, at: int) -> tuple[int, int]:
    value, shift = 0, 1
    for end in range(at, min(at + 10, len(patch))):
        byte = patch[end]
        value += (byte & 0x7F) * shift
        if byte & 0x80:
            return value, end + 1
        shift <<= 7
        value += shift
    raise Refused(DAMAGED)


def footer(patch) -> tuple[int, int]:
    """CRC32 of the game before and after, from a BPS or UPS file."""
    if len(patch) < 16 or crc_of(patch[:-4]) != struct.unpack("<I", patch[-4:])[0]:
        raise Refused(DAMAGED)
    return struct.unpack("<II", patch[-12:-4])


def source_facts(patch) -> tuple[int, int] | None:
    """(size, CRC32) of the game a BPS or UPS patch was made for."""
    if patch[:4] not in (b"BPS1", b"UPS1"):
        return None
    return beat_number(patch, 4)[0], footer(patch)[0]


def repeat_target(out, start: int, dest: int, count: int) -> None:
    """A large BPS or VCDIFF copy can read the bytes it just wrote.
    Grow the available span by doubling. Every copy is disjoint, and
    the only buffer is the destination, a mapped file or a window.
    """
    if not 0 <= start < dest:
        raise Refused(DAMAGED)
    with memoryview(out) as written:
        while count:
            amount = min(dest - start, count)
            written[dest:dest + amount] = written[start:start + amount]
            dest += amount
            count -= amount


def bps(patch, source, file, pause) -> bool:
    if patch[:4] != b"BPS1":
        raise Refused(DAMAGED)
    before, after = footer(patch)
    source_size, at = beat_number(patch, 4)
    target_size, at = beat_number(patch, at)
    note, at = beat_number(patch, at)
    at += note
    if len(source) != source_size or crc_of(source, 0, pause) != before:
        raise Refused(OTHER_VERSION)
    if not 0 < target_size <= LARGEST:
        raise Refused(DAMAGED)
    file.truncate(target_size)
    with mmap.mmap(file.fileno(), target_size) as out, memoryview(source) as view:
        done = read_source = read_target = count = 0
        end = len(patch) - 12
        while at < end:
            number, at = beat_number(patch, at)
            action, length = number & 3, (number >> 2) + 1
            if done + length > target_size:
                raise Refused(DAMAGED)
            if action == 0:
                source_at = done
            elif action == 1:
                piece = patch[at:at + length]
                at += length
            else:
                move, at = beat_number(patch, at)
                move = -(move >> 1) if move & 1 else move >> 1
                if action == 2:
                    read_source += move
                    if read_source < 0:
                        raise Refused(DAMAGED)
                    source_at = read_source
                    read_source += length
                else:
                    read_target += move
                    if not 0 <= read_target < done:
                        raise Refused(DAMAGED)
                    # May read what it is writing: then the piece repeats.
                    if length <= STEP:
                        piece = out[read_target:min(done, read_target + length)]
                        if len(piece) < length:
                            piece = (piece * (length // len(piece) + 1))[:length]
                        if len(piece) != length:
                            raise Refused(DAMAGED)
                        out[done:done + length] = piece
                        del piece
                    else:
                        repeat_target(out, read_target, done, length)
                    read_target += length
            if action in (0, 2):
                if source_at + length > len(view):
                    raise Refused(DAMAGED)
                # Copy from the buffer directly, without a slice-sized bytes object.
                out[done:done + length] = view[source_at:source_at + length]
            elif action == 1:
                if len(piece) != length:
                    raise Refused(DAMAGED)
                out[done:done + length] = piece
                del piece
            done += length
            count += 1
            if not count % 4096:
                pause()
        if done != target_size or crc_of(out, 0, pause) != after:
            raise Refused(DAMAGED)
    return True


def ups(patch, source, file, pause) -> bool:
    if patch[:4] != b"UPS1":
        raise Refused(DAMAGED)
    before, after = footer(patch)
    source_size, at = beat_number(patch, 4)
    target_size, at = beat_number(patch, at)
    if len(source) != source_size or crc_of(source, 0, pause) != before:
        raise Refused(OTHER_VERSION)
    if not 0 < target_size <= LARGEST:
        raise Refused(DAMAGED)
    copy_into(source, file, pause)
    file.truncate(target_size)
    out, done, count, end = Out(file), 0, 0, len(patch) - 12
    while at < end:
        skip, at = beat_number(patch, at)
        done += skip
        stop = patch.find(b"\0", at, end)
        if stop < 0:
            raise Refused(DAMAGED)
        length = stop - at
        room = max(0, min(length, target_size - done))
        for copied in range(0, room, STEP):
            amount = min(STEP, room - copied)
            old = out.read(done + copied, amount).ljust(amount, b"\0")
            mixed = int.from_bytes(old, "big") ^ int.from_bytes(patch[at + copied:at + copied + amount], "big")
            out.write(done + copied, mixed.to_bytes(amount, "big"))
        done += length + 1
        at = stop + 1
        count += 1
        if not count % 4096:
            pause()
    if file_crc(file, pause) != after:
        raise Refused(DAMAGED)
    return True


def ppf(patch, source, file, pause) -> bool:
    """PlayStation discs. Version 2 and 3 can carry 1 KB of the right disc."""
    magic, checked = patch[:5], False
    wide, undo = 4, False
    if magic == b"PPF10":
        at = 56
    elif magic == b"PPF20":
        at = 1084
        size = struct.unpack("<I", patch[56:60])[0]
        if size != len(source) or patch[60:1084] != source[0x9320:0x9720]:
            raise Refused(OTHER_VERSION)
        checked = True
    elif magic == b"PPF30":
        wide, image, block, undo = 8, patch[56], patch[57], bool(patch[58])
        at = 60
        if block:
            start = 0x80A0 if image else 0x9320
            if patch[60:1084] != source[start:start + 1024]:
                raise Refused(OTHER_VERSION)
            at, checked = 1084, True
    else:
        raise Refused(DAMAGED)
    end = len(patch)
    note = patch.rfind(b"@BEGIN_FILE_ID.DIZ")
    if note >= at:
        end = note
    copy_into(source, file, pause)
    out, count = Out(file), 0
    while at < end:
        if at + wide + 1 > end:
            raise Refused(DAMAGED)
        offset = int.from_bytes(patch[at:at + wide], "little")
        size = patch[at + wide]
        at += wide + 1
        if at + size * (2 if undo else 1) > end or offset >= len(source):
            raise Refused(DAMAGED)
        out.write(offset, patch[at:at + size])
        at += size * (2 if undo else 1)
        count += 1
        if not count % 4096:
            pause()
    return checked


def code_table():
    """RFC 3284's default instruction table: (type, size, mode) twice."""
    none = (0, 0, 0)
    table = [((2, 0, 0), none)]                                                 # RUN
    table += [((1, size, 0), none) for size in range(18)]                       # ADD
    for mode in range(9):
        table += [((3, size, mode), none) for size in (0, *range(4, 19))]       # COPY
    for mode in range(6):
        table += [((1, add, 0), (3, copy, mode)) for add in range(1, 5) for copy in range(4, 7)]
    for mode in range(6, 9):
        table += [((1, add, 0), (3, 4, mode)) for add in range(1, 5)]
    table += [((3, 4, mode), (1, 1, 0)) for mode in range(9)]
    return table


class Section:
    def __init__(self, data: bytes) -> None:
        self.data, self.at = data, 0

    def byte(self) -> int:
        if self.at >= len(self.data):
            raise Refused(DAMAGED)
        self.at += 1
        return self.data[self.at - 1]

    def number(self) -> int:
        value = 0
        for _ in range(10):
            byte = self.byte()
            value = value << 7 | byte & 0x7F
            if not byte & 0x80:
                return value
        raise Refused(DAMAGED)

    def take(self, count: int) -> bytes:
        piece = self.data[self.at:self.at + count]
        if count < 0 or len(piece) != count:
            raise Refused(DAMAGED)
        self.at += count
        return piece


WINDOW_LIMIT = 64 << 20


def vcdiff(patch, source, file, pause) -> bool:
    """xdelta3's files (VCDIFF, RFC 3284, with its checksum and LZMA)."""
    if patch[:3] != b"\xd6\xc3\xc4":
        raise Refused(DAMAGED)
    head = Section(patch)
    head.at = 4
    flags = head.byte()
    packer = head.byte() if flags & 1 else 0
    if flags & 2 or (packer and packer != 2):
        raise Refused("This xdelta patch uses a packing birdOS can't read.")
    if flags & 4:
        head.take(head.number())
    streams = [lzma.LZMADecompressor(lzma.FORMAT_XZ, memlimit=256 << 20) for _ in range(3)]
    table, done, checked = code_table(), 0, True
    out, promised = Out(file), len(source)  # make() found room for as much
    while head.at < len(patch):
        pause()
        kind = head.byte()
        segment = b""
        if kind & 3:
            length, position = head.number(), head.number()
            if length > LARGEST:
                raise Refused(DAMAGED)
            if kind & 1:
                if position + length > len(source):
                    raise Refused(OTHER_VERSION)
                segment = memoryview(source)[position:position + length]
            else:
                if length > WINDOW_LIMIT:       # a small patch can have made gigabytes by now
                    raise Refused("This xdelta patch needs more memory than birdOS has for it.")
                segment = out.read(position, length)
        head.number()
        size = head.number()
        if size > WINDOW_LIMIT:
            raise Refused("This xdelta patch needs more memory than birdOS has for it.")
        packed = head.byte()
        lengths = [head.number() for _ in range(3)]
        sum32 = int.from_bytes(head.take(4), "big") if kind & 4 else None
        checked &= sum32 is not None
        sections = []
        for index, length in enumerate(lengths):
            data = head.take(length)
            if packed & 1 << index:
                inner = Section(data)
                whole = inner.number()
                if whole > WINDOW_LIMIT:
                    raise Refused(DAMAGED)
                try:
                    data = streams[index].decompress(data[inner.at:], whole) if whole else b""
                except (lzma.LZMAError, EOFError):
                    raise Refused(DAMAGED) from None
                if len(data) != whole:
                    raise Refused(DAMAGED)
            sections.append(Section(data))
        adds, codes, addresses = sections
        window = bytearray(size)
        near, same, slot, filled, steps = [0] * 4, [0] * 768, 0, 0, 0
        while codes.at < len(codes.data):
            steps += 1
            if not steps % 65536:
                pause()
            for what, count, mode in table[codes.byte()]:
                if not what:
                    continue
                if not count:
                    count = codes.number()
                # One that makes nothing: millions of them fit in a small file.
                if not count or filled + count > size:
                    raise Refused(DAMAGED)
                if what == 1:
                    window[filled:filled + count] = adds.take(count)
                elif what == 2:
                    if count > STEP:
                        window[filled] = adds.byte()
                        repeat_target(window, filled, filled + 1, count - 1)
                    else:
                        window[filled:filled + count] = adds.take(1) * count
                else:
                    here = len(segment) + filled
                    if mode == 0:
                        address = addresses.number()
                    elif mode == 1:
                        address = here - addresses.number()
                    elif mode < 6:
                        address = near[mode - 2] + addresses.number()
                    else:
                        address = same[(mode - 6) * 256 + addresses.byte()]
                    if not 0 <= address < here:
                        raise Refused(DAMAGED)
                    near[slot] = address
                    slot = (slot + 1) % 4
                    same[address % 768] = address
                    taken = min(count, max(0, len(segment) - address))
                    window[filled:filled + taken] = segment[address:address + taken]
                    rest = count - taken
                    if rest:
                        start = address + taken - len(segment)
                        if rest > STEP:
                            repeat_target(window, start, filled + taken, rest)
                        else:
                            piece = window[start:min(filled + taken, start + rest)]
                            if not piece:
                                raise Refused(DAMAGED)
                            if len(piece) < rest:
                                piece = (piece * (rest // len(piece) + 1))[:rest]
                            window[filled + taken:filled + count] = piece
                            del piece
                filled += count
        if filled != size:
            raise Refused(DAMAGED)
        if sum32 is not None and zlib.adler32(window) != sum32:
            raise Refused(OTHER_VERSION)
        if done + size > promised:          # the file doesn't say how large its game gets
            room(pathlib.Path(file.name).parent, size)
        out.write(done, window)
        done += size
    return checked and done > 0


FORMATS = {".ips": ips, ".bps": bps, ".ups": ups, ".ppf": ppf, ".xdelta": vcdiff, ".vcdiff": vcdiff}


# ---- games ----

READ_LIMIT = 32 << 20           # the largest cartridge


def mapped(path: pathlib.Path, pause=nothing):
    """A file's bytes. A mapped page that the card can't give ends the program
    without a word, so a cartridge is read, and a disc read through before it is
    mapped: then it is an error like any other."""
    with open(path, "rb", buffering=0) as file:
        size = os.fstat(file.fileno()).st_size
        if not size:
            raise Refused("The file is empty.")
        if size <= READ_LIMIT:
            data = file.read(size)
            if len(data) != size:
                raise OSError(errno.EIO, os.strerror(errno.EIO), str(path))
            return data
        while file.read(STEP):
            pause()
        return mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)


class Game:
    """One file a patch can be made for: plain, the only game in a zip, or a
    track that a disc's list names."""

    def __init__(self, path: pathlib.Path, extensions: tuple[str, ...], track: str | None = None) -> None:
        self.path, self.track = path, track
        self.stem = path.stem
        self.data_path = path.parent / track if track else path
        self.suffix = self.data_path.suffix
        self.member = None
        if self.data_path.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(self.data_path) as archive:
                    inside = [i for i in archive.infolist()
                              if pathlib.PurePosixPath(i.filename).suffix.lower() in extensions
                              and not i.filename.lower().endswith(".zip")]
            except (OSError, *BROKEN):
                inside = []
            if len(inside) != 1:
                raise Refused("The zip holds no single game.")
            self.member = inside[0]
            self.suffix = pathlib.PurePosixPath(self.member.filename).suffix

    def size(self) -> int:
        return self.member.file_size if self.member else self.data_path.stat().st_size

    def fits(self, facts: tuple[int, int], pause) -> int | None:
        """How many bytes to skip so that this is the patch's game, or None."""
        size, crc = facts
        extra = self.size() - size
        if extra not in (0, 512):       # a copier's header in front of a SNES game
            return None
        if self.member and not extra:
            return 0 if self.member.CRC == crc else None
        data = self.read(pause)
        return extra if crc_of(data, extra, pause) == crc else None

    def read(self, pause=nothing):
        if not self.member:
            return mapped(self.data_path, pause)
        if self.member.file_size > 128 << 20:
            raise Refused("The game in the zip is too large. Unpack it first.")
        try:
            with zipfile.ZipFile(self.data_path) as archive:
                return archive.read(self.member)
        except BROKEN:                      # or locked, or packed in a way Python can't read
            raise Refused("The game can't be read.") from None


SHEET_LIMIT = 1 << 20           # 99 tracks with the longest names are far smaller


def tracks_named(cue: pathlib.Path) -> list[str]:
    try:
        with open(cue, "rb") as file:
            data = file.read(SHEET_LIMIT + 1)
    except OSError:
        return []
    if len(data) > SHEET_LIMIT:
        return []
    names = re.findall(r'^[ \t]*FILE[ \t]+"([^"\r\n\0]+)"', data.decode("utf-8", "surrogateescape"), re.M | re.I)
    return [n for n in names if "/" not in n and "\\" not in n]


def tracks(cue: pathlib.Path) -> list[str]:
    """The files of a disc, if all are there."""
    names = tracks_named(cue)
    return names if all(os.path.isfile(cue.parent / n) for n in names) else []


def named_for(patch_stem: str, game_stem: str) -> bool:
    p, g = patch_stem.casefold(), game_stem.casefold()
    return p == g or (p.startswith(g) and p[len(g)] in " ._-[(+")


def pick(patch_path: pathlib.Path, patch, games: list[pathlib.Path], extensions, own_folder: bool,
         pause) -> tuple[Game, int]:
    """Which game the patch is for, and the bytes of header to leave out."""
    facts = source_facts(patch)
    stem = patch_path.stem
    named = sorted((g for g in games if named_for(stem, g.stem)), key=lambda g: -len(g.stem))
    if named:
        named = [g for g in named if len(g.stem) == len(named[0].stem)]
    if facts:
        order = named + [g for g in games if g not in named]
    else:
        order = named or (games if own_folder and len(games) == 1 else [])
    why = None
    for path in order:
        suffix = path.suffix.lower()
        if suffix in PACKED_DISCS:
            why = why or "Patches can't go into a packed disc image. It needs cue and bin, or iso."
            continue
        if suffix in (".m3u", ".gdi"):
            continue
        try:
            names = tracks(path) if suffix == ".cue" else [None]
            if not names:
                continue
            choices = [Game(path, extensions, name) for name in names]
            if not facts:
                return choices[0], 0                    # a disc's first track holds its data
            for game in choices:
                skip = game.fits(facts, pause)
                if skip is not None:
                    return game, skip
        except Refused as error:
            why = why or str(error)
        except OSError:
            why = why or "The game can't be read."
    if facts and named:
        raise Refused(why or OTHER_VERSION)
    if facts:
        raise Refused(why or "No game here is the version this patch is for.")
    raise Refused(why or "No game here has this patch's name. Name the patch like its game.")


def free_name(folder: pathlib.Path, stem: str, suffixes: list[str]) -> str:
    stem = stem.encode("utf-8", "surrogateescape")[:200].decode("utf-8", "ignore")
    for number in range(1, 100):
        name = stem if number == 1 else f"{stem} {number}"
        if not any(os.path.lexists(folder / (name + s)) for s in suffixes):
            return name
    raise Refused("There are too many games with this name.")


def room(folder: pathlib.Path, need: int) -> None:
    if shutil.disk_usage(folder).free < need + SPARE_BYTES:
        raise Refused(f"Not enough room on the card. It needs {(need >> 20) + 1} MB.")


def sync_folder(folder: pathlib.Path) -> None:
    """So that a new name is on the card before the patch is moved away."""
    try:
        handle = os.open(folder, os.O_RDONLY)
    except OSError:
        return                              # Windows
    try:
        os.fsync(handle)
    except OSError:
        pass
    finally:
        os.close(handle)


def whole(path: pathlib.Path, data: bytes) -> None:
    """The file appears with all of data or not at all."""
    temporary = path.parent / f".{path.name}.making"
    with open(temporary, "wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def copy_track(source: pathlib.Path, target: pathlib.Path, pause) -> None:
    temporary = target.parent / f".{target.name}.making"
    with open(source, "rb") as old, open(temporary, "wb") as new:
        while block := old.read(STEP):
            pause()
            new.write(block)
        new.flush()
        os.fsync(new.fileno())
    os.replace(temporary, target)


def twin(games: list[pathlib.Path], new: pathlib.Path) -> pathlib.Path | None:
    """A game here that is already what was just made: the power went before the
    patch was moved away. A disc is the same when all its tracks are."""
    def files(game: pathlib.Path) -> list[pathlib.Path]:
        return [game.parent / t for t in tracks(game)] if game.suffix.lower() == ".cue" else [game]

    mine = files(new)
    for other in games:
        if other == new or other.suffix.lower() != new.suffix.lower():
            continue
        # One that can't be read is passed over: with an error here the patch would
        # stay, and every start would make one more copy.
        with contextlib.suppress(OSError):
            theirs = files(other)
            if len(theirs) == len(mine) and all(filecmp.cmp(a, b, shallow=False) for a, b in zip(mine, theirs)):
                return other
    return None


def disc(patch_path: pathlib.Path, game: Game, skip: int, stem: str, pause) -> tuple[str, bool]:
    """A new .cue with tracks of its own, so that the original can be deleted.
    The .cue appears last. Its unfinished form says what to clear away after a
    power cut (clean())."""
    folder = game.path.parent
    names = tracks(game.path)
    for number in range(1, 100):
        name = free_name(folder, stem, [".cue", game.suffix])
        files = {t: name + game.suffix if t == game.track else
                 f"{name} (Track {names.index(t) + 1}){pathlib.Path(t).suffix}" for t in names}
        if not any(os.path.lexists(folder / f) for f in files.values()):
            break
        stem = f"{stem} {number + 1}"
    text = game.path.read_bytes()
    for old, new in files.items():
        text = text.replace(f'"{old}"'.encode("utf-8", "surrogateescape"),
                            f'"{new}"'.encode("utf-8", "surrogateescape"))
    cue = folder / (name + ".cue")
    unfinished = folder / f".{cue.name}.making"
    room(folder, sum((folder / t).stat().st_size for t in names))
    unfinished.write_bytes(text)
    try:
        proved = make(patch_path, game, skip, folder / files[game.track], pause)
        for old, new in files.items():
            if old != game.track:
                copy_track(folder / old, folder / new, pause)
        with open(unfinished, "rb") as file:
            os.fsync(file.fileno())
        os.replace(unfinished, cue)
    except BaseException:
        clean(folder)
        raise
    return cue.name, proved


def clean(folder: pathlib.Path) -> None:
    """Removes what a run that was cut off left half made."""
    for unfinished in folder.glob(".*.cue.making"):
        cue = folder / unfinished.name[1:-len(".making")]
        if not cue.exists():
            for name in tracks_named(unfinished):
                if name.startswith(cue.stem):
                    with contextlib.suppress(OSError):
                        (folder / name).unlink()
    for left in folder.glob(".*.making"):
        with contextlib.suppress(OSError):
            left.unlink()


def make(patch_path: pathlib.Path, game: Game, skip: int, out: pathlib.Path, pause=nothing) -> bool:
    """Writes out. True if the patch itself proved that the game was the right
    one. The copy appears whole or not at all."""
    suffix = patch_path.suffix.lower()
    patch, source = mapped(patch_path, pause), game.read(pause)
    if suffix in (".ips", ".ppf") and skip:
        source = memoryview(source)[skip:]
    elif skip:
        source = bytes(source[skip:])
    need = max(len(source), beat_number(patch, beat_number(patch, 4)[1])[0]
               if suffix in (".bps", ".ups") else 0)
    temporary = out.parent / f".{out.name}.making"
    temporary.unlink(missing_ok=True)       # left by a power cut: it would count as used
    room(out.parent, need + len(patch))
    try:
        with open(temporary, "w+b") as file:
            proved = FORMATS[suffix](patch, source, file, pause)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, out)
    except BROKEN:
        raise Refused(DAMAGED) from None
    finally:
        temporary.unlink(missing_ok=True)
    return proved


def new_stem(patch_path: pathlib.Path, games: list[pathlib.Path]) -> str:
    stem = patch_path.stem
    if any(stem.casefold() == g.stem.casefold() for g in games):
        stem += " (Patched)"
    return stem


def move_away(patch_path: pathlib.Path) -> None:
    done = patch_path.parent / DONE_FOLDER
    done.mkdir(exist_ok=True)
    kept = free_name(done, patch_path.stem, [patch_path.suffix])
    os.rename(patch_path, done / (kept + patch_path.suffix))


def stamp(patch: pathlib.Path) -> str:
    """"refused:SIZE:TIME": a disc that was unpacked and turned out not to fit
    this very file. It stays refused until the file changes."""
    found = patch.stat()
    return f"refused:{found.st_size}:{int(found.st_mtime)}"


def asks(game: pathlib.Path) -> tuple[str, str, str, str]:
    """A large game, or one whose copy needs a warning: only when the owner asks."""
    return ("asks", game.name, "", "Open Translations to make it.")


def one(patch_path: pathlib.Path, games: list[pathlib.Path], extensions, own_folder: bool,
        pause=nothing, system: str = "") -> tuple[str, str, str, str]:
    """(state, game, made, sentence) for one patch file."""
    folder = patch_path.parent
    try:
        game, skip = pick(patch_path, mapped(patch_path, pause), games, extensions, own_folder, pause)
    except Refused:
        # What a packed disc holds is only known once it is unpacked.
        packed = [g for g in games if g.suffix.lower() == ".chd" and named_for(patch_path.stem, g.stem)]
        if not packed:
            raise
        if system == "DREAMCAST":
            raise Refused("birdOS can't patch a Dreamcast CHD yet.") from None
        return asks(max(packed, key=lambda g: len(g.stem)))
    if system == "PSP":                     # its saves are shared: said before the copy
        return asks(game.path)
    stem = new_stem(patch_path, [game.path, *games])
    if game.track:
        made, proved = disc(patch_path, game, skip, stem, pause)
    else:
        name = free_name(folder, stem, [game.suffix])
        made = name + game.suffix
        proved = make(patch_path, game, skip, folder / made, pause)
    before = twin([g for g in games if g != game.path], folder / made)
    if before:
        for extra in ([folder / t for t in tracks(folder / made)] if game.track else []):
            extra.unlink()
        (folder / made).unlink()
        made = before.name
    sync_folder(folder)
    move_away(patch_path)
    return ("made" if proved else "unproven", game.path.name, made,
            "Ready as a game of its own." if proved else
            "Made. This patch can't say which version it is for, so try it.")


LOCK = "/run/bird/patching.lock"


@contextlib.contextmanager
def locked(wait: bool):
    """One writer of new games at a time: the indexer here, and the job that
    makes a game the owner asked for (apps/patches). Yields whether it is ours."""
    try:
        handle = os.open(os.environ.get("BIRD_PATCH_LOCK", LOCK), os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        handle = -1                         # a computer without /run/bird
    try:
        if handle >= 0 and fcntl:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
            except OSError:
                yield False
                return
        yield True
    finally:
        if handle >= 0:
            os.close(handle)


def folder(path: pathlib.Path, names: list[str], patches: list[str], extensions: tuple[str, ...],
           own_folder: bool, pause=nothing,
           system: str = "") -> tuple[list[str], list[tuple[str, str, str, str]], bool]:
    """Applies the patches of one folder. names are its games. Returns the games
    it made, a row (patch, state, game, sentence) for each patch, and whether a
    later run should look again although nothing changed."""
    with locked(False) as ours:
        if not ours:
            return [], [], True
        return in_folder(path, names, patches, extensions, own_folder, pause, system)


def in_folder(path, names, patches, extensions, own_folder, pause, system):
    made, rows, again = [], [], False
    clean(path)
    for name in patches:
        pause()
        try:
            state, game, new, said = one(path / name, [path / n for n in names], extensions, own_folder,
                                         pause, system)
            if new and new not in names:
                made.append(new)
        except Refused as error:
            state, game, new, said = "refused", "", "", str(error)
            again |= said.startswith("Not enough room")
        except BROKEN:
            state, game, new, said = "refused", "", "", DAMAGED
        except OSError as error:
            state, game, new, said = "refused", "", "", f"It could not be written: {error.strerror}."
            again = True
        rows.append((name, state, new or game, said))
    return made, rows, again


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print("usage: bird-patch.py PATCH GAME OUT", file=sys.stderr)
        return 2
    patch, game, out = map(pathlib.Path, argv[1:])
    extensions = (game.suffix.lower(), ".gb", ".gbc", ".gba", ".sfc", ".smc", ".nes", ".md", ".bin")
    try:
        chosen, skip = pick(patch, mapped(patch), [game], extensions, True, nothing)
        proved = make(patch, chosen, skip, out)
    except Refused as error:
        print(error, file=sys.stderr)
        return 1
    print("made" if proved else "made, not proven")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
