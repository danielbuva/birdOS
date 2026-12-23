#!/usr/bin/env python3
"""Recover one explicitly selected original volume from a verified card backup.

Host-only regular-image recovery; never invokes a firmware adapter, merges
volumes, writes a card, or re-creates special filesystem metadata.
"""
import argparse
import json
from pathlib import Path
import re
import sys
import tempfile

import core
import inventory_volumes as volumes
import recover
import simulate_card as cards
import simulate_image as fat
import simulate_knulli as knulli


def recover_volume(backup_dir, workspace_parent, role, partition, extent_sha,
                   new_target, *, apply=False, cli=fat.CLI):
    archive = cards._backup_root(backup_dir)
    work = volumes._safe_workspace(workspace_parent, archive)
    target = recover._new_target(archive, new_target)
    if type(partition) is not int or partition < 1 or not re.fullmatch(r"[0-9a-f]{64}", extent_sha):
        raise fat.SimulationError("require the actual partition number and extent SHA-256 from inventory")
    verified = volumes._verified_roles(archive, work, cli)
    kind, receipt, roles, selected = verified
    if role not in roles:
        raise fat.SimulationError("role is not in the verified backup")
    info = roles[role]
    path, identity = knulli._safe_image(archive / info["filename"])
    if identity[2] != info["size_bytes"] or fat._read(path, identity) != info["sha256"]:
        raise fat.SimulationError("archive differs from verified backup role")
    rows = [row for row in cards._layout(path, identity)["partitions"]
            if row.get("partition_number") == partition]
    if len(rows) != 1:
        raise fat.SimulationError("partition is not uniquely present in selected role")
    row = rows[0]
    filesystem = cards._filesystem_kind(row)
    if filesystem is None:
        raise fat.SimulationError("unsupported filesystem; retain the original raw extent")

    with tempfile.TemporaryDirectory(prefix=".bird-volume-recovery-", dir=work) as private:
        private = Path(private)
        image, tree, staged = private / "extent.img", private / "tree", private / "objects-backup"
        observed = cards._extract(path, identity, row, image)
        if observed != extent_sha:
            raise fat.SimulationError("selected extent does not match inventory identity")
        projection = cards._project_partition(image, tree, filesystem)
        if fat._digest(image) != observed:
            raise fat.SimulationError("read-only projection changed its verified extent")
        manifest = core.inventory(tree, lambda _: core.Mapping("original", None, "original-tree recovery only"),
                                  firmware="unknown", target_firmware="none")
        core.backup(tree, staged, manifest)
        if volumes._verified_roles(archive, work, cli) != verified:
            raise fat.SimulationError("original receipt changed before recovery")
        result = recover.recover_original(staged, target, apply=apply)
        if volumes._verified_roles(archive, work, cli) != verified:
            raise fat.SimulationError("original receipt changed during recovery; inspect the separate output")

    metadata = projection.get("metadata_only_entries", [])
    result["review_pending"] = bool(result["review_pending"] or metadata)
    return {"schema": "bird-migration-volume-recovery-v1", "simulated": True,
            "backup_kind": kind, "role": role, "partition_number": partition,
            "selected_data": volumes._active(role, row, selected),
            "filesystem": row["filesystem"], "extent_sha256": observed,
            "archive_sha256": info["sha256"], "projection": projection,
            "original_recovery": result, "review_pending": result["review_pending"],
            "installed": False,
            "notice": "Separate original regular-file recovery only; no inactive save merge or physical write."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("target", type=Path, help="new, separate output directory")
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--role", required=True)
    parser.add_argument("--partition", required=True, type=int)
    parser.add_argument("--extent-sha256", required=True)
    parser.add_argument("--apply", action="store_true", help="recover files; default is preview")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(recover_volume(args.backup, args.workdir, args.role, args.partition,
                                        args.extent_sha256, args.target, apply=args.apply),
                         ensure_ascii=False, indent=2))
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"recover-volume: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
