#!/usr/bin/env python3
"""Recover an original regular-file tree from a verified portable backup.

No destination firmware policy, source card, or raw media access is needed.
A new, separate output directory is required even for retries.
"""
from collections import defaultdict
from pathlib import Path

from core import (MigrationError, verify_backup, _collision_paths, _destination,
                  _install, _key, _portable, _relative, _root, _separate,
                  _sync_dir)


def _new_target(archive, path):
    raw = Path(path)
    parent = _root(raw.parent)
    if not raw.name or raw.name in (".", ".."):
        raise MigrationError("recovery needs a new named output directory")
    target = parent / raw.name
    _separate(archive, target.resolve())
    # Treat equivalent existing siblings as existing targets too, even in a
    # case-sensitive simulation. Never write into an existing directory.
    if any(_key(p.name) == _key(target.name) for p in parent.iterdir()):
        raise MigrationError("recovery output must not already exist")
    return target


def _namespace_collisions(files, directories, unsupported):
    """Extend core's file collision check to empty directories and metadata."""
    regular = [{**row, "destination": row["path"]} for row in files if _portable(row["path"])]
    collisions = _collision_paths(regular)
    aliases = defaultdict(lambda: defaultdict(set))
    # Mark every explicit directory and every original path prefix so
    # directory-only collisions cannot inadvertently create or merge trees.
    for path in [row["path"] for row in files] + directories + [row["path"] for row in unsupported]:
        parts = _relative(path)
        for n in range(1, len(parts) + 1):
            exact = parts[:n]
            folded = tuple(map(_key, exact))
            aliases[folded][exact].add(path)
    for variants in aliases.values():
        if len(variants) > 1:
            collisions.update(*variants.values())
    return collisions


def _reason(path, collisions):
    if not _portable(path):
        return "original filename is not portable; bytes or metadata retained in backup"
    if path in collisions:
        return "original paths collide by case or Unicode equivalence; retained in backup"
    return ""


def _blocked_parent(path, directories):
    parts = _relative(path)
    for n in range(1, len(parts)):
        parent = "/".join(parts[:n])
        row = directories.get(parent)
        if row is None or row["status"] not in ("planned", "created"):
            return parent
    return None


def recover_original(backup_dir, new_target, apply=False):
    """Preview or recover original paths into a wholly new directory.

    All regular-file objects are verified before the output is created. The
    original manifest and objects stay unchanged; unportable and colliding
    paths are held and link/special metadata is reported but never recreated.
    """
    archive = _root(backup_dir)
    manifest = verify_backup(archive)
    target = _new_target(archive, new_target)
    original_dirs = manifest["directories"]
    original_files = manifest["files"]
    collisions = _namespace_collisions(original_files, original_dirs, manifest["unsupported"])
    directory_reports = {}
    for path in sorted(original_dirs, key=lambda p: (len(_relative(p)), p)):
        reason = _reason(path, collisions)
        blocked = _blocked_parent(path, directory_reports)
        if blocked and not reason:
            reason = f"original parent is held for review: {blocked}"
        directory_reports[path] = {"path": path, "status": "retained" if reason else "planned",
                                   "reason": reason}

    record_reports = {}
    for row in original_files:
        path = row["path"]
        reason = _reason(path, collisions)
        blocked = _blocked_parent(path, directory_reports)
        if blocked and not reason:
            reason = f"original parent is held for review: {blocked}"
        record_reports[path] = {"path": path, "category": row["category"],
                                "status": "retained" if reason else "planned",
                                "reason": reason}

    if apply:
        # Verify_backup completed and the entire plan is known. This creates
        # only a fresh private output; other directories are never reused.
        try:
            target.mkdir(mode=0o700)
            _sync_dir(target.parent)
        except OSError as exc:
            raise MigrationError(f"cannot create fresh recovery output: {exc}") from exc

        for path, result in directory_reports.items():
            if result["status"] != "planned":
                continue
            blocked = _blocked_parent(path, directory_reports)
            if blocked:
                result.update(status="retained", reason=f"original parent did not recover: {blocked}")
                continue
            try:
                destination, reason = _destination(target, path)
                if destination is None:
                    result.update(status="conflict", reason=reason)
                    continue
                # Parents are already published in depth order. Any unexpected
                # existing leaf is a conflict rather than an implicit merge.
                destination.mkdir()
                _sync_dir(destination.parent)
                result.update(status="created")
            except FileExistsError:
                result.update(status="conflict", reason="output directory appeared during recovery")
            except (MigrationError, OSError) as exc:
                result.update(status="failed", reason=str(exc))

        for row in original_files:
            path = row["path"]
            result = record_reports[path]
            if result["status"] != "planned":
                continue
            blocked = _blocked_parent(path, directory_reports)
            if blocked:
                result.update(status="retained", reason=f"original parent did not recover: {blocked}")
                continue
            try:
                destination, reason = _destination(target, path)
                if destination is None:
                    result.update(status="conflict", reason=reason)
                    continue
                status = _install(archive/"objects"/row["sha256"], destination, row)
                result.update(status=status, reason="output file appeared during recovery" if status == "conflict" else "")
            except (MigrationError, OSError) as exc:
                result.update(status="failed", reason=str(exc))

    files = [record_reports[row["path"]] for row in original_files]
    directories = list(directory_reports.values())
    unsupported = [{**row, "status": "retained", "recovery_reason":
                    "link or special metadata only; not recreated" +
                    (("; " + _reason(row["path"], collisions)) if _reason(row["path"], collisions) else "")}
                   for row in manifest["unsupported"]]
    review = bool(unsupported or any(row["status"] in ("retained", "failed", "conflict")
                                     for row in files + directories))
    return {"schema": manifest["schema"], "firmware": manifest["firmware"],
            "operation": "recover-original", "applied": apply, "files": files,
            "directories": directories, "unsupported": unsupported,
            "review_pending": review}
