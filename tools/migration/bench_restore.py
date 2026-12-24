#!/usr/bin/env python3
"""Repeatable host-only migration scale fixture, never actual ROMs or cards."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

CLI = Path(__file__).with_name("migrate.py")


def run(*args):
    started = time.perf_counter()
    result = subprocess.run([sys.executable, "-B", CLI, *map(str,args)],
                            check=True, capture_output=True, text=True)
    return json.loads(result.stdout), time.perf_counter() - started


def benchmark(files, distinct, size, workdir=None):
    if not 1 <= distinct <= files <= 100_000 or not 4 <= size <= 1 << 20:
        raise ValueError("fixture needs 1..100000 files, 1..files distinct, 4..1MiB bytes")
    if files * size > 512 << 20:
        raise ValueError("fixture is limited to 512 MiB of logical payload")
    with tempfile.TemporaryDirectory(prefix="bird-migration-scale-", dir=workdir) as tmp:
        root = Path(tmp)
        source, backup, target = (root / name for name in ("source", "backup", "target"))
        games = source / "roms/gb"
        games.mkdir(parents=True)
        (source / "system").mkdir()
        (source / "system/knulli.conf").write_bytes(b"# ordinary fixture\n")
        (target / "Bird").mkdir(parents=True)
        (target / "Bird/layout").write_bytes(b"bird-layout-v1-A\n")
        for i in range(files):
            # Ordinary non-executed test bytes, deliberately repeated to
            # expose content-addressed deduplication, not typical ROM data.
            seed = (i % distinct).to_bytes(4, "little")
            (games / f"Game{i:05}.gb").write_bytes((seed*((size+3)//4))[:size])
        planned, backup_time = run("backup", source, backup)
        checked, verify_time = run("verify", backup)
        completed, restore_time = run("restore", backup, target)
        if not planned["verified"] or not checked["verified"]:
            raise ValueError("benchmark backup did not verify")
        exact = 0
        for path in games.iterdir():
            dst = target / "ROMS/GB" / path.name
            if dst.is_file() and hashlib.sha256(path.read_bytes()).digest() == hashlib.sha256(dst.read_bytes()).digest():
                exact += 1
        if exact != files:
            raise ValueError("benchmark restore did not reproduce all ordinary bytes")
        return {"host_only": True, "files": files, "distinct_payloads": distinct,
                "bytes_per_file": size, "exact_restored": exact,
                "backup_seconds": backup_time, "verify_seconds": verify_time,
                "restore_seconds": restore_time,
                "backup_summary": planned["summary"],
                "statuses": dict(Counter(row["status"] for row in completed["files"])),
                "content_objects": len(list((backup / "objects").iterdir()))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=10_000)
    parser.add_argument("--distinct", type=int, default=1_000)
    parser.add_argument("--bytes", type=int, default=1024)
    parser.add_argument("--workdir", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(benchmark(args.files, args.distinct, args.bytes, args.workdir), indent=2))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"benchmark: {exc}\n")


if __name__ == "__main__":
    main()
