#!/usr/bin/env python3
"""A deliberately small portable preference adapter, using verified backup bytes.

KNULLI's documented saved PulseAudio percentage is the only translated value.
The target is a separate, offline prepared birdOS STORAGE projection, not DATA
or a device. Percentage parity does not imply equal acoustic loudness.
"""
from pathlib import Path
import hashlib
import re
import tempfile

from core import (MigrationError, verify_backup, _root, _separate, _key,
                  _relative, _hash_file, _destination, _install)

SOURCE = "system/knulli.conf"
OLD_SOURCE = "system/batocera.conf"
DESTINATION = ".config/system/configs/system.cfg"
TARGET_MARKER = b"bird-storage-v1\n"
TARGET_KEYS = ("system.audio.volume", "audio.volume", "global.audio.volume")
MAX_CONFIG_BYTES = 1024 * 1024
# A conservative UI review cue, not a medically or acoustically calibrated
# safety guarantee or a change to the OS's supported range.
HIGH_VOLUME_REVIEW = 80


def _lookup(root, relative):
    """Read-only exact name/alias lookup; never follow links or make parents."""
    parent = root
    parts = _relative(relative)
    for n, part in enumerate(parts):
        matches = [path for path in parent.iterdir() if _key(path.name) == _key(part)]
        if not matches:
            return None, ""
        if len(matches) != 1 or matches[0].name != part:
            return None, "existing case or Unicode-equivalent target path"
        path = matches[0]
        if path.is_symlink():
            return None, "existing path is a symbolic link"
        if n < len(parts) - 1:
            if not path.is_dir():
                return None, "target parent is not a real directory"
        parent = path
    return parent, ""


def _percent(text):
    # Canonical decimal values 0..100. Accept up to three digits as both
    # current birdOS readers support that width (no sign, spaces or units).
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{1,3}", text):
        return None
    n = int(text)
    return n if n <= 100 else None


def _read_source(archive, row):
    if row["size"] > MAX_CONFIG_BYTES:
        return None, "source configuration exceeds the prototype's review limit"
    path = archive/"objects"/row["sha256"]
    raw = path.read_bytes()
    if len(raw) != row["size"] or hashlib.sha256(raw).hexdigest() != row["sha256"]:
        raise MigrationError("verified source configuration changed before reading")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, "source configuration encoding is unreviewed"
    values = []
    for line in text.split("\n"):
        key, sep, value = line.partition("=")
        if sep and key == "audio.volume":
            values.append(value)
        elif sep and key.strip() == "audio.volume":
            return None, "source uses an unreviewed spelling of audio.volume"
    if len(values) != 1:
        return None, "source audio.volume is missing or duplicated; review required"
    n = _percent(values[0])
    if n is None:
        return None, "source audio.volume is not an integer from 0 to 100"
    return n, ""


def _target_volume(existing):
    """Read the same precedence as bird-volume.sh, without changing the file."""
    if existing.stat().st_size > MAX_CONFIG_BYTES:
        return None
    raw = existing.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    values = {}
    for line in text.split("\n"):
        key, sep, raw_value = line.partition("=")
        if sep and key in TARGET_KEYS:
            # Do not claim agreement for a value outside the normal explicit
            # format, even if one particular OS reader would pick a fallback.
            values[key] = raw_value
    for key in TARGET_KEYS:
        if values.get(key):
            return _percent(values[key])
    return None


def _report(kind, status, value=None, reason="", target_value=None, applied=False):
    review = status not in ("unchanged", "restored") or (value is not None and value >= HIGH_VOLUME_REVIEW)
    return {
        "firmware": kind,
        "target_firmware": "birdos",
        "source": SOURCE,
        "destination": DESTINATION,
        "status": status,
        "proposed": {"audio.volume": value} if value is not None else {},
        "existing_volume": target_value,
        "applied": applied,
        "reason": reason,
        "high_volume_review": value is not None and value >= HIGH_VOLUME_REVIEW,
        "acoustic_equivalence": False,
        "review_required": review,
        "review_pending": review,
        "retained": [],
    }


def import_settings(backup_dir, storage_dir, apply=False):
    """Preview or create a single volume preference; never edit existing config."""
    archive, storage = _root(backup_dir), _root(storage_dir)
    _separate(archive, storage)
    manifest = verify_backup(archive)
    if manifest["target_firmware"] != "birdos":
        raise MigrationError("backup target is not birdOS")
    marker, conflict = _lookup(storage, ".bird-storage")
    if (conflict or marker is None or not marker.is_file()
            or marker.stat().st_size != len(TARGET_MARKER) or marker.read_bytes() != TARGET_MARKER):
        raise MigrationError("settings need a separate prepared birdOS STORAGE projection")
    firmware = manifest["firmware"]
    rows = {row["path"]: row for row in manifest["files"]}

    def report(status, *args, **kwargs):
        out = _report(firmware, status, *args, **kwargs)
        if SOURCE in rows:
            out["retained"].append({"path": SOURCE, "reason": "full source configuration and all other settings remain in verified backup"})
        if OLD_SOURCE in rows:
            out["retained"].append({"path": OLD_SOURCE, "reason": "legacy configuration is not translated"})
        return out

    if firmware != "knulli":
        return report("unsupported", reason="no reviewed portable settings adapter for this firmware")
    source = rows.get(SOURCE)
    if source is None:
        return report("retained", reason="exact KNULLI source configuration is absent; no stale fallback")
    if OLD_SOURCE in rows:
        # Different releases used different files. Do not guess the effective
        # source configuration when both generations appear in one inventory.
        return report("retained", reason="both current and legacy source configurations are present")
    value, reason = _read_source(archive, source)
    if value is None:
        return report("retained", reason=reason)

    existing, conflict = _lookup(storage, DESTINATION)
    if conflict:
        return report("conflict", value, reason=conflict)
    if existing is not None:
        if not existing.is_file():
            return report("conflict", value, reason="existing configuration is not a regular file")
        target_value = _target_volume(existing)
        if target_value is not None and target_value == value:
            return report("unchanged", value, target_value=target_value)
        return report("conflict", value, target_value=target_value,
                       reason="existing configuration retained unchanged; no automatic merge")
    if not apply:
        return report("planned", value,
                       reason="explicit apply required; equal percentages do not establish equal loudness")

    contents = f"audio.volume={value}\n".encode("ascii")
    # Use the core's checked no-replace publication. Only a new config can be
    # written; every other target preference remains completely untouched.
    destination, reason = _destination(storage, DESTINATION)
    if destination is None:
        return report("conflict", value, reason=reason)
    with tempfile.TemporaryDirectory(prefix="bird-migration-settings-") as tmp:
        candidate = Path(tmp)/"system.cfg"
        candidate.write_bytes(contents)
        sha, size, modified = _hash_file(candidate)
        status = _install(candidate, destination,
                          {"sha256": sha, "size": size, "mtime_ns": modified})
    return report(status, value,
                   reason="existing configuration retained unchanged" if status == "conflict" else "",
                   applied=status == "restored")
