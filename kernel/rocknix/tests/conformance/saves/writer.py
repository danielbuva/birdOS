#!/usr/bin/env python3
"""Original fictional save writer; all writes are ordinary complete operations."""
import argparse
import mmap
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("style", choices=("in-place", "rename", "mapped", "delayed-flush"))
    parser.add_argument("generation", type=int, choices=(0, 1))
    args = parser.parse_args()
    target = args.directory / "fictional.sav"
    pattern = bytes((17 * i + args.generation * 73 + 11) % 256 for i in range(4096)) * 4
    if args.style == "in-place":
        with target.open("r+b") as f:
            f.write(pattern)
            f.flush()
            os.fsync(f.fileno())
    elif args.style == "rename":
        temporary = args.directory / "fictional.next"
        with temporary.open("xb") as f:
            f.write(pattern)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, target)
        fd = os.open(args.directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    elif args.style == "mapped":
        with target.open("r+b") as f:
            with mmap.mmap(f.fileno(), len(pattern), access=mmap.ACCESS_WRITE) as mapping:
                mapping[:] = pattern
                mapping.flush()
            os.fsync(f.fileno())
    else:
        with target.open("r+b", buffering=8192) as f:
            for offset in range(0, len(pattern), 1024):
                f.write(pattern[offset:offset+1024])
            f.flush()
            os.fsync(f.fileno())
    print(f"complete {args.style} generation={args.generation} bytes={len(pattern)}")


if __name__ == "__main__":
    main()
