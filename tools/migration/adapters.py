"""Conservative source classification for read-only desktop card projections.

Firmware-specific discovery and classification are separate from destination
policy.  Only verified portable data is mapped automatically in this MVP.
"""
from dataclasses import dataclass
import importlib.util
from pathlib import Path, PurePosixPath
import re
import sys

from core import Mapping

REPO = Path(__file__).resolve().parents[2]
BIRD_LAYOUTS = {"bird-layout-v1-A", "bird-layout-v1-B", "bird-layout-v1-control"}
FIRMWARES = ("birdos", "muos", "knulli", "rocknix", "unknown")
SAVE = {".srm", ".sav", ".rtc", ".flash", ".eep", ".eeprom", ".dsv", ".mcr", ".mcd"}
STATE = re.compile(r"\.state(?:[0-9]+|\.auto)?(?:\.png)?$|\.(?:ss[0-9]+|dss|ppst)$", re.I)
ASSETS = {"images", "media", "screenshots", "videos", "downloaded_images", "artwork", "miximages"}
METADATA = {"gamelist.xml", "gamelist.xml.bak", "metadata.pegasus.txt"}
SETTINGS = {"config", "configs", ".config", "settings", "system"}
APPLICATIONS = {"ports", "portmaster", "applications", "apps"}


@dataclass(frozen=True)
class Content:
    category: str
    relative: str | None
    reason: str


def exists(root, relative, directory=False):
    path = root
    for component in PurePosixPath(relative).parts:
        path = path / component
        if path.is_symlink():
            return False
    return path.is_dir() if directory else path.is_file()


def marker(root, relative, allowed):
    if not exists(root, relative):
        return False
    try:
        with (root / relative).open("rb") as stream:
            value = stream.read(129)
        return len(value) <= 128 and value.decode("ascii").strip() in allowed
    except (UnicodeError, OSError):
        return False


def detect(root):
    """Return evidence, not a guess from a generic ROM directory."""
    root = Path(root)
    candidates = []
    if marker(root, "Bird/layout", BIRD_LAYOUTS):
        candidates.append(("birdos", "Bird/layout version marker"))
    if exists(root, "system/knulli.conf"):
        candidates.append(("knulli", "system/knulli.conf"))
    if exists(root, "MUOS/save/file", True):
        candidates.append(("muos", "MUOS/save/file (legacy layout)"))
    elif (exists(root, "MUOS/pickles", True) and
          exists(root, "MUOS/wasabi", True)):
        candidates.append(("muos", "MUOS/pickles and MUOS/wasabi (current layout)"))
    # These are shared names on several CFWs. Only report a hint.
    rocknix_hint = (exists(root, ".config/retroarch", True) and
                    exists(root, ".config/emulationstation", True) and
                    exists(root, "roms", True))
    selected = candidates[0][0] if len(candidates) == 1 else "unknown"
    return {"firmware": selected, "evidence": [reason for _, reason in candidates],
            "candidates": [name for name, _ in candidates],
            "hints": ["ROCKNIX-like storage tree; confirm firmware explicitly"]
                     if rocknix_hint else []}


def _index():
    spec = importlib.util.spec_from_file_location("migration_library_index",
                                                  REPO / "bird-library-index.py")
    module = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def canonical_systems():
    """Use the existing indexer's canonical names and aliases."""
    index = _index()
    result = {}
    for system, aliases in index.ROM_ALIASES.items():
        for alias in (system, *aliases):
            key = alias.casefold()
            if key in result and result[key] != system:
                raise ValueError("ambiguous existing system alias")
            result[key] = system
    return result


