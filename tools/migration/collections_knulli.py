"""Publish reviewed complete collections to a prepared KNULLI data projection.

Only the documented native collection file is generated. Display order and
visibility remain the frontend's own settings; original metadata is retained.
"""
from collections import Counter
import hashlib
from pathlib import Path
import tempfile

from adapters import detect
from core import (MigrationError, _collision_paths, _hash_file, _install, _key,
                  _portable, _root, _separate, verify_backup)
from metadata_preview import preview_metadata
from retarget import _mapping, _preview, _real_child, _target_systems

BASE = ("system", "configs", "emulationstation", "collections")
# Pinned CollectionSystemManager::getSystemDecls fixed built-ins.
BUILTIN = {"all", "recent", "favorites", "2players", "4players", "neverplayed",
           "retroachievements", "arcade", "vertical", "lightgun", "wheel",
           "trackball", "spinner", "collections"}


def _folder(target):
    folder = target
    for name in BASE:
        folder = _real_child(folder, name)
        if folder is None:
            raise MigrationError("KNULLI target needs its existing native collections directory")
    return folder


def _name(value):
    if not value or _key(value) in BUILTIN or "," in value or "/" in value or "\\" in value:
        return None
    candidate = f"custom-{value}.cfg"
    return candidate if _portable(candidate) else None


def retarget_collections(backup_dir, target_dir, apply=False):
    archive, target = _root(backup_dir), _root(target_dir)
    _separate(archive, target)
    if detect(target)["firmware"] != "knulli":
        raise MigrationError("collection target needs a prepared KNULLI data marker")
    manifest = verify_backup(archive)
    metadata = preview_metadata(archive)
    folder = _folder(target)
    systems = _target_systems(_real_child(target, "roms"))
    records = {row["path"]: row for row in manifest["files"]}
    routes = {}
    for row in records.values():
        if row["category"] == "game":
            destination, _, _ = _mapping(row, systems, target)
            if destination:
                routes[row["path"]] = {**row, "destination": destination}
    collisions = _collision_paths(list(routes.values()))
    names = Counter(_key(name) for c in metadata["collections"] if (name := _name(c["name"])))
    results = []
    for collection in metadata["collections"]:
        result = {"source_path": collection["source_path"], "source_sha256": collection["source_sha256"],
                  "name": collection["name"], "status": "retained", "entries": []}
        results.append(result)
        name = _name(collection["name"])
        if name is None or names[_key(name)] != 1:
            result["reason"] = "collection name is not portable or is ambiguous"
            continue
        destination = "/".join((*BASE, name))
        result["destination"] = destination
        if any(_key(item.name) == _key(collection["name"] + ".xcc") for item in folder.iterdir()):
            result["reason"] = "a filtered collection has the same target name"
            continue
        members = []
        for entry in collection["entries"]:
            if entry["status"] in ("blank", "comment"):
                continue
            row = routes.get(entry.get("source_path"))
            if (entry["status"] != "proposed" or row is None or row["path"] in collisions
                    or entry.get("source_sha256") != row["sha256"]):
                result["entries"].append({"reference": entry["reference"], "status": "held",
                                          "reason": "no unique reviewed source game"})
                continue
            try:
                state, reason = _preview(target, row["destination"], row)
            except (MigrationError, OSError) as exc:
                state, reason = "failed", str(exc)
            if state != "unchanged":
                result["entries"].append({"reference": entry["reference"], "status": "held",
                                          "reason": reason or "exact target game has not been restored"})
                continue
            members.append(row)
            result["entries"].append({"reference": entry["reference"], "status": "matched",
                                      "target_path": row["destination"], "source_sha256": row["sha256"]})
        if not members or any(row["status"] != "matched" for row in result["entries"]):
            result["reason"] = "collection is incomplete or empty; entire original retained"
            continue
        contents = ("\n".join("./" + row["destination"] for row in members) + "\n").encode("utf-8")
        digest = hashlib.sha256(contents).hexdigest()
        record = {"sha256": digest, "size": len(contents)}
        result["target_sha256"] = digest
        try:
            status, reason = _preview(target, destination, record)
            if apply and status == "planned":
                if (_folder(target) != folder or
                        any(_key(item.name) == _key(collection["name"] + ".xcc") for item in folder.iterdir()) or
                        any(_preview(target, row["destination"], row)[0] != "unchanged" for row in members)):
                    status, reason = "conflict", "target collection folder or game identities changed"
                else:
                    with tempfile.TemporaryDirectory(prefix="bird-migration-collection-") as work:
                        candidate = Path(work) / "collection.cfg"
                        candidate.write_bytes(contents)
                        sha, size, mtime = _hash_file(candidate)
                        status = _install(candidate, folder / name, {"sha256": sha, "size": size, "mtime_ns": mtime})
                        reason = "existing target changed" if status == "conflict" else ""
            result.update(status=status, reason=reason)
        except (MigrationError, OSError) as exc:
            result.update(status="failed", reason=str(exc))
    if verify_backup(archive) != manifest:
        raise MigrationError("original backup changed during collection operation")
    other = [{"source_path": row["source_path"], "source_sha256": row["source_sha256"],
              "reason": "outside native collection publication; original metadata retained"}
             for group in ("gamelists", "display_maps", "retained") for row in metadata[group]]
    return {"schema": "bird-migration-knulli-collections-v1", "firmware": manifest["firmware"],
            "target_firmware": "knulli", "applied": apply, "collections": results,
            "other_metadata_retained": other,
            "review_pending": bool(other or any(row["status"] in ("retained", "failed", "conflict")
                                               for row in results)),
            "notice": "Native file references preserve source order; KNULLI may sort the display. "
                      "No visibility settings changed; enable collections in the frontend if needed."}
