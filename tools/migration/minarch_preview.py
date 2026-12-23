"""Conservative MinUI-family raw SRAM/RTC review on verified projections.

A flat platform-tag save does not record its historical core. Current stock
launcher evidence and an explicit historical provider decision are separate.
"""
from collections import Counter
from pathlib import Path

from adapters import detect
from core import MigrationError, _collision_paths, _hash_file, _key, _portable, _root, _separate, verify_backup
from favorites import _favorite_path
from metadata_preview import Preview
from pickles_preview import _route_adapter
from retarget import _preview

# Exact stock launcher bytes at the source pins documented in README.
# A custom override or different revision is not inferred from its filename.
STOCK_PAKS = {
    ("rg35xxplus", "GB"): ("gambatte", "12911835ff080a4928318050dec01a55fc6ee2cffb849f9e061db586d75ebec3"),
    ("rg35xxplus", "GBA"): ("gpsp", "a4d303b22ac1a439d960283e0b025eb07e270c34902182aa1cda9b1d0195b649"),
    ("rg35xxplus", "FC"): ("fceumm", "57947478f6140b174d6870cbf4eb1b3a96d72b75d7b4b514513802f1c1aa9d81"),
    ("rg35xxplus", "SFC"): ("snes9x2005_plus", "cea2ef002beadccb843ed4a78708dcfc6c65857d9e927c61defea851807ab082"),
    ("rg35xxplus", "MD"): ("picodrive", "6a6315c5a292c37ed91b90fca8cc6c469fc0379f55f09d85522150a841798d75"),
    ("h700", "GB"): ("gambatte", "2386ebbe5bc34b9494ec67483d90667ecfe61c7e1120e14aadaf156d736d859d"),
    ("h700", "GBA"): ("gpsp", "15c92b97861106d080316cf03b0150ef9306447d87cdee9b70c709e78b18bff4"),
    ("h700", "FC"): ("fceumm", "d2413d93a3f5821d3d92cd3b1976884d7cca9897a46b1436116f9326198e6dcb"),
    ("h700", "SFC"): ("snes9x", "61fc186b7140c5cea6253e05e64b70bc75787d620eeb09cc049dbe24082ca6b9"),
    ("h700", "MD"): ("picodrive", "b2ac90bd2089739ff80876b441052c26209fd54220ff91b24500a3808ee28952"),
}
PLATFORMS = {"minui": "rg35xxplus", "nextui": "h700"}
ARCHIVES = {".zip", ".7z"}
PLAYLISTS = {".m3u", ".cue", ".chd", ".pbp"}


def _tag(folder):
    if "(" in folder and folder.endswith(")"):
        return folder.rsplit("(", 1)[1][:-1]
    return folder


def _current_provider(records, unsupported, platform, tag):
    override = f"Emus/{platform}/{tag}.pak/launch.sh"
    builtin = f".system/{platform}/paks/Emus/{tag}.pak/launch.sh"
    if any(override == path or override.startswith(path + "/") for path in unsupported):
        return None, "source override is not a reviewed regular launcher; no fallback"
    script = records.get(override) or records.get(builtin)
    expected = STOCK_PAKS.get((platform, tag))
    if script is None or expected is None or script["sha256"] != expected[1]:
        return None, "current launcher is missing, custom or outside reviewed source revision"
    core = expected[0]
    binary = records.get(f".system/{platform}/cores/{core}_libretro.so")
    if binary is None or not binary["size"]:
        return None, "current launcher names a core whose binary is absent from backup"
    return {"current_core": core, "launcher": script["path"], "launcher_sha256": script["sha256"],
            "core_path": binary["path"], "core_sha256": binary["sha256"]}, ""


