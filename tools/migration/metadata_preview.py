"""Portable, read-only collection and artwork relationships from verified backups.

No files are installed, downloaded or opened through source path references.
Original metadata and asset bytes remain in the verified object store.
"""
import hashlib
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

from adapters import classifier, _index
from core import MigrationError, _portable, _relative, _root, verify_backup
from favorites import _list_system, _source_game, MAX_GAMELIST_BYTES
from coverplayer_preview import preview_coverplayer

MAX_LIST_BYTES = 4 * 1024 * 1024
ASSET_TAGS = ("image", "video", "marquee", "thumbnail", "fanart", "titleshot",
              "manual", "magazine", "map", "bezel", "cartridge", "boxart",
              "boxback", "wheel", "mix")
TEXT_TAGS = ("name", "desc", "rating", "releasedate", "developer", "publisher",
             "genre", "genres", "players", "family", "lang", "region")


def _identity(row):
    return {"source_path": row["path"], "source_sha256": row["sha256"], "source_size": row["size"]}


def _read_verified(root, row, maximum):
    if row["size"] > maximum:
        return None
    raw = (root / "objects" / row["sha256"]).read_bytes()
    if len(raw) != row["size"] or hashlib.sha256(raw).hexdigest() != row["sha256"]:
        raise MigrationError("verified metadata object changed before reading")
    return raw


def _safe_key(path):
    try:
        return path if _portable(path) and len(_relative(path)) >= 3 else None
    except MigrationError:
        return None


def _collection_name(kind, path):
    parts = path.split("/")
    name = parts[-1]
    if (kind == "knulli" and len(parts) == 5 and parts[:4] ==
            ["system", "configs", "emulationstation", "collections"]
            and name.startswith("custom-") and name.endswith(".cfg") and len(name) > 11):
        return name[7:-4]
    if kind == "minui" and len(parts) == 2 and parts[0] == "Collections" and name.endswith(".txt") and len(name) > 4:
        return name[:-4]
    return None


def _collection_ref(kind, reference):
    if kind == "knulli":
        # These are card namespace references, not host absolute paths.
        if reference.startswith("./roms/"):
            return _safe_key(reference[2:])
        if reference.startswith("/userdata/roms/"):
            return _safe_key(reference[len("/userdata/"):])
    elif kind == "minui" and reference.startswith("/Roms/"):
        return _safe_key(reference[1:])
    return None