def _classify_rom(parts, systems):
    if len(parts) < 3:
        return Content("unknown", None, "unclassified file in content root")
    folder = parts[1].casefold()
    tail = parts[2:]
    name = tail[-1]
    lowered = [x.casefold() for x in tail]
    suffix = PurePosixPath(name).suffix.lower()
    if folder == "bios":
        return Content("bios", "/".join(tail), "portable BIOS bytes; compatibility not implied")
    if folder in {"savestates", "states"} or STATE.search(name):
        return Content("save_state", None, "provider/serialization compatibility required")
    if folder == "saves" or suffix in SAVE:
        return Content("save", None, "match ROM and exact provider using existing save importer")
    if folder == "screenshots":
        return Content("capture", "/".join(tail), "user capture")
    if folder in APPLICATIONS:
        return Content("application", None, "executable or app data needs compatibility review")
    if name.casefold() in METADATA or any(x in ASSETS for x in lowered[:-1]):
        return Content("scraped_asset", None, "retain artwork and source metadata; translation pending")
    if name.casefold() in {"favorites.txt", "favorites.xml", "collections.xml"}:
        return Content("favorite_collection", None, "path translation required")
    if suffix in {".sh", ".exe", ".so", ".dll", ".apk", ".py"}:
        return Content("application", None, "not automatically installed")
    canonical = systems.get(folder)
    if canonical and canonical != "Ports":
        return Content("game", "/".join((canonical, *tail)), "preserve game and ordinary sidecars")
    return Content("unknown", None, "unrecognized or ambiguous platform folder")


def classify(firmware, path, systems):
    parts = PurePosixPath(path).parts
    lower = tuple(p.casefold() for p in parts)
    if firmware == "unknown":
        return Content("unknown", None, "firmware unidentified; verified backup only")
    if lower[0] == "roms":
        return _classify_rom(parts, systems)
    if firmware == "knulli" and lower[0] == "bios" and len(parts) > 1:
        return Content("bios", "/".join(parts[1:]), "portable BIOS bytes; compatibility not implied")
    if firmware == "muos" and lower[:2] == ("muos", "bios") and len(parts) > 2:
        return Content("bios", "/".join(parts[2:]), "portable BIOS bytes; compatibility not implied")
    if firmware == "muos" and lower[:2] in (("muos", "pickles"), ("muos", "save")):
        if "state" in lower or STATE.search(parts[-1]):
            return Content("save_state", None, "provider/serialization compatibility required")
        return Content("save", None, "preserve provider-owned tree; inspect exact provenance")
    if firmware == "muos" and lower[:2] == ("muos", "wasabi"):
        return Content("settings", None, "source bookmarks/settings/history; translate only after review")
    if firmware == "muos" and lower[:2] == ("muos", "info"):
        return Content("scraped_asset", None, "source catalogue and metadata; translation pending")
    if lower[0] in {"saves", "states", "savestates"}:
        category = "save_state" if lower[0] != "saves" or STATE.search(parts[-1]) else "save"
        return Content(category, None, "provider-specific progress; no implicit merge")
    if lower[0] == "screenshots" and firmware == "knulli" and len(parts) > 1:
        return Content("capture", "/".join(parts[1:]), "user capture")
    if firmware == "birdos" and lower[0] == "media" and len(parts) > 2:
        if parts[1].upper() in {"LISTEN", "READ", "WATCH"}:
            return Content("media", "/".join((parts[1].upper(), *parts[2:])), "birdOS media contract")
    if firmware == "birdos" and lower[:3] in {("bird", "state", "favorites.txt"),
                                               ("bird", "state", "recent.txt")}:
        return Content("favorite_collection", None, "exact target catalog paths must be checked")
    if lower[0] in APPLICATIONS:
        return Content("application", None, "executable or app data needs compatibility review")
    if lower[0] in SETTINGS or firmware == "birdos" and lower[0] == "bird":
        return Content("settings", None, "preserve original; do not copy runtime or device-bound settings")
    if lower[0] in {"themes", "artwork", "images"}:
        return Content("scraped_asset", None, "retain source assets")
    return Content("unknown", None, "unrecognized source file")


def birdos_destination(content):
    """Destination adapter consumes logical category/path, never source layout."""
    if content.relative is None:
        return None
    prefix = {"game": "ROMS", "bios": "ROMS/bios", "capture": "ROMS/screenshots",
              "media": "MEDIA"}.get(content.category)
    return f"{prefix}/{content.relative}" if prefix else None


def classifier(firmware, target="birdos"):
    if firmware not in FIRMWARES or target != "birdos":
        raise ValueError("unsupported firmware adapter")
    systems = canonical_systems()
    def map_file(path):
        content = classify(firmware, path, systems)
        return Mapping(content.category, birdos_destination(content), content.reason,
                       content.relative)
    return map_file
