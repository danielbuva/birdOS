#!/usr/bin/env python3
"""Cut one finished card image into parts a browser can put back together.

The image holds the base and every pack, each pack in one piece. site/compose.js
joins the parts again. A pack nobody chose becomes zeros, and its directory
entry and allocation bits are cleared, so its space is ordinary free space.
Nothing moves and the browser needs no file system code (docs/CHOICES.md).

Usage: card_parts.py IMAGE OUT NAME PACK_DIRECTORY CHOICES_FILE TILES_FILE
Paths are inside DATA: Bird/runtime/RELEASE/packs, Bird/choices.txt and
Bird/state/home-tiles. The browser fills the last two, so they must be there as
spaces and a newline, 4096 and 128 bytes. Reads regular files only. OUT must not exist.
"""
import gzip
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

SECTOR = 512
# Uncompressed bytes per part. Stays under the 100 MB file limit of the site.
CHUNK = 64 << 20
SUFFIX = ".birdpack"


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


def split(image, out, name, pack_directory, choices, tiles):
    out.mkdir()
    with open(image, "rb") as f:
        total = f.seek(0, 2)
        data = Data(f)
        bitmap, bitmap_size = data.bitmap()
        _, folder = data.find(pack_directory)
        rooms, room = {}, []
        for key, path in (("choices", choices), ("tiles", tiles)):
            (_, _, _, size, _), clusters = data.find(path)
            require(len(clusters) == 1 and 0 < size <= 65536, f"{path} must fit one cluster")
            rooms[key] = [data.at(clusters[0]), size]
            room += clusters
        # Clusters the browser edits. Everything else is copied as it is.
        edited = {data.at(c) for c in folder + room}
        edited |= {bitmap + i*data.cluster for i in range(math.ceil(bitmap_size/data.cluster))}
        packs = {}
        for entry, (offsets, attributes, start, length, flat) in sorted(data.listing(folder).items()):
            require(entry.endswith(SUFFIX) and not attributes & 0x10 and length, f"unexpected {entry}")
            clusters = data.chain(start, length, flat)
            require(clusters == list(range(start, start+len(clusters))), f"{entry} is in pieces")
            begin = data.at(start)
            packs[entry[:-len(SUFFIX)]] = dict(
                bytes=length, at=begin, span=len(clusters)*data.cluster, entries=offsets,
                bits=[bitmap, start-2, len(clusters)])
        require(packs, "no packs")

        # Fixed points: every edited cluster and every pack stands alone.
        spans = {at: (at+data.cluster, None) for at in edited}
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
            add(begin, end, pack, pack is None)
            at = end
        add(at, total)
    plan = dict(schema=1, name=name, raw=total, **rooms, parts=parts,
                packs={k: dict(bytes=p["bytes"], entries=p["entries"], bits=p["bits"])
                       for k, p in packs.items()})
    (out/"card.json").write_text(json.dumps(plan, separators=(",", ":"))+"\n")
    return plan


if __name__ == "__main__":
    if len(sys.argv) != 7:
        sys.exit(__doc__)
    result = split(sys.argv[1], Path(sys.argv[2]), *sys.argv[3:])
    print(f"{len(result['parts'])} parts, {sum(p['bytes'] for p in result['parts'])} bytes, "
          f"{len(result['packs'])} packs")
