"""Read-only CoverPlayer persistence relationships from a verified KNULLI SHARE.

The caller supplies the previously verified inventory and bounded object reader.
No source path is opened and no target application state is written.
"""
import re
from decimal import Decimal, InvalidOperation
from pathlib import PurePosixPath

from core import MigrationError, _portable

# std::quoted writer format; preserve exact positions as decimal strings.
QUOTED = r'"((?:[^"\\]|\\["\\])*)"'
NUMBER = r'([0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?)'
PROGRESS = re.compile(QUOTED + r'\s+' + NUMBER + r'\s+([01])')
BOOKMARK = re.compile(QUOTED + r'\s+' + NUMBER)
COLLECTION = re.compile(QUOTED + r'\s+' + QUOTED + r'(?:\s+' + QUOTED + r')?')
MARKERS = {"LAST": re.compile("LAST " + QUOTED), "ROOT": re.compile("ROOT " + QUOTED)}
MAX_STATE = 4 * 1024 * 1024


def _unquote(value):
    return re.sub(r'\\(["\\])', r'\1', value)


def _identity(row):
    return {"source_path": row["path"], "source_sha256": row["sha256"], "source_size": row["size"]}


def _relative_media(reference):
    if not reference.startswith("/userdata/"):
        return None
    path = reference[len("/userdata/"):]
    try:
        return path if _portable(path) else None
    except MigrationError:
        return None


def _media(records, reference):
    path = _relative_media(reference)
    if path is None:
        return {"status": "retained", "reason": "source media namespace not reviewed"}
    row = records.get(path)
    if row is None:
        return {"status": "unresolved", "source_path": path, "reason": "exact source media absent"}
    if PurePosixPath(path).suffix.lower() != ".mp3":
        return {"status": "retained", **_identity(row), "reason": "not the reviewed CoverPlayer audio format"}
    if (not path.startswith("audiobooks/") or row["category"] != "media"
            or row["destination"] != "MEDIA/LISTEN/" + path):
        return {"status": "retained", **_identity(row), "reason": "media preserved without a reviewed target mapping"}
    return {"status": "proposed", **_identity(row), "destination": row["destination"],
            "reason": "exact source audio identity; player state translation not installed"}


def _folder(records, reference):
    path = _relative_media(reference.rstrip("/"))
    if path is None:
        return {"status": "retained", "reason": "source folder namespace not reviewed"}
    count = sum(key.startswith(path + "/") for key in records)
    return {"status": "retained" if count else "unresolved", "source_path": path,
            "source_file_count": count, "reason": "folder membership preserved; target collection not installed"}


def _position(value):
    # The source writes finite non-negative double positions using precision 17.
    try:
        number = Decimal(value)
        return number.is_finite() and 0 <= number <= Decimal("1.7976931348623157e308")
    except InvalidOperation:
        return False


def _rows(lines, pattern, records, progress):
    result = []
    for line_no, line in lines:
        match = pattern.fullmatch(line)
        if not match or not _position(match[2]):
            result.append({"line": line_no, "status": "retained", "reason": "unreviewed state row"})
            continue
        reference = _unquote(match[1])
        row = {"line": line_no, "reference": reference, "position_seconds": match[2],
               **_media(records, reference)}
        if progress:
            row["completed"] = match[3] == "1"
        result.append(row)
    # Source progress uses last entry for a repeated media ID; do not silently
    # choose between duplicate records in a portable proposal.
    if progress:
        counts = {}
        for row in result:
            if "reference" in row:
                counts[row["reference"]] = counts.get(row["reference"], 0) + 1
        for row in result:
            if counts.get(row.get("reference"), 0) > 1:
                row.update(status="retained", reason="repeated progress identity; original retained")
    return result


def preview_coverplayer(archive, records, read_verified):
    profiles = []
    for profile in ("coverplayer", "coverplayer-test"):
        prefix = f"system/configs/{profile}/CoverPlayer/CoverPlayer/"
        files = {path[len(prefix):]: row for path, row in records.items() if path.startswith(prefix)}
        if not files:
            continue
        report = {"profile": profile, "files": [], "installed": False}
        for name, source in sorted(files.items()):
            info = {**_identity(source), "name": name, "entries": []}
            report["files"].append(info)
            if name not in {"progress-v1.txt", "bookmarks-v1.txt", "collections-v1.txt",
                            "collections-v2.txt", "language-v1.txt"}:
                info["reason"] = "unreviewed application file; original retained"
                continue
            if name == "collections-v1.txt" and "collections-v2.txt" in files:
                info["reason"] = "source prefers existing v2 collection file; legacy bytes retained"
                continue
            raw = read_verified(archive, source, MAX_STATE)
            if raw is None:
                info["reason"] = "state file exceeds review limit"
                continue
            try:
                lines = raw.decode("utf-8").splitlines()
            except UnicodeDecodeError:
                info["reason"] = "unreviewed state encoding"
                continue
            if name == "progress-v1.txt":
                if not lines or lines[0] not in {f"COVERPLAYER_PROGRESS {v}" for v in (1, 2, 3)}:
                    info["reason"] = "unreviewed progress version"
                    continue
                version = int(lines[0][-1])
                info["version"] = version
                start = version  # v1: header; v2: LAST; v3: LAST and ROOT
                markers = () if version == 1 else ("LAST",) if version == 2 else ("LAST", "ROOT")
                for idx, marker in enumerate(markers, 1):
                    match = MARKERS[marker].fullmatch(lines[idx]) if len(lines) > idx else None
                    if match is None:
                        info["reason"] = "unreviewed progress header"
                        break
                    reference = _unquote(match[1])
                    info[marker.lower()] = {"reference": reference,
                        **(_media(records, reference) if marker == "LAST" else _folder(records, reference))} if reference else {"reference": "", "status": "unset"}
                else:
                    info["entries"] = _rows(enumerate(lines[start:], start + 1), PROGRESS, records, True)
            elif name == "bookmarks-v1.txt":
                info["entries"] = _rows(enumerate(lines, 1), BOOKMARK, records, False)
            elif name.startswith("collections-"):
                for i, line in enumerate(lines, 1):
                    match = (COLLECTION if name == "collections-v2.txt" else re.compile(QUOTED)).fullmatch(line)
                    if not match:
                        info["entries"].append({"line": i, "status": "retained", "reason": "unreviewed collection row"})
                        continue
                    if name == "collections-v2.txt":
                        label, reference = _unquote(match[1]), _unquote(match[2])
                        kind = _unquote(match[3]) if match[3] is not None else "audiobook"
                    else:
                        reference = _unquote(match[1])
                        label, kind = PurePosixPath(reference).name, "audiobook"
                    info["entries"].append({"line": i, "name": label, "type": kind,
                                            "reference": reference, **_folder(records, reference)})
            elif name == "language-v1.txt":
                if len(lines) == 1 and lines[0] in {"de", "en"}:
                    info["language"] = lines[0]
                else:
                    info["reason"] = "unreviewed explicit language preference"
        profiles.append(report)
    return profiles
