"""PortMaster opens sooner. Installed as usercustomize.py beside sitecustomize.py
(console.sh), which start_portmaster.sh puts on Python's path.

- The first opening of a card, and the first after a power cut emptied the kept
  files, compiled 100 and more of PortMaster's Python files on the handheld. The
  system carries them compiled (console.sh), each with its source's hash. One
  that matches the card's source is kept like one Python had made itself; an
  updated PortMaster's files don't match and are compiled as before.
- PySDL2 asks for each name an SDL library could have, and each answer started
  ldconfig and more. The libraries are all in one folder.
"""
import ctypes.util
import importlib.machinery
import importlib.util
import os
import sys

SEED = os.environ.get("BIRD_PORTMASTER_SEED", "/usr/config/PortMaster/release/pycache")
LIBRARIES = os.environ.get("BIRD_LIBRARIES", "/usr/lib")

_read = importlib.machinery.SourceFileLoader.get_data
_find = ctypes.util.find_library


def _seeded(loader, path):
    """The system's compiled file for the source being loaded, as Python would
    have written it here."""
    prefix = sys.pycache_prefix
    if not (prefix and path.startswith(prefix) and path.endswith(".pyc")):
        raise FileNotFoundError(path)
    _, found, inside = path[len(prefix):].partition("/PortMaster/")
    if not found:
        raise FileNotFoundError(path)
    seed = _read(loader, os.path.join(SEED, inside))
    stat = os.stat(loader.path)
    if (seed[:4] != importlib.util.MAGIC_NUMBER or seed[4:8] != b"\3\0\0\0"
            or seed[8:16] != importlib.util.source_hash(_read(loader, loader.path))):
        raise FileNotFoundError(path)
    # Checked against the source once. From now on its time and size stand for it.
    data = b"".join((seed[:4], bytes(4), (int(stat.st_mtime) & 0xFFFFFFFF).to_bytes(4, "little"),
                     (stat.st_size & 0xFFFFFFFF).to_bytes(4, "little"), seed[16:]))
    if not sys.dont_write_bytecode:
        loader.set_data(path, data)  # quiet about a card that takes no file
    return data


def _get_data(self, path):
    try:
        return _read(self, path)
    except FileNotFoundError:
        return _seeded(self, path)


def _find_library(name):
    if not name.startswith("SDL2"):
        return _find(name)
    found = f"lib{name}.so.0"
    return found if os.path.exists(os.path.join(LIBRARIES, found)) else None


importlib.machinery.SourceFileLoader.get_data = _get_data
ctypes.util.find_library = _find_library
