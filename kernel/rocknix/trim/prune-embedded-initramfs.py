#!/usr/bin/env python3
"""Drop unused payload from the embedded ROCKNIX initramfs archive.

birdOS boots with Bird's external overlay, which replaces /init and disables
the ROCKNIX splash. The embedded archive still carries files that path never
uses. Every kept entry is copied byte for byte (header, name, data and
padding), so the output is deterministic on any host and Linux unpacks the
kept files exactly as before.

Removed:
  usr/share/consolefonts/*.bdf  setfont only reads the .psfu fonts
  usr/bin/avfsd, usr/lib/libfuse.so.2
                                ROCKNIX .tar update path; birdOS never
                                updates through ROCKNIX
  usr/bin/rocknix-splash        Bird's init replaces load_splash with a no-op

Usage: prune-embedded-initramfs.py <official.cpio> <output.cpio>
The script refuses any input other than the pinned official archive.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

OFFICIAL_SHA256 = "5d2b7b247bfa78db7b1fad490e0c5cdc70ec31af18cac743aee4dc1027d66045"
REMOVED_EXACT = {
    "usr/bin/avfsd",
    "usr/lib/libfuse.so.2",
    "usr/bin/rocknix-splash",
}
REMOVED_SUFFIX_IN_DIR = ("usr/share/consolefonts/", ".bdf")
EXPECTED_REMOVED = 9
TRAILER = "TRAILER!!!"


def align4(value: int) -> int:
    return (value + 3) & ~3


def entries(data: bytes):
    offset = 0
    while True:
        header = data[offset:offset + 110]
        if header[:6] not in (b"070701", b"070702"):
            raise SystemExit(f"unexpected cpio magic at offset {offset}")
        file_size = int(header[54:62], 16)
        name_size = int(header[94:102], 16)
        name = data[offset + 110:offset + 110 + name_size - 1].decode()
        data_start = align4(offset + 110 + name_size)
        end = align4(data_start + file_size)
        yield name, data[offset:end]
        offset = end
        if name == TRAILER:
            return


def removed(name: str) -> bool:
    directory, suffix = REMOVED_SUFFIX_IN_DIR
    return name in REMOVED_EXACT or (
        name.startswith(directory) and name.endswith(suffix)
    )


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    source, output = Path(sys.argv[1]), Path(sys.argv[2])
    if source.is_symlink() or not source.is_file():
        raise SystemExit("unsafe or missing official initramfs")
    if output.exists() or output.is_symlink():
        raise SystemExit("refusing to replace pruned initramfs output")
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != OFFICIAL_SHA256:
        raise SystemExit("official embedded initramfs identity changed")

    kept = []
    dropped = []
    for name, raw in entries(data):
        (dropped if removed(name) else kept).append((name, raw))
    if len(dropped) != EXPECTED_REMOVED:
        raise SystemExit(f"expected {EXPECTED_REMOVED} removals, found {len(dropped)}")
    if kept[-1][0] != TRAILER:
        raise SystemExit("cpio trailer missing")

    result = b"".join(raw for _, raw in kept)
    result += b"\0" * (-len(result) % 512)
    with output.open("xb") as handle:
        handle.write(result)
    for name, raw in dropped:
        print(f"removed\t{len(raw)}\t{name}")
    print(f"bytes\t{len(data)}\t{len(result)}")
    print(f"sha256\t{hashlib.sha256(result).hexdigest()}")


if __name__ == "__main__":
    main()
