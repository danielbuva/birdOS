"""Read-only configurator recommendations from a verified migration backup.

This is not a card or source-build plan, an image signature, or authorization
for installation. It never mutates a configuration or deselects anything.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from core import MigrationError, verify_backup
from saves import SUPPORTED as SAVE_IMPORT_FIRMWARES, _candidate as save_candidate

CATALOG = Path(__file__).resolve().parents[2] / "site/catalog.json"
# These are the migration data model's logical media folders, not a provider
# list. Option availability, dependencies and physical parts come from catalog.
MEDIA_OPTIONS = {"LISTEN": "music", "READ": "books", "WATCH": "movies"}
AVAILABLE_STATUS = {"supported", "untested"}


def _unique_rows(rows, label):
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise MigrationError(f"catalog {label} must be a list of objects")
    indexed = {}
    for row in rows:
        key = row.get("id")
        if not isinstance(key, str) or not key or key in indexed:
            raise MigrationError(f"catalog has missing or repeated {label} id")
        indexed[key] = row
    return indexed


def _strings(value, label):
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise MigrationError(f"catalog {label} must contain strings")
    return value


def _closure(seed, rows, what):
    """Expand explicit dependencies only, not the rest of the catalog."""
    seen, missing = set(), set()
    todo = list(seed)
    while todo:
        key = todo.pop()
        if key in seen:
            continue
        seen.add(key)
        if key not in rows:
            missing.add(key)
            continue
        todo.extend(_strings(rows[key].get("requires"), f"{what} requirements"))
    return seen - missing, missing


def _catalog_index(catalog):
    if not isinstance(catalog, dict) or catalog.get("schema") != 1:
        raise MigrationError("unsupported configurator catalog schema")
    options = _unique_rows(catalog.get("options"), "option")
    offer, source = catalog.get("offer"), catalog.get("source")
    if not isinstance(offer, dict) or not isinstance(source, dict):
        raise MigrationError("catalog offer/source metadata absent")
    choices = _unique_rows(offer.get("choices"), "card choice")
    hidden = set(_strings(offer.get("hidden"), "hidden options"))
    tried = set(_strings(offer.get("tried"), "tried options"))
    source_options = set(_strings(source.get("options"), "source options"))
    profiles = _strings(source.get("profiles"), "source profiles")
    parts = offer.get("parts")
    if not isinstance(parts, dict) or not isinstance(parts.get("zip"), bool) or not isinstance(parts.get("source"), bool):
        raise MigrationError("catalog offer mode absent")
    folders, covers = {}, {}
    part_sizes = {}
    for key, row in options.items():
        if not isinstance(row.get("status"), str):
            raise MigrationError("catalog option status absent")
        _strings(row.get("requires"), "option requirements")
        _strings(row.get("bios"), "option BIOS requirements")
        folder = row.get("folder")
        if folder is not None:
            if not isinstance(folder, str) or not folder or folder.casefold() in folders:
                raise MigrationError("catalog has ambiguous logical system folders")
            folders[folder.casefold()] = key
    for key, row in choices.items():
        if (not isinstance(row.get("part"), str) or not row["part"] or
                not isinstance(row.get("bytes"), int) or isinstance(row["bytes"], bool) or row["bytes"] < 0):
            raise MigrationError("catalog card-part metadata absent")
        old = part_sizes.setdefault(row["part"], row["bytes"])
        if old != row["bytes"]:
            raise MigrationError("catalog disagrees on shared card-part size")
        _strings(row.get("requires"), "card choice requirements")
        for option in _strings(row.get("covers"), "covered options"):
            if option not in options or option in covers:
                raise MigrationError("catalog has ambiguous or unknown card-part coverage")
            covers[option] = key
    return options, choices, folders, covers, hidden, tried, source_options, profiles, offer


def recommend_manifest(manifest, catalog, catalog_sha256):
    """Derive suggestions from a manifest already verified by the caller."""
    options, choices, folders, covers, hidden, tried, source_options, profiles, offer = _catalog_index(catalog)
    # The public configurator's offered() sees every covered option as split,
    # even if the corresponding choice is hidden. Hidden is not base.
    card_parts_mode = not offer["parts"]["zip"]
    source_packs = "packs" in profiles
    files = manifest["files"]
    firmware = manifest["firmware"]
    observations = defaultdict(Counter)
    unmapped = Counter()
    bios_paths, restorable_bios = set(), set()
    saves = [row for row in files if row["category"] == "save" and row["destination"] is None]
    candidates = []
    for row in files:
        category, logical = row["category"], row.get("logical_path")
        if category == "bios" and isinstance(logical, str):
            bios_paths.add(logical)
            if row.get("destination") == f"ROMS/bios/{logical}":
                restorable_bios.add(logical)
            continue
        if category not in ("game", "media"):
            continue
        if not isinstance(logical, str) or "/" not in logical:
            unmapped[category] += 1
            continue
        root = logical.split("/", 1)[0]
        option = folders.get(root.casefold()) if category == "game" else MEDIA_OPTIONS.get(root.upper())
        system = options[option]["folder"] if option in options and category == "game" else root.upper()
        # The output tracks observed files, which may include ordinary sidecars
        # or files held for manual review; it is not a count of playable titles.
        count = observations[(category, system, option)]
        count["files"] += 1
        if row["destination"] is not None:
            count["mapped_files"] += 1
        else:
            count["retained_files"] += 1
    if firmware in SAVE_IMPORT_FIRMWARES:
        candidates = [row for row in saves if save_candidate(firmware, row["path"]) == "battery"]
    if candidates:
        observations[("tool", "SAVE_IMPORT", "save-import")]["files"] = len(candidates)
        observations[("tool", "SAVE_IMPORT", "save-import")]["retained_files"] = len(candidates)

    public_choices, all_candidates, source_selected = set(), set(), set()
    observed_options = defaultdict(set)
    observed = []
    for (category, system, key), count in sorted(observations.items(), key=lambda item: (item[0][0], item[0][1], item[0][2] or "")):
        record = {"category": category, "logical_system": system, "option": key,
                  "observed_files": count["files"], "mapped_files": count["mapped_files"],
                  "retained_files": count["retained_files"]}
        row = options.get(key)
        if row is None:
            record.update(status="unsupported", tried=False,
                          card={"kind": "unsupported", "reason": "No corresponding catalog option"},
                          source={"selectable": False, "reason": "No corresponding catalog option"},
                          bios_missing_from_backup=[])
            observed.append(record)
            continue
        required_bios = row["bios"]
        record.update(status=row["status"], tried=key in tried, hidden=key in hidden,
                      bios_required=sorted(required_bios),
                      bios_missing_from_backup=sorted(b for b in required_bios if b not in bios_paths),
                      bios_retained_only=sorted(b for b in required_bios if b in bios_paths and b not in restorable_bios),
                      bios_case_variants={b: sorted(p for p in bios_paths if p.casefold() == b.casefold())
                                          for b in required_bios if b not in bios_paths and any(p.casefold() == b.casefold() for p in bios_paths)})
        required_options, missing_options = _closure([key], options, "option")
        unavailable = sorted(missing_options | {o for o in required_options if options[o]["status"] not in AVAILABLE_STATUS})
        hidden_options = sorted(required_options & hidden)
        card_seed = {covers[o] for o in required_options if o in covers}
        card_required, missing_choices = _closure(card_seed, choices, "card choice")
        hidden_choices = sorted(card_required & hidden)
        for part_choice in card_required:
            observed_options[part_choice].add(key)
        if card_parts_mode:
            all_candidates |= card_required
        if unavailable:
            card = {"kind": "unsupported", "reason": "Unavailable catalog option or dependency", "unavailable_options": unavailable}
        elif not card_parts_mode:
            card = {"kind": "legacy_zip", "reason": "Optional card-part controls do not apply in this offer mode"}
        elif missing_choices or hidden_options or hidden_choices:
            card = {"kind": "hidden_or_unavailable", "reason": "Option or required choice is not publicly offered",
                    "hidden_options": hidden_options, "hidden_choices": hidden_choices,
                    "missing_choices": sorted(missing_choices)}
        elif card_required:
            card = {"kind": "optional", "reason": "Existing optional card-part choice"}
            public_choices |= card_required
        else:
            card = {"kind": "base", "reason": "Included per current catalog: supported/untested, not hidden, not split"}
        card["choice_ids"] = sorted(card_required) if card_parts_mode else []
        record["card"] = card
        absent_source = sorted(required_options - source_options)
        if not source_packs or unavailable or hidden_options or absent_source:
            source = {"selectable": False, "reason": "Not a currently supported source-pack option/dependency",
                      "missing_source_options": absent_source, "hidden_options": hidden_options,
                      "unavailable_options": unavailable}
        else:
            source = {"selectable": True, "required_options": sorted(required_options)}
            source_selected |= required_options
        record["source"] = source
        observed.append(record)

    part_candidates = []
    parts = {}
    for key in sorted(all_candidates):
        item = choices[key]
        entry = {"choice": key, "part": item["part"], "bytes": item["bytes"],
                 "name": item.get("name", key), "hidden": key in hidden,
                 "required_by_observed_options": sorted(observed_options[key]),
                 "requires": sorted(item["requires"]), "proposed": key in public_choices}
        part_candidates.append(entry)
        if key in public_choices:
            part = parts.setdefault(item["part"], {"part": item["part"], "bytes": item["bytes"], "choice_ids": []})
            part["choice_ids"].append(key)
    selected_parts = [parts[p] for p in sorted(parts)]
    # `offer.download` describes a published release in the catalog; it is not
    # checked over a network or authenticated by this read-only preview.
    download = offer.get("download")
    return {"schema": "bird-migration-selection-v1", "catalog_sha256": catalog_sha256,
            "source_firmware": firmware, "target_firmware": manifest["target_firmware"],
            "offer": {"version": offer.get("version"), "stage": offer.get("stage"),
                      "download": download, "download_available": download is not None,
                      "download_status": "catalog_declared_unverified" if download is not None else "not_offered",
                      "mode": "card_parts" if card_parts_mode else "legacy_zip"},
            "download_available": download is not None,
            "observed": observed, "unmapped_files": dict(sorted(unmapped.items())),
            "card_part_choices": sorted(public_choices), "card_parts": selected_parts,
            "card_part_candidates": part_candidates,
            "card_parts_bytes": sum(p["bytes"] for p in selected_parts),
            "source_option_selections": sorted(source_selected),
            "source_offer_available": bool(offer["parts"]["source"]),
            "save_import": {"retained_save_files": len(saves), "candidate_battery_paths": len(candidates),
                            "source_layout_supported": firmware in SAVE_IMPORT_FIRMWARES,
                            "candidate_only": bool(candidates), "compatibility_proven": False,
                            "reason": "Exact provider/target route still requires save-import preview; states are not inferred"},
            "notice": "Positive recommendations only. Do not deselect unobserved capabilities. BIOS names indicate backup presence, not authenticity or compatibility. No configuration, release or image was changed."}


def recommend_selection(backup_dir, catalog_path=None):
    """Verify backup bytes, read the selected catalog, and return a preview."""
    manifest = verify_backup(Path(backup_dir))
    try:
        content = Path(catalog_path or CATALOG).read_bytes()
        catalog = json.loads(content)
    except (OSError, ValueError) as exc:
        raise MigrationError(f"cannot read configurator catalog: {exc}") from exc
    return recommend_manifest(manifest, catalog, hashlib.sha256(content).hexdigest())
