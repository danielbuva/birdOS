#!/usr/bin/env python3
"""Apply, verify or measure the birdOS SYSTEM prune policy (system-prune.tsv).

  system-prune.py apply TREE POLICY MKFS_TIME
      Remove pruned paths from an unpacked SYSTEM tree and mask units, keeping
      every surviving directory's mtime, so only declared nodes change.
  system-prune.py verify BEFORE.tsv AFTER.tsv POLICY
      Compare two inventory-rootfs.py inventories and prove the delta is
      exactly the policy: every matched node gone, masks point at /dev/null,
      no symlink left dangling, every kept core present, nothing else changed.
  system-prune.py measure INVENTORY.tsv POLICY
      Print logical path bytes and unique file bodies the policy removes from an inventory.
"""

from __future__ import annotations

import os
import pathlib
import re
import shutil
import sys

CORE_DIR = "usr/lib/libretro/"
CORE_FILE = re.compile(r"usr/lib/libretro/([^/]+)_libretro\.(so|info)$")


def fail(message: str) -> None:
    raise SystemExit(f"error: {message}")


def safe(path: str) -> bool:
    parts = path.split("/")
    return bool(path) and not path.startswith("/") and all(p not in ("", ".", "..") for p in parts) \
        and "\t" not in path and "\n" not in path


def read_policy(path: pathlib.Path) -> tuple[list[str], list[str], set[str]]:
    prunes: list[str] = []
    masks: list[str] = []
    cores: set[str] = set()
    seen: set[tuple[str, str]] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 2 or (fields[0], fields[1]) in seen:
            fail(f"{path}:{number}: malformed or duplicate row")
        kind, value = fields
        seen.add((kind, value))
        if kind == "prune" and safe(value):
            prunes.append(value)
        elif kind == "mask" and safe(value) and value.startswith("usr/lib/systemd/system/"):
            masks.append(value)
        elif kind == "keep-core" and re.fullmatch(r"[A-Za-z0-9_]+", value):
            cores.add(value)
        else:
            fail(f"{path}:{number}: unknown or unsafe row")
    if not cores:
        fail("policy keeps no cores")
    for prune in prunes:
        if prune.startswith(CORE_DIR):
            fail(f"cores are pruned by keep-core, not prune rows: {prune}")
        for other in prunes + masks:
            if other != prune and other.startswith(prune + "/"):
                fail(f"policy rows overlap: {prune} and {other}")
    return prunes, masks, cores


def pruned(path: str, prunes: list[str], cores: set[str]) -> bool:
    for prune in prunes:
        if path == prune or path.startswith(prune + "/"):
            return True
    match = CORE_FILE.match(path)
    return bool(match) and match.group(1) not in cores


def read_inventory(path: pathlib.Path) -> dict[str, list[str]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].split("\t")[:2] != ["path", "type"]:
        fail(f"malformed inventory: {path}")
    records: dict[str, list[str]] = {}
    for line in lines[1:]:
        fields = line.split("\t")
        if len(fields) != 10 or not fields[0] or fields[0] in records:
            fail(f"malformed inventory record: {path}")
        records[fields[0]] = fields
    return records


def resolve(records: dict[str, list[str]], path: str, terminal: frozenset[str] = frozenset()) -> str | None:
    """Resolve PATH inside the inventory's tree; None if it dangles.

    A path in TERMINAL (a masked unit) counts as resolved where it stands."""
    parts: list[str] = []
    pending = [p for p in path.split("/") if p]
    hops = 0
    while pending:
        part = pending.pop(0)
        if part == ".":
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        candidate = "/".join(parts + [part])
        record = records.get(candidate)
        if record is None:
            return None
        if candidate in terminal:
            return candidate
        if record[1] == "symlink":
            hops += 1
            if hops > 40:
                return None
            target = record[7]
            if target.startswith("/"):
                parts = []
            pending = [p for p in target.split("/") if p] + pending
            continue
        parts.append(part)
    return "/".join(parts)


def apply(tree: pathlib.Path, policy: pathlib.Path, mkfs_time: int) -> None:
    prunes, masks, cores = read_policy(policy)
    if tree.is_symlink() or not tree.is_dir():
        fail("tree must be a directory")
    targets: list[pathlib.Path] = []
    for prune in prunes:
        target = tree / prune
        if not (target.exists() or target.is_symlink()):
            fail(f"prune target missing: {prune}")
        targets.append(target)
    library = tree / CORE_DIR
    present = {m.group(1) for name in os.listdir(library)
               if (m := CORE_FILE.match(CORE_DIR + name))}
    missing = sorted(cores - present)
    if missing:
        fail(f"kept cores missing: {missing}")
    for name in sorted(os.listdir(library)):
        match = CORE_FILE.match(CORE_DIR + name)
        if match and match.group(1) not in cores:
            targets.append(library / name)
    for mask in masks:
        if not ((tree / mask).exists() or (tree / mask).is_symlink()):
            fail(f"mask target missing: {mask}")
    parents = {target.parent for target in targets} | {(tree / m).parent for m in masks}
    times = {parent: os.lstat(parent).st_mtime_ns for parent in parents}
    for target in targets:
        if target.is_symlink() or not target.is_dir():
            target.unlink()
        else:
            shutil.rmtree(target)
    for mask in masks:
        target = tree / mask
        target.unlink()
        os.symlink("/dev/null", target)
        os.utime(target, ns=(mkfs_time * 10**9, mkfs_time * 10**9), follow_symlinks=False)
    for parent, mtime in times.items():
        if parent.exists():
            os.utime(parent, ns=(mtime, mtime), follow_symlinks=False)
    print(f"pruned-targets\t{len(targets)}\nmasked-units\t{len(masks)}")


