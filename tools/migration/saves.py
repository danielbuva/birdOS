#!/usr/bin/env python3
"""Bridge verified desktop migration backups to birdOS's existing save importer.

The target is a quiescent, prepared directory projection. This is not a raw
card writer, and the explicit route file is not authenticated by this bridge.
"""
from pathlib import Path
import json
import re
import subprocess
import sys
import tempfile

from core import MigrationError, verify_backup, _hash_file, _portable, _relative, _root, _separate

IMPORTER = Path(__file__).resolve().parents[2] / "kernel/rocknix/provision/import_os_saves.py"
SUPPORTED = {"muos", "knulli", "rocknix"}
# Exact preserved source layout supported by import_os_saves.py; do not infer
# a core from an extension or rewrite unknown newer layouts into old ones.
BATTERY = (".srm", ".rtc", ".flash", ".eep", ".eeprom")
STATE = re.compile(r"\.state(?:[0-9]+|\.auto)?(?:\.png)?$")
OTHER_SAVE = {".sav", ".dsv", ".mcr", ".mcd", ".dss", ".ppst"}
PROGRESS = {"save", "save_state"}
CONFIG = {
    "knulli": {"system/batocera.conf", "system/knulli.conf"},
    "rocknix": {".config/system/configs/system.cfg"},
}


def _candidate(kind, path):
    """Return the role of a projected file in the existing importer's contract."""
    parts = path.split("/")
    if path in CONFIG.get(kind, ()):
        return "config"
    if kind == "muos":
        if len(parts) < 5 or parts[:3] not in (
            ["MUOS", "save", "file"], ["MUOS", "save", "state"]
        ):
            return None
        if parts[2] == "state":
            return "state" if STATE.search(parts[-1]) else None
    elif kind == "knulli":
        if len(parts) < 3 or parts[0] != "saves":
            return None
    elif kind == "rocknix":
        if len(parts) < 3 or parts[0] != "roms":
            return None
        if parts[1] == "savestates":
            return "state" if STATE.search(parts[-1]) else None
    else:
        return None
    if STATE.search(parts[-1]):
        return "state"
    return "battery" if parts[-1].endswith(BATTERY) else None


def _progress(record):
    path = record["path"]
    name = path.rsplit("/", 1)[-1]
    return (record["category"] in PROGRESS or name.lower().endswith(BATTERY)
            or Path(name).suffix.lower() in OTHER_SAVE
            or STATE.search(name.lower()) is not None)


def _copy_checked(source, destination, expected):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as output:
        actual = _hash_file(source, output)[:2]
    if actual != expected or _hash_file(destination)[:2] != expected:
        raise MigrationError("migration save projection did not verify")


def _result(kind, apply, routes_sha, items, retained, states_left, other_files, exit_code):
    return {
        "firmware": kind,
        "target_firmware": "birdos",
        "applied": apply,
        "routes_sha256": routes_sha,
        "items": items,
        "retained": retained,
        "states_left": states_left,
        "other_files": other_files,
        "importer_exit": exit_code,
        "review_pending": bool(retained or exit_code == 3),
    }


def _held(record, reason):
    return {"path": record["path"], "category": record["category"], "reason": reason}


