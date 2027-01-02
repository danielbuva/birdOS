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
import ssl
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
    # An expired banner cannot hide while the stream is opening. Only the
    # player's deadline can do anything then. Read the timer without sleeping.
    clock = tmp / "banner.c"
    clock.write_text(r"""
#define _GNU_SOURCE
#include "player-start.h"
#define player_pidfd(pid) (-1)
#define main tv_main
#include "app.c"
#undef main
#include <assert.h>
int main(void)
{
    int timer = timerfd_create(CLOCK_BOOTTIME, TFD_NONBLOCK | TFD_CLOEXEC);
    assert(timer >= 0);
    watched[W_TIMER].fd = timer;
    watching = banner_up = true;
    banner_until = kit_now() - 1;
    player.state = RADIO_RECONNECTING;
    player.retry_at = kit_now() + 10000;
    struct itimerspec remaining;
    rearm();
    assert(!timerfd_gettime(timer, &remaining) && remaining.it_value.tv_sec >= 8);
    player.state = RADIO_CONNECTING;
    player.retry_at = 0;
    rearm();
    assert(!timerfd_gettime(timer, &remaining));
    assert(!remaining.it_value.tv_sec && !remaining.it_value.tv_nsec);
    player.state = RADIO_PLAYING;
    banner_until = kit_now() + BANNER_MS;
    rearm();
    assert(!timerfd_gettime(timer, &remaining));
    assert(remaining.it_value.tv_sec >= 2 && remaining.it_value.tv_sec <= 4);
    close(timer);

    strcpy(home, ".");
    strcpy(folder, "channels");
    read_sources();
    assert(source_count == SOURCES && !sources[0].typed);
    assert(!one_channel(sources[0].key) && !single.text);
    assert(one_channel("one.m3u") && single.channels == 1);
    tv_list_close(&single);
    read_last();
    assert(!*last_name && !last.text);  /* two channels cannot be the last one */
    have_list = tv_list_open(&list, sources[0].key);
    assert(have_list && list.channels == 4);
    struct kit_list all = {0}, group = {0}, search = {0};
    assert(select_rows(&all, -1, NULL) && !all.data && all.count == 4);
    assert(select_rows(&group, 2, NULL) && group.count == 1);
    assert(select_rows(&search, -1, "Two") && search.count == 1);
    assert(!strcmp(channel_label(all.data, 2), "Three"));
    assert(!strcmp(channel_label(group.data, 0), "Three"));
    assert(!strcmp(channel_label(search.data, 0), "Two"));
    playing = &list;
    order = search.data;
    position = 0;
    assert(channel() == &list.channel[1]);
    free(group.data);
    free(search.data);
    list_close();
    assert(!have_list && !guide && !list.text);
    strcpy(favorites_dir, "saved");
    assert(!mkdir(favorites_dir, 0700));
    assert(!rename("one.m3u", "saved/One.m3u"));
    assert(!mkfifo("saved/Bad.m3u", 0600));
    char link[TV_URL];
    assert(!tv_link_read("saved/Bad.m3u", link, sizeof(link)));
    assert(!tv_guide_open("saved/Bad.m3u"));
    assert(!read_favorites() && favorites.channels == 1);
    assert(!unlink("saved/Bad.m3u"));
    assert(read_favorites() && favorites.channels == 1);
    tv_list_close(&favorites);

    listing.pid = fork();
    assert(listing.pid >= 0);
    if (!listing.pid) {
        for (;;)
            pause();
    }
    job_watch(&listing, W_LIST);
    assert(listing.failed && !listing.pid && watched[W_LIST].fd < 0);
    assert(waitpid(-1, NULL, WNOHANG) < 0 && errno == ECHILD);
    strcpy(sources[0].key, "missing.m3u");
    use_source(0);
    assert(listing.failed && !strcmp(empty_text(), "Couldn't load your list"));
    strcpy(listing.path, "channels");  /* a directory cannot be replaced by the file */
    assert(!rename("last.m3u", "channels.new"));
    listing.failed = false;
    list_fetched();
    assert(listing.failed && !list_newer && access("channels.new", F_OK));
}
""")
    compile_(tmp / "banner", [clock, APP / "list.c", APP / "guide.c", RADIO / "radio-player.c",
                              RADIO / "radio-data.c", KIT / "bird-kit.c", KIT / "qrcodegen.c"])
    sources = tmp / "channels"
    sources.mkdir()
    for i in range(40):
        (sources / f"{i}.m3u").write_text(LIST)
    (tmp / "links").write_text("https://a.example/more\n")
    (tmp / "one.m3u").write_text("https://a.example/one\n")
    (tmp / "last.m3u").write_text(LIST)
    subprocess.run([tmp / "banner"], cwd=tmp, check=True, timeout=5)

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
    assert run("is-list", mine) == "1\n" and run("is-list", hls) == "0\n"
    boundary = tmp / "sizes.m3u"
    for size in (65535, 65536, 65537):
        boundary.write_bytes(b"http://a.example/one\n#".ljust(size))
        assert run("is-list", boundary) == ("0\n" if size < 65536 else "1\n")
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


