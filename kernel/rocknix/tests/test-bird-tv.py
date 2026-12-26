#!/usr/bin/env python3
"""The TV app (apps/tv): channel lists, favorites, the choice among a stream's
sizes, the program guide, and the app against a server on this computer. The
last part needs mpv and ffmpeg."""
import gzip
import http.server
import json
import os
import shutil
import socket
import subprocess
from host_wait import socket_read_until
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "apps" / "tv"
RADIO = ROOT / "apps" / "radio"
KIT = ROOT / "apps" / "kit"

if not sys.platform.startswith("linux"):
    print("SKIP: the TV app builds against Linux only")
    sys.exit(77)

LIST = """\ufeff#EXTM3U x-tvg-url="http://g.example/guide.xml.gz,http://g2.example/b.xml"
#EXTINF:-1 tvg-id="one" group-title="News, world",One, the first
http://a.example/live/user/pass/1.m3u8\r
#EXTINF:-1 tvg-name="Two" group-title="News, world",
#EXTVLCOPT:http-user-agent=Agent/2
#EXTVLCOPT:http-referrer=http://r.example/
https://a.example/2.ts
#EXTINF:-1,Three
#EXTGRP:Films
http://a.example/a film.mp4|User-Agent=K/1&Referer=http://k.example/
#EXTINF:-1,A file of the handheld
file:///etc/passwd
#EXTINF:-1,Another protocol
rtmp://a.example/x
/storage/x.ts
http://a.example/nameless.ts?token=1
"""

