#!/usr/bin/env python3
"""PortMaster opens before Wi-Fi has an answer and draws without it; a download
waits; leaving neither waits nor leaves the network lock held."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
CODE = r'''
import os, socket, threading, time
result = os.environ["BIRD_NETWORK_RESULT"]
# PortMaster's own question (pugwash/util.py), before and after the answer.
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(0)
s.connect(("1.1.1.1", 1)); assert s.getsockname()[0]; s.close()
start = time.monotonic()
threading.Timer(.4, lambda: open(result, "w").write("69\n")).start()
found = socket.getaddrinfo("127.0.0.1", 80, type=socket.SOCK_STREAM)
assert .3 < time.monotonic() - start < 5 and found[0][4] == ("127.0.0.1", 80)
# A real connection, with TLS's subclass of the socket loaded after ours.
import ssl
server = socket.create_server(("127.0.0.1", 0))
client = socket.create_connection(server.getsockname()); peer, _ = server.accept()
client.sendall(b"x"); assert peer.recv(1) == b"x"
assert issubclass(ssl.SSLSocket, socket.socket)
u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.connect(("127.0.0.1", 9))
assert u.getsockname()[0] == "127.0.0.1"
# No answer at all: a lookup ends its wait by itself.
os.unlink(result); start = time.monotonic()
socket.getaddrinfo("127.0.0.1", 80); assert .9 < time.monotonic() - start < 5
'''
with tempfile.TemporaryDirectory() as tmp:
    folder = pathlib.Path(tmp, "hook")
    folder.mkdir()
    (folder / "sitecustomize.py").write_bytes((ROOT / "tools/system/portmaster-sitecustomize.py").read_bytes())
    subprocess.run([sys.executable, "-B", "-c", CODE], check=True, env={
        **os.environ, "PYTHONPATH": str(folder), "BIRD_NETWORK_RESULT": f"{tmp}/result", "BIRD_NETWORK_LIMIT": "1"})
# What PortMaster does by itself as it opens, against a copy of its names.
HOOKS = r'''
import contextlib, json, os, pathlib, sys, time
tools = pathlib.Path(os.environ["TOOLS"])
import harbourmaster.harbour as harbour
from harbourmaster.util import net
config = tools / "PortMaster/config"
asked = []
class Window:
    events = type("Events", (), {"running": True})()
    @contextlib.contextmanager
    def enable_messages(self):
        yield
    def message(self, text):
        asked.append(text)
def opened(**kwargs):
    made = harbour.HarbourMaster({"no-check": False}, **kwargs)
    return made.made_with, made.config["no-check"]
# A card without a port list waits for it, and says for what.
assert opened(callback=Window()) == (False, False) and asked == ["Connecting to Wi-Fi..."]
# With a list it opens on that list, and later choices check again.
(config / "020.source.json").write_text(json.dumps({"last_checked": "x", "data": {"ports": []}}))
assert opened(callback=Window()) == (True, False) and len(asked) == 1
# Its own update question is put off, not the one chosen in Options.
url = "https://example.invalid/latest/download/version.json"
(config / "config.json").write_text(json.dumps({"update_checked": "x"}))
assert net.fetch_data_if_changed(url) == (None, {}) and net.fetch_data_if_changed(url[:-4] + "zip") == "fetched"
(config / "config.json").write_text("{}")
assert net.fetch_data_if_changed(url) == (None, {})
(config / "config.json").write_text(json.dumps({"update_checked": None}))
assert net.fetch_data_if_changed(url) == "fetched"
# With Wi-Fi's answer everything is PortMaster's own again.
(config / "config.json").write_text(json.dumps({"update_checked": "x"}))
pathlib.Path(os.environ["BIRD_NETWORK_RESULT"]).write_text("0")
assert opened(callback=Window()) == (False, False) and net.fetch_data_if_changed(url) == "fetched"
# Asked to close while it waits: the lookup gives up at once.
os.unlink(os.environ["BIRD_NETWORK_RESULT"])
import socket
window = Window(); window.events = type("Events", (), {"running": False})()
(config / "020.source.json").unlink()
opened(callback=window)
start = time.monotonic()
try:
    socket.getaddrinfo("127.0.0.1", 80)
except socket.gaierror:
    assert time.monotonic() - start < 1
else:
    raise AssertionError("still waited")
'''
with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp)
    package = root / "path/harbourmaster"
    (package / "util").mkdir(parents=True)
    (root / "tools/PortMaster/config").mkdir(parents=True)
    (package / "__init__.py").write_text("import os, pathlib\nHM_TOOLS_DIR = pathlib.Path(os.environ['TOOLS'])\n")
    (package / "harbour.py").write_text(
        "from harbourmaster import HM_TOOLS_DIR\n"
        "class HarbourMaster:\n"
        "    def __init__(self, config, callback=None):\n"
        "        self.config = dict(config); self.made_with = config['no-check']\n")
    (package / "util/__init__.py").write_text("")
    (package / "util/net.py").write_text("def fetch_data_if_changed(url, validators=None):\n    return 'fetched'\n")
    (root / "path/sitecustomize.py").write_bytes((ROOT / "tools/system/portmaster-sitecustomize.py").read_bytes())
    subprocess.run([sys.executable, "-B", "-c", HOOKS], check=True, env={
        **os.environ, "PYTHONPATH": str(root / "path"), "TOOLS": str(root / "tools"),
        "BIRD_NETWORK_RESULT": f"{tmp}/result", "BIRD_NETWORK_LIMIT": "5"})

# Leaving ends the Wi-Fi attempt as a whole: nothing of it keeps the lock.
network = (ROOT / "kernel/rocknix/stock-root/bird-network.sh").read_text()
bounded = network[network.index("bounded_command() {"):]
bounded = bounded[:bounded.index("\n}\n") + 3]
timeout = shutil.which("timeout") or shutil.which("gtimeout")
if timeout and shutil.which("flock"):
    with tempfile.TemporaryDirectory() as tmp:
        attempt = f"TIMEOUT_PROGRAM={timeout}\n{bounded}: >{tmp}/begun\nbounded_command 20s sleep 20\ntrue\n"
        owner = subprocess.Popen(["bash", "-c",
            f'exec 9>{tmp}/lock; flock 9; exec "{timeout}" 30s bash -c "$1"', "_", attempt])
        while not pathlib.Path(tmp, "begun").exists():
            time.sleep(.01)
        time.sleep(.3)
        owner.terminate()
        owner.wait(5)
        subprocess.run(["flock", "-w", "2", f"{tmp}/lock", "true"], check=True)
else:
    print("skip - the network lock: no timeout or flock here")
start = (ROOT / "tools/system/start_portmaster.sh").read_text()
install = (ROOT / "tools/system/install-providers.sh").read_text()
assert "export PYTHONPATH=/usr/lib/bird-portmaster\n" in start
assert '"$dest/lib/bird-portmaster/sitecustomize.py"' in install
print("PortMaster network wait: PASS")
