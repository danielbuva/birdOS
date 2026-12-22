#!/usr/bin/env python3
"""Migrate one uniquely recognized FAT32 data partition in simulated card images.

Host-only regular-file MBR/GPT simulation (at most 512 MiB per image).
No physical device access, mounts, repartitioning, loader writes, or
production image authentication. All non-selected extents remain byte-exact.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

from layout_probe import LayoutProbeError, probe_image
import simulate_image as fat


def _open_checked(path, identity):
    """Read-only regular file handle; require the observed identity."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    stream = os.fdopen(os.open(path, flags), "rb")
    opened = os.fstat(stream.fileno())
    if not stat.S_ISREG(opened.st_mode) or fat._identity(opened) != identity:
        stream.close()
        raise fat.SimulationError("card image changed before extent read")
    return stream


def _still_same(path, stream, identity):
    if (fat._identity(os.fstat(stream.fileno())) != identity
            or fat._identity(path.lstat()) != identity):
        raise fat.SimulationError("card image changed during extent read")


def _extent_sha(path, identity, offset, size, output=None):
    if offset < 0 or size < 0 or offset + size > identity[2]:
        raise fat.SimulationError("extent is outside the observed regular-file image")
    digest = hashlib.sha256()
    with _open_checked(path, identity) as source:
        source.seek(offset)
        remaining = size
        while remaining:
            count = min(remaining, fat.CHUNK)
            data = source.read(count)
            if len(data) != count:
                raise fat.SimulationError("short read from card image")
            if output is not None:
                output.write(data)
            digest.update(data)
            remaining -= len(data)
        _still_same(path, source, identity)
    return digest.hexdigest()


def _extract(path, identity, partition, destination):
    offset, size = partition["offset_bytes"], partition["size_bytes"]
    with destination.open("xb") as output:
        digest = _extent_sha(path, identity, offset, size, output)
        output.flush()
        os.fsync(output.fileno())
    if destination.stat().st_size != size or fat._digest(destination) != digest:
        raise fat.SimulationError("private partition extraction did not verify")
    if _extent_sha(path, identity, offset, size) != digest:
        raise fat.SimulationError("partition changed after extraction")
    return digest


def _layout(path, identity):
    report = probe_image(path)
    if fat._identity(path.lstat()) != identity:
        raise fat.SimulationError("card image changed during layout probe")
    if report["status"] != "partitioned" or report["partition_table"] not in ("mbr", "gpt"):
        raise fat.SimulationError("an unambiguous, partitioned MBR/GPT image is required")
    if report["size_bytes"] != identity[2]:
        raise fat.SimulationError("image length differs from layout report")
    # Flat fixture tables with the first partition at/after 1 MiB.
    # Extended containers overlap their logical volumes and need a separate
    # geometry review; keep at least 1 MiB at GPT's trailing table boundary.
    previous_end = 1 << 20
    last_usable = identity[2] - ((1 << 20) if report["partition_table"] == "gpt" else 0)
    ordered = sorted(report["partitions"], key=lambda row: row["offset_bytes"] or 0)
    for row in ordered:
        start, size = row["offset_bytes"], row["size_bytes"]
        if (type(start) is not int or type(size) is not int or size <= 0
                or start < previous_end or start + size > last_usable
                or (row["filesystem"] or {}).get("status") == "container"):
            raise fat.SimulationError("unsupported, overlapping or unaligned fixture extents")
        previous_end = start + size
    return report


def _candidate_partitions(path, identity, layout, workspace, cli):
    examined = []
    recognized = []
    for row in layout["partitions"]:
        file_system = row["filesystem"] or {}
        record = {"index": row["index"], "offset_bytes": row["offset_bytes"],
                  "size_bytes": row["size_bytes"], "filesystem": file_system}
        examined.append(record)
        if (file_system.get("status") != "identified" or file_system.get("type") != "vfat"
                or file_system.get("version") != "FAT32"):
            record["status"] = "not_supported_by_simulation"
            continue
        private_image = workspace / f"partition-{row['index']}.img"
        _extract(path, identity, row, private_image)
        fat._clean(private_image)
        projection = workspace / f"partition-{row['index']}"
        projection.mkdir()
        # Copy the FAT root, including an empty volume if there are no files.
        fat._run("mcopy", "-s", "-m", "-i", private_image, "::/", projection)
        detection = fat._migrate(cli, "detect", projection)
        record["detection"] = detection
        if len(detection.get("candidates", [])) > 1:
            record["status"] = "conflicting_markers"
        elif detection.get("firmware") != "unknown":
            record["status"] = "recognized"
            recognized.append((row, private_image, detection))
        else:
            record["status"] = "no_recognized_marker"
    return examined, recognized


