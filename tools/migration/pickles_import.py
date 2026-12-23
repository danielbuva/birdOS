"""Explicit reviewed Pickles battery import through birdOS's existing owner.

Private staging only adapts the source layout. The existing save importer
still decides conflicts and publishes; no state or historical copy is staged.
"""
from pathlib import Path
import hashlib
import json
import re
import tempfile

from core import MigrationError, _hash_file, _relative, _root, verify_backup
from pickles_preview import preview_pickles, _route_adapter
from saves import _copy_checked


def _check_owner_paths(adapter, target, destination):
    # The legacy and other managed locations are inspected by the owner's
    # conflict check. Require real path components before it reads any.
    parts = _relative(destination)
    if len(parts) < 4 or parts[0] != "Saves":
        raise MigrationError("reviewed managed save destination is not representable")
    title_file = "/".join(parts[2:])
    adapter.safe(target, destination)
    adapter.safe(target, "Saves/" + title_file)
    for path in (target / "Saves").iterdir():
        if re.fullmatch(r"[A-Za-z0-9_]+_p1_[0-9a-f]{64}_[0-9a-f]{64}", path.name):
            adapter.safe(target, f"Saves/{path.name}/{title_file}")


def _plan_digest(results, route_sha):
    keys = ("source_path", "source_sha256", "rom_sha256", "proposed_save", "provider",
            "confirmed_source_core", "launcher_sha256", "core_sha256")
    planned = [{key: row.get(key) for key in keys} for row in results if row["status"] == "planned"]
    return hashlib.sha256(json.dumps({"routes": route_sha, "planned": planned},
                                     sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _import_reviewed(backup_dir, target_dir, route_file, preview_fn, schema, notice,
                     apply=False, expected_plan=None):
    """One owner bridge shared by source-specific reviewed raw-memory adapters."""
    archive, target = _root(backup_dir), _root(target_dir)
    route_file = Path(route_file)
    adapter = _route_adapter()
    try:
        adapter.profile(target)
    except (ValueError, OSError) as exc:
        raise MigrationError("target needs the prepared birdOS v1 save profile") from exc
    preview = preview_fn(archive, target, route_file)
    manifest = verify_backup(archive)
    records = {row["path"]: row for row in manifest["files"]}
    results = [dict(row) for row in preview["items"]]
    route_id = _hash_file(route_file)[:2]
    if route_id[0] != preview["routes_sha256"]:
        raise MigrationError("route bytes changed after save review")

    with tempfile.TemporaryDirectory(prefix="bird-reviewed-save-import-") as work:
        work = Path(work)
        route = work / "routes" / route_file.name
        _copy_checked(route_file, route, route_id)
        sources, staged = [], {}
        for index, result in enumerate(results):
            if result["status"] != "reviewable":
                continue
            try:
                _check_owner_paths(adapter, target, result["proposed_save"])
            except (MigrationError, ValueError, OSError) as exc:
                result.update(status="retained", reason=f"managed save namespace needs review: {exc}")
                continue
            row = records[result["source_path"]]
            title = _relative(result["birdos_route"].removeprefix("/storage/roms/"))
            # The owner's muOS reader uses the core folder and ROM stem,
            # with relative subdirectories below the system for disambiguation.
            source = work / f"source-{index}"
            path = source.joinpath("MUOS", "save", "file", result["provider"],
                                   *title[1:-1], Path(result["proposed_save"]).name)
            _copy_checked(archive / "objects" / row["sha256"], path, (row["sha256"], row["size"]))
            sources.append((source, "muos"))
            staged[str(path)] = result
        plan_sha = _plan_digest(results, route_id[0])
        if sources:
            try:
                routes = adapter.read_routes(route)
                report, imports = adapter.plan(target, sources, routes)
            except (ValueError, OSError) as exc:
                raise MigrationError("existing save importer could not review the staged progress") from exc
            seen = set()
            for status, items in report.items.items():
                for item in items:
                    result = staged.get(item["source"])
                    if result is None:
                        raise MigrationError("unexpected source in existing save importer report")
                    seen.add(item["source"])
                    result["owner_status"] = status
                    expected = result["proposed_save"]
                    if status in ("import", "done") and item.get("dest") == expected:
                        result.update(status="planned" if status == "import" else "unchanged",
                                      reason=item.get("reason") or "existing save owner approved the exact destination")
                    else:
                        result.update(status="retained", reason=(item.get("reason")
                                      or "existing importer did not select the reviewed destination"))
            for path, result in staged.items():
                if path not in seen:
                    result.update(status="retained", reason="existing import owner did not review the item")
            eligible = []
            for source, sha, destination in imports:
                result = staged.get(str(source))
                if (result and result["status"] == "planned" and destination == result["proposed_save"]
                        and sha.hex() == result["source_sha256"]):
                    eligible.append((source, sha, destination))
            eligible_sources = {str(source) for source, _, _ in eligible}
            for path, result in staged.items():
                if result["status"] == "planned" and path not in eligible_sources:
                    result.update(status="retained", reason="existing import plan differed from reviewed identity")
            plan_sha = _plan_digest(results, route_id[0])
            if expected_plan is not None and plan_sha != expected_plan:
                raise MigrationError("reviewed save import plan changed; preview again")
            if apply and eligible:
                # Recheck exact original ROM/progress and route identities
                # immediately before asking the existing publisher to copy.
                fresh = preview_fn(archive, target, route_file)
                if fresh["routes_sha256"] != route_id[0]:
                    raise MigrationError("route bytes changed before save import")
                current = {row["source_path"]: row for row in fresh["items"]}
                checked = []
                for item in eligible:
                    source, _, destination = item
                    result = staged[str(source)]
                    updated = current.get(result["source_path"], {})
                    if (updated.get("status") == "reviewable" and
                            all(updated.get(key) == result.get(key) for key in
                                ("source_sha256", "rom_sha256", "provider", "birdos_route", "proposed_save",
                                 "confirmed_source_core", "launcher_sha256", "core_sha256"))):
                        try:
                            _check_owner_paths(adapter, target, destination)
                        except (MigrationError, ValueError, OSError) as exc:
                            result.update(status="retained", reason=f"target namespace changed: {exc}")
                            continue
                        checked.append(item)
                    else:
                        result.update(status="retained", reason="reviewed progress or target ROM changed")
                if expected_plan is not None and len(checked) != len(eligible):
                    raise MigrationError("reviewed save import plan changed before publication; preview again")
                try:
                    done = set(adapter.apply(target, checked, report)) if checked else set()
                except (ValueError, OSError) as exc:
                    raise MigrationError("existing save publisher interrupted; keep backup and rerun preview") from exc
                for source, _, destination in checked:
                    staged[str(source)].update(status="copied" if destination in done else "retained",
                                               reason="verified owner readback" if destination in done
                                               else "existing importer refused publication")
        elif expected_plan is not None and plan_sha != expected_plan:
            raise MigrationError("reviewed save import plan changed; preview again")
    if verify_backup(archive) != manifest:
        raise MigrationError("original backup changed during save import")
    return {**preview, "schema": schema, "items": results,
            "applied": apply, "plan_sha256": plan_sha, "review_pending": bool(preview.get("other_retained") or
                any(row["status"] == "retained" for row in results)),
            "notice": notice}


def import_pickles(backup_dir, target_dir, route_file, apply=False, expected_plan=None):
    return _import_reviewed(backup_dir, target_dir, route_file, preview_pickles,
                            "bird-migration-pickles-import-v1",
                            "Same-provider raw battery import only after exact ROM/checksum review; "
                            "states, historical and legacy progress are not imported. No physical device or core-build proof.",
                            apply=apply, expected_plan=expected_plan)
