#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Is BIRD-DATA whole, by every rule that fsck.exfat reads?

card_whole.py DEVICE   print the first doubts, exit 1 if there are any

Linux keeps exFAT's mark "not properly unmounted" for ever once it has found it.
Whoever wants to take it away has to know first that nothing is wrong. card_map.py
alone doesn't: it follows blocks, not checksums, names or the card's own tables
(kernel/rocknix/tests/test-card-whole.py compares both with fsck.exfat). Any doubt
counts, also one that harms nobody. This only reads, and changes nothing itself.
Only an offline volume gives a stable answer. An open file that has just been
unlinked can still own space until the last process closes it.
"""
import os
import struct
import sys

import card_map

DIRTY, FAILED = 2, 4  # the volume's flags


def turn(total, data, bits=16):
    """exFAT's checksum: one bit round, then the next byte."""
    top, mask = bits - 1, (1 << bits) - 1
    for byte in data:
        total = ((total << top | total >> 1) + byte) & mask
    return total


def cases(table):
    """The volume's own upper case, unpacked."""
    words, upper, k = struct.unpack(f"<{len(table) // 2}H", table), [], 0
    while k < len(words):
        if words[k] == 0xFFFF and k + 1 < len(words):
            upper += range(len(upper), len(upper) + words[k + 1])
            k += 1
        else:
            upper.append(words[k])
        k += 1
    return upper + list(range(len(upper), 65536))


class Volume(card_map.Volume):
    def load(self):
        self.doubts, self.names, self.upper, self.lost = [], set(), None, False
        boot = self.read(0, 512)
        self.sector = 1 << boot[108] if 9 <= boot[108] <= 12 else 512
        self.flags, = struct.unpack_from("<H", boot, 106)
        self.boot_region()
        super().load()
        if self.halves:
            self.doubts.append("a name written in part")

    def boot_region(self):
        size = 12 * self.sector
        first = None
        for offset in (0, size):
            region = self.read(offset, size)
            # VolumeFlags and PercentInUse need not agree with the second copy.
            body = region[:106] + region[108:112] + region[113:11 * self.sector]
            want = struct.pack("<I", turn(0, body, 32)) * (self.sector // 4)
            if region[510:512] != b"\x55\xaa" or region[11 * self.sector:] != want:
                self.doubts.append("the second boot region" if offset else "the first sectors")
            if offset and body != first:
                self.doubts.append("the boot regions disagree")
            first = body

    def unaccounted(self):
        # faults() already checked that no runs overlap and all their bits
        # are set. Compare totals without a second bitmap or another read.
        # Count the case table, bitmap and root too. Ignore the padding bits.
        n, tail = divmod(self.count, 8)
        used = int.from_bytes(self.bitmap[:n], "little").bit_count()
        if tail:
            used += (self.bitmap[n] & ((1 << tail) - 1)).bit_count()
        fixed = sum(b - a + 1 for _, runs in self.fixed for a, b in runs)
        files = sum(b - a + 1 for _, runs in self.files.values() for a, b in runs)
        return used - fixed - files

    def chain(self, first, size, contiguous=False):
        runs = super().chain(first, size, contiguous)
        if runs and not contiguous and self.fat[runs[-1][1]] != 0xFFFFFFFF:
            self.doubts.append("a chain goes on after its file")
        return runs

    def entries(self, folder, data, waiting):
        if self.upper is None:  # The root folder comes first, and names its table anywhere.
            for i in range(0, len(data), 32):
                if data[i] == 0x82:
                    first, size = struct.unpack_from("<IQ", data, i + 20)
                    table = self.content(self.chain(first, size))[:size]
                    if turn(0, table, 32) != struct.unpack_from("<I", data, i + 4)[0]:
                        self.doubts.append("the table of upper case")
                    self.upper = cases(table)
                    break
            else:
                raise ValueError("no table of upper case")
        i = 0
        while i < len(data) and data[i]:
            kind, more = data[i], 0
            if kind == 0x85:
                more = data[i + 1]
                self.file(folder, data[i:i + 32 * (more + 1)])
            elif kind & 0x80 and kind not in (0x81, 0x82, 0x83, 0xA0):
                self.doubts.append(f"an unknown entry in {folder or '/'}")
            i += 32 * (more + 1)
        if any(data[i::32]):
            self.doubts.append(f"entries behind the end of {folder or '/'}")
        super().entries(folder, data, waiting)

    def file(self, folder, entry):
        where = folder or "/"
        if len(entry) < 96 or not card_map.WHOLE.fullmatch(entry[32::32]):
            self.doubts.append(f"a name written in part in {where}")
            return
        if turn(0, entry[:2] + entry[4:]) != struct.unpack_from("<H", entry, 2)[0]:
            self.doubts.append(f"an entry's checksum in {where}")
        length, name_hash = entry[35], struct.unpack_from("<H", entry, 36)[0]
        text = b"".join(entry[k + 2:k + 32] for k in range(64, len(entry), 32) if entry[k] == 0xC1)
        if not length or len(text) < 2 * length or len(text) - 2 * length >= 30:
            self.doubts.append(f"a name's length in {where}")
            return
        path = folder + "/" + text[:2 * length].decode("utf-16-le", "replace")
        self.lost |= bool(card_map.LOST.fullmatch(path))
        name = b"".join(struct.pack("<H", self.upper[c]) for c in struct.unpack(f"<{length}H", text[:2 * length]))
        if any(c < 32 or c in b'"*/:<>?\\|' for c in struct.unpack(f"<{length}H", name)):
            self.doubts.append(f"a name no system allows in {where}")
        if turn(0, name) != name_hash:
            self.doubts.append(f"a name's number in {where}")
        if (folder, name) in self.names:
            self.doubts.append(f"one name twice in {where}")
        self.names.add((folder, name))
        flags, valid = entry[33], struct.unpack_from("<Q", entry, 40)[0]
        first, size = struct.unpack_from("<IQ", entry, 52)
        is_folder = entry[4] & 16
        if (valid > size or not flags & 1 and first or bool(first) != bool(size)
                or is_folder and (valid != size or not size or size % self.cluster)):
            self.doubts.append(f"a file's size in {where}")


def doubts(device):
    """All reasons not to call the volume whole, and its flags."""
    os.sync()
    volume = Volume(device)
    found = volume.doubts + [card_map.say(fault) for fault in sorted(volume.faults())]
    if not found and (count := volume.unaccounted()):
        # These might include bad clusters. Never free them from this count.
        found.append(f"unaccounted allocated clusters: {count}")
    if volume.lost:
        found.append("Bird/.lost- is there")
    if volume.flags & FAILED:
        found.append("the card reported a failure")
    return found, volume.flags


def main(argv):
    if len(argv) != 1:
        sys.exit(__doc__)
    found, flags = doubts(argv[0])
    for doubt in found[:20]:
        print(doubt)
    print("whole" if not found else f"{len(found)} doubts",
          "and marked as not properly unmounted" if flags & DIRTY else "and not marked", sep=", ")
    return bool(found)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, IndexError, struct.error) as error:
        print("the card could not be read:", error)
        sys.exit(2)
