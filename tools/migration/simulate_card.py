#!/usr/bin/env python3
"""Migrate one uniquely recognized data partition in simulated card images.

Host-only regular-file MBR/GPT simulation (at most 512 MiB per image):
FAT32 to FAT32, or FAT32/ext4/exFAT to a fresh exFAT DATA extent.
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
import shutil
import stat
import sys
import tempfile
from types import SimpleNamespace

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


def _filesystem_kind(row):
    fs = row["filesystem"] or {}
    if fs.get("status") != "identified":
        return None
    if fs.get("type") == "vfat" and fs.get("version") == "FAT32":
        return "fat32"
    if fs.get("type") in ("ext4", "exfat"):
        return fs["type"]
    return None


def _project_partition(image, projection, filesystem):
    """Reuse filesystem-specific, independently verified directory readers."""
    if filesystem == "fat32":
        fat._clean(image)
        projection.mkdir()
        fat._run("mcopy", "-s", "-m", "-i", image, "::/", projection)
        return {"metadata": "regular files and directories; FAT mtime precision"}
    try:
        if filesystem == "ext4":
            from ext4_projection import project_ext4, Ext4ProjectionError
            report = project_ext4(image, projection)
            return {"metadata": "regular files and directories; original metadata not recreated",
                    "metadata_only_entries": [row for row in report["records"] if not row["projected"]],
                    "limitations": report["limitations"]}
        if filesystem == "exfat":
            from exfat_projection import project_exfat
            return project_exfat(image, projection)
    except (ImportError, RuntimeError, OSError, ValueError) as exc:
        raise fat.SimulationError(f"{filesystem} read-only projection failed: {exc}") from exc
    raise fat.SimulationError("unsupported filesystem projection")


def _candidate_partitions(path, identity, layout, workspace, cli, *, target=False):
    examined = []
    recognized = []
    for row in layout["partitions"]:
        file_system = row["filesystem"] or {}
        record = {"index": row["index"], "partition_number": row.get("partition_number"),
                  "offset_bytes": row["offset_bytes"],
                  "size_bytes": row["size_bytes"], "filesystem": file_system}
        examined.append(record)
        kind = _filesystem_kind(row)
        if kind is None or (target and kind not in ("fat32", "exfat")):
            record["status"] = "not_supported_by_simulation"
            continue
        private_image = workspace / f"partition-{row['index']}.img"
        record["extent_sha256"] = _extract(path, identity, row, private_image)
        projection = workspace / f"partition-{row['index']}"
        record["projection"] = _project_partition(private_image, projection, kind)
        detection = fat._migrate(cli, "detect", projection)
        record["detection"] = detection
        if len(detection.get("candidates", [])) > 1:
            record["status"] = "conflicting_markers"
        elif detection.get("firmware") != "unknown":
            record["status"] = "recognized"
            recognized.append((row, private_image, detection, projection))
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


def _expected_data(examined, recognized, expected):
    """Bind a previously established selection to fresh exact image evidence."""
    if any(row.get("status") == "conflicting_markers" for row in examined):
        raise fat.SimulationError("source contains conflicting markers; do not select a fallback")
    matches = [entry for entry in recognized
               if entry[0].get("partition_number") == expected["partition"]]
    if len(matches) != 1:
        raise fat.SimulationError("configured source partition is not uniquely recognized")
    row, image, detection, _ = matches[0]
    if (row["offset_bytes"] != expected["offset_bytes"]
            or row["size_bytes"] != expected["size_bytes"]
            or row["filesystem"] != expected["filesystem"]
            or detection["firmware"] != expected["firmware"]
            or fat._digest(image) != expected["extent_sha256"]):
        raise fat.SimulationError("configured source partition differs from selection evidence")
    return matches[0]


def _validate_expected(expected):
    fields = {"sha256", "partition", "offset_bytes", "size_bytes",
              "filesystem", "extent_sha256", "firmware"}
    if (not isinstance(expected, dict) or set(expected) != fields
            or any(type(expected[key]) is not int or expected[key] <= 0
                   for key in ("partition", "offset_bytes", "size_bytes"))
            or not isinstance(expected["filesystem"], dict)
            or expected["firmware"] != "knulli"):
        raise fat.SimulationError("source selection evidence is unsupported or incomplete")
    for key in ("sha256", "extent_sha256"):
        if not isinstance(expected[key], str) or not re.fullmatch(r"[0-9a-f]{64}", expected[key]):
            raise fat.SimulationError("source selection has no valid image or extent digest")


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


CARD_BACKUP_RECEIPT = "card-backup.json"
CARD_BACKUP_IMAGE = "source.img"
CARD_BACKUP_SCHEMA = 1


def _backup_root(backup):
    backup = Path(backup)
    if backup.is_symlink() or not backup.is_dir():
        raise fat.SimulationError("whole-card backup directory is not a real directory")
    return backup.resolve()


def _selected_geometry(layout, row):
    return {"partition_table": layout["partition_table"],
            "sector_size_bytes": layout["sector_size_bytes"],
            **{key: row[key] for key in ("index", "start_sector", "sectors",
                                        "offset_bytes", "size_bytes")}}


def _data_manifest_sha(backup, cli):
    manifest = backup / "manifest.json"
    initial = fat._digest(manifest)
    if not fat._migrate(cli, "verify", backup).get("verified"):
        raise fat.SimulationError("selected-data backup does not verify")
    if fat._digest(manifest) != initial:
        raise fat.SimulationError("selected-data manifest changed during verification")
    return initial


def _check_escrow_image(image, expected_sha, size, selected):
    archived, identity = fat._image(image)
    if identity[2] != size or fat._read(archived, identity) != expected_sha:
        raise fat.SimulationError("original source-image escrow does not match its receipt")
    layout = _layout(archived, identity)
    selected_rows = [row for row in layout["partitions"] if row["index"] == selected["index"]]
    if len(selected_rows) != 1 or _selected_geometry(layout, selected_rows[0]) != selected:
        raise fat.SimulationError("selected source geometry does not match archived image")
    if _filesystem_kind(selected_rows[0]) is None:
        raise fat.SimulationError("archived selected data volume is not a supported filesystem")
    return archived, identity


def _validate_receipt(receipt):
    fields = {"schema", "source_image", "size_bytes", "sha256",
              "data_manifest_sha256", "selected_data"}
    if (not isinstance(receipt, dict) or set(receipt) != fields
            or type(receipt["schema"]) is not int or receipt["schema"] != CARD_BACKUP_SCHEMA
            or receipt["source_image"] != CARD_BACKUP_IMAGE
            or type(receipt["size_bytes"]) is not int
            or not 0 < receipt["size_bytes"] <= fat.MAX_IMAGE_BYTES):
        raise fat.SimulationError("whole-card completion receipt is unsupported or incomplete")
    for field in ("sha256", "data_manifest_sha256"):
        if not isinstance(receipt[field], str) or not re.fullmatch(r"[0-9a-f]{64}", receipt[field]):
            raise fat.SimulationError("whole-card completion receipt has no valid byte digest")
    selected = receipt["selected_data"]
    numeric = {"sector_size_bytes", "index", "start_sector", "sectors", "offset_bytes", "size_bytes"}
    if (not isinstance(selected, dict) or set(selected) != numeric | {"partition_table"}
            or selected["partition_table"] not in ("mbr", "gpt")
            or any(type(selected[key]) is not int or selected[key] <= 0 for key in numeric)
            or selected["start_sector"] * selected["sector_size_bytes"] != selected["offset_bytes"]
            or selected["sectors"] * selected["sector_size_bytes"] != selected["size_bytes"]
            or selected["offset_bytes"] + selected["size_bytes"] > receipt["size_bytes"]):
        raise fat.SimulationError("whole-card completion receipt has invalid extent geometry")
    return receipt


def verify_card_backup(backup_dir, *, cli=fat.CLI):
    """Recheck a complete local card backup, not authenticity or device safety."""
    backup = _backup_root(backup_dir)
    receipt_path = backup / CARD_BACKUP_RECEIPT
    if not receipt_path.is_file() or receipt_path.is_symlink():
        raise fat.SimulationError("whole-card backup incomplete: no valid completion receipt")
    _, receipt_identity = fat._image(receipt_path)
    if receipt_identity[2] > 64 * 1024:
        raise fat.SimulationError("whole-card completion receipt is unexpectedly large")
    with _open_checked(receipt_path, receipt_identity) as stream:
        receipt = _validate_receipt(json.load(stream))
        _still_same(receipt_path, stream, receipt_identity)
    if _data_manifest_sha(backup, cli) != receipt["data_manifest_sha256"]:
        raise fat.SimulationError("selected-data manifest does not match whole-card receipt")
    archive = backup / CARD_BACKUP_IMAGE
    if not archive.is_file() or archive.is_symlink():
        raise fat.SimulationError("whole-card backup incomplete: original source-image escrow missing")
    archived, identity = _check_escrow_image(archive, receipt["sha256"],
                                            receipt["size_bytes"], receipt["selected_data"])
    # All byte identities must still be true when returning this receipt.
    if (fat._read(archived, identity) != receipt["sha256"]
            or fat._digest(backup / "manifest.json") != receipt["data_manifest_sha256"]
            or fat._identity(receipt_path.lstat()) != receipt_identity):
        raise fat.SimulationError("whole-card backup changed during verification")
    return {"verified": True, "simulated": True, "receipt": receipt}


def _retain_card_backup(source, source_id, source_sha, source_layout, source_row,
                        backup_dir, cli):
    """Publish verified escrow and its completion receipt after data backup."""
    backup = _backup_root(backup_dir)
    image_path = fat._new_path(backup / CARD_BACKUP_IMAGE)
    receipt_path = fat._new_path(backup / CARD_BACKUP_RECEIPT)
    # This is a small bounded simulation, not an allocation guarantee:
    # concurrent files may consume space after this check; any ENOSPC still
    # stops publication and leaves the ordinary content backup available.
    if shutil.disk_usage(backup).free < source_id[2] + (1 << 20):
        raise fat.SimulationError("insufficient space for original-image escrow; data backup retained")
    try:
        manifest_sha = _data_manifest_sha(backup, cli)
        selected = _selected_geometry(source_layout, source_row)
        receipt = {"schema": CARD_BACKUP_SCHEMA, "source_image": CARD_BACKUP_IMAGE,
                   "size_bytes": source_id[2], "sha256": source_sha,
                   "data_manifest_sha256": manifest_sha, "selected_data": selected}
        with tempfile.TemporaryDirectory(prefix=".bird-card-escrow-", dir=backup) as temporary:
            temporary = Path(temporary)
            image_stage = temporary / CARD_BACKUP_IMAGE
            fat._copy_image(source, source_id, source_sha, image_stage)
            image_stage.chmod(0o600)
            with image_stage.open("rb") as stream:
                os.fsync(stream.fileno())
            _check_escrow_image(image_stage, source_sha, source_id[2], selected)
            if (_data_manifest_sha(backup, cli) != manifest_sha
                    or fat._read(source, source_id) != source_sha):
                raise fat.SimulationError("source or selected-data backup changed before escrow")
            os.link(image_stage, image_path)
            fat._sync_directory(backup)
            # Receipt is the whole-card completion marker. Write it only
            # after original bytes, extent geometry and selected-data manifest
            # have verified; neither escrow nor receipt can replace a file.
            receipt_stage = temporary / CARD_BACKUP_RECEIPT
            with receipt_stage.open("x", encoding="utf-8") as stream:
                os.fchmod(stream.fileno(), 0o600)
                json.dump(receipt, stream, indent=2, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.link(receipt_stage, receipt_path)
            fat._sync_directory(backup)
        return verify_card_backup(backup, cli=cli)
    except (fat.SimulationError, LayoutProbeError, OSError, ValueError) as exc:
        raise fat.SimulationError(f"whole-card escrow could not be verified; data backup retained: {exc}") from exc


def _fresh_exfat(source_tree, seed_tree, target_row, target_sector_size, backup,
                 restored_partition, cli, retain_original):
    """Restore portable data into a new, production-format disposable exFAT extent.

    The regular-file content backup and full raw escrow must be complete before
    creating the staged target filesystem. The seed's names and regular file
    bytes are retained; the new exFAT filesystem does not recreate timestamps,
    DOS attributes or the previous volume's filesystem metadata.
    """
    if target_sector_size != 512:
        raise fat.SimulationError("the existing exFAT builder needs 512-byte card sectors")
    backup_result = fat._migrate(cli, "backup", source_tree, backup)
    if not (backup_result.get("verified") and fat._migrate(cli, "verify", backup).get("verified")):
        raise fat.SimulationError("selected-data backup did not verify")
    retain_original(backup)

    try:
        from exfat_projection import _library, _checked_tree, project_exfat, REPO
        _, _, _, builder = _library(REPO)
        seed_before = _checked_tree(seed_tree)
        with tempfile.TemporaryDirectory(prefix=".bird-fresh-exfat-",
                                         dir=restored_partition.parent) as tmp:
            work = Path(tmp)
            data = work / "data"
            shutil.copytree(seed_tree, data)
            if _checked_tree(data) != seed_before:
                raise fat.SimulationError("private seed data projection differs")
            report = fat._migrate(cli, "restore", backup, data)
            if (any(row["status"] not in ("retained", "restored", "unchanged")
                    for row in report["files"]) or report.get("all_mapped_files_verified") is not True):
                raise fat.SimulationError("restore had conflicts or failures or unverified namespace; backup retained", report)
            try:
                before = _checked_tree(data)
                old_files, old_dirs = seed_before
                new_files, new_dirs = before
                if (any(new_files.get(name) != identity for name, identity in old_files.items())
                        or not old_dirs <= new_dirs):
                    raise fat.SimulationError("restored data changed the seed's projected bytes")
                builder.exfat(work, SimpleNamespace(start=target_row["start_sector"],
                                                     length=target_row["sectors"]))
                image = work / "data.img"
                if image.stat().st_size != target_row["size_bytes"]:
                    raise fat.SimulationError("new exFAT extent differs from seed geometry")
                fat._run("fsck.exfat", "-n", image)
                readback = work / "verified"
                project_exfat(image, readback)
                if (_checked_tree(readback) != before or _checked_tree(data) != before
                        or _checked_tree(seed_tree) != seed_before):
                    raise fat.SimulationError("fresh exFAT byte/name readback differs")
                verify_card_backup(backup, cli=cli)
                digest = fat._digest(image)
                with image.open("rb") as stream:
                    os.fsync(stream.fileno())
                os.link(image, restored_partition)
                fat._sync_directory(restored_partition.parent)
            except (ImportError, RuntimeError, OSError, ValueError) as exc:
                if isinstance(exc, fat.SimulationError) and exc.report is not None:
                    raise
                raise fat.SimulationError(f"fresh exFAT output not published: {exc}", report) from exc
    except (ImportError, RuntimeError, OSError, ValueError) as exc:
        if isinstance(exc, fat.SimulationError):
            raise
        raise fat.SimulationError(f"fresh exFAT output not published; backup retained: {exc}") from exc
    return {"verified": True, "output_sha256": digest, "restore": report,
            "metadata": "fresh exFAT: file bytes and names verified, not timestamps or DOS attributes"}


def simulate_card(source_img, seed_img, expected_seed_sha, backup_dir, new_output_img,
                  *, cli=fat.CLI, expected_source_selection=None,
                  after_verified_card_backup=None, before_publish=None):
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
    if expected_source_selection is not None:
        _validate_expected(expected_source_selection)
        if source_sha != expected_source_selection["sha256"]:
            raise fat.SimulationError("source image differs from configured selection evidence")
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
            seed, seed_id, seed_layout, seed_workspace, cli, target=True)
        try:
            if expected_source_selection is None:
                chosen_source = _one_data(source_candidates, recognized_sources)
            else:
                chosen_source = _expected_data(source_candidates, recognized_sources,
                                               expected_source_selection)
            source_row, source_partition, detection, source_tree = chosen_source
            seed_row, seed_partition, _, seed_tree = _one_data(
                seed_candidates, recognized_seeds, target=True)
        except fat.SimulationError as exc:
            raise fat.SimulationError(str(exc), {"source_candidates": source_candidates,
                                               "seed_candidates": seed_candidates}) from exc

        # Original card images have not been modified; no output staging
        # exists yet. The same FAT simulator performs the verified backup
        # and non-overwriting file restore into a private selected extent.
        restored_partition = scratch / "restored.img"
        source_kind, seed_kind = _filesystem_kind(source_row), _filesystem_kind(seed_row)
        if seed_kind == "fat32" and source_kind != "fat32":
            raise fat.SimulationError("non-FAT source requires a fresh exFAT target in this simulation")

        def retain_original(verified_backup):
            _retain_card_backup(source, source_id, source_sha, source_layout,
                                source_row, verified_backup, cli)
            if after_verified_card_backup is not None:
                after_verified_card_backup(verified_backup)

        try:
            if seed_kind == "fat32":
                result = fat.simulate(source_partition, seed_partition, fat._digest(seed_partition),
                                      backup, restored_partition, cli=cli,
                                      after_verified_backup=retain_original)
            else:
                result = _fresh_exfat(source_tree, seed_tree, seed_row,
                                      seed_layout["sector_size_bytes"], backup,
                                      restored_partition, cli, retain_original)
        except fat.SimulationError as exc:
            raise fat.SimulationError(str(exc), {"source_candidates": source_candidates,
                                               "seed_candidates": seed_candidates,
                                               "partition_restore": exc.report}) from exc
        if not result["verified"]:
            raise fat.SimulationError("selected data partition was not verified")
        card_backup = verify_card_backup(backup, cli=cli)

        receipt = {
            "source_candidates": source_candidates, "seed_candidates": seed_candidates,
            "source_data_index": source_row["index"],
            "source_partition_number": source_row.get("partition_number"),
            "target_data_index": seed_row["index"],
            "source_firmware": detection["firmware"], "partition_restore": result["restore"],
            "source_filesystem": source_kind, "target_filesystem": seed_kind,
            "target_metadata": result.get("metadata", "FAT mtime precision; file bytes and names"),
            "outside_extent_byte_exact": False,
            "card_backup": card_backup["receipt"],
            "original_image_preserved": True,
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
                if (_filesystem_kind(final_row) != seed_kind
                        or (seed_kind == "exfat" and (final_row["filesystem"] or {}).get("label") != "BIRD-DATA")):
                    raise fat.SimulationError("final data extent is not the expected filesystem", receipt)
                readback = stage / "readback.img"
                got = _extract(staged, staged_id, final_row, readback)
                if got != result["output_sha256"]:
                    raise fat.SimulationError("whole-card data extent differs from verified partition", receipt)
                projection = stage / "readback"
                _project_partition(readback, projection, seed_kind)
                if fat._migrate(cli, "detect", projection)["firmware"] != "birdos":
                    raise fat.SimulationError("restored card no longer carries the expected data marker", receipt)
                if fat._read(source, source_id) != source_sha or fat._read(seed, seed_id) != seed_sha:
                    raise fat.SimulationError("an original image changed during the simulation", receipt)
                if verify_card_backup(backup, cli=cli) != card_backup:
                    raise fat.SimulationError("whole-card backup no longer verifies", receipt)
                final_sha = fat._digest(staged)
                with staged.open("rb") as stream:
                    os.fsync(stream.fileno())
                if before_publish is not None:
                    before_publish(backup)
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
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["verify-backup"]:
        parser = argparse.ArgumentParser(prog="simulate_card.py verify-backup",
                                         description="Recheck a local whole-card backup")
        parser.add_argument("backup_dir", type=Path)
        args = parser.parse_args(argv[1:])
        try:
            result = verify_card_backup(args.backup_dir)
        except (fat.SimulationError, LayoutProbeError, OSError, ValueError) as exc:
            print(json.dumps({"verified": False, "error": str(exc)}, indent=2), file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    parser = argparse.ArgumentParser(description=__doc__,
                                     epilog="Or use verify-backup BACKUP_DIR to recheck a local backup.")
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
