#!/usr/bin/env python3
"""What the file check of BIRD at start reads, and what asking earlier would save. Read-only.

usage: check-bird-reads.py [--times N] [--folders] [DEVICE]

DEVICE is BIRD's partition on a running handheld (/dev/mmcblk0p1), or an image
of one. It is only ever opened for reading, so nothing on the card can change.
Before each round the pages of this check are dropped from memory, which Linux
allows for clean pages only, and /sys counts what the card then delivers.

Takes the same way through the card as early-fatseal.c: the reserved sectors,
the pages of the file table that the seal's map names, then every folder from
the root down. The digest is made from those bytes and compared with the seal,
so the way is right when it says "sealed". Rounds, in turn:

  now     one read after the other, as the check does today
  levels  all folders of one depth are asked for at once, then read
  ahead   that, and all pieces of the file table at once too

The folder names of BIRD are printed with --folders, never what is in a file.
"""
import argparse
import os
from pathlib import Path
import statistics
import struct
import sys
import time

SECTOR, PAGE, PIECE, MAP_AT, MAP_BYTES = 512, 4096, 128 << 10, 64, 128
MAGIC = b"BIRDFATSEAL\1"
K1, K2, MASK = 0x9e3779b97f4a7c15, 0xc2b2ae3d27d4eb4f, (1 << 64)-1


