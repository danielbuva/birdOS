#!/usr/bin/env python3
"""Retarget one verified universal backup to a prepared KNULLI projection.

This conservative reverse route does not rewrite the source inventory or
duplicate its object store. It copies only reviewed user content; save and
application compatibility decisions are deliberately out of scope.
"""
from collections import defaultdict
from pathlib import Path

from adapters import canonical_systems, classifier, detect
from core import (MigrationError, verify_backup, _collision_paths, _destination,
                  _hash_file, _install, _key, _portable, _relative, _root,
                  _separate)


def _real_child(parent, name):
    """Require the documented directory spelling and no equivalent aliases."""
    if not parent.is_dir() or parent.is_symlink():
        return None
    matches = [path for path in parent.iterdir() if _key(path.name) == _key(name)]
    if len(matches) != 1 or matches[0].name != name:
        return None
    path = matches[0]
    return path if path.is_dir() and not path.is_symlink() else None


def _target_systems(roms):
    systems = canonical_systems()
    aliases = defaultdict(list)
    if roms is not None:
        for path in sorted(roms.iterdir(), key=lambda entry: entry.name):
            canonical = systems.get(path.name.casefold())
            if canonical is not None:
                # Even a non-directory or linked duplicate is ambiguous;
                # never follow or reinterpret it as the intended ROM root.
                aliases[canonical].append(path)
    return aliases


def _mapping(record, systems, target):
    category, logical = record["category"], record["logical_path"]
    if logical is None:
        return None, "no reviewed universal content path; retained in backup", None
    if category == "game":
        parts = _relative(logical)
        if len(parts) < 2:
            return None, "game lacks a canonical system and content path", None
        candidates = systems.get(parts[0], ())
        if len(candidates) > 1:
            return None, "multiple KNULLI ROM folders match the canonical system", None
        if len(candidates) != 1:
            return None, "KNULLI target lacks an existing recognized folder for this system", None
        folder = candidates[0]
        if folder.is_symlink() or not folder.is_dir():
            return None, "KNULLI target system folder is not a real directory", None
        base = ("roms", folder.name)
        mapped = "/".join((*base, *parts[1:]))
    elif category in ("bios", "capture"):
        base = ("bios" if category == "bios" else "screenshots",)
        if _real_child(target, base[0]) is None:
            return None, f"KNULLI target lacks its existing {base[0]} directory", None
        mapped = "/".join((*base, *_relative(logical)))
    else:
        return None, "no reviewed KNULLI target mapping for this category; retained in backup", None
    if not _portable(mapped):
        return None, "target filename is not portable; retained in backup", None
    return mapped, "", base


def _preview(target, destination, record):
    """Check existing target without creating any parent directory."""
    parts = _relative(destination)
    parent = target
    for n, name in enumerate(parts):
        matches = [path for path in parent.iterdir() if _key(path.name) == _key(name)]
        if not matches:
            return "planned", ""
        if len(matches) != 1 or matches[0].name != name:
            return "conflict", "existing case or Unicode-equivalent target path"
        child = matches[0]
        if n == len(parts) - 1:
            if child.is_symlink() or not child.is_file():
                return "conflict", "existing target is not a regular file"
            if _hash_file(child)[:2] == (record["sha256"], record["size"]):
                return "unchanged", ""
            return "conflict", "existing target bytes differ"
        if child.is_symlink() or not child.is_dir():
            return "conflict", "target parent is not a real directory"
        parent = child
    raise AssertionError("empty destination")


def _base_exists(target, base):
    root = target
    for part in base:
        root = _real_child(root, part)
        if root is None:
            return False
    return True


def retarget(backup_dir, target_dir, apply=False):
    """Preview by default; explicitly apply eligible copies without replacement.

    The target schema is recognized from the existing KNULLI marker and actual
    prepared folders. No target manifest is persisted or substituted for the
    verified source manifest. A subsequent inverse migration can inventory the
    destination as a new source, while the original backup remains untouched.
    """
    archive, target = _root(backup_dir), _root(target_dir)
    _separate(archive, target)
    manifest = verify_backup(archive)
    if detect(target)["firmware"] != "knulli":
        raise MigrationError("retarget needs a prepared KNULLI directory with its exact marker")
    # Source provenance and portable categories come from the reviewed current
    # adapter, not from proposed old destination strings stored in a backup.
    approved = classifier(manifest["firmware"])
    for row in manifest["files"]:
        current = approved(row["path"])
        if current.category != row["category"] or current.logical_path != row["logical_path"]:
            raise MigrationError("verified source classification differs from current reviewed adapter")
    roms = _real_child(target, "roms")
    systems = _target_systems(roms)
    rows, bases = [], {}
    for record in manifest["files"]:
        destination, reason, base = _mapping(record, systems, target)
        row = {**record, "destination": destination, "reason": reason}
        rows.append(row)
        if destination is not None:
            bases[row["path"]] = base
    collisions = _collision_paths([row for row in rows if row["destination"] is not None])

    reports = []
    for row in rows:
        path, name = row["path"], row["destination"]
        result = {"path": path, "category": row["category"], "logical_path": row["logical_path"],
                  "destination": name}
        if name is None:
            status, reason = "retained", row["reason"]
        elif path in collisions:
            status, reason = "conflict", "multiple source mappings collide; retained in backup"
        else:
            try:
                status, reason = _preview(target, name, row)
                if apply and status == "planned":
                    # Check the prepared target namespace again before letting
                    # the core create any content subdirectories.
                    if not _base_exists(target, bases[path]):
                        status, reason = "conflict", "prepared target folder changed since planning"
                    else:
                        destination, reason = _destination(target, name)
                        if destination is None:
                            status = "conflict"
                        else:
                            status = _install(archive/"objects"/row["sha256"], destination, row)
                            reason = "existing target changed" if status == "conflict" else ""
            except (MigrationError, OSError) as exc:
                status, reason = "failed", str(exc)
        reports.append({**result, "status": status, "reason": reason})
    return {"schema": manifest["schema"], "firmware": manifest["firmware"],
            "target_firmware": "knulli", "original_target_firmware": manifest["target_firmware"],
            "applied": apply, "files": reports, "unsupported": manifest["unsupported"],
            "directories_retained": manifest["directories"],
            "review_pending": bool(manifest["unsupported"] or
                                   any(row["status"] in ("retained", "failed", "conflict") for row in reports))}
