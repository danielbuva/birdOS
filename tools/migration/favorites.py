#!/usr/bin/env python3
"""Translate reviewed KNULLI ES favorites from a verified desktop backup.

Only ordinary documented gamelists are recognized. Collections, ambiguous
records and unresolved games remain in the backup. The explicit target is a
prepared, quiescent birdOS directory projection, never a raw device.
"""
from collections import defaultdict
import hashlib
from pathlib import Path
import tempfile
from xml.etree import ElementTree as ET

from adapters import classifier, detect, _index
from core import (MigrationError, verify_backup, _hash_file, _install,
                  _portable, _relative, _root, _separate, _collision_paths)

MAX_GAMELIST_BYTES = 32 * 1024 * 1024
FAVORITES = "Bird/state/favorites.txt"


def _list_system(path):
    parts = path.split("/")
    if len(parts) == 3 and parts[0] == "roms" and parts[-1] == "gamelist.xml":
        return parts[1]
    if (len(parts) == 6 and parts[:4] == ["system", "configs", "emulationstation", "gamelists"]
            and parts[-1] == "gamelist.xml"):
        return parts[4]
    return None


def _collection(path):
    parts = path.split("/")
    return (len(parts) == 5 and parts[:4] ==
            ["system", "configs", "emulationstation", "collections"]
            and parts[-1].startswith("custom-") and parts[-1].endswith(".cfg"))


def _hold(path, reason, reference=None):
    row = {"path": path, "reason": reason}
    if reference is not None:
        row["reference"] = reference
    return row


def _source_game(system, reference):
    # EmulationStation can store paths relative to the system ROM root
    # or absolute under KNULLI's /userdata. Interpret the documented card
    # namespace only as a manifest key: never open an absolute host path.
    if not isinstance(reference, str):
        return None
    prefix = f"/userdata/roms/{system}/"
    if reference.startswith("./"):
        rel = reference[2:]
    elif reference.startswith(prefix):
        rel = reference[len(prefix):]
    else:
        return None
    try:
        if not _portable(rel):
            return None
        parts = _relative(rel)
    except MigrationError:
        return None
    return "/".join(("roms", system, *parts))


def _read_list(backup, row, system, retained):
    path = row["path"]
    if row["size"] > MAX_GAMELIST_BYTES:
        retained.append(_hold(path, "gamelist exceeds the prototype's 32 MiB review limit"))
        return None
    # verify_backup has checked every object's bytes. Read again against the
    # recorded identity so the parser receives the exact verified metadata.
    raw = (backup / "objects" / row["sha256"]).read_bytes()
    if len(raw) != row["size"] or hashlib.sha256(raw).hexdigest() != row["sha256"]:
        raise MigrationError("verified gamelist object changed before parsing")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        retained.append(_hold(path, "gamelist could not be read as documented XML"))
        return None
    if root.tag != "gameList":
        retained.append(_hold(path, "unrecognized gamelist root"))
        return None
    positive, negative = set(), set()
    for entry in root.findall("game"):
        fav = entry.findall("favorite")
        marker = fav[0].text if len(fav) == 1 else None
        paths = entry.findall("path")
        ref = paths[0].text if len(paths) == 1 else None
        source_game = _source_game(system, ref)
        if len(fav) > 1 or len(fav) == 1 and marker not in ("true", "false"):
            retained.append(_hold(path, "unrecognized or conflicting favorite marker", ref))
            if source_game:
                negative.add(source_game)
            continue
        if marker != "true":
            if source_game:
                negative.add(source_game)
            continue
        if source_game is None:
            retained.append(_hold(path, "favorite path is outside the reviewed source card path format", ref))
            continue
        positive.add(source_game)
    for game in sorted(positive & negative):
        retained.append(_hold(path, "duplicate gamelist entries disagree on favorite status", game))
    return positive - negative


def _existing_path(root, relative):
    """Read-only lookup without following directory or file links."""
    path = root
    for part in _relative(relative):
        path = path / part
        if path.is_symlink():
            return None
    return path


def _favorite_path(record, target, approved, catalog, extensions):
    mapped = approved(record["path"])
    if (record["category"] != "game" or mapped.category != "game"
            or record["logical_path"] != mapped.logical_path
            or record["destination"] != mapped.destination or mapped.destination is None
            or not mapped.destination.startswith("ROMS/")):
        return None, "source ROM has no matching reviewed target game mapping"
    relative = mapped.destination.removeprefix("ROMS/")
    system, _, filename = relative.partition("/")
    if not filename or Path(filename).suffix.lower() not in extensions.get(system, ()):
        return None, "mapped file is not eligible for the current birdOS game catalog"
    # Canonical catalogue keys are NFC even when the originating computer uses
    # decomposed filenames. Require the actual target bytes at the key too;
    # don't advertise a canonical path that a projected filesystem cannot open.
    canonical = catalog.composed(relative)
    try:
        launch = catalog.checked_catalog_path(f"/storage/roms/{canonical}", record["path"])
    except (SystemExit, UnicodeError):
        return None, "mapped name cannot be represented in the birdOS favorites protocol"
    if not _portable(relative):
        return None, "mapped target path is not portable"
    expected = (record["sha256"], record["size"])
    for name in sorted({mapped.destination, "ROMS/" + canonical}):
        candidate = _existing_path(target, name)
        if candidate is None or not candidate.is_file():
            return None, "exact mapped ROM or its canonical catalog path is absent on the target"
        if _hash_file(candidate)[:2] != expected:
            return None, "target ROM bytes differ from the verified source"
    return launch, ""