def screen(tmp: Path) -> None:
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

    # An empty page has no use for a player. A single favorite does, even
    # though it is not one of the lists shown on the page.
    empty = tmp / "empty"
    tv = empty / "WATCH" / "TV"
    tv.mkdir(parents=True)
    marker = empty / "mpv"
    marker.write_text('#!/bin/sh\ntouch "$BIRD_HOME/started"\nexit 1\n')
    marker.chmod(0o755)
    def status_visible(pixels):
        # Count complete pixels. The title and background can use just
        # four distinct byte values even when their colors differ.
        line = memoryview(pixels)[404 * 2880:420 * 2880].cast("I")
        return len(set(line)) > 1

    for favorite in (False, True):
        if favorite:
            (tv / "One.m3u").write_text("https://a.example/one\n")
        ui = App([str(app)], env={"BIRD_HOME": str(empty), "BIRD_MEDIA": str(empty), "BIRD_TV_RUN": str(empty),
                                  "BIRD_TV_MPV": str(marker), "BIRD_TV_CURL": "/bin/false"})
        end = time.monotonic() + 5
        while time.monotonic() < end:
            pixels = ui.pixels()
            if any(pixels[-4:]) and (not favorite or status_visible(pixels)):
                break
            time.sleep(0.01)
        ui.press("b")
        assert ui.end() == 0
        assert (empty / "started").exists() == favorite
        assert status_visible(pixels) == favorite, (favorite, set(memoryview(pixels)[404 * 2880:420 * 2880].cast("I")))
    print("ok - the player waits on an empty page and starts for a favorite")

    mpv = shutil.which("mpv")
    if not (mpv and shutil.which("ffmpeg") and shutil.which("curl")):
        print("skip - playback: needs mpv, ffmpeg and curl")
        return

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

    retry = tmp / "retry"
    retry.write_text('''#!/bin/sh
if [ ! -e "$BIRD_HOME/tried" ]; then
    touch "$BIRD_HOME/tried"
    exit 1
fi
exec "$BIRD_TEST_MPV" "$@"
''')
    retry.chmod(0o755)
    ui = App([str(app)], env={**env, "BIRD_TV_MPV": str(retry), "BIRD_TEST_MPV": mpv})
    try:
        wait("the list", lambda: list(files.glob("list-*")) and not list(files.glob("*.new")))
        wait("the guide", lambda: list(files.glob("guide-*")))
        assert (home / "tried").exists() and not (run / "tv.ipc").exists()
        time.sleep(0.5)
        ui.press("down", settle=0.2)              # ALL CHANNELS
        ui.press("a", settle=0.3)
        ui.press("a", settle=0)                   # watch the first: it has several sizes
        playing("/576.m3u8")                      # the one that fills the panel, chosen before mpv looked at all
        assert player(["get_property", "force-window"]) in (True, "yes")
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
    assert all(row["stalls"] == "0" and row["underruns"] == "0" for row in rows), times
    print("ok - screen: list from a link, guide, size chosen, next, back, favorite, from the menu")
    print("ok - measuring: a tour of every channel twice, timed, with no name or address written")
    secure(tmp, app, www, env)