def verify(before_path: pathlib.Path, after_path: pathlib.Path, policy: pathlib.Path) -> None:
    prunes, masks, cores = read_policy(policy)
    before = read_inventory(before_path)
    after = read_inventory(after_path)
    for prune in prunes:
        if prune not in before:
            fail(f"prune row matches nothing: {prune}")
    for mask in masks:
        if mask not in before:
            fail(f"mask row matches nothing: {mask}")
    expected_gone = {path for path in before if pruned(path, prunes, cores)}
    added = sorted(after.keys() - before.keys())
    if added:
        fail(f"prune added paths: {added[:5]}")
    gone = before.keys() - after.keys()
    if gone != expected_gone:
        fail(f"removed set differs from policy: {sorted(gone ^ expected_gone)[:10]}")
    for core in sorted(cores):
        record = after.get(f"{CORE_DIR}{core}_libretro.so")
        if record is None or record[1] != "file":
            fail(f"kept core missing after prune: {core}")
    groups: dict[str, list[str]] = {}
    for path, fields in before.items():
        if fields[8] != "-":
            groups.setdefault(fields[8], []).append(path)
    for path, fields in after.items():
        old = before[path]
        if path in masks:
            if fields[1] != "symlink" or fields[2:5] != ["0777", "0", "0"] or \
                    fields[6] != "9" or fields[7] != "/dev/null":
                fail(f"mask target is not /dev/null: {path}")
            continue
        new_cmp = list(fields)
        old_cmp = list(old)
        if fields[1] == "dir" and old[1] == "dir":
            new_cmp[6] = old_cmp[6] = "-"  # directory byte size follows entry count
        if old[8] != fields[8]:
            members = groups.get(old[8], [])
            survivors = sorted((p for p in members if p in after), key=os.fsencode)
            wanted = "-" if len(survivors) == 1 else survivors[0]
            if len(survivors) == len(members) or fields[8] != wanted:
                fail(f"hardlink authority changed unexpectedly: {path}")
            new_cmp[8] = old_cmp[8] = "-"
        if new_cmp != old_cmp:
            fail(f"undeclared change: {path}")
    dangling = []
    for path, fields in after.items():
        if fields[1] != "symlink" or path in masks:
            continue
        if resolve(before, path) is not None and resolve(after, path, frozenset(masks)) is None:
            dangling.append(path)
    if dangling:
        fail(f"prune left dangling symlinks: {sorted(dangling)[:10]}")
    removed_bytes = sum(int(before[p][6]) for p in expected_gone if before[p][1] == "file"
                        and (before[p][8] == "-" or before[p][8] == p))
    print(f"verified-pruned-nodes\t{len(expected_gone)}")
    print(f"verified-pruned-file-bytes\t{removed_bytes}")
    print(f"verified-mask-targets\t{len(masks)}")
    print(f"verified-kept-cores\t{len(cores)}")


def measure(inventory: pathlib.Path, policy: pathlib.Path) -> None:
    prunes, masks, cores = read_policy(policy)
    records = read_inventory(inventory)
    total = files = 0
    gone = gone_files = 0
    # Each inventory hardlink authority names a single body. A policy that
    # omits just one name does not remove the body from the resulting image.
    bodies: dict[str, int] = {}
    kept_bodies: set[str] = set()
    for path, fields in records.items():
        if fields[1] != "file":
            continue
        size = int(fields[6])
        total += size
        files += 1
        authority = path if fields[8] == "-" else fields[8]
        bodies[authority] = size
        if pruned(path, prunes, cores):
            gone += size
            gone_files += 1
        else:
            kept_bodies.add(authority)
    print(f"system-file-bytes\t{total}\t{files}")
    print(f"pruned-file-bytes\t{gone}\t{gone_files}")
    print(f"kept-file-bytes\t{total - gone}\t{files - gone_files}")
    body_total = sum(bodies.values())
    body_kept = sum(bodies[p] for p in kept_bodies)
    print(f"system-unique-file-body-bytes\t{body_total}\t{len(bodies)}")
    print(f"pruned-unique-file-body-bytes\t{body_total-body_kept}\t{len(bodies)-len(kept_bodies)}")
    print(f"kept-unique-file-body-bytes\t{body_kept}\t{len(kept_bodies)}")


def main() -> None:
    args = sys.argv[1:]
    if len(args) == 4 and args[0] == "apply":
        apply(pathlib.Path(args[1]), pathlib.Path(args[2]), int(args[3]))
    elif len(args) == 4 and args[0] == "verify":
        verify(pathlib.Path(args[1]), pathlib.Path(args[2]), pathlib.Path(args[3]))
    elif len(args) == 3 and args[0] == "measure":
        measure(pathlib.Path(args[1]), pathlib.Path(args[2]))
    else:
        fail(__doc__.strip())


if __name__ == "__main__":
    main()