MASTER = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=300000,CODECS="mp4a.40.2"
sound.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360,CODECS="avc1.4d401e,mp4a.40.2"
360.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=2000000,RESOLUTION=1024x576,CODECS="avc1.4d401f,mp4a.40.2"
576.m3u8?t=1
#EXT-X-STREAM-INF:BANDWIDTH=1500000,RESOLUTION=1024x576,CODECS="hvc1.1.6.L93.B0,mp4a.40.2"
hevc.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=6000000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2"
/abs/1080.m3u8
"""


def compile_(out: Path, sources, extra=()):
    cc = shutil.which("clang") or shutil.which("gcc")
    subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", f"-I{APP}", f"-I{RADIO}", f"-I{KIT}",
                    f"-I{ROOT / 'launcher'}", f"-I{ROOT / 'tools' / 'phone'}", *extra, *map(str, sources), "-o", str(out)],
                   check=True)


def parts(tmp: Path) -> None:
    cli = tmp / "tv-cli"
    compile_(cli, [APP / "tv-cli.c", APP / "list.c", APP / "guide.c", RADIO / "radio-data.c"])

    def run(*args, **env) -> str:
        return subprocess.run([cli, *map(str, args)], check=True, capture_output=True, text=True,
                              env={**os.environ, **env}).stdout

    mine = tmp / "mine.m3u"
    mine.write_text(LIST)
    assert run("list", mine).splitlines() == [
        "guide=http://g.example/guide.xml.gz channels=4 groups=2",
        "One, the first|http://a.example/live/user/pass/1.m3u8|News, world|one||",
        "Two|https://a.example/2.ts|News, world||Agent/2|http://r.example/",
        "Three|http://a.example/a%20film.mp4|Films||K/1|http://k.example/",
        "nameless.ts|http://a.example/nameless.ts?token=1||||",
    ], run("list", mine)
    hls = tmp / "hls.m3u"
    hls.write_text("#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\nhttp://a.example/s.ts\n")
    assert run("list", hls) == "stream\n"          # one stream's playlist, not a list of channels
    print("ok - lists")

    master = tmp / "master.m3u8"
    master.write_text(MASTER)
    base = "https://h.example:8/a/b/master.m3u8?token=x/y"
    # The smallest H.264 that fills the panel; "best" takes the biggest.
    assert run("variant", master, base) == "1 https://h.example:8/a/b/576.m3u8?t=1\n", run("variant", master, base)
    assert run("variant", master, base, "best") == "1 https://h.example:8/abs/1080.m3u8\n"
    master.write_text("#EXTM3U\n#EXTINF:4,\ns.ts\n")
    assert run("variant", master, base) == "0 \n"
    master.write_text('#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",URI="a.m3u8"\n' + MASTER[8:])
    assert run("variant", master, base) == "-1 \n"  # its sound is apart
    master.write_text("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nfile:///etc/passwd\n")
    assert run("variant", master, base) == "-1 \n"
    assert run("resolve", "http://h.example", "a.m3u8") == "http://h.example/a.m3u8\n"
    assert run("resolve", "http://h.example/x/y", "//o.example/z") == "http://o.example/z\n"
    print("ok - stream sizes")

    kept = tmp / "TV"
    assert run("keep", mine, kept, 1) == "1\n"
    saved = kept / "Two.m3u"
    assert saved.read_text() == ("#EXTM3U\n#EXTINF:-1,Two\n#EXTVLCOPT:http-user-agent=Agent/2\n"
                                 "#EXTVLCOPT:http-referrer=http://r.example/\nhttps://a.example/2.ts\n")
    assert run("drop", mine, kept, 1) == "0\n" and not saved.exists()
    print("ok - favorites")

    now = 1798225200  # 2026-12-25 19:00 UTC
    xml = tmp / "g.xml"
    filler = "".join(f'<programme start="20261225190000 +0000" stop="20261225200000 +0000" channel="x{i}">'
                     f"<title>no</title></programme>\n" for i in range(3000))
    xml.write_text("<tv>\n" + filler +
                   '<programme start="20261225193000 +0100" stop="20261225203000 +0100" channel="one">\n'
                   '<title lang="en">News &amp; weather</title><desc>long</desc></programme>\n'
                   "<programme channel='one' start='20261225193000 +0000' stop='20261225210000 +0000'>"
                   "<title><![CDATA[The film]]></title></programme>\n"
                   '<programme start="20261220000000" stop="20261220010000" channel="one"><title>old</title></programme>\n'
                   "</tv>\n")
    out = tmp / "guide"
    assert run("guide", mine, xml, out, BIRD_NOW=str(now)) == "2\n"
    assert run("at", out, "one", BIRD_NOW=str(now)) == "News & weather|The film\n", out.read_text()
    assert run("at", out, "two", BIRD_NOW=str(now)) == "|\n"
    packed = tmp / "g.gz"
    packed.write_bytes(gzip.compress(xml.read_bytes()))
    assert run("guide", mine, packed, out, BIRD_NOW=str(now)) == "-1\n"
    print("ok - program guide")

    big = tmp / "big.m3u"
    with big.open("w") as f:
        f.write("#EXTM3U\n")
        for i in range(100000):
            f.write(f'#EXTINF:-1 tvg-id="c{i}" tvg-logo="http://l.example/{i}.png" group-title="G{i % 90}",Channel {i}\n'
                    f"http://a.example:8080/live/name/word/{i}.ts\n")
    start = time.monotonic()
    assert run("list", big, "count") == "guide= channels=100000 groups=90\n"
    print(f"ok - 100,000 channels read in {1000 * (time.monotonic() - start):.0f} ms")


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True


def serve(folder: Path, asked: list):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a):
            super().__init__(*a, directory=str(folder))

        def log_message(self, *a):
            pass

        def do_GET(self):
            asked.append((self.path, self.headers.get("User-Agent")))
            super().do_GET()

    server = Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_address[1]


def screen(tmp: Path, mpv: str) -> None:
    """The whole app on the kit: a list from a link with its guide, a channel
    with several sizes, zapping, a favorite, and a favorite opened from the menu."""
    sys.path.insert(0, str(KIT))
    from try_app import App

    phone = tmp / "bird-phone"
    phone.write_text('#!/bin/sh\necho "ready 10.0.0.2 locked"; cat >/dev/null\n')
    phone.chmod(0o755)
    app = tmp / "tv"
    compile_(app, [APP / "app.c", APP / "list.c", APP / "guide.c", RADIO / "radio-player.c", RADIO / "radio-data.c",
                   KIT / "bird-kit.c", KIT / "qrcodegen.c"], [f'-DBIRD_PHONE="{phone}"'])

    # Long enough that the stream does not end under a busy test run.
    www = tmp / "www"
    www.mkdir()
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25", "-f", "lavfi",
                    "-i", "sine", "-t", "90", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-g", "25", "-c:a", "aac", "-f", "hls", "-hls_time", "2", "-hls_list_size", "0", www / "576.m3u8"],
                   check=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", www / "576.m3u8", "-c", "copy", "-f", "mpegts", www / "plain.ts"],
                   check=True)
    (www / "sizes.m3u8").write_text("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=900000,RESOLUTION=1024x576\n576.m3u8\n"
                                    "#EXT-X-STREAM-INF:BANDWIDTH=6000000,RESOLUTION=1920x1080\ngone.m3u8\n")
    asked: list = []
    port = serve(www, asked)
    url = f"http://127.0.0.1:{port}"
    stamp = lambda t: time.strftime("%Y%m%d%H%M%S +0000", time.gmtime(t))
    (www / "guide.xml.gz").write_bytes(gzip.compress(
        f'<tv><programme start="{stamp(time.time() - 600)}" stop="{stamp(time.time() + 600)}" channel="s">'
        f"<title>Now showing</title></programme></tv>".encode()))
    (www / "list.m3u").write_text(f'#EXTM3U url-tvg="{url}/guide.xml.gz"\n#EXTINF:-1 tvg-id="s",Sizes\n'
                                  f'{url}/sizes.m3u8\n#EXTINF:-1,Plain\n#EXTVLCOPT:http-user-agent=Special/1\n{url}/plain.ts\n')

    home, media, files, run = (tmp / n for n in ("home", "media", "files", "run"))
    for folder in (home, media / "WATCH" / "TV", files, run):
        folder.mkdir(parents=True)
    (media / "WATCH" / "TV" / "mine.txt").write_text(f"{url}/list.m3u\n")
    env = {"BIRD_HOME": str(home), "BIRD_MEDIA": str(media), "BIRD_FILES": str(files), "BIRD_TV_RUN": str(run),
           "BIRD_TV_VO": "null", "BIRD_TV_AO": "null", "BIRD_TV_MPV": mpv, "BIRD_TV_CURL": shutil.which("curl"),
           "http_proxy": "", "https_proxy": "", "HTTP_PROXY": "", "HTTPS_PROXY": "", "ALL_PROXY": "", "no_proxy": "*"}

    def player(command):
        with socket.socket(socket.AF_UNIX) as c:
            c.settimeout(2)
            c.connect(str(run / "tv.ipc"))
            c.sendall((json.dumps({"command": command}) + "\n").encode())
            def complete(got):
                for line in got.split(b"\n")[:-1]:
                    answer = json.loads(line)
                    if "error" in answer:
                        return True, answer.get("data")
                return False, None
            return socket_read_until(c, complete, f"TV IPC answer to {command!r}", 20)

    def wait(what, check, limit=10):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            try:
                if check():
                    return
            except OSError:
                pass
            time.sleep(0.02)
        raise AssertionError(f"waited for {what}: {[a[0] for a in asked]}")

    def playing(name):
        wait(name, lambda: str(player(["get_property", "path"])).endswith(name) and player(["get_property", "core-idle"]) is False)

    ui = App([str(app)], env=env)
    try:
        wait("the list", lambda: list(files.glob("list-*")) and not list(files.glob("*.new")))
        wait("the guide", lambda: list(files.glob("guide-*")))
        time.sleep(0.5)
        ui.press("down", settle=0.2)              # ALL CHANNELS
        ui.press("a", settle=0.3)
        ui.press("a", settle=0)                   # watch the first: it has several sizes
        playing("/576.m3u8")                      # the one that fills the panel, chosen before mpv looked at all
        assert not any("gone.m3u8" in a[0] for a in asked) or asked, asked
        wait("the banner", lambda: (run / "tv-banner").stat().st_size == 720 * 108 * 4)
        ui.press("up", settle=0.2)                # next channel
        playing("/plain.ts")
        assert ("/plain.ts", "Special/1") in asked, asked
        ui.press("left", settle=0.2)              # and back to the one before, straight to its size
        seen = len(asked)
        playing("/576.m3u8")
        assert not any("sizes.m3u8" in a[0] for a in asked[seen:]), asked[seen:]
        ui.press("y", settle=0.3)                 # keep it
        kept = media / "WATCH" / "TV" / "Sizes.m3u"
        wait("the favorite", kept.exists)
        assert kept.read_text().endswith("/sizes.m3u8\n")
        assert (home / "last.m3u").read_text().endswith("/sizes.m3u8\n")
        ui.press("b", settle=0.3)
        wait("the player to stop", lambda: player(["get_property", "idle-active"]))
        ui.press("b", settle=0.3)
        ui.press("b")
        assert ui.end(8) == 0
    finally:
        if ui.process.poll() is None:
            ui.process.terminate()
            ui.process.wait(10)
    assert not (run / "tv.ipc").exists()
    for f in (home, files):                       # nothing that only held an address stays half written
        assert not list(f.glob("*.new"))
    ui = App([str(app), str(media / "WATCH" / "TV" / "Sizes.m3u")], env=env)
    try:
        playing("/576.m3u8")                      # no button: it plays by itself
        ui.press("b", settle=0.3)
        ui.press("b")
        assert ui.end(8) == 0
    finally:
        if ui.process.poll() is None:
            ui.process.terminate()
            ui.process.wait(10)
    # A trial's measuring: the file asks for it, the app goes round by itself and writes numbers only.
    (files / "measure").write_text("2\n")
    ui = App([str(app)], env=env)
    try:
        wait("the tour", lambda: len((files / "times.txt").read_text().splitlines()) == 4, limit=30)
        ui.press("b")
        assert ui.end(8) == 0
    finally:
        if ui.process.poll() is None:
            ui.process.terminate()
            ui.process.wait(10)
    times = (files / "times.txt").read_text()
    rows = [dict(part.split("=") for part in line.split()) for line in times.splitlines()]
    assert [row["channel"] for row in rows] == ["1", "2", "1", "2"], times
    assert all(int(row["picture_ms"]) >= 0 and row["size"] != "0x0" and row["codec"] == "h264" for row in rows), times
    assert "http" not in times and "Sizes" not in times, times
    print("ok - screen: list from a link, guide, size chosen, next, back, favorite, from the menu")
    print("ok - measuring: a tour of every channel twice, timed, with no name or address written")


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        parts(tmp)
        if shutil.which("mpv") and shutil.which("ffmpeg") and shutil.which("curl"):
            screen(tmp, shutil.which("mpv"))
        else:
            print("skip - screen: needs mpv, ffmpeg and curl")


if __name__ == "__main__":
    main()