class Volume:
    def __init__(self, path):
        self.path = path
        fd = self.open()
        boot = os.pread(fd, SECTOR, 0)
        self.per_cluster, self.reserved, tables = boot[13]*SECTOR, *struct.unpack_from("<HB", boot, 14)
        self.table_bytes, self.root = struct.unpack_from("<I", boot, 36)[0]*SECTOR, struct.unpack_from("<I", boot, 44)[0]
        if boot[510:512] != b"\x55\xaa" or boot[11:13] != b"\0\2" or tables != 2 or not self.per_cluster or \
                not 16 <= self.reserved <= 64 or not 0 < self.table_bytes <= 4 << 20:
            sys.exit(f"{path} is not a BIRD this check knows")
        self.table_at = self.reserved*SECTOR
        self.data_at = self.table_at + 2*self.table_bytes
        seal = os.pread(fd, SECTOR, (self.reserved-1)*SECTOR)
        self.seal = seal if seal.startswith(MAGIC) else None
        if self.seal:
            pages = seal[MAP_AT:MAP_AT+MAP_BYTES]
        else:  # As for a new seal: the pages with an entry.
            whole = b"".join(os.pread(fd, PIECE, self.table_at+x) for x in range(0, self.table_bytes, PIECE))[:self.table_bytes]
            pages = bytearray(MAP_BYTES)
            for page in range((self.table_bytes+PAGE-1)//PAGE):
                if any(whole[page*PAGE:(page+1)*PAGE]):
                    pages[page//8] |= 1 << page % 8
        self.map = bytes(pages)
        os.close(fd)
        self.runs = []
        for page in range((self.table_bytes+PAGE-1)//PAGE):
            if self.map[page//8] >> page % 8 & 1:
                if self.runs and self.runs[-1][1] == page*PAGE:
                    self.runs[-1][1] += PAGE
                else:
                    self.runs.append([page*PAGE, (page+1)*PAGE])
        for run in self.runs:
            run[1] = min(run[1], self.table_bytes)

    def open(self):
        return os.open(self.path, os.O_RDONLY | os.O_CLOEXEC)

    def place(self, cluster):
        return self.data_at + (cluster-2)*self.per_cluster

    def forget(self):
        """Drop what this check read from memory. Clean pages only, nothing is written."""
        fd = self.open()
        for at, size in ((0, self.table_at + 2*self.table_bytes), *((self.place(c), self.per_cluster) for c in self.clusters)):
            os.posix_fadvise(fd, at, size, os.POSIX_FADV_DONTNEED)
        os.close(fd)

    def walk(self, way="now"):
        """One round. Returns its time in ms and what it read, in order."""
        table, seen, reads = bytearray(self.table_bytes), [], []
        began = time.monotonic()
        fd = self.open()

        def read(at, size, what):
            body = b""
            while len(body) < size:
                part = os.pread(fd, min(PIECE, size-len(body)), at+len(body))
                if not part:
                    raise OSError("the card ends early")
                body += part
            reads.append((what, at, size, body))
            return body

        def ask(pieces):
            """Tell Linux about all of them, neighbours as one, and wait for none."""
            merged = []
            for at, size in sorted(pieces):
                if merged and merged[-1][0]+merged[-1][1] == at:
                    merged[-1][1] += size
                else:
                    merged.append([at, size])
            for at, size in merged:
                os.posix_fadvise(fd, at, size, os.POSIX_FADV_WILLNEED)

        read(0, SECTOR, "reserved")
        for sector in range(self.reserved):
            if sector != self.reserved-1:
                read(sector*SECTOR, SECTOR, "reserved")
        read((self.reserved-1)*SECTOR, SECTOR, "seal")
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_RANDOM)
        if way == "ahead":
            ask([(self.table_at+a, b-a) for a, b in self.runs] + [(self.place(self.root), self.per_cluster)])
        for start, end in self.runs:
            table[start:end] = read(self.table_at+start, end-start, "table")

        def chain(cluster):
            while 2 <= cluster < self.table_bytes//4 and len(seen) < 65536:
                yield cluster
                cluster = struct.unpack_from("<I", table, cluster*4)[0] & 0x0fffffff

        level = [(self.root, "/")]
        depth = 0
        while level:
            if way != "now":
                ask([(self.place(c), self.per_cluster) for first, _ in level for c in chain(first)])
            below = []
            for first, name in level:
                long, count, ended = "", 0, False
                for cluster in chain(first):
                    body = read(self.place(cluster), self.per_cluster, "folder")
                    seen.append(cluster)
                    for at in range(0, len(body), 32):
                        entry = body[at:at+32]
                        if not entry[0]:
                            ended = True
                            break
                        count += 1
                        if entry[11] == 15 and entry[0] != 0xe5:
                            long = (entry[1:11]+entry[14:26]+entry[28:32]).decode("utf-16-le", "replace").split("\0")[0] + long
                            continue
                        if entry[0] not in (0xe5, 0x2e) and not entry[11] & 8 and entry[11] & 16:
                            low, high = struct.unpack_from("<H", entry, 26)[0], struct.unpack_from("<H", entry, 20)[0]
                            below.append((low | high << 16, f"{name}{long or entry[:11].decode('latin1').strip()}/"))
                        long = ""
                    if ended:
                        break
                self.folders.append((depth, name, count, len(list(chain(first)))))
            level, depth = below, depth+1
        read((self.reserved-1)*SECTOR, SECTOR, "seal")
        took = (time.monotonic()-began)*1000
        os.close(fd)
        self.clusters = seen
        return took, reads

    def sealed(self, reads):
        """Is the digest of what was read the one the check would compare?"""
        a, b, size = K2, K1, 0
        table = bytearray(self.table_bytes)
        for at, end, body in ((x[1], x[1]+x[2], x[3]) for x in reads if x[0] == "table"):
            table[at-self.table_at:end-self.table_at] = body
        parts = [x[3] for x in reads if x[0] == "reserved"][1:] + [self.map] + [bytes(table[s:e]) for s, e in self.runs] + \
            [x[3] for x in reads if x[0] == "folder"]
        for part in parts:
            for word in struct.unpack(f"<{len(part)//8}Q", part):
                a = (a ^ word)*K1 & MASK
                a ^= a >> 29
                b = (b+word)*K2 & MASK
                b ^= b >> 31
            size += len(part)
        want = MAGIC.ljust(16, b"\0") + struct.pack("<6Q", a, b, size, a ^ MASK, b ^ MASK, size ^ MASK) + self.map
        return bool(self.seal) and self.seal == want.ljust(SECTOR, b"\0")


def counter(path):
    """Reads, sectors and ms the card has spent on this partition so far."""
    try:
        words = (Path("/sys/class/block")/Path(path).resolve().name/"stat").read_text().split()
        return int(words[0]), int(words[2])
    except OSError:
        return 0, 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--times", type=int, default=8)
    parser.add_argument("--folders", action="store_true")
    parser.add_argument("device", nargs="?", default="/dev/mmcblk0p1")
    args = parser.parse_args()
    card = Volume(args.device)
    card.folders, card.clusters = [], []
    _, reads = card.walk()
    folders, size = card.folders[:], lambda what: sum(x[2] for x in reads if x[0] == what)
    print(f"seal: {'sealed' if card.sealed(reads) else 'NOT the one of these bytes' if card.seal else 'none'}, "
          f"cluster {card.per_cluster} bytes, file table {card.table_bytes >> 10} KB")
    print(f"asked for: reserved sectors {card.reserved}, file table {size('table') >> 10} KB in {len(card.runs)} pieces, "
          f"{len(folders)} folders in {len(card.clusters)} clusters ({size('folder') >> 10} KB)")
    for depth in range(max(x[0] for x in folders)+1):
        here = [x for x in folders if x[0] == depth]
        print(f"  depth {depth}: {len(here)} folders, {sum(x[2] for x in here)} entries, {sum(x[3] for x in here)} clusters")
    if args.folders:
        for depth, name, count, clusters in folders:
            print(f"  {name} entries={count} clusters={clusters}")
    ways, seen = ("now", "levels", "ahead"), {}
    for _ in range(args.times):
        for way in ways:
            card.forget()
            before = counter(args.device)
            took, again = card.walk(way)
            after = counter(args.device)
            if [x[3] for x in again] != [x[3] for x in reads]:
                sys.exit("BIRD changed while it was read: run this again when nothing uses it")
            seen.setdefault(way, []).append((took, after[0]-before[0], (after[1]-before[1])//2))
    for way in ways:
        times = sorted(x[0] for x in seen[way])
        print(f"{way:7} ms median {statistics.median(times):6.1f} ({times[0]:.1f} to {times[-1]:.1f}, n={len(times)}), "
              f"card: {statistics.median(x[1] for x in seen[way]):.0f} reads, {statistics.median(x[2] for x in seen[way]):.0f} KB")


if __name__ == "__main__":
    main()
