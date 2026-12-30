#!/usr/bin/env python3
"""Derive the HDMI-off RG34XX-SP DTB from the shipping DTB.

Why: the sun4i DRM driver binds every enabled node of the display graph as one
component group, so HDMI support cannot be dropped by kernel config. The
driver skips disabled nodes, so disabling the HDMI output path (encoder, PHY,
TV TCON, connector and HDMI sound card) lets the internal panel bind alone and
skips the HDMI probes at boot.

Pure Python (no dtc/fdtput on the Mac). Each target node gets
status = "disabled": an existing status property is replaced in place,
otherwise the property is added as the node's first property, which is what
libfdt (fdtput) does.
Padding is zeroed and the result is pinned, so any host produces the same
bytes (fdtput gives the same tree but leaves stale padding bytes).

Releases built from an HDMI-off card carry only the HDMI-off DTB, so --restore
rebuilds the exact shipping DTB from it; both directions are pinned.

Usage: make-hdmi-off-dtb.py <shipping.dtb> <hdmi-off.dtb>
       make-hdmi-off-dtb.py --restore <hdmi-off.dtb> <shipping.dtb>
"""

from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

# What tools/system/kernel.sh pins: the board tree with its overlays.
SHIPPING_SHA256 = "85892a40d9be4ba8e21f6a854405998468728dc5ea3a0c4499530713b2eac79d"
RESULT_SHA256 = "1878e1f209035dad8ad42e42f63e9b3b56734d9b503635201fab3f92838daa25"
# The same two of the tree for the revised screen (docs/UNIT_SETUP.md).
REVISED_SHA256 = "b318ffaa4ffe0540e1ced431f9c1cb64c2c86bbb46415d7791989b7eb21f43a9"
REVISED_RESULT_SHA256 = "2fe646d51843a9429be90776e5c64ae22290bd55ea56cf55f268b94ca3a93d32"
# And of the RG SP's, for a trial card (PANEL2 = 2 in card.py).
RG_SP_SHA256 = "c1627ff36e7e215c885eebce344423c3917759c3b7e42d30dac15edafe293695"
RG_SP_RESULT_SHA256 = "49cfa8a128d8757dd5df820d4c01fd9a49d4b3963899af9ce285556090242fdb"
# And the RG35XX SP's (devices/README.md).
RG35XXSP_SHA256 = "9f30eeca90745581e57ec58b6907e1ee2cc2e779f8b29ac24aa11ae07d4dbcb3"
RG35XXSP_RESULT_SHA256 = "175e38e158129c910c8a690059455e07af286dc03a8fb26269a0f292dcf41a41"
# Target node -> its status in the shipping DTB (None: no status property).
TARGETS = {
    "/soc/hdmi@6000000": b"okay\0",
    "/soc/hdmi-phy@6010000": None,
    "/soc/lcd-controller@6515000": None,
    "/connector": None,
    "/soc/ahub1_mach_hdmi": b"okay\0",
}
BEGIN_NODE, END_NODE, PROP, NOP, END = 1, 2, 3, 4, 9
DISABLED = b"disabled\0"


def pad4(data: bytes) -> bytes:
    return data + b"\0" * (-len(data) % 4)