class Preview:
    def __init__(self, archive):
        self.archive = _root(archive)
        self.manifest = verify_backup(self.archive)
        self.kind = self.manifest["firmware"]
        self.records = {row["path"]: row for row in self.manifest["files"]}
        self.approved = classifier(self.kind)
        self.catalog = _index().CATALOG
        self.extensions = {s.directory: tuple(e.lower() for e in s.extensions)
                           for s in self.catalog.SYSTEMS if s.directory != "Ports"}

    def game(self, path):
        if path is None:
            return {"status": "retained", "reason": "unreviewed source path syntax"}
        row = self.records.get(path)
        if row is None:
            return {"status": "unresolved", "source_path": path, "reason": "exact source ROM absent"}
        mapped = self.approved(path)
        if (row["category"] != "game" or mapped.category != "game"
                or row["logical_path"] != mapped.logical_path
                or row["destination"] != mapped.destination or mapped.destination is None):
            return {"status": "retained", **_identity(row), "reason": "no matching reviewed game mapping"}
        logical = mapped.logical_path
        system, _, name = logical.partition("/")
        if Path(name).suffix.lower() not in self.extensions.get(system, ()):
            return {"status": "retained", **_identity(row), "reason": "not a supported catalog game extension"}
        canonical = self.catalog.composed(logical)
        try:
            route = self.catalog.checked_catalog_path("/storage/roms/" + canonical, path)
        except (SystemExit, UnicodeError):
            return {"status": "retained", **_identity(row), "reason": "unrepresentable catalog path"}
        return {"status": "proposed", **_identity(row), "logical_path": logical,
                "canonical_logical_path": canonical, "birdos_route": route}

    def collection(self, row, name):
        result = {**_identity(row), "name": name, "entries": []}
        raw = _read_verified(self.archive, row, MAX_LIST_BYTES)
        if raw is None:
            return {**result, "reason": "collection exceeds review limit; original retained"}
        try:
            lines = raw.decode("utf-8").splitlines()
        except UnicodeDecodeError:
            return {**result, "reason": "unreviewed collection encoding"}
        seen = set()
        for i, original in enumerate(lines, 1):
            # Pinned KNULLI skips blank/comment/0-prefixed rows and trims
            # before resolving relative to /userdata; MinUI documents full paths.
            line = original.strip() if self.kind == "knulli" else original
            entry = {"line": i, "reference": original}
            if self.kind == "knulli" and original.startswith(("#", "0")):
                entry["status"] = "comment"
            elif not line:
                entry["status"] = "blank"
            else:
                entry.update(self.game(_collection_ref(self.kind, line)))
                path = entry.get("source_path")
                if entry["status"] == "proposed":
                    if path in seen:
                        entry["status"] = "duplicate"
                    seen.add(path)
            result["entries"].append(entry)
        return result

    def display_names(self, row):
        info = {**_identity(row), "entries": []}
        raw = _read_verified(self.archive, row, MAX_LIST_BYTES)
        if raw is None:
            return {**info, "reason": "display map exceeds review limit"}
        try:
            lines = raw.decode("utf-8").splitlines()
        except UnicodeDecodeError:
            return {**info, "reason": "unreviewed display map encoding"}
        parent = row["path"].rsplit("/", 1)[0]
        for i, original in enumerate(lines, 1):
            name, sep, label = original.partition("\t")
            entry = {"line": i, "reference": original}
            if not sep or "/" in name or "\\" in name or not label:
                entry.update(status="retained", reason="unreviewed map row")
            else:
                entry.update(self.game(_safe_key(parent + "/" + name)),
                             display_name=label, hidden=label.startswith("."))
            info["entries"].append(entry)
        return info

    def gamelist(self, row, system):
        info = {**_identity(row), "system": system, "games": []}
        raw = _read_verified(self.archive, row, MAX_GAMELIST_BYTES)
        if raw is None:
            return {**info, "reason": "gamelist exceeds review limit"}
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            return {**info, "reason": "unreadable documented XML; original retained"}
        if root.tag != "gameList":
            return {**info, "reason": "unrecognized gamelist root"}
        for entry in root.findall("game"):
            paths = entry.findall("path")
            reference = paths[0].text if len(paths) == 1 else None
            game = {"reference": reference, **self.game(_source_game(system, reference)), "assets": [],
                    "metadata": {tag: [node.text or "" for node in entry.findall(tag)]
                                 for tag in TEXT_TAGS if entry.findall(tag)}}
            for tag in ASSET_TAGS:
                for node in entry.findall(tag):
                    ref = node.text
                    path = _source_game(system, ref)
                    item = {"kind": tag, "reference": ref}
                    if path is None:
                        item.update(status="retained", reason="unreviewed asset reference")
                    elif path not in self.records:
                        item.update(status="unresolved", source_path=path, reason="asset absent from backup")
                    else:
                        asset = self.records[path]
                        item.update(_identity(asset), category=asset["category"],
                                    status="proposed" if asset["category"] == "scraped_asset" else "retained",
                                    reason="asset bytes preserved; future target mapping only")
                    game["assets"].append(item)
            info["games"].append(game)
        return info


# PaperPlane's pinned media_index.h/media_index.c define these exact
# folder/extension precedence rules. Do not substitute other frontend rules.
PAPERPLANE_MEDIA = {
    "boxart": ("picture", ("png", "jpg", "jpeg"), 0),
    ".media": ("picture", ("png",), 3),
    "video": ("video", ("mp4",), 0),
    ".videos": ("video", ("mp4",), 1),
    "labels": ("label", ("png", "jpg", "jpeg"), 0),
    "screenshots": ("screenshot", ("png", "jpg", "jpeg"), 0),
}


