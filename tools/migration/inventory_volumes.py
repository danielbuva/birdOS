"""Read-only per-volume inventory from verified simulated whole-card backups.

Original raw archives remain the recovery authority. This command does not
merge source volumes, authorize migration from an inactive SHARE, restore files,
or write a physical device. Unsupported filesystems are explicitly held.
"""
from pathlib import Path
import argparse
import json
import os
import sys
import tempfile

import adapters
import core
import simulate_card as cards
import simulate_image as fat
import simulate_knulli as knulli
from layout_probe import LayoutProbeError


def _safe_workspace(path, backup):
    work = Path(path).resolve(strict=True)
    if (not work.is_dir() or work == backup or backup in work.parents
            or any(base == work or base in work.parents
                   for base in (Path("/dev"), Path("/proc"), Path("/sys")))):
        raise fat.SimulationError("choose an existing private workspace outside the backup")
    return work


def _verified_roles(backup, workspace, cli):
    if os.path.lexists(backup / knulli.RECEIPT):
        receipt = knulli.verify_knulli_backup(backup, workspace_parent=workspace, cli=cli)["receipt"]
        roles = receipt["images"]
        active = receipt["selection"]["selected"]
        return ("knulli-pair", receipt, roles, active)
    receipt = cards.verify_card_backup(backup, cli=cli)["receipt"]
    roles = {"source": {"filename": receipt["source_image"],
                        "size_bytes": receipt["size_bytes"], "sha256": receipt["sha256"]}}
    return ("single-card", receipt, roles, {"role": "source", **receipt["selected_data"]})


def _active(role, row, selected):
    if role != selected["role"]:
        return False
    if row["offset_bytes"] != selected["offset_bytes"] or row["size_bytes"] != selected["size_bytes"]:
        return False
    if "partition" in selected:
        return row.get("partition_number") == selected["partition"]
    return row["index"] == selected["index"]


def _volume(path, identity, role, row, selected, workspace, systems):
    record = {"role": role, "index": row["index"], "partition_number": row.get("partition_number"),
              "start_sector": row["start_sector"], "offset_bytes": row["offset_bytes"],
              "size_bytes": row["size_bytes"], "filesystem": row["filesystem"],
              "selected_data": _active(role, row, selected),
              "regular_files_inventoried": False, "status": "held"}
    kind = cards._filesystem_kind(row)
    if kind is None:
        record.update(status="unsupported_filesystem", reason="raw extent preserved; no reviewed file reader",
                      extent_sha256=cards._extent_sha(path, identity, row["offset_bytes"], row["size_bytes"]))
        return record
    with tempfile.TemporaryDirectory(prefix=".bird-volume-inventory-", dir=workspace) as private:
        private = Path(private)
        image = private / "extent.img"
        tree = private / "tree"
        record["extent_sha256"] = cards._extract(path, identity, row, image)
        try:
            projection = cards._project_partition(image, tree, kind)
            if fat._digest(image) != record["extent_sha256"]:
                raise fat.SimulationError("read-only projection changed its verified extent")
            detection = adapters.detect(tree)
            firmware = detection["firmware"]
            uncertain = len(detection["candidates"]) != 1 or firmware == "unknown"
            # Never infer a firmware from an arbitrary same-name directory.
            effective = "unknown" if uncertain else firmware

            def classify(relative):
                value = adapters.classify(effective, relative, systems)
                return core.Mapping(value.category, None, "inventory only")

            manifest = core.inventory(tree, classify, firmware=effective, target_firmware="none")
            record.update(status=("ambiguous_firmware" if len(detection["candidates"]) > 1 else
                                  "unknown_firmware" if uncertain else "inventoried"),
                          detection=detection, regular_files_inventoried=True,
                          files=[{key: item[key] for key in ("path", "size", "sha256", "mtime_ns", "category")}
                                 for item in manifest["files"]],
                          directories=manifest["directories"],
                          metadata_only=projection.get("metadata_only_entries", []) + manifest["unsupported"],
                          projection=projection,
                          reason="read-only inventory; no restore or cross-volume merge")
        except (OSError, RuntimeError, ValueError, ImportError) as exc:
            record.update(status="unreadable_filesystem", reason=str(exc))
    return record


def inventory_backup_volumes(backup_dir, workspace_parent, *, cli=fat.CLI):
    backup = cards._backup_root(backup_dir)
    work = _safe_workspace(workspace_parent, backup)
    verified = _verified_roles(backup, work, cli)
    kind, receipt, roles, selected = verified
    systems = adapters.canonical_systems()
    volumes = []
    images = {}
    for role, info in sorted(roles.items()):
        path, identity = knulli._safe_image(backup / info["filename"])
        if identity[2] != info["size_bytes"] or fat._read(path, identity) != info["sha256"]:
            raise fat.SimulationError("archive differs from verified backup role")
        layout = cards._layout(path, identity)
        for row in layout["partitions"]:
            volumes.append(_volume(path, identity, role, row, selected, work, systems))
        if fat._read(path, identity) != info["sha256"]:
            raise fat.SimulationError("original archive changed during read-only inventory")
        images[role] = {"sha256": info["sha256"], "size_bytes": info["size_bytes"],
                        "archive_filename": info["filename"], "unchanged": True}
    if _verified_roles(backup, work, cli) != verified:
        raise fat.SimulationError("original receipt changed during inventory")
    if sum(row["selected_data"] for row in volumes) != 1:
        raise fat.SimulationError("verified selection did not identify exactly one inventoried extent")
    return {"schema": "bird-migration-volume-inventory-v1", "simulated": True,
            "backup_kind": kind, "images": images, "volumes": volumes,
            "all_partition_regular_files_inventoried": all(row["regular_files_inventoried"] for row in volumes),
            "installed": False,
            "notice": "Raw original bytes remain escrowed. Inventory does not authorize copying inactive data, "
                      "restore metadata/unsupported volumes, or claim physical migration completeness."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--workdir", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(inventory_backup_volumes(args.backup, args.workdir), ensure_ascii=False, indent=2))
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"inventory-volumes: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