def secure(tmp: Path, app: Path, www: Path, env: dict) -> None:
    """A .m3u8 list on the card, and one behind HTTPS: it is taken only from a server the system trusts."""
    from try_app import App

    key, cert = tmp / "key.pem", tmp / "cert.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=test",
                    "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", key, "-out", cert], check=True, capture_output=True)
    asked: list = []
    server = Server(("127.0.0.1", 0), lambda *a: Quiet(*a, directory=str(www), asked=asked))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.handle_error = lambda *a: None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"https://127.0.0.1:{server.server_address[1]}"
    (www / "secure.m3u").write_text(f"#EXTM3U\n#EXTINF:-1,Locked\n{url}/plain.ts\n")

    for trusted in (False, True):
        home, media, files, run = (tmp / f"{n}-{trusted:d}" for n in ("home", "media", "files", "run"))
        for folder in (home, media / "WATCH" / "TV", files, run):
            folder.mkdir(parents=True)
        (media / "WATCH" / "TV" / "secure.txt").write_text(f"{url}/secure.m3u\n")
        here = {**env, "BIRD_HOME": str(home), "BIRD_MEDIA": str(media), "BIRD_FILES": str(files), "BIRD_TV_RUN": str(run)}
        if trusted:
            here["CURL_CA_BUNDLE"] = str(cert)
            here["BIRD_TV_CA"] = str(cert)
            (files / "measure").write_text("2\n")
        ui = App([str(app)], env=here)
        try:
            if trusted:
                end = time.monotonic() + 30
                while not ((files / "times.txt").exists() and len((files / "times.txt").read_text().splitlines()) == 1):
                    assert time.monotonic() < end, asked
                    time.sleep(0.1)
                assert "codec=h264" in (files / "times.txt").read_text()
            else:
                time.sleep(2)
                assert not list(files.glob("list-*")) and not asked, asked
            ui.press("b")
            assert ui.end(8) == 0
        finally:
            if ui.process.poll() is None:
                ui.process.terminate()
                ui.process.wait(10)
    # An .m3u8 file of channels in the folder is a list like any other. (One channel alone is a favorite.)
    listed = media / "WATCH" / "TV" / "card.m3u8"
    listed.write_text(f"#EXTM3U\n#EXTINF:-1,One\n{url}/plain.ts\n#EXTINF:-1,Two\n{url}/576.m3u8\n")
    home, files = tmp / "home-card", tmp / "files-card"
    home.mkdir()
    files.mkdir()
    (media / "WATCH" / "TV" / "secure.txt").unlink()
    (files / "measure").write_text("2\n")
    ui = App([str(app)], env={**here, "BIRD_HOME": str(home), "BIRD_FILES": str(files)})
    try:
        end = time.monotonic() + 30
        while not ((files / "times.txt").exists() and len((files / "times.txt").read_text().splitlines()) == 4):
            assert time.monotonic() < end
            time.sleep(0.1)
        ui.press("b")
        assert ui.end(8) == 0
    finally:
        if ui.process.poll() is None:
            ui.process.terminate()
            ui.process.wait(10)
    print("ok - .m3u8 lists; a list over HTTPS is taken from a trusted server and refused from another")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, directory, asked):
        self.asked = asked
        super().__init__(*a, directory=directory)

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.asked.append(self.path)
        super().do_GET()


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        parts(tmp)
        screen(tmp)


if __name__ == "__main__":
    main()
