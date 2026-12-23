#!/usr/bin/env python3
"""PortMaster opens before Wi-Fi has an answer; its first download waits."""
import os
import pathlib
import subprocess
import sys
import tempfile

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
start = (ROOT / "tools/system/start_portmaster.sh").read_text()
install = (ROOT / "tools/system/install-providers.sh").read_text()
assert "export PYTHONPATH=/usr/lib/bird-portmaster\n" in start
assert '"$dest/lib/bird-portmaster/sitecustomize.py"' in install
print("PortMaster network wait: PASS")