def _one_data(examined, recognized, *, target=False):
    if (any(row.get("status") == "conflicting_markers" for row in examined)
            or len(recognized) != 1
            or (target and recognized[0][2]["firmware"] != "birdos")):
        kind = "birdOS seed" if target else "source"
        raise fat.SimulationError(f"expected exactly one recognized {kind} data partition",
                                  {"partition_candidates": examined})
    return recognized[0]


def _splice(private_card, partition_file, partition):
    offset, size = partition["offset_bytes"], partition["size_bytes"]
    path, identity = fat._image(partition_file)
    if identity[2] != size or private_card.stat().st_size < offset + size:
        raise fat.SimulationError("restored data partition must fit exactly in the seed geometry")
    # Only a private regular-file seed copy is opened for write, never either
    # original or any device. Copy exactly this known extent.
    with private_card.open("r+b") as out, _open_checked(path, identity) as incoming:
        out.seek(offset)
        remaining = size
        while remaining:
            count = min(remaining, fat.CHUNK)
            data = incoming.read(count)
            if len(data) != count or out.write(data) != count:
                raise fat.SimulationError("short private extent copy")
            remaining -= len(data)
        out.flush()
        os.fsync(out.fileno())
        _still_same(path, incoming, identity)


def _unchanged_outside(seed, seed_id, staged, staged_id, partition):
    if seed_id[2] != staged_id[2]:
        raise fat.SimulationError("whole-card length changed")
    start = partition["offset_bytes"]
    end = start + partition["size_bytes"]
    with _open_checked(seed, seed_id) as old, _open_checked(staged, staged_id) as new:
        for offset, count in ((0, start), (end, seed_id[2] - end)):
            old.seek(offset)
            new.seek(offset)
            remaining = count
            while remaining:
                size = min(remaining, fat.CHUNK)
                a, b = old.read(size), new.read(size)
                if len(a) != size or len(b) != size or a != b:
                    raise fat.SimulationError("whole-card bytes outside the data extent changed")
                remaining -= size
        _still_same(seed, old, seed_id)
        _still_same(staged, new, staged_id)


def _geometry(layout):
    return (layout["size_bytes"], layout["partition_table"], layout["sector_size_bytes"],
            [(p["index"], p["start_sector"], p["sectors"], p["partition_type"],
              p["partition_name"]) for p in layout["partitions"]])


