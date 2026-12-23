"""Read-only current MustardOS Pickles raw SRAM/RTC compatibility review.

Use the actual source content parent and core identity; never choose a
rotated backup or import progress automatically.
"""
from collections import Counter
import importlib.util
from pathlib import Path
import re
import sys
import zlib

from adapters import detect
from core import MigrationError, _collision_paths, _hash_file, _key, _portable, _root, _separate, verify_backup
from favorites import _favorite_path
from metadata_preview import Preview, _read_verified
from saves import IMPORTER
from retarget import _preview


def _route_adapter():
    # Reuse the existing birdOS save owner's route grammar and true core
    # aliases; do not implement an independent provider resolver.
    spec = importlib.util.spec_from_file_location("migration_pickles_route_adapter", IMPORTER)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    sys.path.insert(0, str(IMPORTER.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    return module


class _CRC:
    def __init__(self):
        self.value = 0

    def write(self, chunk):
        self.value = zlib.crc32(chunk, self.value)


def _region(path):
    parts = path.split("/")
    if len(parts) < 6 or parts[:3] != ["MUOS", "pickles", "sram"]:
        return None
    suffix = Path(parts[-1]).suffix
    if suffix not in (".srm", ".rtc") or not Path(parts[-1]).stem:
        return None
    return parts[3], tuple(parts[4:-1]), Path(parts[-1]).stem, suffix


def _checksum(archive, row, records):
    sidecar = records.get(row["path"] + ".sum")
    if sidecar is None:
        return "matching source checksum is absent; retain for manual review"
    raw = _read_verified(archive, sidecar, 160)
    if raw is None:
        return "source checksum exceeds reviewed format"
    try:
        fields = raw.decode("ascii").split()
    except UnicodeError:
        return "source checksum has unreviewed encoding"
    if (len(fields) != 5 or not re.fullmatch(r"[0-9a-fA-F]{8}", fields[0])
            or not all(re.fullmatch(r"-?[0-9]+", item) for item in fields[1:])):
        return "source checksum format needs review"
    if row["size"] <= 0 or int(fields[1]) != row["size"]:
        return "source checksum length differs from preserved file"
    crc = _CRC()
    if _hash_file(archive / "objects" / row["sha256"], crc)[:2] != (row["sha256"], row["size"]):
        raise MigrationError("verified Pickles object changed during review")
    if crc.value != int(fields[0], 16):
        return "source checksum does not match live progress; no stale backup selected"
    # The source's original inode/time can change during card projection.
    # Check byte CRC and length only, plus the existing manifest SHA.
    return None


def preview_pickles(backup_dir, target_dir, route_file):
    archive, target = _root(backup_dir), _root(target_dir)
    _separate(archive, target)
    if detect(target)["firmware"] != "birdos":
        raise MigrationError("Pickles review needs a prepared birdOS data marker")
    review = Preview(archive)
    if review.kind != "muos":
        raise MigrationError("Pickles review needs a verified muOS source backup")
    route_file = Path(route_file)
    if route_file.name not in ("core-routes.tsv", "run-content.sh"):
        raise MigrationError("choose the reviewed target core-routes.tsv or run-content.sh")
    route_id = _hash_file(route_file)
    adapter = _route_adapter()
    try:
        routes = adapter.read_routes(route_file)
    except (SystemExit, ValueError, OSError) as exc:
        raise MigrationError("invalid target route table") from exc

    by_name = {}
    collisions = _collision_paths([row for row in review.records.values() if row["destination"] is not None])
    for path, row in review.records.items():
        parts = path.split("/")
        if row["category"] == "game" and len(parts) >= 3 and parts[0].casefold() == "roms":
            by_name.setdefault((tuple(parts[1:-1]), Path(parts[-1]).stem), []).append(row)
    results, others = [], []
    for path, row in review.records.items():
        region = _region(path)
        if region is None:
            if path.startswith(("MUOS/pickles/", "MUOS/save/")):
                others.append({"source_path": path, "source_sha256": row["sha256"],
                               "reason": "other source progress or metadata retained; no merge or state import"})
            continue
        provider, parent, stem, suffix = region
        result = {"source_path": path, "source_sha256": row["sha256"],
                  "provider": provider, "status": "retained"}
        results.append(result)
        if not _portable(path):
            result["reason"] = "source save path is not portable"
            continue
        checksum_reason = _checksum(archive, row, review.records)
        if checksum_reason:
            result["reason"] = checksum_reason
            continue
        candidates = by_name.get((parent, stem), [])
        if len(candidates) != 1 or candidates[0]["path"] in collisions:
            result["reason"] = "no unique exact source ROM parent/stem identity"
            continue
        game = candidates[0]
        if review.game(game["path"])["status"] != "proposed":
            result["reason"] = "source ROM has no reviewed game mapping"
            continue
        launch, reason = _favorite_path(game, target, review.approved, review.catalog, review.extensions)
        if launch is None:
            result["reason"] = reason
            continue
        status, reason = _preview(target, game["destination"], game)
        if status != "unchanged":
            result["reason"] = reason or "target namespace or content differs"
            continue
        title = launch.removeprefix("/storage/roms/")
        system = title.split("/", 1)[0]
        route = routes.get(system)
        if route is None or adapter.canonical(provider) != adapter.canonical(route[0]):
            result["reason"] = "target route does not name the same core provider"
            continue
        proposed = f"Saves/{route[1]}/{title}/{Path(title).stem}{suffix}"
        state, reason = _preview(target, proposed, row)
        if state not in ("planned", "unchanged"):
            result["reason"] = "existing managed save differs or needs review: " + reason
            continue
        result.update(status="reviewable", source_rom=game["path"], rom_sha256=game["sha256"],
                      birdos_route=launch, proposed_save=proposed, target_save_status=state,
                      reason="matching source checksum, ROM bytes and provider; no publication performed")
    destinations = Counter(_key(row["proposed_save"]) for row in results if row["status"] == "reviewable")
    for row in results:
        if row["status"] == "reviewable" and destinations[_key(row["proposed_save"])] != 1:
            row.update(status="retained", reason="multiple source progress records propose the same managed destination")
    if _hash_file(route_file) != route_id:
        raise MigrationError("target routes changed during review")
    if verify_backup(archive) != review.manifest:
        raise MigrationError("original backup changed during Pickles review")
    return {"schema": "bird-migration-pickles-preview-v1", "applied": False,
            "routes_sha256": route_id[0], "items": results, "other_retained": others,
            "review_pending": True,
            "notice": "Reviewable means matching raw source checksum, exact ROM and provider only; "
                      "not exact core-build compatibility, production authentication, or permission to overwrite saves."}
