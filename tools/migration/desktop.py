#!/usr/bin/env python3
"""Optional desktop front end for the offline migration CLI (projected cards only)."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import os
import queue
import stat
import subprocess
import sys
import threading

CLI = Path(__file__).resolve().with_name("migrate.py")
LAYOUT_PROBE = Path(__file__).resolve().with_name("layout_probe.py")
VOLUME_INVENTORY = Path(__file__).resolve().with_name("inventory_volumes.py")
VOLUME_RECOVERY = Path(__file__).resolve().with_name("recover_volume.py")
CARD_REHEARSAL = Path(__file__).resolve().with_name("simulate_card.py")
KNULLI_REHEARSAL = Path(__file__).resolve().with_name("simulate_knulli.py")
REHEARSAL_ACTIONS = ("rehearse-card", "rehearse-knulli")
FIRMWARES = ("auto", "birdos", "muos", "knulli", "rocknix", "paperplane", "minui", "nextui", "plorp", "unknown")
PICKLES_ACTIONS = ("pickles-save-preview", "pickles-save-apply")
MINARCH_ACTIONS = ("minarch-probe", "minarch-save-preview", "minarch-save-apply")
REVIEW_ACTIONS = ("save-preview", "save-apply", "favorites-preview", "favorites-apply", *PICKLES_ACTIONS, *MINARCH_ACTIONS)


class DesktopError(RuntimeError):
    pass


def call_cli(arguments, cli=CLI):
    """Run the existing verified migration implementation; never use a shell."""
    process = subprocess.run([sys.executable, "-B", str(cli), *map(str, arguments)],
                             capture_output=True, text=True, encoding="utf-8",
                             env=dict(os.environ, PYTHONIOENCODING="utf-8"), check=False)
    if process.returncode:
        raise DesktopError(process.stderr.strip() or "Migration command failed.")
    try:
        value = json.loads(process.stdout)
    except ValueError as exc:
        raise DesktopError("The migration command returned an invalid report.") from exc
    if not isinstance(value, dict):
        raise DesktopError("The migration command returned an invalid report.")
    return value


def ordinary_image_path(value):
    """Check only path metadata; the adjacent probe does all image reads."""
    image = Path(value)
    if not stat.S_ISREG(image.lstat().st_mode):
        raise DesktopError("Choose an ordinary simulated image file, not a device or symbolic link.")
    absolute = image.resolve(strict=True)
    if any(Path(base) == absolute or Path(base) in absolute.parents for base in ("/dev", "/proc", "/sys")):
        raise DesktopError("Device and kernel pseudo-filesystem paths are not supported.")
    return str(absolute)


def separate(first, second):
    if not first or not second:
        return True
    a, b = Path(first).resolve(), Path(second).resolve()
    return a != b and a not in b.parents and b not in a.parents


def route_identity(value):
    """Notice ordinary route-file replacements between preview and apply.

    This is not authentication. The CLI still validates the selected route table.
    """
    route = Path(value)
    info = route.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 16 * 1024 * 1024:
        raise DesktopError("Choose a reviewed regular route file from the target build (up to 16 MiB).")
    def identity(st):
        return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    digest = hashlib.sha256()
    with route.open("rb") as stream:
        if identity(os.fstat(stream.fileno())) != identity(info):
            raise DesktopError("Route file changed. Choose it again.")
        while chunk := stream.read(64 * 1024):
            digest.update(chunk)
        if identity(os.fstat(stream.fileno())) != identity(info):
            raise DesktopError("Route file changed. Choose it again.")
    if identity(route.lstat()) != identity(info):
        raise DesktopError("Route file changed. Choose it again.")
    return (str(route.resolve()), *identity(info), digest.hexdigest())


@dataclass(frozen=True)
class ImageRehearsal:
    source: str
    seed: str
    seed_sha256: str
    backup: str
    output: str
    knulli: bool = False
    sd2: str = ""
    workspace: str = ""

    def arguments(self):
        source = ordinary_image_path(self.source)
        seed = ordinary_image_path(self.seed)
        second = ordinary_image_path(self.sd2) if self.sd2 else ""
        if (not isinstance(self.seed_sha256, str) or len(self.seed_sha256) != 64 or
                any(c not in "0123456789abcdef" for c in self.seed_sha256)):
            raise DesktopError("Enter the reviewed SHA-256 of the prepared seed image.")
        if self.sd2 and not self.knulli:
            raise DesktopError("A second source image requires the configured KNULLI SHARE workflow.")
        paths = [source, seed]
        if second:
            paths.append(second)
        files = [Path(path) for path in paths]
        if len({(p.stat().st_dev, p.stat().st_ino) for p in files}) != len(files):
            raise DesktopError("Source, seed and second source must be distinct regular images.")
        for value in (self.backup, self.output):
            path = Path(value)
            if (not value or path.exists() or path.is_symlink() or not path.parent.is_dir()
                    or path.parent.is_symlink()):
                raise DesktopError("Choose new backup and output paths in existing directories.")
            resolved = path.resolve()
            if any(base == resolved or base in resolved.parents for base in
                   (Path("/dev"), Path("/proc"), Path("/sys"))):
                raise DesktopError("Device and kernel pseudo-filesystem destinations are not supported.")
            paths.append(str(resolved))
        if self.knulli:
            path = Path(self.workspace)
            if not self.workspace or not path.is_dir() or path.is_symlink():
                raise DesktopError("Choose a separate private workspace for KNULLI SHARE selection.")
            paths.append(str(path.resolve()))
        if not all(separate(a, b) for i, a in enumerate(paths) for b in paths[i + 1:]):
            raise DesktopError("Source images, backup, output and workspace must be separate.")
        args = [source, seed, self.seed_sha256, self.backup, self.output]
        if self.knulli:
            args.extend(["--workdir", self.workspace])
            if second:
                args.extend(["--sd2", second])
        return args


@dataclass
class Workflow:
    source: str = ""
    firmware: str = "auto"
    backup: str = ""
    target: str = ""
    planned: tuple[str, str] | None = None
    verified: str | None = None
    busy: bool = False
    routes: str = ""
    save_review: tuple | None = None
    favorites_review: tuple | None = None
    pending_review: tuple | None = None
    blocked_target: str | None = None
    image: str = ""
    volume_workspace: str = ""
    volume_inventory_key: tuple | None = None
    volume_options: tuple = ()
    volume_selection: tuple | None = None
    volume_target: str = ""
    volume_review: tuple | None = None
    pending_volume: tuple | None = None
    rehearsal: ImageRehearsal | None = None
    pickles_review: tuple | None = None
    minarch_probe: tuple | None = None
    minarch_suggestions: tuple = ()
    minarch_declarations: tuple = ()
    minarch_review: tuple | None = None

    def invalidate_review(self):
        self.save_review = self.favorites_review = self.pending_review = None
        self.volume_review = self.pending_volume = None
        self.pickles_review = self.minarch_review = None

    def volume_inventory_current(self):
        return bool(self.backup and self.verified == self.backup and
                    self.volume_inventory_key == (self.backup, self.volume_workspace))

    def volume_request(self):
        return (self.backup, self.volume_workspace, self.volume_selection, self.volume_target)

    def target_ready(self):
        return bool(self.target and self.backup and self.verified == self.backup)

    def ready(self, action):
        if self.busy:
            return False
        if action in REHEARSAL_ACTIONS:
            return bool(self.rehearsal and self.rehearsal.knulli == (action == "rehearse-knulli"))
        if action == "inspect-image":
            return bool(self.image)
        if action == "plan":
            return bool(self.source)
        if action == "backup":
            return bool(self.backup and self.source and self.planned == (self.source, self.firmware))
        if action == "verify":
            return bool(self.backup)
        if action == "volume-inventory":
            return bool(self.backup and self.verified == self.backup and self.volume_workspace)
        if action == "volume-preview":
            return bool(self.volume_inventory_current() and self.volume_target
                        and self.volume_selection in self.volume_options)
        if action == "volume-apply":
            return bool(self.ready("volume-preview") and self.volume_review == self.volume_request())
        if action in ("recommend", "metadata"):
            return bool(self.backup and self.verified == self.backup)
        if action == "restore":
            return self.target_ready()
        safe_target = self.target_ready() and self.blocked_target != self.target
        if action == "favorites-preview":
            return safe_target
        if action in ("save-preview", "pickles-save-preview", "minarch-probe"):
            return safe_target and bool(self.routes)
        if action == "save-apply":
            return bool(safe_target and self.save_review and
                        self.save_review[:3] == (self.backup, self.target, self.routes))
        if action == "pickles-save-apply":
            return bool(safe_target and self.pickles_review and
                        self.pickles_review[:3] == (self.backup, self.target, self.routes))
        if action == "minarch-save-preview":
            return bool(safe_target and self.minarch_probe and self.minarch_suggestions
                        and self.minarch_probe[:3] == (self.backup, self.target, self.routes)
                        and self.minarch_declarations
                        and len({tag for tag, _ in self.minarch_declarations}) == len(self.minarch_declarations)
                        and all(pair in self.minarch_suggestions for pair in self.minarch_declarations))
        if action == "minarch-save-apply":
            return bool(self.ready("minarch-save-preview") and self.minarch_review
                        and self.minarch_review[4] == self.minarch_declarations)
        if action == "favorites-apply":
            return safe_target and self.favorites_review == (self.backup, self.target)
        return False

    def arguments(self, action):
        if not self.ready(action):
            raise DesktopError("Complete the previous step before continuing.")
        if action in REHEARSAL_ACTIONS:
            if any(not separate(path, dest)
                   for path in (self.source, self.target, self.backup)
                   for dest in (self.rehearsal.backup, self.rehearsal.output)):
                raise DesktopError("Rehearsal output and backup must be separate from current active folders.")
            return [action, *self.rehearsal.arguments()]
        if action == "inspect-image":
            return [action, ordinary_image_path(self.image)]
        if action in ("plan", "backup"):
            args = [action, self.source]
            if action == "backup":
                if not separate(self.source, self.backup):
                    raise DesktopError("Choose a backup folder outside the source card.")
                args.append(self.backup)
            if self.firmware != "auto":
                args.extend(["--from", self.firmware])
            return args
        if action == "volume-inventory":
            if not all(separate(path, self.volume_workspace)
                       for path in (self.backup, self.source, self.target)):
                raise DesktopError("Choose a separate private workspace outside the source, backup and target.")
            return [action, self.backup, "--workdir", self.volume_workspace]
        if action in ("volume-preview", "volume-apply"):
            if not all(separate(path, self.volume_target)
                       for path in (self.backup, self.source, self.target, self.volume_workspace)):
                raise DesktopError("Choose a new recovery folder separate from all current inputs and targets.")
            target = Path(self.volume_target)
            if target.exists() or target.is_symlink() or not target.parent.is_dir():
                raise DesktopError("Choose a new recovery folder under an existing directory.")
            role, partition, digest, _ = self.volume_selection
            if action == "volume-preview":
                self.volume_review = None
                self.pending_volume = self.volume_request()
            return [action, self.backup, self.volume_target, "--workdir", self.volume_workspace,
                    "--role", role, "--partition", str(partition), "--extent-sha256", digest] + (
                        ["--apply"] if action == "volume-apply" else [])
        if action in ("verify", "recommend", "metadata"):
            return [action, self.backup]
        if not separate(self.source, self.target) or not separate(self.backup, self.target):
            raise DesktopError("Choose a separate prepared birdOS target folder.")
        if action == "restore":
            return [action, self.backup, self.target]
        if action in MINARCH_ACTIONS:
            try:
                selection = (self.backup, self.target, self.routes, route_identity(self.routes))
            except (DesktopError, OSError):
                self.invalidate_review()
                raise
            args = [self.backup, self.target, self.routes]
            if action == "minarch-probe":
                self.invalidate_review()
                self.minarch_probe = None
                self.minarch_suggestions = self.minarch_declarations = ()
                self.pending_review = selection
                return ["minarch-preview", *args]
            if self.minarch_probe != selection:
                self.invalidate_review()
                raise DesktopError("Routes changed. Inspect MinUI-family provider evidence again.")
            declarations = self.minarch_declarations
            for tag, core in declarations:
                args.extend(["--source-core", f"{tag}={core}"])
            if action == "minarch-save-preview":
                self.invalidate_review()
                self.pending_review = (*selection, declarations)
                return ["minarch-import", *args]
            if not self.minarch_review or self.minarch_review[:5] != (*selection, declarations):
                self.invalidate_review()
                raise DesktopError("The historical provider or route selection changed. Preview again.")
            return ["minarch-import", *args, "--apply", "--expected-plan", self.minarch_review[5]]
        if action.startswith("save-") or action in PICKLES_ACTIONS:
            try:
                selection = (self.backup, self.target, self.routes, route_identity(self.routes))
            except (DesktopError, OSError):
                self.invalidate_review()
                raise
            if action.endswith("-preview"):
                self.invalidate_review()
                self.pending_review = selection
            elif action == "pickles-save-apply":
                if not self.pickles_review or self.pickles_review[:4] != selection:
                    self.invalidate_review()
                    raise DesktopError("Route file changed. Preview Pickles saves again.")
                return ["pickles-import", self.backup, self.target, self.routes, "--apply",
                        "--expected-plan", self.pickles_review[4]]
            elif self.save_review != selection:
                self.invalidate_review()
                raise DesktopError("Route file changed. Preview compatible saves again.")
            return ["pickles-import" if action in PICKLES_ACTIONS else "save-import", self.backup,
                    self.target, self.routes] + (["--apply"] if action.endswith("-apply") else [])
        if action == "favorites-preview":
            self.invalidate_review()
            self.pending_review = (self.backup, self.target)
        return ["favorites", self.backup, self.target] + (["--apply"] if action.endswith("-apply") else [])

    def completed(self, action, result):
        if action in REHEARSAL_ACTIONS:
            valid = (self.rehearsal is not None and result.get("simulated") is True
                     and result.get("verified") is True and result.get("source_and_seed_unchanged") is True
                     and result.get("original_image_preserved") is True
                     and result.get("outside_extent_byte_exact") is True
                     and result.get("seed_sha256") == self.rehearsal.seed_sha256
                     and result.get("backup") == str(Path(self.rehearsal.backup).resolve())
                     and result.get("output") == str(Path(self.rehearsal.output).resolve())
                     and (action != "rehearse-knulli" or
                          (result.get("all_presented_roles_preserved") is True
                           and result.get("inactive_data_not_merged") is True)))
            if valid and self.rehearsal:
                self.backup = self.verified = self.rehearsal.backup
                self.invalidate_review()
                self.volume_inventory_key = None
                self.volume_options = ()
            self.rehearsal = None
        if action == "volume-inventory":
            self.volume_inventory_key = None
            self.volume_options = ()
            self.volume_selection = None
            self.volume_target = ""
            self.volume_review = self.pending_volume = None
            if result.get("schema") == "bird-migration-volume-inventory-v1" and result.get("simulated") is True:
                choices = []
                for row in result.get("volumes", []):
                    role, partition, digest = row.get("role"), row.get("partition_number"), row.get("extent_sha256")
                    if (row.get("regular_files_inventoried") is True and role in ("source", "SD1", "SD2")
                            and type(partition) is int and partition > 0 and isinstance(digest, str)
                            and len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)):
                        choices.append((role, partition, digest, bool(row.get("selected_data"))))
                if len({row[:2] for row in choices}) == len(choices):
                    self.volume_options = tuple(choices)
                    self.volume_inventory_key = (self.backup, self.volume_workspace)
        if action == "volume-preview":
            current = self.volume_request()
            choice = self.volume_selection
            if (self.volume_inventory_current() and choice in self.volume_options
                    and current == self.pending_volume
                    and result.get("schema") == "bird-migration-volume-recovery-v1"
                    and result.get("installed") is False and result.get("simulated") is True
                    and (result.get("role"), result.get("partition_number"),
                         result.get("extent_sha256"), result.get("selected_data")) == choice
                    and result.get("original_recovery", {}).get("applied") is False):
                self.volume_review = current
            self.pending_volume = None
        if action == "volume-apply":
            self.volume_review = self.pending_volume = None
        if action == "plan":
            self.planned = (self.source, self.firmware)
        if action in ("backup", "verify"):
            self.verified = self.backup if result.get("verified") is True else None
        if action in ("backup", "verify", "restore", "save-apply", "favorites-apply", "pickles-save-apply", "minarch-save-apply"):
            self.invalidate_review()
        if action == "restore":
            self.blocked_target = None if result.get("all_mapped_files_verified") is True else self.target
        if action == "save-preview":
            try:
                current = (self.backup, self.target, self.routes, route_identity(self.routes))
            except (DesktopError, OSError):
                current = None
            items = result.get("items")
            if (current is not None and current == self.pending_review and
                    isinstance(items, dict) and isinstance(items.get("import"), list) and items["import"] and
                    result.get("applied") is False and result.get("routes_sha256") == current[3][-1]):
                self.save_review = current
            self.pending_review = None
        elif action == "pickles-save-preview":
            try:
                current = (self.backup, self.target, self.routes, route_identity(self.routes))
            except (DesktopError, OSError):
                current = None
            plan, items = result.get("plan_sha256"), result.get("items")
            if (current is not None and current == self.pending_review and
                    result.get("schema") == "bird-migration-pickles-import-v1" and
                    result.get("applied") is False and result.get("routes_sha256") == current[3][-1] and
                    isinstance(plan, str) and len(plan) == 64 and all(c in "0123456789abcdef" for c in plan)
                    and isinstance(items, list) and any(row.get("status") == "planned" for row in items)):
                self.pickles_review = (*current, plan)
            self.pending_review = None
        elif action in ("minarch-probe", "minarch-save-preview"):
            try:
                current = (self.backup, self.target, self.routes, route_identity(self.routes))
            except (DesktopError, OSError):
                current = None
            items = result.get("items")
            if (current is not None and result.get("applied") is False and
                    result.get("routes_sha256") == current[3][-1] and isinstance(items, list)):
                if action == "minarch-probe" and current == self.pending_review and result.get("schema") == "bird-migration-minarch-preview-v1":
                    pairs = set()
                    for row in items:
                        parts = row.get("source_path", "").split("/")
                        core = row.get("current_core")
                        if len(parts) == 3 and parts[0] == "Saves" and isinstance(core, str):
                            pairs.add((parts[1], core))
                    if len({tag for tag, _ in pairs}) == len(pairs):
                        self.minarch_suggestions = tuple(sorted(pairs))
                        self.minarch_probe = current
                elif action == "minarch-save-preview" and (*current, self.minarch_declarations) == self.pending_review:
                    plan = result.get("plan_sha256")
                    if (result.get("schema") == "bird-migration-minarch-import-v1" and
                            isinstance(plan, str) and len(plan) == 64 and all(c in "0123456789abcdef" for c in plan)
                            and any(row.get("status") == "planned" for row in items)):
                        self.minarch_review = (*current, self.minarch_declarations, plan)
            self.pending_review = None
        elif action == "favorites-preview":
            current = (self.backup, self.target)
            if (current == self.pending_review and result.get("status") == "planned" and
                    result.get("applied") is False and isinstance(result.get("proposed_entries"), list) and result["proposed_entries"]):
                self.favorites_review = current
            self.pending_review = None

    def failed(self, action):
        if action in REHEARSAL_ACTIONS:
            self.rehearsal = None
        if action in ("volume-inventory", "volume-preview", "volume-apply"):
            self.volume_inventory_key = None
            self.volume_options = ()
            self.volume_review = self.pending_volume = None
        if action == "plan":
            self.planned = None
        if action in ("backup", "verify", "recommend", "metadata", "restore", *REVIEW_ACTIONS):
            self.verified = None
            self.invalidate_review()


def count_items(value):
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, (list, tuple, dict)):
        return len(value)
    return 0


def detail_items(label, value):
    if isinstance(value, list):
        return [f"{label}: " + (json.dumps(row, ensure_ascii=False, sort_keys=True) if isinstance(row, dict) else str(row)) for row in value]
    if isinstance(value, dict):
        return [f"{label}: {key} — {item}" for key, item in value.items()]
    return []


def compatibility_report(action, report):
    firmware = report.get("source_firmware", report.get("firmware", "unknown"))
    preview = action.endswith("-preview")
    title = "Compatible save" if action.startswith("save-") else "Favorites"
    lines = [f"{title} {'preview (nothing copied)' if preview else 'apply report'}",
             f"Source firmware: {firmware or 'unknown'}",
             "Existing files are not overwritten. Unreviewed or incompatible data stays in the backup."]
    details = []
    if action.startswith("save-"):
        lines.append("Route file selected by user; not independently authenticated.")
        if report.get("routes_sha256"):
            lines.append(f"Reviewed route SHA-256: {report['routes_sha256']}")
        items = report.get("items", {})
        if isinstance(items, dict):
            for status, rows in sorted(items.items()):
                lines.append(f"{status}: {count_items(rows):,}")
                details += detail_items(status, rows)
        else:
            lines.append(f"Items: {count_items(items):,}")
            details += detail_items("Item", items)
        fields = (("retained", "Retained"), ("review_pending", "Review pending"),
                  ("applied", "Applied"), ("states_left", "States left"), ("other_files", "Other files"))
        if report.get("importer_exit") is not None:
            lines.append(f"Importer result code: {report['importer_exit']}")
    else:
        lines.append(f"Status: {report.get('status', 'unknown')}")
        if report.get("destination"):
            lines.append(f"Destination: {report['destination']}")
        fields = (("proposed_entries", "Proposed entries"), ("eligible", "Eligible"),
                  ("retained", "Retained"), ("collections_retained", "Collections retained"),
                  ("review_pending", "Review pending"), ("applied", "Applied"))
    for field, label in fields:
        value = report.get(field)
        if isinstance(value, bool):
            lines.append(f"{label}: {'yes' if value else 'no'}")
        else:
            lines.append(f"{label}: {count_items(value):,}")
        details += detail_items(label, value)
    lines.extend(details[:200])
    if len(details) > 200:
        lines.append("Save the complete report to inspect all entries.")
    return lines


def recommendation_report(report):
    offer = report.get("offer", {})
    choices = report.get("card_part_choices", [])
    sources = report.get("source_option_selections", [])
    lines = ["Installation recommendations only — no choices or image changed.",
             f"Source firmware: {report.get('source_firmware', 'unknown')}",
             f"Catalog SHA-256: {report.get('catalog_sha256', 'unknown')}",
             "Release download: " + ("declared by catalog; not verified" if report.get("download_available") is True else "not offered"),
             f"Catalog mode: {offer.get('mode', 'unknown')}",
             f"Suggested optional card choices: {', '.join(choices) or 'none'}",
             f"Suggested unique optional content: {report.get('card_parts_bytes', 0):,} bytes",
             "Source build choices (positive suggestions): " + (", ".join(sources) or "none"),
             "Source configurator mode: " + ("offered" if report.get("source_offer_available") else "not offered")]
    for item in report.get("observed", []):
        card = item.get("card", {})
        lines.append(f"• {item.get('logical_system', 'unknown')}: {item.get('status', 'unknown')}; {card.get('kind', 'unknown')}; {item.get('observed_files', 0):,} files; tried: {'yes' if item.get('tried') else 'not listed'}")
        if card.get("choice_ids"):
            lines.append("  Card choices: " + ", ".join(card["choice_ids"]))
        if card.get("kind") not in ("base", "optional"):
            lines.append(f"  {card.get('reason', 'Review required')}")
        if item.get("bios_missing_from_backup"):
            lines.append("  BIOS names not found exactly in the backup: " + ", ".join(item["bios_missing_from_backup"]))
        if item.get("bios_retained_only"):
            lines.append("  BIOS retained only: " + ", ".join(item["bios_retained_only"]))
    for candidate in report.get("card_part_candidates", []):
        if not candidate.get("proposed"):
            lines.append(f"• Existing part {candidate.get('choice')}: {'hidden' if candidate.get('hidden') else 'not proposed'}; review only, not a download choice")
    save_import = report.get("save_import", {})
    if save_import.get("retained_save_files"):
        lines.append(f"Retained saves: {save_import['retained_save_files']:,}; compatible-layout battery candidates: {save_import.get('candidate_battery_paths', 0):,}; compatibility still requires preview.")
    lines.append("Do not deselect unobserved capabilities. BIOS filename presence does not establish authenticity or compatibility.")
    return lines


def layout_report(report):
    def filesystem(row):
        data = row or {}
        return (f"{data.get('status') or 'not probed'}; type: {data.get('type') or 'unknown'}; "
                f"label: {data.get('label') or '(none reported)'}; "
                f"filesystem UUID: {data.get('uuid') or '(none reported)'}")
    lines = ["Simulated image inspection (read-only; no source or target selected)",
             f"Firmware: {report.get('firmware') or 'unknown'} — layout alone does not establish firmware identity",
             f"Layout status: {report.get('status') or 'unknown'}",
             f"Image size: {report.get('size_bytes', 0):,} bytes",
             f"Partition table: {report.get('partition_table') or 'none recognized'}",
             ("Sector size: " + (f"{report['sector_size_bytes']} bytes" if report.get("sector_size_bytes") else "not reported")),
             f"Whole-image filesystem: {filesystem(report.get('whole_image'))}"]
    for row in report.get("partitions", []):
        lines.append(f"• Partition {row.get('partition_number') or 'unknown'} (record {row.get('index')}): start sector {row.get('start_sector')}; {row.get('sectors')} sectors; {row.get('size_bytes')} bytes")
        lines.append(f"  Partition type: {row.get('partition_type') or 'unknown'}; name: {row.get('partition_name') or '(none reported)'}")
        lines.append(f"  Filesystem: {filesystem(row.get('filesystem'))}")
    lines.extend(f"Note: {note}" for note in report.get("notes", []))
    lines.append("Inspection alone cannot enable restore or flashing. Use a separately verified backup to restore.")
    return lines


def metadata_report(report):
    collections = report.get("collections", [])
    lists = report.get("gamelists", [])
    maps = report.get("display_maps", [])
    lines = ["Organization preview only — no metadata installed.",
             f"Source firmware: {report.get('firmware', 'unknown')}",
             f"Collections: {len(collections)}; gamelists: {len(lists)}; display maps: {len(maps)}"]
    for collection in collections:
        counts = Counter(row.get("status") for row in collection.get("entries", []))
        lines.append(f"• {collection.get('name')}: {sum(counts.values())} rows — "
                     + ", ".join(f"{key}: {count}" for key, count in sorted(counts.items())))
    for gamelist in lists:
        games = gamelist.get("games", [])
        assets = Counter(asset.get("status") for game in games for asset in game.get("assets", []))
        lines.append(f"• {gamelist.get('system')}: {len(games)} game records; "
                     + ", ".join(f"{key} assets: {count}" for key, count in sorted(assets.items())))
    if "paperplane_media" in report:
        games = report["paperplane_media"]
        assets = Counter(asset.get("status") for game in games for asset in game.get("assets", []))
        lines.append(f"PaperPlane media: {len(games)} game records; "
                     + ", ".join(f"{kind}: {count}" for kind, count in sorted(assets.items())))
        lines.append(f"Unassociated media files: {len(report.get('paperplane_unassociated', []))}")
    for profile in report.get("coverplayer", []):
        files = profile["files"]
        rows = Counter(row.get("status") for file in files for row in file["entries"])
        lines.append(f"CoverPlayer ({profile['profile']}): {len(files)} state files; "
                     + ", ".join(f"{kind}: {count}" for kind, count in sorted(rows.items())))
    lines.append(f"Held metadata records: {len(report.get('retained', []))}")
    lines.append("Save the report for exact source order and object identities. Original metadata remains in backup.")
    return lines


def volume_report(report):
    lines = ["Original card volume inventory — read-only; no files installed.",
             f"Backup kind: {report.get('backup_kind', 'unknown')}"]
    for row in report.get("volumes", []):
        filesystem = (row.get("filesystem") or {}).get("type", "unknown")
        selected = "selected data" if row.get("selected_data") else "other retained volume"
        files = len(row.get("files", []))
        status = row.get("status", "unknown")
        lines.append(f"• {row.get('role')} partition {row.get('partition_number')} — {filesystem}; "
                     f"{selected}; {status}; {files:,} inventoried files")
        if row.get("extent_sha256"):
            lines.append(f"  Extent SHA-256: {row['extent_sha256']}")
        if not row.get("regular_files_inventoried"):
            lines.append("  No complete file inventory; original raw extent retained.")
    lines.append("Save the full report for exact original file identities and held metadata. "
                 "No inactive data is merged.")
    return lines


def report_lines(action, report):
    if action in REHEARSAL_ACTIONS:
        rows = report.get("partition_restore", {}).get("files", [])
        counts = Counter(row.get("status", "unknown") for row in rows)
        lines = ["Regular-image rehearsal only — no physical disk flashed.",
                 f"Source filesystem: {report.get('source_filesystem', 'unknown')}",
                 f"Target filesystem: {report.get('target_filesystem', 'unknown')}",
                 f"Verified new image: {report.get('verified') is True}",
                 f"Original image preserved: {report.get('original_image_preserved') is True}",
                 f"Output SHA-256: {report.get('output_sha256', 'unavailable')}"]
        if action == "rehearse-knulli":
            lines.append(f"All presented source roles preserved: {report.get('all_presented_roles_preserved') is True}")
            selected = report.get("selection", {}).get("selected", {})
            lines.append(f"Configured SHARE: {selected.get('role')} partition {selected.get('partition')}")
        lines.extend(f"• {status}: {count:,}" for status, count in sorted(counts.items()))
        lines.append("Keep the verified backup. Held files remain available for separate review and recovery. "
                     "Seed SHA-256 is not production authentication.")
        return lines
    if action == "volume-inventory":
        return volume_report(report)
    if action in ("volume-preview", "volume-apply"):
        recovery = report.get("original_recovery", {})
        counts = Counter(row.get("status", "unknown") for row in recovery.get("files", []))
        lines = [f"Original-volume {'recovery' if recovery.get('applied') else 'preview'} only — no installation.",
                 f"{report.get('role')} partition {report.get('partition_number')}",
                 f"Extent SHA-256: {report.get('extent_sha256')}"]
        lines.extend(f"• {status}: {count:,}" for status, count in sorted(counts.items()))
        lines.extend(f"• {row.get('path')}: {row.get('reason')}" for row in recovery.get("files", [])
                     if row.get("status") in ("retained", "conflict", "failed"))
        if report.get("review_pending"):
            lines.append("Some data or metadata is held; review the full report and retain the original backup.")
        lines.append("No files are merged into the active installation.")
        return lines
    if action == "inspect-image":
        return layout_report(report)
    if action == "recommend":
        return recommendation_report(report)
    if action == "metadata":
        return metadata_report(report)
    if action in PICKLES_ACTIONS or action in MINARCH_ACTIONS:
        rows = report.get("items", [])
        counts = Counter(row.get("status", "unknown") for row in rows)
        title = ("Current muOS Pickles raw save review" if action in PICKLES_ACTIONS
                 else "MinUI-family raw save review — current launcher is not historical writer proof")
        lines = [title + " — no states or historical copies.",
                 f"Plan: {report.get('plan_sha256', 'unavailable')}"]
        lines += [f"• {status}: {count:,}" for status, count in sorted(counts.items())]
        lines += [f"{row.get('status')}: {row.get('source_path')}"
                  + (f" → {row['proposed_save']}" if row.get("proposed_save") else "")
                  + (f" [current core: {row['current_core']}]" if row.get("current_core") else "")
                  + f" — {row.get('reason', '')}" for row in rows[:200]]
        lines.append(f"Other retained source records: {len(report.get('other_retained', []))}. "
                     "Save the full report; original backup stays unchanged.")
        return lines
    if action in REVIEW_ACTIONS:
        return compatibility_report(action, report)
    if action != "restore":
        summary = report.get("summary", {})
        detection = report.get("detection", {})
        lines = [f"Source firmware: {summary.get('firmware', 'unknown')}"]
        lines += [f"• {item}" for item in detection.get("evidence", [])]
        lines += [f"• {item}" for item in detection.get("hints", [])]
        lines.append(f"Files: {summary.get('files', 0):,}  |  Data: {summary.get('bytes', 0):,} bytes")
        if "unique_bytes" in summary:
            lines.append(f"Backup content: {summary['unique_bytes']:,} bytes (plus manifest and filesystem overhead)")
        if "directories" in summary:
            lines.append(f"Directories recorded: {summary['directories']:,}")
        lines.append(f"Mapped for restore: {summary.get('automatic', 0):,}  |  Backup only: {summary.get('backup_only', 0):,}")
        categories = summary.get("categories", {})
        manifest = report.get("manifest", {})
        backup_only = Counter(row["category"] for row in manifest.get("files", []) if row.get("destination") is None)
        for category, count in sorted(categories.items()):
            suffix = f" ({backup_only[category]:,} backup only)" if manifest else ""
            lines.append(f"• {category}: {count:,}{suffix}")
        omitted = summary.get("unsupported", len(manifest.get("unsupported", [])))
        lines.append(f"Non-regular entries (metadata only): {omitted:,}")
        if manifest:
            retained = [row for row in manifest.get("files", []) if row.get("destination") is None]
            exceptions = [f"Backup only: {row.get('path')} — {row.get('reason', '')}" for row in retained]
            exceptions += [f"Metadata only: {row.get('path')} — {row.get('reason', '')}" for row in manifest.get("unsupported", [])]
            lines.extend(exceptions[:200])
            if len(exceptions) > 200:
                lines.append("Save the complete report to inspect all retained entries.")
        if report.get("verified"):
            lines.append("Backup verified. Keep it until you have reviewed all restored files.")
        return lines
    rows = report.get("files", [])
    totals = Counter(row.get("status", "unknown") for row in rows)
    lines = ["Restore report (only the selected target folder is written)"]
    lines.extend(f"• {status}: {count:,}" for status, count in sorted(totals.items()))
    lines.append(f"Non-regular entries (metadata only): {len(report.get('unsupported', [])):,}")
    exceptions = [f"{row.get('status')}: {row.get('path')} — {row.get('reason', '')}" for row in rows if row.get("status") not in ("restored", "unchanged")]
    exceptions += [f"Metadata only: {row.get('path')} — {row.get('reason', '')}" for row in report.get("unsupported", [])]
    lines.extend(exceptions[:200])
    if len(exceptions) > 200:
        lines.append(f"… {len(exceptions) - 200:,} additional entries. Save the complete report to inspect them.")
    if totals.get("failed") or totals.get("conflict") or report.get("all_mapped_files_verified") is not True:
        lines.append("Review failed or conflicting files before save/favorites import. Existing files were not replaced.")
    if report.get("namespace_verified") is False:
        lines.append("Target namespace changed; restore is not verified. Use an offline, quiescent target and retry.")
        for issue in report.get("namespace_issues", []):
            lines.append(f"Namespace: {issue.get('directory')} — {issue.get('reason')}")
    return lines


def main():
    # Tk is optional and imported only for the graphical entry point.
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, simpledialog, ttk
    except ImportError:
        print("desktop: Tkinter is unavailable; use migrate.py instead", file=sys.stderr)
        return 1

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"desktop: graphical display unavailable ({exc}); use migrate.py instead", file=sys.stderr)
        return 1
    root.title("birdOS Migration")
    root.minsize(720, 650)
    state = Workflow()
    results = queue.Queue()
    last_report = None
    controls = {}
    labels = {key: tk.StringVar(value="Choose a folder…") for key in ("source", "backup", "target")}
    labels["routes"] = tk.StringVar(value="Choose the reviewed route file from the target build…")
    firmware = tk.StringVar(value="auto")
    status = tk.StringVar(value="No card has been inspected.")
    shell = ttk.Frame(root, padding=18)
    shell.pack(expand=True, fill="both")
    shell.columnconfigure(0, weight=1)
    shell.rowconfigure(7, weight=1)
    ttk.Label(shell, text="Move your library to birdOS", font=("TkDefaultFont", 15, "bold")).grid(row=0, column=0, sticky="w")
    ttk.Label(shell, text="Offline preview · projected card folders only · no flashing or erasing", wraplength=900).grid(row=1, column=0, sticky="w", pady=(3, 12))

    def set_folder(key, value):
        nonlocal last_report
        if state.busy or not value:
            return
        last_report = None
        setattr(state, key, value)
        state.invalidate_review()
        labels[key].set(value)
        if key == "source":
            state.planned = None
            state.verified = None
            status.set("Source changed. Preview before backing up.")
        elif key == "backup":
            state.verified = None
            status.set("Backup changed. Verify before restoring.")
        elif key == "target":
            status.set("Target changed. Preview compatible data again before applying.")
        elif key == "routes":
            status.set("Route file changed. Preview compatible saves before applying.")
        refresh()

    def choose(key):
        value = filedialog.askdirectory(parent=root, mustexist=True, title=f"Choose {key} folder")
        set_folder(key, value)

    def choose_image():
        value = filedialog.askopenfilename(parent=root, title="Choose ordinary simulated image file",
                                           filetypes=[("Image files", "*.img *.raw *.bin"), ("All files", "*")])
        if value and not state.busy:
            state.image = value
            start("inspect-image")

    def choose_rehearsal():
        source_path = filedialog.askopenfilename(parent=root, title="Choose simulated source card image",
                                                  filetypes=[("Image files", "*.img *.raw *.bin"), ("All files", "*")])
        if not source_path:
            return
        knulli = messagebox.askyesnocancel(
            "Source layout", "Is this a KNULLI card with configured SHARE selection?\n"
            "Yes: use its boot setting and any second card.\n"
            "No: use a single recognized data extent.", parent=root)
        if knulli is None:
            return
        sd2 = workspace = ""
        if knulli:
            extra = messagebox.askyesnocancel("KNULLI SD2", "Is a second source card part of this setup?", parent=root)
            if extra is None:
                return
            if extra:
                sd2 = filedialog.askopenfilename(parent=root, title="Choose simulated KNULLI SD2 image")
                if not sd2:
                    return
            workspace = filedialog.askdirectory(parent=root, mustexist=True, title="Choose separate private workspace")
            if not workspace:
                return
        seed = filedialog.askopenfilename(parent=root, title="Choose prepared birdOS seed image")
        if not seed:
            return
        digest = simpledialog.askstring("Seed SHA-256", "Enter the independently reviewed seed SHA-256 (not authentication):",
                                        parent=root)
        if digest is None:
            return
        parent = filedialog.askdirectory(parent=root, mustexist=True, title="Choose where to keep the entire original backup")
        if not parent:
            return
        name = simpledialog.askstring("New backup", "New backup folder name:", initialvalue="birdOS-card-backup", parent=root)
        if name is None:
            return
        if not name or Path(name).name != name or name in (".", "..") or "/" in name or "\\" in name:
            messagebox.showerror("Backup folder", "Use a new folder name, not a path.", parent=root)
            return
        output = filedialog.asksaveasfilename(parent=root, title="New simulated card image",
                                              initialfile="birdOS-migrated.img", defaultextension=".img")
        if not output:
            return
        state.rehearsal = ImageRehearsal(source_path, seed, digest.strip().lower(), str(Path(parent) / name),
                                         output, knulli=knulli, sd2=sd2, workspace=workspace)
        start("rehearse-knulli" if knulli else "rehearse-card")

    def choose_routes():
        value = filedialog.askopenfilename(parent=root, title="Choose reviewed route file from target build")
        set_folder("routes", value)

    def choose_new_backup():
        folder = filedialog.askdirectory(parent=root, mustexist=True, title="Choose where to keep the backup")
        if not folder:
            return
        name = simpledialog.askstring("New backup", "New folder name:", initialvalue="birdOS-backup", parent=root)
        if name is None:
            return
        if not name or Path(name).name != name or name in (".", "..") or "/" in name or "\\" in name:
            messagebox.showerror("Backup folder", "Use a new folder name, not a path.", parent=root)
            return
        target = Path(folder) / name
        if target.exists() or target.is_symlink():
            messagebox.showerror("Backup folder", "That folder exists. Choose a new name or verify the existing backup.", parent=root)
            return
        set_folder("backup", str(target))

    def block(title, row, key):
        frame = ttk.LabelFrame(shell, text=title, padding=9)
        frame.grid(row=row, column=0, sticky="ew", pady=(0, 8))
        frame.columnconfigure(0, weight=1)
        ttk.Label(frame, textvariable=labels[key], wraplength=460).grid(row=0, column=0, sticky="w")
        return frame

    source = block("1. Inspect source card", 2, "source")
    controls["source"] = ttk.Button(source, text="Choose source", command=lambda: choose("source"))
    controls["source"].grid(row=0, column=1, sticky="e")
    inner = ttk.Frame(source)
    inner.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(5, 0))
    ttk.Label(inner, text="Firmware:").pack(side="left")
    controls["firmware"] = ttk.Combobox(inner, textvariable=firmware, values=FIRMWARES, width=12, state="readonly")
    controls["firmware"].pack(side="left", padx=6)

    def firmware_changed(_event):
        nonlocal last_report
        last_report = None
        state.firmware = firmware.get()
        state.planned = None
        state.verified = None
        state.invalidate_review()
        status.set("Firmware selection changed. Preview to continue.")
        refresh()

    controls["firmware"].bind("<<ComboboxSelected>>", firmware_changed)
    controls["plan"] = ttk.Button(inner, text="Preview", command=lambda: start("plan"))
    controls["plan"].pack(side="right")
    ttk.Label(source, text="Image inspection is read-only and separate from folder selection.", wraplength=460).grid(row=2, column=0, sticky="w", pady=(5, 0))
    controls["choose_image"] = ttk.Button(source, text="Inspect simulated image…", command=choose_image)
    controls["choose_image"].grid(row=2, column=1, sticky="e", pady=(5, 0))

    controls["choose_rehearsal"] = ttk.Button(source, text="Rehearse whole-card migration…", command=choose_rehearsal)
    controls["choose_rehearsal"].grid(row=3, column=0, columnspan=2, sticky="w", pady=(5, 0))

    backup = block("2. Keep a verified backup", 3, "backup")
    controls["new_backup"] = ttk.Button(backup, text="New backup…", command=choose_new_backup)
    controls["new_backup"].grid(row=0, column=1)
    controls["existing_backup"] = ttk.Button(backup, text="Existing…", command=lambda: choose("backup"))
    controls["existing_backup"].grid(row=0, column=2, padx=(5, 0))
    controls["backup"] = ttk.Button(backup, text="Back up", command=lambda: start("backup"))
    controls["backup"].grid(row=1, column=1, pady=(5, 0))
    controls["verify"] = ttk.Button(backup, text="Verify", command=lambda: start("verify"))
    controls["verify"].grid(row=1, column=2, pady=(5, 0))
    controls["recommend"] = ttk.Button(backup, text="Recommend installation choices", command=lambda: start("recommend"))
    controls["recommend"].grid(row=2, column=1, columnspan=2, sticky="e", pady=(5, 0))
    controls["metadata"] = ttk.Button(backup, text="Preview organization", command=lambda: start("metadata"))
    controls["metadata"].grid(row=2, column=0, sticky="w", pady=(5, 0))
    def choose_volume_workspace():
        value = filedialog.askdirectory(parent=root, mustexist=True,
                                        title="Choose a separate private volume workspace")
        if value and not state.busy:
            state.volume_workspace = value
            start("volume-inventory")

    controls["volume_inventory"] = ttk.Button(backup, text="Inspect retained card volumes…",
                                               command=choose_volume_workspace)
    controls["volume_inventory"].grid(row=3, column=0, columnspan=3, sticky="w", pady=(5, 0))
    def choose_recovery_volume():
        if not state.volume_inventory_current() or not state.volume_options:
            return
        choices = "\n".join(f"{n}. {role} partition {part} ({'selected data' if active else 'other volume'})"
                            for n, (role, part, digest, active) in enumerate(state.volume_options, 1))
        number = simpledialog.askinteger("Recover original volume", "Choose a volume by number:\n" + choices,
                                         minvalue=1, maxvalue=len(state.volume_options), parent=root)
        if number is None:
            return
        folder = filedialog.askdirectory(parent=root, mustexist=True, title="Choose where to put recovered files")
        if not folder:
            return
        name = simpledialog.askstring("New recovery folder", "New folder name:",
                                      initialvalue="birdOS-original-volume", parent=root)
        if name is None:
            return
        if not name or Path(name).name != name or name in (".", "..") or "/" in name or "\\" in name:
            messagebox.showerror("Recovery folder", "Use a new folder name, not a path.", parent=root)
            return
        state.volume_selection = state.volume_options[number - 1]
        state.volume_target = str(Path(folder) / name)
        state.volume_review = state.pending_volume = None
        start("volume-preview")

    controls["choose_volume_recovery"] = ttk.Button(backup, text="Preview volume recovery…",
                                                   command=choose_recovery_volume)
    controls["choose_volume_recovery"].grid(row=4, column=0, sticky="w", pady=(5, 0))
    controls["volume-apply"] = ttk.Button(backup, text="Recover reviewed volume",
                                         command=lambda: start("volume-apply"))
    controls["volume-apply"].grid(row=4, column=1, columnspan=2, sticky="e", pady=(5, 0))
    target = block("3. Restore to prepared birdOS", 4, "target")
    controls["target"] = ttk.Button(target, text="Choose target", command=lambda: choose("target"))
    controls["target"].grid(row=0, column=1)
    controls["restore"] = ttk.Button(target, text="Restore safe mappings", command=lambda: start("restore"))
    controls["restore"].grid(row=1, column=1, pady=(5, 0))
    compatibility = ttk.LabelFrame(shell, text="4. Review optional compatible saves and favorites", padding=9)
    compatibility.grid(row=5, column=0, sticky="ew", pady=(0, 8))
    compatibility.columnconfigure(0, weight=1)
    ttk.Label(compatibility, textvariable=labels["routes"], wraplength=460).grid(row=0, column=0, sticky="w")
    controls["routes"] = ttk.Button(compatibility, text="Choose routes…", command=choose_routes)
    controls["routes"].grid(row=0, column=1, columnspan=2, sticky="e")
    ttk.Label(compatibility, text="Reviewed route data is not independently authenticated.", wraplength=460).grid(row=1, column=0, sticky="w")
    controls["save-preview"] = ttk.Button(compatibility, text="Preview legacy saves", command=lambda: start("save-preview"))
    controls["save-preview"].grid(row=1, column=1, padx=4, pady=(4, 0))
    controls["save-apply"] = ttk.Button(compatibility, text="Apply legacy saves", command=lambda: start("save-apply"))
    controls["save-apply"].grid(row=1, column=2, pady=(4, 0))
    ttk.Label(compatibility, text="Unreviewed data stays in the backup; no overwrite.", wraplength=460).grid(row=2, column=0, sticky="w")
    controls["favorites-preview"] = ttk.Button(compatibility, text="Preview favorites", command=lambda: start("favorites-preview"))
    controls["favorites-preview"].grid(row=2, column=1, padx=4, pady=(4, 0))
    controls["favorites-apply"] = ttk.Button(compatibility, text="Apply favorites", command=lambda: start("favorites-apply"))
    controls["favorites-apply"].grid(row=2, column=2, pady=(4, 0))
    ttk.Label(compatibility, text="Current muOS Pickles: review separately; do not merge older progress.",
              wraplength=460).grid(row=3, column=0, sticky="w")
    controls["pickles-save-preview"] = ttk.Button(compatibility, text="Preview Pickles saves",
                                                   command=lambda: start("pickles-save-preview"))
    controls["pickles-save-preview"].grid(row=3, column=1, padx=4, pady=(4, 0))
    controls["pickles-save-apply"] = ttk.Button(compatibility, text="Apply Pickles saves",
                                                 command=lambda: start("pickles-save-apply"))
    controls["pickles-save-apply"].grid(row=3, column=2, pady=(4, 0))
    def choose_minarch_writers():
        if not state.minarch_probe or not state.minarch_suggestions:
            return
        suggested = ", ".join(f"{tag}={core}" for tag, core in state.minarch_suggestions)
        value = simpledialog.askstring("Confirm historical writers",
            "Only keep TAG=CORE pairs for which you know that core actually wrote the saved progress. "
            "The current stock launcher is evidence, not historical proof.",
            initialvalue=suggested, parent=root)
        if value is None:
            return
        pairs = []
        for part in value.split(","):
            tag, sep, core = part.strip().partition("=")
            if not sep or (tag, core) not in state.minarch_suggestions:
                messagebox.showerror("Confirm source cores", "Use only reviewed TAG=CORE pairs, or cancel.", parent=root)
                return
            pairs.append((tag, core))
        state.minarch_declarations = tuple(sorted(pairs))
        state.minarch_review = None
        start("minarch-save-preview")

    controls["minarch-probe"] = ttk.Button(compatibility, text="Inspect MinUI-family saves",
                                            command=lambda: start("minarch-probe"))
    controls["minarch-probe"].grid(row=4, column=0, sticky="w", pady=(4, 0))
    controls["choose_minarch_writers"] = ttk.Button(compatibility, text="Confirm writers and preview…",
                                                      command=choose_minarch_writers)
    controls["choose_minarch_writers"].grid(row=4, column=1, padx=4, pady=(4, 0))
    controls["minarch-save-apply"] = ttk.Button(compatibility, text="Apply MinUI saves",
                                                command=lambda: start("minarch-save-apply"))
    controls["minarch-save-apply"].grid(row=4, column=2, pady=(4, 0))
    ttk.Label(shell, textvariable=status, wraplength=900).grid(row=6, column=0, sticky="ew")
    log_frame = ttk.Frame(shell)
    log_frame.grid(row=7, column=0, sticky="nsew", pady=8)
    log_frame.columnconfigure(0, weight=1)
    log_frame.rowconfigure(0, weight=1)
    log = tk.Text(log_frame, wrap="word", height=10, state="disabled", font="TkDefaultFont")
    log.grid(row=0, column=0, sticky="nsew")
    scrollbar = ttk.Scrollbar(log_frame, command=log.yview)
    scrollbar.grid(row=0, column=1, sticky="ns")
    log.configure(yscrollcommand=scrollbar.set)
    bottom = ttk.Frame(shell)
    bottom.grid(row=8, column=0, sticky="ew")
    progress = ttk.Progressbar(bottom, mode="indeterminate")
    progress.pack(side="left", fill="x", expand=True, padx=(0, 8))

    def save_report():
        if last_report is None or state.busy:
            return
        value = filedialog.asksaveasfilename(parent=root, defaultextension=".json", initialfile="birdOS-migration-report.json", filetypes=[("JSON report", "*.json")])
        if not value:
            return
        try:
            with Path(value).open("x", encoding="utf-8") as stream:
                json.dump(last_report, stream, indent=2, ensure_ascii=False)
                stream.write("\n")
        except OSError as exc:
            messagebox.showerror("Save report", str(exc), parent=root)

    controls["save"] = ttk.Button(bottom, text="Save full report…", command=save_report)
    controls["save"].pack(side="right")

    def render(message):
        log.configure(state="normal")
        log.delete("1.0", "end")
        log.insert("1.0", message)
        log.configure(state="disabled")

    def refresh():
        for key, widget in controls.items():
            if key in ("plan", "backup", "verify", "recommend", "metadata", "restore", *REVIEW_ACTIONS):
                enabled = state.ready(key)
            elif key == "choose_volume_recovery":
                enabled = not state.busy and state.volume_inventory_current() and bool(state.volume_options)
            elif key == "volume-apply":
                enabled = state.ready(key)
            elif key == "choose_minarch_writers":
                enabled = (not state.busy and state.target_ready() and bool(state.minarch_suggestions)
                           and state.minarch_probe and state.minarch_probe[:3] == (state.backup, state.target, state.routes))
            elif key == "volume_inventory":
                enabled = not state.busy and bool(state.backup and state.verified == state.backup)
            elif key == "save":
                enabled = not state.busy and last_report is not None
            else:
                enabled = not state.busy
            widget.configure(state=("readonly" if key == "firmware" else "normal") if enabled else "disabled")

    def start(action):
        try:
            args = state.arguments(action)
        except (DesktopError, OSError) as exc:
            status.set(str(exc))
            refresh()
            return
        if action in REHEARSAL_ACTIONS and not messagebox.askyesno(
                "Simulated migration only", f"Keep a verified backup in:\n{state.rehearsal.backup}\n"
                f"Create a new regular image:\n{state.rehearsal.output}\n"
                "The source and seed remain unchanged. No physical cards are written.", parent=root):
            return
        if action == "volume-apply" and not messagebox.askyesno(
                "Recover original volume", f"Recover the reviewed original files into this new folder?\n"
                f"{state.volume_target}\nThe active installation and verified backup remain unchanged.", parent=root):
            return
        if action != "volume-apply" and action.endswith("-apply") and not messagebox.askyesno("Apply reviewed data", "Apply the reviewed compatible data to the selected target? The verified backup remains; existing data will not be overwritten.", parent=root):
            return
        state.busy = True
        if action in ("backup", "verify"):
            state.verified = None
        if action in ("backup", "verify", "restore", "save-apply", "favorites-apply", "pickles-save-apply", "minarch-save-apply"):
            state.invalidate_review()
        refresh()
        status.set({"inspect-image": "Inspecting ordinary image read-only…", "rehearse-card": "Verifying backup and rehearsing migration…", "rehearse-knulli": "Checking configured SHARE and rehearsing migration…", "plan": "Inspecting source…", "backup": "Backing up and verifying…", "verify": "Verifying backup…", "recommend": "Checking catalog recommendations…", "metadata": "Checking portable organization…", "volume-inventory": "Verifying and inspecting original volumes…", "volume-preview": "Reviewing original files…", "volume-apply": "Recovering to a separate folder…", "restore": "Restoring safe mappings…", "save-preview": "Reviewing compatible saves…", "save-apply": "Applying reviewed saves…", "pickles-save-preview": "Reviewing current Pickles progress…", "pickles-save-apply": "Applying the exact reviewed Pickles plan…", "minarch-probe": "Inspecting current source launchers…", "minarch-save-preview": "Reviewing explicitly confirmed raw saves…", "minarch-save-apply": "Applying exact reviewed MinUI-family plan…", "favorites-preview": "Reviewing favorites…", "favorites-apply": "Applying reviewed favorites…"}[action])
        progress.start(15)
        def worker():
            try:
                if action == "inspect-image":
                    value = call_cli(args[1:], cli=LAYOUT_PROBE)
                elif action == "volume-inventory":
                    value = call_cli(args[1:], cli=VOLUME_INVENTORY)
                elif action in ("volume-preview", "volume-apply"):
                    value = call_cli(args[1:], cli=VOLUME_RECOVERY)
                elif action in REHEARSAL_ACTIONS:
                    value = call_cli(args[1:], cli=KNULLI_REHEARSAL if action == "rehearse-knulli" else CARD_REHEARSAL)
                else:
                    value = call_cli(args)
                results.put((action, value, None))
            except Exception as exc:
                results.put((action, None, str(exc)))
        threading.Thread(target=worker, daemon=False).start()

    def poll():
        nonlocal last_report
        try:
            action, value, error = results.get_nowait()
        except queue.Empty:
            root.after(80, poll)
            return
        state.busy = False
        progress.stop()
        if error is not None:
            last_report = None
            state.failed(action)
            status.set(f"{action.capitalize()} did not finish. Review the report below.")
            render(error)
        else:
            state.completed(action, value)
            if action in REHEARSAL_ACTIONS:
                labels["backup"].set(state.backup or "Choose a folder…")
            last_report = value
            status.set({"inspect-image": "Image report ready; source, backup and target selection unchanged.", "rehearse-card": "Rehearsal complete. Review the image and backup report.", "rehearse-knulli": "Configured SHARE rehearsal complete. Review both source roles.", "plan": "Preview complete. Review what will be held in the backup.", "backup": "Backup verified." if state.verified else "Backup not verified.", "verify": "Backup verified." if state.verified else "Backup not verified.", "recommend": "Recommendations ready; nothing selected or downloaded.", "metadata": "Organization preview ready; nothing installed.", "volume-inventory": "Original volume inventory ready; nothing installed.", "volume-preview": "Review the separate recovery preview.", "volume-apply": "Recovery attempt complete. Review the report.", "restore": "Restore attempt complete. Review the report.", "save-preview": "Review the save proposal before applying." if state.save_review else "No eligible reviewed save proposal; inspect retained data.", "save-apply": "Save apply attempt complete. Review the report.", "pickles-save-preview": "Review Pickles progress; no files imported." if state.pickles_review else "No eligible reviewed Pickles plan.", "pickles-save-apply": "Pickles apply attempt complete. Review the report.", "minarch-probe": "Review source core evidence before confirming historical writers.", "minarch-save-preview": "Review the exact MinUI-family plan before applying." if state.minarch_review else "No eligible reviewed MinUI-family saves.", "minarch-save-apply": "MinUI-family apply attempt complete. Review the report.", "favorites-preview": "Review the favorites proposal before applying." if state.favorites_review else "No eligible reviewed favorites proposal; inspect retained data.", "favorites-apply": "Favorites apply attempt complete. Review the report."}[action])
            render("\n".join(report_lines(action, value)))
        refresh()
        root.after(80, poll)

    def close():
        if state.busy:
            messagebox.showinfo("Migration running", "Let the current operation finish before closing.", parent=root)
        else:
            root.destroy()

    root.protocol("WM_DELETE_WINDOW", close)
    refresh()
    root.after(80, poll)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
