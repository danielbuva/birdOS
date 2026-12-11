#!/usr/bin/env python3
"""Select the measured RG34XX-SP XOR routine without generic boot calibration.

The generic kernel benchmarks multiple XOR implementations for unknown CPUs.
This fixed Cortex-A53 device consistently selects upstream xor_block_32regs;
the algorithm stays unchanged and only calibration is bypassed.
"""
from pathlib import Path
import argparse
import hashlib

SOURCE_SHA256 = "cb023f0c92b242de395dda9a90d48f9d71b5dd9a34f79fef76a84a9687111c84"
SUFFIX = b"\n/* birdOS RG34XX-SP: fixed Cortex-A53 selection, no boot benchmark. */\n#define XOR_SELECT_TEMPLATE(x) (&xor_block_32regs)\n"

def transform(source: bytes) -> bytes:
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise SystemExit("unexpected ARM64 XOR header; refusing patch")
    return source + SUFFIX

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    if args.source.is_symlink() or not args.source.is_file():
        raise SystemExit("unsafe or missing ARM64 XOR header")
    result = transform(args.source.read_bytes())
    args.source.write_bytes(result)

if __name__ == "__main__":
    main()
