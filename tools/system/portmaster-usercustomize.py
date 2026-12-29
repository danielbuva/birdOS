"""PortMaster opens sooner. Installed as usercustomize.py beside sitecustomize.py
(console.sh), which start_portmaster.sh puts on Python's path.

- The first opening of a card, and the first after a power cut emptied the kept
  files, compiled 100 and more of PortMaster's Python files on the handheld. The
  system carries them compiled (console.sh), each with its source's hash. One
  that matches the card's source is kept like one Python had made itself; an
  updated PortMaster's files don't match and are compiled as before.
- PySDL2 asks for each name an SDL library could have, and each answer started
  ldconfig and more. The libraries are all in one folder.
- The port pictures, 100 MB on a card's first opening online and the changed
  parts after that, were downloaded before the first screen. PortMaster's own
  step now runs behind it. A port shows its picture once it has arrived.
"""
import copy
import ctypes.util
import importlib.abc
import importlib.machinery
import importlib.util
import json
import os
import queue
import re
import shutil
import sys
import threading
import time
import types
import zipfile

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


_pictures = queue.Queue()
_queued = set()
_installing = []  # what the player asked for goes first


class _Quiet:
    """What the thread gives PortMaster to report to: the screen is not its."""

    def __getattr__(self, name):
        return lambda *args, **kwargs: None

    def progress(self, *args, **kwargs):
        while _installing:
            time.sleep(.1)


def _screen(source):
    """PortMaster's own screen is open: not a command that ends when it is done."""
    return hasattr(source.hm.callback, "events") and "fifo_control" not in sys.argv


def _stale(source):
    md5 = getattr(source, "_data", {}).get("images.zip", {}).get("md5")
    try:
        return md5 is not None and source._images_md5_file.read_text().strip() != md5
    except OSError:
        return True


def _publish(source, names):
    images = {port: dict(kinds) for port, kinds in list(source.images.items())}
    for name in names:
        if name.casefold().endswith((".png", ".jpg")) and name.count(".") >= 2:
            port, kind, _ = name.casefold().rsplit(".", 2)
            images.setdefault(source.clean_name(port + ".zip"), {})[kind] = name
    source.images = images


def _parts(source, work, module):
    """A new card has none of the pictures. PortMaster would take them as one
    file, and begin again if closed before its end. Its parts are kept one by
    one, recorded as PortMaster records them, and its own step then finishes."""
    data = work._data
    names = sorted(name for name in data if re.fullmatch(r"images\.\d{3}\.zip", name))
    try:
        have = json.loads(work._images_json_file.read_text())
    except (OSError, ValueError):
        have = {}
    old = [name for name in names if have.get(name, {}).get("md5") != data[name]["md5"]]
    if len(old) <= work.MAX_IMAGES_XXX_ZIP:  # PortMaster takes these part by part
        return True
    download = module.net.download if hasattr(module, "net") else module.download
    for name in old:
        part = download(work.hm.temp_dir / name, data[name]["url"], data[name]["md5"],
                        callback=work.hm.callback)
        if part is None:
            return False
        images = []
        with zipfile.ZipFile(part) as archive:
            for entry in archive.namelist():
                if entry.casefold().endswith((".png", ".jpg")):
                    image = work.clean_name(entry.rsplit("/", 1)[-1])
                    (work._images_dir / image).write_bytes(archive.read(entry))
                    images.append(image)
        part.unlink()
        have[name] = {"md5": data[name]["md5"], "images": images}
        have.setdefault("images.zip", "")
        new = work._images_json_file.with_suffix(".new")
        new.write_text(json.dumps(have))
        os.replace(new, work._images_json_file)
        _publish(source, images)
    return True


def _fetch_pictures():
    try:
        os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
    except OSError:
        pass
    while True:
        source, step, module = _pictures.get()
        folder = source.hm.cfg_dir / "bird-images"  # PortMaster's own goes as it closes
        try:
            folder.mkdir(exist_ok=True)
            work = copy.copy(source)
            work.hm = types.SimpleNamespace(callback=_Quiet(), temp_dir=folder)
            if _parts(source, work, module):
                step(work)
                source._images_md5 = work._images_md5
                _publish(source, os.listdir(source._images_dir))
        except Exception as error:
            print(f"birdOS: port pictures wait for the next opening: {error!r}", file=sys.stderr)
        finally:
            shutil.rmtree(folder, ignore_errors=True)  # its one-file download stays otherwise
            _queued.discard(id(source))


def _installs_first(harbour):
    for name in ("install_port", "check_runtime"):
        call = getattr(harbour, name, None)
        if call and not hasattr(call, "_bird"):
            def first(*args, _call=call, **kwargs):
                _installing.append(1)
                try:
                    return _call(*args, **kwargs)
                finally:
                    _installing.pop()

            first._bird = True
            setattr(harbour, name, first)


def _lists(module):
    source = module.__dict__.get("PortMasterV3")
    if source is None or "_bird" in source.__dict__:
        return
    # 2026.07.28 calls the pictures' step _update; later versions _update_images.
    name = "_update_images" if hasattr(source, "_update_images") else "_update"
    step, make, read = getattr(source, name), source.__init__, source._load_images
    source._bird = True

    def later(self):
        if not _screen(self):
            return step(self)
        _installs_first(type(self.hm))
        if id(self) not in _queued:
            _queued.add(id(self))
            _pictures.put((self, step, module))
            if not any(thread.name == "bird-pictures" for thread in threading.enumerate()):
                threading.Thread(target=_fetch_pictures, name="bird-pictures", daemon=True).start()

    def init(self, *args, **kwargs):
        make(self, *args, **kwargs)
        if _screen(self) and _stale(self):  # a download that was cut off
            later(self)

    def load_images(self):
        if not _stale(self):
            return read(self)
        # One warning for each of 1,500 pictures that are on their way.
        module.logger.disable(module.__name__)
        try:
            read(self)
        finally:
            module.logger.enable(module.__name__)

    setattr(source, name, later)
    source.__init__, source._load_images = init, load_images


class _Hooks(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name not in ("harbourmaster.source", "harbourmaster.source.portmaster"):
            return None
        spec = importlib.machinery.PathFinder.find_spec(name, path, target)
        if not spec:
            return None
        load = spec.loader.exec_module

        def exec_module(module):
            load(module)
            try:
                _lists(module)
            except Exception as error:
                print(f"birdOS: {name} stays as it is: {error!r}", file=sys.stderr)

        spec.loader.exec_module = exec_module
        return spec


importlib.machinery.SourceFileLoader.get_data = _get_data
ctypes.util.find_library = _find_library
sys.meta_path.insert(0, _Hooks())
