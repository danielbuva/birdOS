#!/usr/bin/env python3
"""Desktop migration engine for disposable card-directory projections.

No physical disk access or privileged commands. Backups and verified restores
are deliberately separate steps; target must be a prepared birdOS data tree.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from adapters import FIRMWARES, classifier, detect
from core import MigrationError, backup, inventory, restore, verify_backup
from favorites import import_favorites
from saves import import_saves
from retarget import retarget
from collections_knulli import retarget_collections
from settings import import_settings
from selection import recommend_selection
from metadata_preview import preview_metadata
from pickles_preview import preview_pickles
from pickles_import import import_pickles
from minarch_preview import preview_minarch
from minarch_import import import_minarch
from recover import recover_original


def result(value):
    print(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True))


def source_kind(path, explicit):
    if not path.is_dir() or path.is_symlink():
        raise MigrationError("source must be an existing projected card directory")
    evidence = detect(path)
    if explicit and evidence["firmware"] not in ("unknown", explicit):
        raise MigrationError("explicit firmware conflicts with a recognized source marker")
    if explicit and len(evidence["candidates"]) > 1:
        raise MigrationError("conflicting firmware markers; isolate the intended data volume")
    return explicit or evidence["firmware"], evidence


def summarize(manifest):
    counts = Counter(row["category"] for row in manifest["files"])
    return {"firmware": manifest["firmware"], "target_firmware": manifest["target_firmware"],
            "files": len(manifest["files"]), "bytes": sum(row["size"] for row in manifest["files"]),
            "categories": dict(counts),
            "unique_bytes": sum({row["sha256"]: row["size"] for row in manifest["files"]}.values()),
            "unsupported": len(manifest["unsupported"]),
            "directories": len(manifest["directories"]),
            "automatic": sum(row["destination"] is not None for row in manifest["files"]),
            "backup_only": sum(row["destination"] is None for row in manifest["files"])}


def plan(source, explicit=None):
    kind, evidence = source_kind(source, explicit)
    manifest = inventory(source, classifier(kind), firmware=kind, target_firmware="birdos")
    return manifest, evidence


def prepare_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("detect", "plan", "backup"):
        sub = subparsers.add_parser(name)
        sub.add_argument("source", type=Path)
        if name != "detect":
            sub.add_argument("--from", dest="firmware", choices=FIRMWARES,
                             help="explicit identification when a generic layout is ambiguous")
        if name == "backup":
            sub.add_argument("backup", type=Path, help="new backup directory outside source")
    subparsers.add_parser("verify").add_argument("backup", type=Path)
    subparsers.add_parser("recommend").add_argument("backup", type=Path)
    subparsers.add_parser("metadata").add_argument("backup", type=Path)
    pickles = subparsers.add_parser("pickles-preview")
    pickles.add_argument("backup", type=Path)
    pickles.add_argument("target", type=Path)
    pickles.add_argument("routes", type=Path)
    pickles_copy = subparsers.add_parser("pickles-import")
    pickles_copy.add_argument("backup", type=Path)
    pickles_copy.add_argument("target", type=Path)
    pickles_copy.add_argument("routes", type=Path)
    pickles_copy.add_argument("--apply", action="store_true", help="publish reviewed same-provider raw saves")
    pickles_copy.add_argument("--expected-plan", help="exact plan SHA-256 from reviewed preview")
    for action in ("minarch-preview", "minarch-import"):
        minarch = subparsers.add_parser(action)
        minarch.add_argument("backup", type=Path)
        minarch.add_argument("target", type=Path)
        minarch.add_argument("routes", type=Path)
        minarch.add_argument("--source-core", action="append", default=[], help="confirm historical TAG=CORE writer")
        if action == "minarch-import":
            minarch.add_argument("--apply", action="store_true")
            minarch.add_argument("--expected-plan", help="exact plan SHA-256 from reviewed preview")
    sub = subparsers.add_parser("restore")
    sub.add_argument("backup", type=Path)
    sub.add_argument("target", type=Path, help="existing simulated birdOS data projection")
    for name in ("save-import", "favorites", "retarget-knulli", "collections-knulli", "settings-volume", "recover-original"):
        sub = subparsers.add_parser(name)
        sub.add_argument("backup", type=Path)
        sub.add_argument("target", type=Path, help=("prepared, quiescent birdOS STORAGE projection"
                                                   if name == "settings-volume" else
                                                   "prepared, quiescent KNULLI projection"
                                                   if name in ("retarget-knulli", "collections-knulli") else "new empty original-tree recovery directory"
                                                   if name == "recover-original" else
                                                   "prepared, quiescent birdOS DATA projection"))
        if name == "save-import":
            sub.add_argument("routes", type=Path, help="reviewed target route file; not authenticated here")
        sub.add_argument("--apply", action="store_true", help="publish eligible copies; default preview")
    return parser


def main(argv=None):
    parser = prepare_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "detect":
            _, evidence = source_kind(args.source, None)
            result(evidence)
        elif args.command == "plan":
            manifest, evidence = plan(args.source, args.firmware)
            result({"detection": evidence, "summary": summarize(manifest), "manifest": manifest})
        elif args.command == "backup":
            manifest, evidence = plan(args.source, args.firmware)
            backup(args.source, args.backup, manifest)
            checked = verify_backup(args.backup)
            result({"detection": evidence, "summary": summarize(checked), "verified": True})
        elif args.command == "verify":
            result({"summary": summarize(verify_backup(args.backup)), "verified": True})
        elif args.command == "recommend":
            result(recommend_selection(args.backup))
        elif args.command == "metadata":
            result(preview_metadata(args.backup))
        elif args.command == "pickles-preview":
            result(preview_pickles(args.backup, args.target, args.routes))
        elif args.command == "pickles-import":
            if args.apply and not args.expected_plan:
                raise MigrationError("review Pickles import first and supply its exact --expected-plan SHA-256")
            result(import_pickles(args.backup, args.target, args.routes, apply=args.apply, expected_plan=args.expected_plan))
        elif args.command in ("minarch-preview", "minarch-import"):
            declarations = {}
            for value in args.source_core:
                tag, sep, core = value.partition("=")
                if not sep or not tag or not core or tag in declarations:
                    raise MigrationError("use one explicit historical provider declaration per TAG=CORE")
                declarations[tag] = core
            if args.command == "minarch-preview":
                result(preview_minarch(args.backup, args.target, args.routes, declarations))
            else:
                if args.apply and not args.expected_plan:
                    raise MigrationError("review MinUI-family import first and supply its exact --expected-plan SHA-256")
                result(import_minarch(args.backup, args.target, args.routes, declarations,
                                      apply=args.apply, expected_plan=args.expected_plan))
        elif args.command == "restore":
            if detect(args.target)["firmware"] != "birdos":
                raise MigrationError("target needs a recognized birdOS data layout marker")
            verified = verify_backup(args.backup)
            if verified["target_firmware"] != "birdos":
                raise MigrationError("backup was not planned for this destination adapter")
            # The manifest is an inventory, not authority to select arbitrary
            # target paths. Reapply the reviewed source and target adapters.
            approved = classifier(verified["firmware"], verified["target_firmware"])
            for row in verified["files"]:
                mapped = approved(row["path"])
                if (row["category"] != mapped.category or
                        row["logical_path"] != mapped.logical_path or
                        row["destination"] is not None and row["destination"] != mapped.destination):
                    raise MigrationError("backup mapping differs from current reviewed adapter")
            result(restore(args.backup, args.target))
        elif args.command == "save-import":
            if detect(args.target)["firmware"] != "birdos":
                raise MigrationError("target needs a recognized birdOS data layout marker")
            result(import_saves(args.backup, args.target, args.routes, apply=args.apply))
        elif args.command == "favorites":
            result(import_favorites(args.backup, args.target, apply=args.apply))
        elif args.command == "retarget-knulli":
            result(retarget(args.backup, args.target, apply=args.apply))
        elif args.command == "collections-knulli":
            result(retarget_collections(args.backup, args.target, apply=args.apply))
        elif args.command == "settings-volume":
            result(import_settings(args.backup, args.target, apply=args.apply))
        elif args.command == "recover-original":
            result(recover_original(args.backup, args.target, apply=args.apply))
    except (MigrationError, OSError, ValueError) as exc:
        parser.exit(1, f"migration: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
