#!/usr/bin/env python3
"""BF2: seeded fictional library generation and outside indexer/menu checks."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import tempfile
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE / "conformance/library-scale"))
from adapter import missing_guest_inputs, run_index, run_menu_catalog
from fixture import COUNTS, DEFAULT_SEED, DUPLICATE_TITLE, files, make_card, plan


def source_digest(entries, seed):
    h = hashlib.sha256()
    for name, content in files(entries, seed):
        h.update(name.encode("utf-8") + b"\0")
        h.update(hashlib.sha256(content).digest())
    return h.hexdigest()


def verify_source(card, entries, seed):
    # Read original address and art bytes, never interpreting fixtures as
    # runnable cartridges or consulting the indexer's private functions.
    want = dict(files(entries, seed))
    actual_paths = {p.relative_to(card).as_posix() for p in (card / "ROMS").rglob("*")
                    if p.is_file()}
    assert actual_paths == set(want)
    for name, data in want.items():
        assert (card / name).read_bytes() == data, f"fixture does not match: {name}"


def audit(repo, work, count, seed, missing, execute_menu):
    entries = plan(count, seed)
    assert entries == plan(count, seed)
    assert entries != plan(count, seed + "-different")
    assert tuple(entries) == plan(COUNTS[-1], seed)[:count]
    card = work / str(count)
    make_card(card, entries, seed)
    verify_source(card, entries, seed)

    rows, inventory, catalog, _ = run_index(repo, card)
    assert len(rows) == count
    names = {entry.relative: entry for entry in entries}
    observed = Counter(row["relative_path"] for row in rows)
    assert observed == Counter(names.keys())
    assert all(row["section"] == "PLAY" for row in rows)
    assert len({row["category"] for row in rows}) == 1
    # An unchanged second run must keep every original address and output.
    repeat, inventory2, catalog2, _ = run_index(repo, card)
    assert rows == repeat and inventory == inventory2 and catalog == catalog2
    verify_source(card, entries, seed)

    labels = Counter(row["display_name"] for row in rows)
    distinct_paths_duplicate_title = [row["relative_path"] for row in rows
                                      if row["display_name"].casefold() == DUPLICATE_TITLE.casefold()]
    authored_duplicates = [entry.relative for entry in entries
                           if Path(entry.relative).stem == DUPLICATE_TITLE]
    assert set(distinct_paths_duplicate_title) == set(authored_duplicates)
    # All same-title editions intentionally share one original payload,
    # yet every distinct card address must still be present.
    assert len({(card / name).read_bytes() for name in authored_duplicates}) == 1

    original_non_latin = {entry.relative for entry in entries
                          if entry.writing_system not in ("Latin", "Latin with accents")}
    unlabeled = sum(row["relative_path"] in original_non_latin and
                    row["display_name"].casefold() == "untitled" for row in rows)
    art = sum(entry.has_art for entry in entries)
    long_names = sum(len(Path(entry.relative).stem.encode("utf-8")) >= 140 for entry in entries)
    assert long_names and original_non_latin and authored_duplicates and 0 < art < count

    print(f"PASS index {count}: {len(observed)} exact unique addresses; "
          f"{long_names} long names; {len(original_non_latin)} non-Latin names; "
          f"{len(authored_duplicates)} same-title/content addresses; {count-art} without art; "
          f"repeat outputs identical", flush=True)
    print(f"OBSERVED index {count}: {len(labels)} distinct display labels, "
          f"{unlabeled}/{len(original_non_latin)} non-Latin stems displayed as UNTITLED; "
          f"source SHA256 {source_digest(entries, seed)}", flush=True)

    if execute_menu and not missing:
        n, shots = run_menu_catalog(repo, card, work / ("menu-" + str(count)))
        print(f"PASS guest catalog {count}: {n} actual terminal requests, "
              f"{len(shots)} pictures exported; not a text-fit audit", flush=True)
        return n
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT, help="existing birdOS checkout")
    parser.add_argument("--seed", default=DEFAULT_SEED)
    parser.add_argument("--generate", type=Path, help="create one original library at a NEW absent directory, then stop")
    parser.add_argument("--count", type=int, choices=COUNTS, help="fixture size; default test all")
    parser.add_argument("--index-only", action="store_true", help="explicitly run index checks without a menu")
    args = parser.parse_args()
    if args.generate:
        if not args.count:
            parser.error("--generate requires --count")
        entries = plan(args.count, args.seed)
        make_card(args.generate, entries, args.seed)
        verify_source(args.generate, entries, args.seed)
        print(f"CREATED {args.count} original addresses at {args.generate}; "
              f"source SHA256 {source_digest(entries, args.seed)}")
        print("Address placeholders are not runnable games.")
        return 0

    missing = missing_guest_inputs()
    with tempfile.TemporaryDirectory(prefix="bird-fictional-library-") as tmp:
        work = Path(tmp)
        # Prove independent on-disk replay for the smallest size. Reuse one
        # generator; compare full independently read path/content streams.
        first = plan(COUNTS[0], args.seed)
        copy = work / "replay"
        make_card(copy, first, args.seed)
        verify_source(copy, first, args.seed)
        other = work / "replay-again"
        make_card(other, first, args.seed)
        verify_source(other, first, args.seed)
        assert {p.relative_to(copy).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in copy.rglob("*") if p.is_file()} == {
                    p.relative_to(other).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in other.rglob("*") if p.is_file()}
        print("PASS independent 500-entry seed replay: same source names and bytes", flush=True)

        selected = (args.count,) if args.count else COUNTS
        requests = sum(audit(args.repo, work, count, args.seed, missing, not args.index_only)
                       for count in selected)
    if args.index_only:
        print("INDEX ONLY: no full standalone menu claim.")
        return 0
    if missing:
        print("SKIP full menu: " + ", ".join(missing))
        print("Index output is verified; launcher pictures, sorting on screen and interaction are not.")
        return 77
    print(f"PASS {requests} actual guest terminal requests; no content ran.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