def simulate_card(source_img, seed_img, expected_seed_sha, backup_dir, new_output_img,
                  *, cli=fat.CLI):
    """Migrate only a unique strongly marked data extent and verify a new card."""
    if not re.fullmatch(r"[0-9a-f]{64}", expected_seed_sha):
        raise fat.SimulationError("expected seed SHA-256 must be 64 lowercase hex digits")
    source, source_id = fat._image(source_img)
    seed, seed_id = fat._image(seed_img)
    if any(base == path or base in path.parents for path in (source, seed)
           for base in (Path("/dev"), Path("/proc"), Path("/sys"))):
        raise fat.SimulationError("device and kernel pseudo-filesystem images are not supported")
    if source_id[:2] == seed_id[:2]:
        raise fat.SimulationError("source and seed must be distinct image files")
    backup, output = fat._new_path(backup_dir), fat._new_path(new_output_img)
    if backup == output:
        raise fat.SimulationError("backup and output must be separate")
    source_sha = fat._read(source, source_id)
    seed_sha = fat._read(seed, seed_id)
    if seed_sha != expected_seed_sha:
        raise fat.SimulationError("seed image SHA-256 does not match caller-supplied digest")
    source_layout, seed_layout = _layout(source, source_id), _layout(seed, seed_id)

    with tempfile.TemporaryDirectory(prefix="bird-card-partitions-") as scratch:
        scratch = Path(scratch)
        source_workspace, seed_workspace = scratch / "source", scratch / "seed"
        source_workspace.mkdir()
        seed_workspace.mkdir()
        source_candidates, recognized_sources = _candidate_partitions(
            source, source_id, source_layout, source_workspace, cli)
        seed_candidates, recognized_seeds = _candidate_partitions(
            seed, seed_id, seed_layout, seed_workspace, cli)
        try:
            source_row, source_partition, detection = _one_data(source_candidates, recognized_sources)
            seed_row, seed_partition, _ = _one_data(seed_candidates, recognized_seeds, target=True)
        except fat.SimulationError as exc:
            raise fat.SimulationError(str(exc), {"source_candidates": source_candidates,
                                               "seed_candidates": seed_candidates}) from exc

        # Original card images have not been modified; no output staging
        # exists yet. The same FAT simulator performs the verified backup
        # and non-overwriting file restore into a private selected extent.
        restored_partition = scratch / "restored.img"
        try:
            result = fat.simulate(source_partition, seed_partition, fat._digest(seed_partition),
                                  backup, restored_partition, cli=cli)
        except fat.SimulationError as exc:
            raise fat.SimulationError(str(exc), {"source_candidates": source_candidates,
                                               "seed_candidates": seed_candidates,
                                               "partition_restore": exc.report}) from exc
        if not result["verified"]:
            raise fat.SimulationError("selected data partition was not verified")

        receipt = {
            "source_candidates": source_candidates, "seed_candidates": seed_candidates,
            "source_data_index": source_row["index"], "target_data_index": seed_row["index"],
            "source_firmware": detection["firmware"], "partition_restore": result["restore"],
            "outside_extent_byte_exact": False,
        }
        try:
            with tempfile.TemporaryDirectory(prefix=".bird-migrate-card-", dir=output.parent) as stage:
                stage = Path(stage)
                staged = stage / "output.img"
                fat._copy_image(seed, seed_id, seed_sha, staged)
                _splice(staged, restored_partition, seed_row)
                staged, staged_id = fat._image(staged)
                _unchanged_outside(seed, seed_id, staged, staged_id, seed_row)
                receipt["outside_extent_byte_exact"] = True
                # Independent layout and selected filesystem re-read.
                final_layout = _layout(staged, staged_id)
                if _geometry(final_layout) != _geometry(seed_layout):
                    raise fat.SimulationError("final card layout differs from the seed", receipt)
                final_row = next(row for row in final_layout["partitions"]
                                 if row["index"] == seed_row["index"])
                fs = final_row["filesystem"] or {}
                if (fs.get("type") != "vfat" or fs.get("version") != "FAT32"
                        or fs.get("status") != "identified"):
                    raise fat.SimulationError("final data extent is not the expected FAT32", receipt)
                readback = stage / "readback.img"
                got = _extract(staged, staged_id, final_row, readback)
                if got != result["output_sha256"]:
                    raise fat.SimulationError("whole-card data extent differs from verified partition", receipt)
                fat._clean(readback)
                projection = stage / "readback"
                projection.mkdir()
                fat._run("mcopy", "-s", "-m", "-i", readback, "::/", projection)
                if fat._migrate(cli, "detect", projection)["firmware"] != "birdos":
                    raise fat.SimulationError("restored card no longer carries the expected data marker", receipt)
                if fat._read(source, source_id) != source_sha or fat._read(seed, seed_id) != seed_sha:
                    raise fat.SimulationError("an original image changed during the simulation", receipt)
                if not fat._migrate(cli, "verify", backup).get("verified"):
                    raise fat.SimulationError("backup no longer verifies", receipt)
                final_sha = fat._digest(staged)
                with staged.open("rb") as stream:
                    os.fsync(stream.fileno())
                os.link(staged, output)
                fat._sync_directory(output.parent)
        except (fat.SimulationError, LayoutProbeError, OSError, ValueError) as exc:
            if isinstance(exc, fat.SimulationError) and exc.report is not None:
                raise
            raise fat.SimulationError(f"whole-card staging or publication failed; backup retained: {exc}",
                                      receipt) from exc
    return {"simulated": True, "verified": True, "source_sha256": source_sha,
            "seed_sha256": seed_sha, "output_sha256": final_sha,
            "backup": str(backup), "output": str(output),
            "source_and_seed_unchanged": True, "source_data_only": True,
            "source_other_extents_not_inventoried": True, **receipt}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_img", type=Path)
    parser.add_argument("seed_img", type=Path)
    parser.add_argument("expected_seed_sha", help="known SHA-256, not authentication")
    parser.add_argument("backup_dir", type=Path)
    parser.add_argument("new_output_img", type=Path)
    args = parser.parse_args(argv)
    try:
        result = simulate_card(args.source_img, args.seed_img, args.expected_seed_sha,
                               args.backup_dir, args.new_output_img)
    except (fat.SimulationError, LayoutProbeError, OSError, ValueError) as exc:
        failure = {"simulated": True, "error": str(exc)}
        if isinstance(exc, fat.SimulationError) and exc.report is not None:
            failure["report"] = exc.report
        print(json.dumps(failure, indent=2, sort_keys=True), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
