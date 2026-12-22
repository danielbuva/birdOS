#!/usr/bin/env python3
"""Report when an independent LZ4 frame can enter the fast loader's decoder."""
import argparse
from importlib import import_module
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
headroom = import_module("headroom")

# See jump/patches/stream.patch, stream-defer.patch and base.config.
SECTOR = 512
DESC = 64 << 10
READ_TICKS_PER_KIB = 1041
DECODE_TICKS_PER_KIB = 91


def bulk_bytes(size, joined_tail=False):
    """One aligned extent, with the partial last sector normally read by PIO."""
    sectors = (size + (SECTOR - 1 if joined_tail else 0)) // SECTOR
    if sectors > 65535:
        raise ValueError("split command outside the one-extent model")
    return sectors * SECTOR if sectors >= 8 else 0


def report(data, image, *, joined_tail=False, detail=False):
    bulk = bulk_bytes(len(data), joined_tail)
    parsed = headroom.one.lz4.parse_lz4_frame(
        data, output_limit=headroom.STAGING - headroom.one.LINUX_LOAD, record_blocks=True)
    if parsed.output != image:
        raise ValueError("decoded Image mismatch")
    headroom.one.validate_image(image, headroom.STAGING)
    maximum = 1 << (8 + 2 * (parsed.block_descriptor >> 4))
    # The driver publishes one descriptor behind progress. Assume completion
    # is already visible at the final return, which skips that callback.
    count = (bulk + DESC - 1) // DESC
    visible = max(0, count - 2) * DESC
    # run() reserves time for a maximum-size block, even for a short one.
    # Each estimate uses the earliest possible callback and no preceding
    # decoder work. Real blocks can start later or run after this transfer.
    ticks = (maximum >> 10) * DECODE_TICKS_PER_KIB
    required = ((ticks + READ_TICKS_PER_KIB - 1) // READ_TICKS_PER_KIB) << 10
    available = admitted = 0
    steps = []
    for end, output in parsed.block_ends:
        closed = ((end + DESC - 1) // DESC + 1) * DESC
        eligible = end <= visible
        fits = eligible and bulk - closed >= required
        if eligible:
            available = output
        if fits:
            admitted = output
        if detail:
            steps.append(dict(input_end=end, output_end=output,
                              first_closed=closed if eligible else None, fits_budget=fits))
    result = dict(frame_bytes=len(data), sectors=(len(data) + SECTOR - 1) // SECTOR,
                  bulk_bytes=bulk, joined_tail=joined_tail, block_max=maximum,
                  blocks=parsed.blocks, published_bytes=visible, required_bytes=required,
                  remaining_by_input=len(image) - available,
                  remaining_by_budget=len(image) - admitted)
    if detail:
        result["steps"] = steps
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="exact decoded Linux Image")
    parser.add_argument("frames", type=Path, nargs="+")
    parser.add_argument("--joined-tail", action="store_true", help="model fat-tail instead of the ordinary reader")
    parser.add_argument("--detail", action="store_true", help="include each block's earliest eligible callback")
    args = parser.parse_args()
    try:
        image = args.image.read_bytes()
        for path in args.frames:
            result = report(path.read_bytes(), image, joined_tail=args.joined_tail, detail=args.detail)
            print(json.dumps(dict(frame=str(path), **result)))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"frame report unavailable: {exc}\n")


if __name__ == "__main__":
    main()