def _report(kind, status, proposed, eligible, held, collections, *, applied=False):
    return {"firmware": kind, "target_firmware": "birdos", "status": status,
            "applied": applied, "destination": FAVORITES, "proposed_entries": proposed,
            "eligible": eligible, "retained": held, "collections_retained": collections,
            "review_pending": bool(held or collections or status in ("conflict", "unsupported"))}


def import_favorites(backup_dir, target_dir, apply=False):
    """Preview or publish an exact favorites file without replacing existing data."""
    archive, target = _root(backup_dir), _root(target_dir)
    _separate(archive, target)
    manifest = verify_backup(archive)
    if manifest["target_firmware"] != "birdos":
        raise MigrationError("backup target is not birdOS")
    kind = manifest["firmware"]
    if kind != "knulli":
        held = [_hold(row["path"], "no reviewed favorites adapter for this firmware")
                for row in manifest["files"] if row["category"] == "favorite_collection"
                or row["path"].rsplit("/", 1)[-1] == "gamelist.xml"]
        return _report(kind, "unsupported", [], [], held, [])
    if detect(target)["firmware"] != "birdos":
        raise MigrationError("target needs a recognized birdOS data layout marker")
    target_file = _existing_path(target, FAVORITES)
    if target_file is None or not target_file.parent.is_dir():
        raise MigrationError("target needs the prepared Bird/state directory")

    records = {row["path"]: row for row in manifest["files"]}
    retained, collections, lists = [], [], defaultdict(list)
    for path, row in records.items():
        system = _list_system(path)
        if system is not None:
            lists[system].append((path, _read_list(archive, row, system, retained)))
        elif _collection(path):
            collections.append(_hold(path, "custom collection retained verbatim; no birdOS collection reader"))
        elif path.rsplit("/", 1)[-1] == "gamelist.xml":
            retained.append(_hold(path, "gamelist is outside the reviewed KNULLI locations"))
    approved = classifier("knulli", "birdos")
    catalog = _index().CATALOG
    extensions = {system.directory: tuple(ext.lower() for ext in system.extensions)
                  for system in catalog.SYSTEMS if system.directory != "Ports"}
    collisions = _collision_paths([row for row in records.values() if row["destination"] is not None])
    eligible = []
    for system in sorted(lists):
        gamelists = lists[system]
        positive = set().union(*(games for _, games in gamelists if games is not None))
        for game in sorted(positive):
            if any(games is None or game not in games for _, games in gamelists):
                retained.append(_hold(game, "multiple source gamelists disagree or need review"))
                continue
            row = records.get(game)
            if row is None:
                retained.append(_hold(game, "exact source ROM is absent from the verified backup"))
                continue
            if game in collisions:
                retained.append(_hold(game, "source mappings collide; restore requires review"))
                continue
            live, reason = _favorite_path(row, target, approved, catalog, extensions)
            if live is None:
                retained.append(_hold(game, reason))
                continue
            eligible.append({"source": game, "destination": live,
                             "gamelists": sorted(path for path, _ in gamelists)})
    # If two raw source names collapse onto one live path, do not silently
    # choose one; the rest of the migration has the same no-merge policy.
    by_path = defaultdict(list)
    for row in eligible:
        by_path[row["destination"]].append(row)
    eligible = []
    for _, rows in sorted(by_path.items()):
        if len(rows) == 1:
            eligible.extend(rows)
        else:
            retained.extend(_hold(row["source"], "multiple source games map to one favorite path")
                            for row in rows)
    proposed = [row["destination"] for row in eligible]
    retained.sort(key=lambda row: (row["path"], row["reason"], row.get("reference") or ""))
    collections.sort(key=lambda row: row["path"])
    if not proposed:
        return _report(kind, "nothing-to-import", proposed, eligible, retained, collections)
    contents = ("\n".join(proposed) + "\n").encode("utf-8")
    if target_file.exists():
        if (not target_file.is_file() or
                _hash_file(target_file)[:2] != (hashlib.sha256(contents).hexdigest(), len(contents))):
            return _report(kind, "conflict", proposed, eligible, retained, collections)
        return _report(kind, "unchanged", proposed, eligible, retained, collections)
    if not apply:
        return _report(kind, "planned", proposed, eligible, retained, collections)

    # Use the migration core's verified same-filesystem no-replace publication.
    # The generated candidate exists only in private scratch, not in the
    # backup, so the original metadata and object store remain unchanged.
    with tempfile.TemporaryDirectory(prefix="bird-migration-favorites-") as tmp:
        candidate = Path(tmp) / "favorites.txt"
        candidate.write_bytes(contents)
        sha, size, mtime = _hash_file(candidate)
        status = _install(candidate, target_file,
                          {"sha256": sha, "size": size, "mtime_ns": mtime})
    return _report(kind, status, proposed, eligible, retained, collections,
                   applied=status == "restored")
