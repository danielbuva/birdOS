#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test channels for a TV trial, from the files make-media.sh made.

    python3 serve.py MEDIA [PORT]        (8931, and HTTPS on the next one)

/list.m3u is the channel list; its addresses follow the one you asked it under. The HTTPS
channel is there when openssl is: its certificate is made at the start and no program should
trust it, so it shows what decrypting costs, not that certificates are checked.

A bad network, for every stream at once, while the address is opened in any browser or curl:

    /slow?kbit=1500&s=30      at most this fast, for this long
    /silent?s=20              nothing arrives, for this long
    /normal                   back at once
"""
import http.server
import pathlib
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

if len(sys.argv) < 2:
    sys.exit(__doc__)
MEDIA = pathlib.Path(sys.argv[1]).resolve()
SEGMENTS = {p: sorted(MEDIA.glob(p + "_*.ts")) for p in ("v360", "v720", "v1080", "v720p50", "v576")}
STARTED = time.time() - 60
CHANNELS = [("Three sizes", "sizes.m3u8"), ("720p", "v720.m3u8"), ("1080p", "v1080.m3u8"),
            ("720p endless TS", "v720.ts"), ("SD MPEG-2 TS", "v576.ts"), ("720p50 endless TS", "v720p50.ts")]


HTTPS_PORT = None
BAD = {"until": 0.0, "kbit": 0}


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def put(self, data):
        """Sends, as badly as was asked for."""
        for i in range(0, len(data), 4096):
            while time.monotonic() < BAD["until"] and not BAD["kbit"]:
                time.sleep(0.1)
            piece = data[i:i + 4096]
            self.wfile.write(piece)
            if time.monotonic() < BAD["until"]:
                time.sleep(len(piece) * 8 / (BAD["kbit"] * 1000))

    def reply(self, data, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.put(data)

    def live(self, name):
        """A live playlist: six segments that move on every four seconds."""
        files = SEGMENTS[name]
        first = int((time.time() - STARTED) / 4)
        out = ["#EXTM3U", "#EXT-X-VERSION:3", "#EXT-X-TARGETDURATION:5", f"#EXT-X-MEDIA-SEQUENCE:{first}",
               f"#EXT-X-DISCONTINUITY-SEQUENCE:{first // len(files)}"]
        for k in range(first, first + 6):
            if k % len(files) == 0 and k != first:
                out.append("#EXT-X-DISCONTINUITY")
            out += ["#EXTINF:4.0,", f"{files[k % len(files)].name}?n={k}"]
        self.reply(("\n".join(out) + "\n").encode(), "application/vnd.apple.mpegurl")

    def endless(self, name):
        """One MPEG-TS stream with no end, a second ahead and then at the film's speed."""
        self.send_response(200)
        self.send_header("Content-Type", "video/mp2t")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        files = SEGMENTS[name]
        rate = sum(f.stat().st_size for f in files) / (4 * len(files))
        sent, start = 0, time.monotonic()
        k = 0
        while True:
            data = files[k % len(files)].read_bytes()
            k += 1
            for i in range(0, len(data), 8192):
                self.put(data[i:i + 8192])
                sent += len(data[i:i + 8192])
                wait = sent / rate - 1 - (time.monotonic() - start)
                if wait > 0:
                    time.sleep(wait)

    def do_GET(self):
        path = self.path.split("?")[0].lstrip("/")
        stem, _, end = path.rpartition(".")
        try:
            if path in ("slow", "silent", "normal"):
                asked = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                seconds = int(asked.get("s", ["20"])[0])
                BAD["kbit"] = max(int(asked.get("kbit", ["1500"])[0]), 1) if path == "slow" else 0
                BAD["until"] = 0 if path == "normal" else time.monotonic() + seconds
                print(f"{time.strftime('%H:%M:%S')} network: {path} {self.path.partition('?')[2]}", flush=True)
                self.send_response(204)
                self.send_header("Content-Length", "0")
                self.end_headers()
            elif path == "list.m3u":
                host = self.headers.get("Host")
                lines = [f"#EXTINF:-1,{n}\nhttp://{host}/{f}\n" for n, f in CHANNELS]
                if HTTPS_PORT:
                    lines.append(f"#EXTINF:-1,720p over HTTPS\nhttps://{host.rpartition(':')[0]}:{HTTPS_PORT}/v720.m3u8\n")
                self.reply(("#EXTM3U\n" + "".join(lines)).encode(), "audio/x-mpegurl")
            elif path == "sizes.m3u8":
                out = "#EXTM3U\n"
                for n, bandwidth, size in (("v360", 928000, "640x360"), ("v720", 2628000, "1280x720"),
                                           ("v1080", 5128000, "1920x1080")):
                    out += f"#EXT-X-STREAM-INF:BANDWIDTH={bandwidth},RESOLUTION={size}\n{n}.m3u8\n"
                self.reply(out.encode(), "application/vnd.apple.mpegurl")
            elif end == "m3u8" and stem in SEGMENTS:
                self.live(stem)
            elif end == "ts" and stem in SEGMENTS:
                self.endless(stem)
            elif any(path == f.name for files in SEGMENTS.values() for f in files):
                self.reply((MEDIA / path).read_bytes(), "video/mp2t")
            else:
                self.send_error(404)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True


port = int(sys.argv[2]) if len(sys.argv) > 2 else 8931
missing = [name for name, files in SEGMENTS.items() if not files]
if missing:
    sys.exit(f"no files for {', '.join(missing)} in {MEDIA}: run make-media.sh {MEDIA}")


def secure(port):
    """The same files over HTTPS, under a certificate made now."""
    with tempfile.TemporaryDirectory() as folder:
        key, cert = f"{folder}/key.pem", f"{folder}/cert.pem"
        try:
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj",
                            "/CN=tv-trial", "-keyout", key, "-out", cert], check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError):
            return None
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
    server = http.server.ThreadingHTTPServer(("", port), Handler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.handle_error = lambda *a: None  # a client that refuses the certificate
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return port


HTTPS_PORT = secure(port + 1)
http.server.ThreadingHTTPServer(("", port), Handler).serve_forever()
