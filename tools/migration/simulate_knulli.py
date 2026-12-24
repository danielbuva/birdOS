#!/usr/bin/env python3
"""Simulated KNULLI SD1/SD2 migration with exact active-SHARE evidence.

Only small regular image files, local backups and a new simulated birdOS
output. No real-device access, mounts, fallback, progress merging or
production image authentication.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

import simulate_card as cards
import simulate_image as fat
from knulli_share import select_active_share, _safe_image
from layout_probe import LayoutProbeError

RECEIPT = "knulli-share-backup.json"
SCHEMA = 1
ROLES = {"SD1", "SD2"}


def _filename(role, active):
    return cards.CARD_BACKUP_IMAGE if role == active else f"inactive-{role.lower()}.img"


def _expected(selection):
    selected = selection["selected"]
    return {"sha256": selection["images"][selected["role"]]["sha256"],
            "partition": selected["partition"], "offset_bytes": selected["offset_bytes"],
            "size_bytes": selected["size_bytes"], "filesystem": selected["filesystem"],
            "extent_sha256": selected["extent_sha256"], "firmware": "knulli"}


def _validate_receipt(receipt):
    if (not isinstance(receipt, dict)
            or set(receipt) != {"schema", "selection", "active_card_receipt_sha256", "images"}
            or type(receipt["schema"]) is not int or receipt["schema"] != SCHEMA
            or not isinstance(receipt["selection"], dict)
            or not isinstance(receipt["images"], dict)):
        raise fat.SimulationError("unsupported KNULLI backup completion receipt")
    selection = receipt["selection"]
    selected = selection.get("selected")
    if (selection.get("status") != "selected" or selection.get("firmware") != "knulli"
            or not isinstance(selected, dict) or selected.get("role") not in ROLES
            or not isinstance(selection.get("images"), dict)):
        raise fat.SimulationError("backup has no verified active-SHARE selection")
    active = selected["role"]
    roles = set(receipt["images"])
    if "SD1" not in roles or not roles <= ROLES or active not in roles or roles != set(selection["images"]):
        raise fat.SimulationError("backup roles do not match active-SHARE evidence")
    for role, image in receipt["images"].items():
        expected = selection["images"][role]
        if (not isinstance(image, dict) or set(image) != {"filename", "size_bytes", "sha256"}
                or not isinstance(expected, dict)
                or image["filename"] != _filename(role, active)
                or type(image["size_bytes"]) is not int
                or not 0 < image["size_bytes"] <= fat.MAX_IMAGE_BYTES
                or image["size_bytes"] != expected.get("size_bytes")
                or image["sha256"] != expected.get("sha256")
                or not isinstance(image["sha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", image["sha256"])):
            raise fat.SimulationError("backup role bytes do not match active-SHARE evidence")
    digest = receipt["active_card_receipt_sha256"]
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise fat.SimulationError("backup lacks exact active-card receipt digest")
    try:
        cards._validate_expected(_expected(selection))
    except (KeyError, TypeError) as exc:
        raise fat.SimulationError("backup lacks exact selected partition evidence") from exc
    return receipt


def _verify_origins(roles, report):
    for role, (path, identity) in roles.items():
        expected = report["images"][role]
        if identity[2] != expected["size_bytes"] or fat._read(path, identity) != expected["sha256"]:
            raise fat.SimulationError(f"original {role} image differs from selection evidence")


def verify_knulli_backup(backup_dir, *, workspace_parent=None, cli=fat.CLI):
    """Recheck both local raw originals and independently rederive selection."""
    backup = cards._backup_root(backup_dir)
    marker = backup / RECEIPT
    if not marker.is_file() or marker.is_symlink():
        raise fat.SimulationError("KNULLI backup incomplete: no role completion receipt")
    _, receipt_id = fat._image(marker)
    if receipt_id[2] > 1 << 20:
        raise fat.SimulationError("KNULLI role receipt is unexpectedly large")
    with cards._open_checked(marker, receipt_id) as stream:
        receipt = _validate_receipt(json.load(stream))
        cards._still_same(marker, stream, receipt_id)
    active = receipt["selection"]["selected"]["role"]
    active_receipt = backup / cards.CARD_BACKUP_RECEIPT
    card = cards.verify_card_backup(backup, cli=cli)["receipt"]
    if (fat._digest(active_receipt) != receipt["active_card_receipt_sha256"]
            or card["sha256"] != receipt["images"][active]["sha256"]
            or card["size_bytes"] != receipt["images"][active]["size_bytes"]
            or card["selected_data"]["offset_bytes"] != receipt["selection"]["selected"]["offset_bytes"]
            or card["selected_data"]["size_bytes"] != receipt["selection"]["selected"]["size_bytes"]):
        raise fat.SimulationError("active raw/data backup differs from KNULLI role receipt")

    archives = {}
    for role, image in receipt["images"].items():
        archive = backup / image["filename"]
        if not archive.is_file() or archive.is_symlink():
            raise fat.SimulationError(f"KNULLI backup missing original {role} raw image")
        archives[role] = _safe_image(archive)
    report = receipt["selection"]
    _verify_origins(archives, report)
    # Reuse the source-backed selector rather than reconstructing its grammar,
    # UUID rules or actual partition-number rules here.
    observed = select_active_share(archives["SD1"][0],
                                   archives["SD2"][0] if "SD2" in archives else None,
                                   workspace_parent=workspace_parent or backup.parent, cli=cli)
    if observed != report:
        raise fat.SimulationError("archived roles do not reproduce the recorded active-SHARE selection")
    _verify_origins(archives, report)
    if (fat._digest(active_receipt) != receipt["active_card_receipt_sha256"]
            or fat._identity(marker.lstat()) != receipt_id):
        raise fat.SimulationError("role completion receipt changed during verification")
    return {"verified": True, "simulated": True, "receipt": receipt}


def _retain_roles(backup_dir, roles, selection, workspace_parent, cli):
    """Publish only the inactive raw copy; the active original already exists."""
    backup = cards._backup_root(backup_dir)
    marker = fat._new_path(backup / RECEIPT)
    active = selection["selected"]["role"]
    _verify_origins(roles, selection)
    active_receipt = backup / cards.CARD_BACKUP_RECEIPT
    cards.verify_card_backup(backup, cli=cli)
    active_sha = fat._digest(active_receipt)
    images = {role: {"filename": _filename(role, active),
                     "size_bytes": selection["images"][role]["size_bytes"],
                     "sha256": selection["images"][role]["sha256"]} for role in roles}
    receipt = {"schema": SCHEMA, "selection": selection, "images": images,
               "active_card_receipt_sha256": active_sha}
    try:
        inactive_size = sum(images[role]["size_bytes"] for role in roles if role != active)
        if shutil.disk_usage(backup).free < inactive_size + (1 << 20):
            raise fat.SimulationError("insufficient space to retain both original roles")
        with tempfile.TemporaryDirectory(prefix=".bird-knulli-escrow-", dir=backup) as temp:
            temp = Path(temp)
            for role, (source, identity) in roles.items():
                if role == active:
                    continue
                image = images[role]
                target = fat._new_path(backup / image["filename"])
                staged = temp / image["filename"]
                fat._copy_image(source, identity, image["sha256"], staged)
                staged.chmod(0o600)
                with staged.open("rb") as stream:
                    os.fsync(stream.fileno())
                if fat._digest(staged) != image["sha256"]:
                    raise fat.SimulationError(f"inactive {role} raw copy did not verify")
                os.link(staged, target)
                fat._sync_directory(backup)
            _verify_origins(roles, selection)
            if fat._digest(active_receipt) != active_sha:
                raise fat.SimulationError("active completion receipt changed before role escrow")
            # Re-run the selector on the completed archived role images before
            # making a completion marker. If a role copy or selection is
            # incomplete, no marker and no new target are authorized.
            archived = {role: backup / image["filename"] for role, image in images.items()}
            observed = select_active_share(archived["SD1"], archived.get("SD2"),
                                           workspace_parent=workspace_parent, cli=cli)
            if observed != selection:
                raise fat.SimulationError("completed role images do not reproduce the selected SHARE")
            receipt_stage = temp / RECEIPT
            with receipt_stage.open("x", encoding="utf-8") as stream:
                os.fchmod(stream.fileno(), 0o600)
                json.dump(receipt, stream, indent=2, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.link(receipt_stage, marker)
            fat._sync_directory(backup)
        return verify_knulli_backup(backup, workspace_parent=workspace_parent, cli=cli)
    except (fat.SimulationError, LayoutProbeError, OSError, ValueError) as exc:
        raise fat.SimulationError(f"KNULLI role backup incomplete; no target authorized: {exc}") from exc


def simulate_knulli(sd1, seed, expected_seed_sha, backup, output, *, sd2=None,
                     workspace_parent, cli=fat.CLI):
    """Migrate exactly one configured SHARE, never combine source data trees."""
    # Preflight output/backup names before reading/projecting any data.
    backup_path, output_path = fat._new_path(backup), fat._new_path(output)
    if backup_path == output_path:
        raise fat.SimulationError("backup and output must be separate")
    roles = {"SD1": _safe_image(sd1)}
    if sd2 is not None:
        roles["SD2"] = _safe_image(sd2)
    seed_path, seed_id = _safe_image(seed)
    if len({identity[:2] for _, identity in roles.values()} | {seed_id[:2]}) != len(roles) + 1:
        raise fat.SimulationError("source role images and seed must be distinct regular images")
    selection = select_active_share(roles["SD1"][0],
                                    roles["SD2"][0] if "SD2" in roles else None,
                                    workspace_parent=workspace_parent, cli=cli)
    if selection["status"] != "selected":
        raise fat.SimulationError(f"active SHARE held: {selection['reason']}", selection)
    _verify_origins(roles, selection)
    active = selection["selected"]["role"]
    role_backup = None

    def retain_all(verified_backup):
        nonlocal role_backup
        role_backup = _retain_roles(verified_backup, roles, selection, workspace_parent, cli)

    def verify_before_publish(verified_backup):
        _verify_origins(roles, selection)
        if (role_backup is None or verify_knulli_backup(
                verified_backup, workspace_parent=workspace_parent, cli=cli) != role_backup):
            raise fat.SimulationError("complete KNULLI role backup no longer verifies")
        _verify_origins(roles, selection)
        if fat._read(seed_path, seed_id) != expected_seed_sha:
            raise fat.SimulationError("original seed changed after active-SHARE selection")

    result = cards.simulate_card(roles[active][0], seed_path, expected_seed_sha,
                                 backup_path, output_path, cli=cli,
                                 expected_source_selection=_expected(selection),
                                 after_verified_card_backup=retain_all,
                                 before_publish=verify_before_publish)
    return {**result, "selection": selection, "knulli_role_backup": role_backup["receipt"],
            "all_presented_roles_preserved": True,
            "inactive_data_not_merged": True}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["verify-backup"]:
        parser = argparse.ArgumentParser(prog="simulate_knulli.py verify-backup")
        parser.add_argument("backup", type=Path)
        parser.add_argument("--workdir", type=Path)
        args = parser.parse_args(argv[1:])
        run = lambda: verify_knulli_backup(args.backup, workspace_parent=args.workdir)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("sd1", type=Path)
        parser.add_argument("seed", type=Path)
        parser.add_argument("expected_seed_sha")
        parser.add_argument("backup", type=Path)
        parser.add_argument("output", type=Path)
        parser.add_argument("--sd2", type=Path)
        parser.add_argument("--workdir", type=Path, required=True)
        args = parser.parse_args(argv)
        run = lambda: simulate_knulli(args.sd1, args.seed, args.expected_seed_sha,
                                      args.backup, args.output, sd2=args.sd2,
                                      workspace_parent=args.workdir)
    try:
        print(json.dumps(run(), indent=2, sort_keys=True))
    except (fat.SimulationError, LayoutProbeError, OSError, ValueError) as exc:
        error = {"verified": False, "simulated": True, "error": str(exc)}
        if isinstance(exc, fat.SimulationError) and exc.report is not None:
            error["report"] = exc.report
        print(json.dumps(error, indent=2, sort_keys=True), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