def transform(blob: bytes, restore: bool) -> bytes:
    """Disable the HDMI nodes, or (restore) undo exactly that change."""
    (magic, totalsize, off_struct, off_strings, off_rsvmap, version,
     last_comp, boot_cpuid, size_strings, size_struct) = struct.unpack(
        ">10I", blob[:40])
    if magic != 0xD00DFEED or version != 17:
        raise SystemExit("not a version 17 flattened device tree")
    strings = blob[off_strings:off_strings + size_strings]
    if b"\0status\0" not in b"\0" + strings:
        raise SystemExit("strings block lacks 'status'")
    status_off = (b"\0" + strings).index(b"\0status\0")

    def name_at(offset: int) -> bytes:
        return strings[offset:strings.index(b"\0", offset)]

    def status_prop(value: bytes) -> bytes:
        return struct.pack(">III", PROP, len(value), status_off) + pad4(value)

    out = bytearray()
    path: list[str] = []
    pending: list[bytes | None] = []  # per open node: replacement still owed
    found = set()
    pos = off_struct
    end = off_struct + size_struct
    while pos < end:
        (token,) = struct.unpack(">I", blob[pos:pos + 4])
        if token == BEGIN_NODE:
            if pending and pending[-1] is not None:
                raise SystemExit("HDMI node status not found")
            name_end = blob.index(b"\0", pos + 4)
            name = blob[pos + 4:name_end].decode()
            nxt = pos + 4 + len(pad4(blob[pos + 4:name_end + 1]))
            out.extend(blob[pos:nxt])
            path.append(name)
            full = "/" + "/".join(p for p in path if p)
            owed = None
            if full in TARGETS:
                found.add(full)
                original = TARGETS[full]
                if restore:
                    # An added status was the first property: drop it.
                    owed = original if original is not None else b""
                elif original is None:
                    # libfdt adds a missing property as the first property.
                    out.extend(status_prop(DISABLED))
                else:
                    owed = DISABLED
            pending.append(owed)
            pos = nxt
        elif token == PROP:
            length, nameoff = struct.unpack(">II", blob[pos + 4:pos + 12])
            nxt = pos + 12 + ((length + 3) & ~3)
            if pending and pending[-1] is not None and name_at(nameoff) == b"status":
                expected = DISABLED if restore else TARGETS["/" + "/".join(p for p in path if p)]
                if blob[pos + 12:pos + 12 + length] != expected:
                    raise SystemExit("HDMI node status changed")
                if pending[-1]:
                    out.extend(status_prop(pending[-1]))
                pending[-1] = None
            else:
                out.extend(blob[pos:nxt])
            pos = nxt
        elif token == END_NODE:
            if pending.pop() is not None:
                raise SystemExit("HDMI node status not found")
            out.extend(blob[pos:pos + 4])
            path.pop()
            pos += 4
        elif token in (NOP, END):
            out.extend(blob[pos:pos + 4])
            pos += 4
        else:
            raise SystemExit(f"unknown FDT token {token}")
    if found != set(TARGETS):
        raise SystemExit(f"missing HDMI nodes: {sorted(set(TARGETS) - found)}")

    rsvmap = blob[off_rsvmap:off_struct]
    new_struct = bytes(out)
    new_off_struct = off_rsvmap + len(rsvmap)
    new_off_strings = new_off_struct + len(new_struct)
    new_total = new_off_strings + len(strings)
    header = struct.pack(">10I", magic, new_total, new_off_struct, new_off_strings,
                         off_rsvmap, version, last_comp, boot_cpuid,
                         len(strings), len(new_struct))
    return header + blob[40:off_rsvmap] + rsvmap + new_struct + strings


def main() -> None:
    args = sys.argv[1:]
    restore = bool(args) and args[0] == "--restore"
    if restore:
        args = args[1:]
    if len(args) != 2:
        raise SystemExit(__doc__)
    source, output = Path(args[0]), Path(args[1])
    if source.is_symlink() or not source.is_file():
        raise SystemExit("unsafe or missing source DTB")
    if output.exists() or output.is_symlink():
        raise SystemExit("refusing to replace DTB output")
    blob = source.read_bytes()
    pins = {SHIPPING_SHA256: RESULT_SHA256, REVISED_SHA256: REVISED_RESULT_SHA256,
            RG_SP_SHA256: RG_SP_RESULT_SHA256,
            RG35XXSP_SHA256: RG35XXSP_RESULT_SHA256}
    if restore:
        pins = {after: before for before, after in pins.items()}
    want_out = pins.get(hashlib.sha256(blob).hexdigest())
    if want_out is None:
        raise SystemExit("source DTB identity changed")
    result = transform(blob, restore)
    if hashlib.sha256(result).hexdigest() != want_out:
        raise SystemExit("derived DTB identity changed")
    with output.open("xb") as handle:
        handle.write(result)
    kind = "shipping (HDMI-on)" if restore else "HDMI-off"
    print(f"{kind} DTB: {output} ({len(result)} bytes)")


if __name__ == "__main__":
    main()