def preview_minarch(backup_dir, target_dir, route_file, source_cores=None):
    archive, target = _root(backup_dir), _root(target_dir)
    _separate(archive, target)
    if detect(target)["firmware"] != "birdos":
        raise MigrationError("MinUI-family review needs a prepared birdOS data marker")
    review = Preview(archive)
    platform = PLATFORMS.get(review.kind)
    if platform is None:
        raise MigrationError("choose a verified MinUI or explicit NextUI backup")
    declarations = source_cores or {}
    route_file = Path(route_file)
    if route_file.name not in ("core-routes.tsv", "run-content.sh"):
        raise MigrationError("choose the reviewed target core-routes.tsv or run-content.sh")
    route_id = _hash_file(route_file)
    adapter = _route_adapter()
    try:
        routes = adapter.read_routes(route_file)
    except (SystemExit, ValueError, OSError) as exc:
        raise MigrationError("invalid target route table") from exc

    by_name, archives = {}, set()
    collisions = _collision_paths([row for row in review.records.values() if row["destination"] is not None])
    for path, record in review.records.items():
        parts = path.split("/")
        if len(parts) >= 3 and parts[0] == "Roms" and record["category"] == "game":
            tag = _tag(parts[1])
            by_name.setdefault((tag, parts[-1]), []).append(record)
            if Path(parts[-1]).suffix.lower() in ARCHIVES:
                archives.add(tag)
    # Ordinary directory ancestors are expected; only directory leaves
    # named launch.sh cannot count as an absent override.
    nonregular = {row["path"] for row in review.manifest["unsupported"]}
    nonregular.update(path for path in review.manifest["directories"] if path.endswith("/launch.sh"))
    entries = []
    for path, record in review.records.items():
        parts = path.split("/")
        if parts[0] != "Saves":
            continue
        result = {"source_path": path, "source_sha256": record["sha256"], "status": "retained"}
        entries.append(result)
        if len(parts) != 3 or Path(parts[-1]).suffix not in (".sav", ".rtc") or not _portable(path):
            result["reason"] = "unreviewed save format, nested file, or compressed/other memory data"
            continue
        tag, file = parts[1:]
        suffix = Path(file).suffix
        basename = file[:-len(suffix)]
        if Path(basename).suffix.lower() in ARCHIVES | PLAYLISTS or (review.kind == "nextui" and tag in archives):
            result["reason"] = "archive or multi-disc alternative-name mapping needs separate review"
            continue
        if not record["size"]:
            result["reason"] = "empty raw save retained"
            continue
        evidence, reason = _current_provider(review.records, nonregular, platform, tag)
        if evidence is None:
            result["reason"] = reason
            continue
        result.update(evidence)
        declared = declarations.get(tag)
        if not declared or adapter.canonical(declared) != adapter.canonical(evidence["current_core"]):
            result["reason"] = "current launcher is not historical writer proof; confirm the core that made this save"
            continue
        matching = by_name.get((tag, basename), [])
        if len(matching) != 1 or matching[0]["path"] in collisions:
            result["reason"] = "no unique original full ROM filename within the source tag"
            continue
        game = matching[0]
        parent = Path(game["path"]).parent
        if (parent / (parent.name + ".m3u")).as_posix() in review.records:
            result["reason"] = "source game has a companion multi-disc playlist; held"
            continue
        if review.game(game["path"])["status"] != "proposed":
            result["reason"] = "source ROM has no reviewed portable game mapping"
            continue
        launch, reason = _favorite_path(game, target, review.approved, review.catalog, review.extensions)
        if launch is None:
            result["reason"] = reason
            continue
        state, reason = _preview(target, game["destination"], game)
        if state != "unchanged":
            result["reason"] = reason or "target game namespace needs review"
            continue
        title = launch.removeprefix("/storage/roms/")
        route = routes.get(title.split("/", 1)[0])
        if route is None or adapter.canonical(declared) != adapter.canonical(route[0]):
            result["reason"] = "target route uses a different provider"
            continue
        output_suffix = ".srm" if suffix == ".sav" else ".rtc"
        destination = f"Saves/{route[1]}/{title}/{Path(title).stem}{output_suffix}"
        state, reason = _preview(target, destination, record)
        if state not in ("planned", "unchanged"):
            result["reason"] = "existing managed save differs or needs review: " + reason
            continue
        result.update(status="reviewable", provider=evidence["current_core"],
                      confirmed_source_core=declared, source_rom=game["path"],
                      rom_sha256=game["sha256"], birdos_route=launch, proposed_save=destination,
                      target_save_status=state, reason="current launcher, declared writer, exact ROM/provider agree; no copy")
    counts = Counter(_key(row["proposed_save"]) for row in entries if row["status"] == "reviewable")
    for row in entries:
        if row["status"] == "reviewable" and counts[_key(row["proposed_save"])] != 1:
            row.update(status="retained", reason="multiple source files map to the same managed destination")
    if _hash_file(route_file) != route_id or verify_backup(archive) != review.manifest:
        raise MigrationError("original verified backup or routes changed during review")
    return {"schema": "bird-migration-minarch-preview-v1", "firmware": review.kind,
            "applied": False, "routes_sha256": route_id[0], "items": entries,
            "notice": "Raw full-name SRAM/RTC only. Source writer is an explicit user declaration, "
                      "not authentication, exact core-build proof, or permission to overwrite."}