def import_saves(backup_dir, target_dir, routes, apply=False):
    """Use verified objects only; preview by default, apply with explicit consent.

    Returns the existing importer's JSON items, with stable source-relative
    paths, and explicit retained entries. Exit 3 from the importer represents
    partial review/conflicts, not failure. Other failures raise MigrationError;
    independently published files may already be present and can be reviewed
    by rerunning preview. The backup is never modified.
    """
    backup_dir, target_dir = _root(backup_dir), _root(target_dir)
    _separate(backup_dir, target_dir)
    manifest = verify_backup(backup_dir)
    if manifest["target_firmware"] != "birdos":
        raise MigrationError("backup target is not birdOS")
    kind = manifest["firmware"]
    if kind not in SUPPORTED:
        held = [_held(row, "no reviewed foreign save importer for this firmware")
                for row in manifest["files"] if kind == "unknown" or _progress(row)]
        return _result(kind, False, None, {}, held, 0, 0, None)

    route_path = Path(routes)
    if route_path.name not in ("core-routes.tsv", "run-content.sh"):
        raise MigrationError("choose an explicit target core-routes.tsv or run-content.sh")
    # Use an isolated, unchanged route copy with the same basename; the
    # existing importer parses the exact supplied route schema. Merely having
    # these bytes is not proof of production release trust.
    route_identity = _hash_file(route_path)[:2]
    all_records = {row["path"]: row for row in manifest["files"]}
    project = {}
    held = {}
    for row in manifest["files"]:
        path = row["path"]
        role = _candidate(kind, path)
        if not role:
            if _progress(row):
                held[path] = _held(row, "unsupported save layout or format; retained in verified backup")
            continue
        if not _portable(path):
            held[path] = _held(row, "source name not portable to private staging; retained in backup")
            continue
        project[path] = role
        if role == "state":
            held[path] = _held(row, "save state requires exact emulator build; never imported here")

    # The existing KNULLI importer finds either filename, preferring batocera.
    # If both have different bytes, do not guess which configuration is active.
    configs = [path for path, role in project.items() if role == "config"]
    if kind == "knulli" and len({all_records[p]["sha256"] for p in configs}) > 1:
        for path, role in project.items():
            if role == "battery":
                held[path] = _held(all_records[path], "conflicting source core configurations; review required")
        for path in configs:
            held[path] = _held(all_records[path], "conflicting source core configurations; retained in backup")
        return _result(kind, False, route_identity[0], {}, sorted(held.values(), key=lambda row: row["path"]),
                       sum(role == "state" and not path.endswith(".png") for path, role in project.items()), 0, 3)

    with tempfile.TemporaryDirectory(prefix="bird-migration-saves-") as temporary:
        root = Path(temporary)
        staged_source = root / "source"
        staged_source.mkdir()
        staged_routes = root / "routes" / route_path.name
        _copy_checked(route_path, staged_routes, route_identity)
        for path in sorted(project):
            row = all_records[path]
            _copy_checked(backup_dir / "objects" / row["sha256"],
                          staged_source.joinpath(*_relative(path)),
                          (row["sha256"], row["size"]))
        args = [sys.executable, "-B", str(IMPORTER), str(target_dir),
                str(staged_routes), str(staged_source), "--from", kind, "--json"]
        if kind == "rocknix" and configs:
            args += ["--config", str(staged_source.joinpath(*_relative(configs[0])))]
        if apply:
            args.append("--apply")
        try:
            proc = subprocess.run(args, capture_output=True, text=True, check=False)
        except OSError as exc:
            raise MigrationError(f"save importer could not be started: {exc}") from exc
        if proc.returncode not in (0, 3):
            # Avoid reporting ephemeral private staging paths; rerun preview to
            # see any already-published saves after an interrupted apply.
            message = proc.stderr.strip().replace(str(staged_source), "<verified-backup-projection>")
            raise MigrationError(f"save importer failed ({proc.returncode}): {message}")
        try:
            report = json.loads(proc.stdout)
            original_items = report["items"]
            items = {}
            for status, values in original_items.items():
                items[status] = []
                for value in values:
                    # Never expose an expired temporary source path in a report
                    # that the desktop UI keeps for later user review.
                    path = Path(value["source"]).relative_to(staged_source).as_posix()
                    row = all_records[path]
                    item = {**value, "source": path}
                    items[status].append(item)
                    if status not in ("import", "copied", "done"):
                        held[path] = _held(row, value.get("reason") or "retained in backup")
            # Ensure any projected battery not listed in importer output is
            # explicit. States are already listed by full name above.
            processed = {item["source"] for values in items.values() for item in values}
            for path, role in project.items():
                if role == "battery" and path not in processed:
                    held[path] = _held(all_records[path], "not eligible in existing importer; retained in backup")
            return _result(kind, apply, route_identity[0], items,
                           sorted(held.values(), key=lambda row: row["path"]),
                           report["states_left"], report["other_files"], proc.returncode)
        except (ValueError, TypeError, KeyError) as exc:
            raise MigrationError("existing save importer did not return its expected JSON report") from exc
