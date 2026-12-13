"""Build an independent-block ARM64 size fixture for guest checks and the isolated slab diagnostic."""
import argparse
from pathlib import Path
import struct

import headroom


def frame_at_size(image, size):
    # Keep the real entry code. Include zero padding in the declared ARM64
    # reservation. The fixture cannot be confused with the accepted kernel.
    headroom.one.validate_image(image, headroom.direct.STAGING)
    block = 4 << 20
    # Magic, descriptor, HC, end mark and one length per raw block.
    blocks = (size - 11 + block + 3) // (block + 4)
    length = size - 11 - 4 * blocks
    if length < len(image) or length <= (blocks - 1) * block:
        raise ValueError("cannot represent this frame length with raw blocks")
    data = bytearray(image)
    reservation = max(struct.unpack_from("<Q", image, 16)[0], (length + 4095) & ~4095)
    struct.pack_into("<Q", data, 16, reservation)
    data.extend(bytes(length - len(image)))
    descriptor = b"\x60\x70"
    hc = headroom.one.lz4.xxh32(descriptor) >> 8 & 255
    result = bytearray(b"\x04\x22\x4d\x18" + descriptor + bytes([hc]))
    for offset in range(0, length, block):
        part = data[offset:offset+block]
        result.extend(struct.pack("<I", len(part) | 0x80000000))
        result.extend(part)
    result.extend(bytes(4))
    return data, result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--bytes", type=int, default=headroom.WINDOW)
    args = parser.parse_args()
    if not 0 < args.bytes <= headroom.WINDOW:
        parser.error("outside the trial input window")
    image, frame = frame_at_size(args.image.read_bytes(), args.bytes)
    headroom.one.validate_kernel(frame, headroom.direct.STAGING, headroom.WINDOW)
    args.out.mkdir()
    (args.out/"Image").write_bytes(image)
    (args.out/"KERNEL.lz4").write_bytes(frame)
    print(f"Boundary fixture: {len(frame)} compressed, {len(image)} expanded")