def _ascii_fold(value):
    # C strncasecmp/FAT's ASCII behavior is verified; avoid guessing
    # locale-specific non-ASCII equivalence in an offline projection.
    return value.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"))


def _paperplane_media(preview):
    candidates, games = defaultdict(list), defaultdict(list)
    media_records = {}
    for path, row in preview.records.items():
        parts = path.split("/")
        if len(parts) < 3 or _ascii_fold(parts[0]) != "roms":
            continue
        media = PAPERPLANE_MEDIA.get(_ascii_fold(parts[-2]))
        if len(parts) >= 4 and media is not None:
            kind, extensions, base_rank = media
            suffix = _ascii_fold(Path(parts[-1]).suffix.removeprefix("."))
            media_records[path] = row
            if suffix not in extensions or row["category"] != "scraped_asset":
                continue
            key = ("/".join(parts[:-2]), _ascii_fold(Path(parts[-1]).stem))
            candidates[key].append({**_identity(row), "kind": kind, "rank": base_rank + extensions.index(suffix)})
        elif row["category"] == "game":
            key = ("/".join(parts[:-1]), _ascii_fold(Path(parts[-1]).stem))
            games[key].append(row)
    items, seen = [], set()
    for key, rows in sorted(games.items()):
        if not candidates.get(key):
            continue
        by_kind = defaultdict(list)
        for candidate in candidates[key]:
            by_kind[candidate["kind"]].append(candidate)
            seen.add(candidate["source_path"])
        for row in rows:
            game = preview.game(row["path"])
            assets = []
            for kind, alternatives in sorted(by_kind.items()):
                ordered = sorted(alternatives, key=lambda a: (a["rank"], a["source_path"]))
                first = ordered[0]["rank"]
                ties = sum(a["rank"] == first for a in ordered) != 1
                for candidate in ordered:
                    if len(rows) != 1 or game["status"] != "proposed":
                        status, reason = "retained", "source game identity is ambiguous or unsupported"
                    elif ties and candidate["rank"] == first:
                        status, reason = "retained", "same precedence candidates collide"
                    elif ties or candidate["rank"] != first:
                        status, reason = "alternate", "higher precedence asset or unresolved winning tie"
                    else:
                        status, reason = "proposed", "source-preferred asset; target runtime mapping not implied"
                    assets.append({**candidate, "status": status, "reason": reason})
            items.append({**game, "assets": assets})
    unassociated = [{**_identity(row), "reason": "unmatched or unreviewed source media; original retained"}
                    for path, row in sorted(media_records.items()) if path not in seen]
    return items, unassociated


def preview_metadata(backup_dir):
    preview = Preview(backup_dir)
    collections, scraped, display, held = [], [], [], []
    for row in preview.records.values():
        path = row["path"]
        name = _collection_name(preview.kind, path)
        system = _list_system(path) if preview.kind == "knulli" else None
        if name is not None:
            collections.append(preview.collection(row, name))
        elif system is not None:
            scraped.append(preview.gamelist(row, system))
        elif preview.kind == "minui" and path.startswith("Roms/") and path.endswith("/map.txt"):
            display.append(preview.display_names(row))
        elif row["category"] == "favorite_collection":
            held.append({**_identity(row), "reason": "unreviewed collection/favorite metadata"})
    result = {"schema": "bird-migration-metadata-preview-v1", "firmware": preview.kind,
              "collections": collections, "gamelists": scraped, "display_maps": display,
              "retained": held, "installed": False,
              "notice": "Portable relationships only. Original objects retained; future destination "
                        "adapter must verify restored game and asset identities before publication."}
    if preview.kind == "knulli":
        result["coverplayer"] = preview_coverplayer(preview.archive, preview.records, _read_verified)
    if preview.kind == "paperplane":
        result["paperplane_media"], result["paperplane_unassociated"] = _paperplane_media(preview)
    return result
