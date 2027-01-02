#!/usr/bin/env python3
"""Original public memory-operation oracle: host or explicit QEMU user runner."""
import os
from pathlib import Path
import platform
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).parent / "conformance" / "memory"))
from adapter import run  # noqa: E402

SIZES = (1, 2, 3, 7, 8, 15, 16, 17, 31, 32, 33, 63, 64, 65,
         127, 128, 129, 257, 1023, 4095, 4096, 4097, 8193)
FILE_BYTES = 196608


def expected_fields(page):
    # Independently compute the arithmetic oracle in Python, without using
    # any memory-copy or mapped-memory implementation from the tested process.
    source = bytes((37 * i + i // 7 + 11) % 256 for i in range(8193 + 192))
    copied_sum = 64 * sum(sum(source[64 + s:64 + s + n])
                        for n in SIZES for s in range(64))
    page_sum = sum((13 * o + 19 * p + 7) % 256
                   for p in range(32) for o in range(page))

    # Arithmetic-series sums for the peer sequence (128 rounds × 257 words).
    def peer_total(producer):
        return (128 * 257 * (1 + producer * 1000000)
                + 257 * 1009 * 127 * 128 // 2
                + 128 * 17 * 256 * 257 // 2)

    return {
        "page_bytes": page,
        "anonymous_bytes": 32 * page,
        "anonymous_sum": page_sum,
        "copy_cases": len(SIZES) * 64 * 64,
        "copy_bytes": sum(SIZES) * 64 * 64,
        "copy_sum": copied_sum,
        "peer_reads": 2 * 128 * 257,
        "peer0_sum": peer_total(1),
        "peer1_sum": peer_total(0),
        "mapped_bytes": 3 * page,
    }


def check(condition, detail):
    if not condition:
        raise AssertionError(detail)


def main():
    if platform.system() != "Linux":
        print("SKIP: Linux/POSIX diagnostic host required")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-memory-") as name:
        work = Path(name)
        fixture = work / "mapped.bin"
        fixture.write_bytes(b"\x3c" * FILE_BYTES)
        try:
            actual = run(work, fixture)
        except FileNotFoundError as exc:
            print(f"SKIP: configured compiler or runner unavailable: {exc}")
            return 77
        page = actual.get("page_bytes", 0)
        check(0 < page <= 65536 and page & (page - 1) == 0, "page size")
        pinned = actual.pop("distinct_cpu_affinity", None)
        check(pinned in (0, 1), "affinity report")
        expected = expected_fields(page)
        check(actual == expected,
              f"diagnostic output differs: expected {expected}; got {actual}")
        changed = bytes((17*i + 31*(i//page) + 0x4d) % 256
                        for i in range(3*page))
        want = changed + b"\x3c" * (FILE_BYTES - len(changed))
        check(fixture.read_bytes() == want, "reopened fixture does not match all expected bytes")
        route = "explicit-runner" if os.getenv("BIRD_MEMORY_RUNNER") else "native-host"
        print(f"PASS {route}: {actual['anonymous_bytes']} anonymous bytes, "
              f"{actual['copy_cases']} alignment/size copies ({actual['copy_bytes']} bytes), "
              f"{actual['peer_reads']} peer observations, "
              f"{actual['mapped_bytes']} mapped bytes and intact remaining file")
        print("Distinct logical CPU affinity verified" if pinned else
              "Synchronized workers passed; distinct CPU affinity unconfirmed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
