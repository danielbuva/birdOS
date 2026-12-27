"""PortMaster draws first. Wi-Fi is waited for only by what the player asked for.

run-content.sh starts PortMaster and Wi-Fi together and writes how Wi-Fi ended to
/run/bird/network-result: 0 is online, anything else is offline. Until then:

- PortMaster asks once, early, whether it has an address and stays offline when
  it has none. That question gets a yes, and a download waits for the result.
- What PortMaster does by itself as it opens is put off: its hourly refresh of
  the port lists, when the card has them, and the question about its own update.
  Both run on an opening that finds Wi-Fi up, or from PortMaster's Options.
- A wait ends when PortMaster is asked to close.

start_portmaster.sh puts this folder on Python's path, so an update of
PortMaster cannot lose it. The names used below are those of 2026.07.28 and of
the versions it updates itself to. A name that is gone brings the wait back and
nothing else.
"""
import importlib.abc
import importlib.machinery
import json
import os
import pathlib
import socket
import sys
import threading
import time

RESULT = os.environ.get("BIRD_NETWORK_RESULT", "/run/bird/network-result")
LIMIT = float(os.environ.get("BIRD_NETWORK_LIMIT", 95))  # Wi-Fi's own limit is 91 s

_lookup = socket.getaddrinfo
_gui = None


def _result():
    try:
        with open(RESULT) as file:
            return file.read().strip()
    except OSError:
        return ""


def _closing():
    """Select + Start, in PortMaster or from birdOS (SDL turns TERM into a quit)."""
    if _gui is not None and not getattr(getattr(_gui, "events", None), "running", True):
        return True
    sdl = sys.modules.get("sdl2")
    return bool(sdl and threading.current_thread() is threading.main_thread()
                and sdl.SDL_QuitRequested())


def _getaddrinfo(*args, **kwargs):
    end = time.monotonic() + LIMIT
    while not _result() and time.monotonic() < end:
        if _closing():
            raise socket.gaierror(socket.EAI_AGAIN, "PortMaster is closing")
        time.sleep(.05)
    # Without a network the lookup fails by itself, at once.
    return _lookup(*args, **kwargs)


class _Socket(socket.socket):
    _undecided = False

    def connect(self, address):
        if self.type == socket.SOCK_DGRAM and self.family == socket.AF_INET and not _result():
            self._undecided = True
            return None
        return super().connect(address)

    def getsockname(self):
        return ("Wi-Fi", 0) if self._undecided else super().getsockname()


def _read(file):
    try:
        value = json.loads(file.read_text())
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _has_list(config):
    return any(source.get("last_checked") and source.get("data")
               for source in map(_read, config.glob("*.source.json")))


def _harbour(module):
    """The port lists as the card has them, instead of a wait for newer ones."""
    make = module.HarbourMaster.__init__

    def init(self, config, *args, **kwargs):
        global _gui
        callback = kwargs.get("callback")
        if hasattr(callback, "events"):
            _gui = callback
        if _result():
            return make(self, config, *args, **kwargs)
        tools = pathlib.Path(kwargs.get("tools_dir") or module.HM_TOOLS_DIR)
        if _has_list(tools / "PortMaster" / "config"):
            # PortMaster's own switch. It holds back these two refreshes only.
            make(self, {**config, "no-check": True}, *args, **kwargs)
            self.config["no-check"] = bool(config.get("no-check"))
        elif callback is None:
            make(self, config, *args, **kwargs)
        else:  # nothing to show without the network: say what it waits for
            with callback.enable_messages():
                callback.message("Connecting to Wi-Fi...")
                make(self, config, *args, **kwargs)

    module.HarbourMaster.__init__ = init


def _put_off(url):
    """PortMaster's own update question, unless it was chosen in Options."""
    if _result() or not str(url).endswith("/version.json"):
        return False
    tools = pathlib.Path(sys.modules["harbourmaster"].HM_TOOLS_DIR)
    # Options > Update PortMaster writes a null here.
    return _read(tools / "PortMaster/config/config.json").get("update_checked", "") is not None


def _fetches(module):
    if hasattr(module, "fetch_data_if_changed"):
        changed = module.fetch_data_if_changed
        module.fetch_data_if_changed = lambda url, *args, **kwargs: (
            (None, {}) if _put_off(url) else changed(url, *args, **kwargs))
    elif not hasattr(module, "__path__"):  # 2026.07.28: harbourmaster/util.py
        fetch = module.fetch
        module.fetch = lambda url: None if _put_off(url) else fetch(url)


_HOOKS = {"harbourmaster.harbour": _harbour, "harbourmaster.util": _fetches,
          "harbourmaster.util.net": _fetches}


class _Hooks(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        hook = _HOOKS.get(name)
        spec = hook and importlib.machinery.PathFinder.find_spec(name, path, target)
        if not spec:
            return None
        load = spec.loader.exec_module

        def exec_module(module):
            load(module)
            try:
                hook(module)
            except Exception as error:
                print(f"birdOS: {name} stays as it is: {error!r}", file=sys.stderr)

        spec.loader.exec_module = exec_module
        return spec


socket.getaddrinfo = _getaddrinfo
socket.socket = _Socket
sys.meta_path.insert(0, _Hooks())
