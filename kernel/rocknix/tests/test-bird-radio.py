#!/usr/bin/env python3
"""Internet radio app (apps/radio): station data, station files, and the player
against a live stream on this computer. The player part needs mpv and ffmpeg."""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from host_words import words_before

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "apps" / "radio"

if not sys.platform.startswith("linux"):
    print("SKIP: the radio app builds against Linux only")
    sys.exit(77)

CSV = (
    '"changeuuid","stationuuid","name","url","url_resolved","tags","countrycode","codec","bitrate"\n'
    '"x","u1"," Jazz, ""Live"" ","http://a/pls","http://a/stream","jazz,swing","FR","MP3","128"\n'
    '"x","u2","No address","ftp://nope","","","FR","MP3","0"\n'
    '"x","u3","Two\nlines\x1b[31m","https://b/s?x=1&y=2","","","DE","AAC","64"\n'
)

CACHE = r'''
#define _GNU_SOURCE
#include <sys/syscall.h>
#undef SYS_pidfd_open
#define main radio_main
#include "app.c"
#undef main
#include <assert.h>
static int lines;
void kit_post(void) {}
void kit_status(const char *text) { (void)text; lines++; }
int main(void)
{
    struct source src = { .q = RADIO_COUNTRIES, .path = "directory.csv" };
    assert(parse(&src) == 1);
    assert(!strcmp(choices[0].name, "France") && !strcmp(choices[0].key, "FR"));
    FILE *maps = fopen("/proc/self/maps", "r");
    char line[1024];
    assert(maps);
    while (fgets(line, sizeof(line), maps))
        assert(!strstr(line, "/directory.csv"));
    fclose(maps);
    assert(!unlink(src.path) && !parse(&src));
    assert(!strcmp(choices[0].name, "France"));
    assert(!mkfifo(src.path, 0600));
    assert(!parse(&src));
    assert(!radio_station_read(src.path, &current));
    assert(!unlink(src.path));
    strcpy(curl, "/bin/false");
    strcpy(fetch.path, "directory.csv");
    fetch_try();
    assert(fetch.failed && !fetch.pid && watched[W_FETCH].fd < 0);
    assert(waitpid(-1, NULL, WNOHANG) < 0 && errno == ECHILD);

    int pair[2];
    assert(!socketpair(AF_UNIX, SOCK_STREAM, 0, pair));
    radio_player_init(&player, "/bin/false", "player.ipc", NULL);
    player.fd = pair[0];
    player.state = RADIO_CONNECTING;
    watched[W_TIMER].fd = timerfd_create(CLOCK_BOOTTIME, TFD_NONBLOCK | TFD_CLOEXEC);
    assert(watched[W_TIMER].fd >= 0);
    assert(dprintf(pair[1], "{\"error\":\"success\"}\n") > 0);
    ready(NULL);
    assert(!lines);
    assert(dprintf(pair[1], "{\"event\":\"playback-restart\"}\n") > 0);
    ready(NULL);
    assert(lines == 1);
    for (int i = 0; i < 2; i++) {
        assert(dprintf(pair[1], "{\"name\":\"media-title\",\"data\":\"Title\"}\n") > 0);
        ready(NULL);
        assert(lines == 2);  /* only the first title changed the screen */
    }
    close(watched[W_TIMER].fd);
    close(pair[0]);
    close(pair[1]);
}
'''

START = r'''
#include <sys/syscall.h>
#undef SYS_pidfd_open   /* exercise the fallback in this file, too */
#include "player-start.h"
#include "radio.h"
#include <assert.h>
#include <fcntl.h>

int main(void)
{
    struct radio_player p;
    radio_player_init(&p, "/bin/false", "player.ipc", NULL);
    p.keeper = "/bin/false";
    radio_warm(&p);
    assert(!p.keeper && !p.pid && p.fd < 0);
    assert(waitpid(-1, NULL, WNOHANG) < 0 && errno == ECHILD);

    pid_t child = fork();
    assert(child >= 0);
    if (!child) {
        for (;;)
            pause();
    }
    assert(player_finish(child, 0) == -1);
    assert(waitpid(child, NULL, WNOHANG) < 0 && errno == ECHILD);

    struct sockaddr_un addr = { .sun_family = AF_UNIX, .sun_path = "player.ipc" };
    int server = socket(AF_UNIX, SOCK_STREAM, 0);
    assert(server >= 0 && !bind(server, (struct sockaddr *)&addr, sizeof(addr)));
    assert(!listen(server, 1));
    int client = player_connect(&addr);
    assert(client >= 0 && (fcntl(client, F_GETFL) & O_NONBLOCK));
    close(client);
    close(server);
    unlink(addr.sun_path);

    int pair[2], small = 1024;
    assert(!socketpair(AF_UNIX, SOCK_STREAM, 0, pair));
    assert(!setsockopt(pair[0], SOL_SOCKET, SO_SNDBUF, &small, sizeof(small)));
    char line[65536];
    memset(line, 'a', sizeof(line) - 1);
    line[sizeof(line) - 1] = 0;
    child = fork();
    assert(child >= 0);
    if (!child) {
        close(pair[0]);
        char buf[2048];
        size_t used = 0;
        ssize_t n;
        while ((n = read(pair[1], buf, sizeof(buf))) > 0) {
            assert(!memcmp(buf, line, (size_t)n));
            used += (size_t)n;
        }
        _exit(used != strlen(line));
    }
    close(pair[1]);
    assert(player_send(pair[0], line));
    close(pair[0]);
    assert(!player_finish(child, 1000));
}
'''

HARNESS = r'''
#include "radio.h"
#include <assert.h>
#include <poll.h>
#include <string.h>
#include <sys/file.h>
#include <fcntl.h>
#include <stdlib.h>
#include <unistd.h>
#include <time.h>

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static void until(struct radio_player *p, enum radio_state s, double limit)
{
    for (double end = now() + limit; p->state != s;) {
        struct pollfd w = { radio_player_fd(p), POLLIN, 0 };
        int due = radio_player_timeout(p);
        assert(now() < end);
        poll(&w, 1, due < 0 || due > 100 ? 100 : due);
        radio_player_step(p);
    }
}
static int held(const char *lock)
{
    int fd = open(lock, O_WRONLY), r = flock(fd, LOCK_EX | LOCK_NB);
    close(fd);
    return r != 0;
}
int main(int argc, char **argv)
{
    (void)argc;
    struct radio_player p;
    const char *lock = argv[4];
    radio_player_init(&p, argv[1], argv[2], lock);
    assert(!radio_play(&p, "file:///etc/passwd"));
    assert(!radio_play(&p, "http://x/a b"));
    assert(radio_play(&p, argv[5]));
    until(&p, RADIO_PLAYING, 5);
    assert(held(lock));
    pid_t first = p.pid;
    double start = now();
    assert(radio_play(&p, argv[6]));
    until(&p, RADIO_PLAYING, 5);
    assert(p.pid == first);                    /* a station change keeps the player */
    printf("switch %.2f\n", now() - start);
    radio_pause(&p, true);
    assert(p.state == RADIO_PAUSED && !held(lock) && radio_player_timeout(&p) == -1);
    for (int i = 0; i < 20; i++) { radio_player_step(&p); usleep(10000); }
    assert(p.state == RADIO_PAUSED);
    radio_pause(&p, false);
    until(&p, RADIO_PLAYING, 5);
    assert(held(lock));
    kill(p.pid, SIGKILL);                      /* a crashed player comes back */
    until(&p, RADIO_RECONNECTING, 5);
    until(&p, RADIO_PLAYING, 8);
    assert(p.pid != first);
    assert(radio_play(&p, argv[7]));           /* goes silent without closing */
    until(&p, RADIO_PLAYING, 5);
    until(&p, RADIO_RECONNECTING, 12);
    radio_stop(&p);
    assert(!held(lock) && p.state == RADIO_STOPPED);
    return 0;
}
'''


def serve(sound: bytes, stall_after: float = 0.0) -> int:
    """A live station: a short burst, then the sound's own pace."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()

    def one(conn: socket.socket) -> None:
        try:
            conn.recv(4096)
            conn.sendall(b"HTTP/1.0 200 OK\r\nContent-Type: audio/mpeg\r\n\r\n")
            start, sent, at = time.monotonic(), 0, 0
            while True:
                if stall_after and time.monotonic() - start > stall_after:
                    time.sleep(60)
                    return
                chunk = sound[at:at + 1024] or sound[:1024]
                at = (at + 1024) % len(sound)
                conn.sendall(chunk)
                sent += len(chunk)
                ahead = sent - 16000 * (time.monotonic() - start) - (8000 if stall_after else 48000)
                if ahead > 0:
                    time.sleep(ahead / 16000)
        except OSError:
            pass
        finally:
            conn.close()

    def accept() -> None:
        while True:
            conn, _ = listener.accept()
            threading.Thread(target=one, args=(conn,), daemon=True).start()

    threading.Thread(target=accept, daemon=True).start()
    return listener.getsockname()[1]


def screen(tmp: Path, mpv: Path, sound: bytes) -> None:
    """The whole app on the kit, with a file for a panel: pick a country, play,
    keep a favorite, type a search, leave."""
    sys.path.insert(0, str(ROOT / "apps" / "kit"))
    from try_app import App

    app = tmp / "radio-app"
    subprocess.run([shutil.which("clang") or shutil.which("gcc"), "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
                    f"-I{APP}", f"-I{ROOT / 'apps' / 'kit'}", f"-I{ROOT / 'launcher'}", APP / "app.c",
                    APP / "radio-data.c", APP / "radio-player.c", ROOT / "apps" / "kit" / "bird-kit.c",
                    ROOT / "apps" / "kit" / "qrcodegen.c", "-o", app], check=True)
    port = serve(sound)
    (tmp / "countries").write_text("name,iso_3166_1,stationcount\nFrance,FR,9\n")
    (tmp / "stations").write_text("stationuuid,name,url,url_resolved,countrycode,tags,codec,bitrate\n"
                                  f"u1,One,,http://127.0.0.1:{port}/1,FR,,MP3,128\n"
                                  f"u2,Two,,http://127.0.0.1:{port}/2,FR,,MP3,128\n")
    tools = tmp / "tools"
    tools.mkdir()
    (tools / "curl").write_text(f"""#!/bin/sh
while [ $# -gt 1 ]; do [ "$1" = --output ] && out=$2; shift; done
echo "$1" >>{tmp}/asked
case $1 in */csv/countries*) cp {tmp}/countries "$out";; */stations/search*) cp {tmp}/stations "$out";; *) : >"$out";; esac
""")
    (tools / "bird-phone").write_text(f'#!/bin/sh\necho "ready 10.0.0.2 locked"; cat >/dev/null; echo off >{tmp}/off\n')
    (tools / "retry").write_text('''#!/bin/sh
if [ ! -e "$BIRD_HOME/tried" ]; then
    touch "$BIRD_HOME/tried"
    exit 1
fi
exec "$BIRD_TEST_MPV" "$@"
''')
    for tool in tools.iterdir():
        tool.chmod(0o755)
    home, media, run = tmp / "home", tmp / "media", tmp / "run"
    home.mkdir()
    run.mkdir()
    media.mkdir()
    env = {"PATH": f"{tools}:{os.environ['PATH']}", "BIRD_HOME": str(home), "BIRD_MEDIA": str(media),
           "BIRD_RADIO_KEEPER": str(tools / "none"), "BIRD_RADIO_LID_SETTING": str(home / "lid"),
           "BIRD_RADIO_RUN": str(run), "BIRD_RADIO_CURL": str(tools / "curl"), "BIRD_RADIO_MPV": str(mpv)}
    ui = App([str(app)], env={**env, "BIRD_RADIO_MPV": str(tools / "retry"), "BIRD_TEST_MPV": str(mpv)})

    def press(*buttons: str, wait: float = 0.8) -> None:
        for button in buttons:
            ui.press(button, settle=0.2)
        time.sleep(wait)

    try:
        time.sleep(0.8)
        assert not (home / "cache").exists()
        assert (home / "tried").exists() and not (run / "radio.ipc").exists()
        band = ui.pixels()[404 * 2880:420 * 2880]
        assert len(set(memoryview(band).cast("I"))) > 1  # the failed player left an error on the status line
        press("down", "a")                  # COUNTRY
        assert (home / "cache/countries-.csv").exists()
        press("a")                          # France
        press("a", "y")                     # play One and keep it
        assert (run / "radio.ipc").exists()  # a working retry after startup failed
        assert (media / "LISTEN" / "Radio" / "One.m3u").read_text().endswith("/1\n")
        press("r1")                         # zap to Two
        assert (home / "last.m3u").read_text().endswith("/2\n")
        press("b", "b")
        press("down", "down", "a")          # from COUNTRY to SEARCH BY NAME
        press("a", "start")                 # type one letter, done
        press("b")
        assert "/csv/stations/search?name=" in (tmp / "asked").read_text(), (tmp / "asked").read_text()
        ui.press("b")
        assert ui.end(8) == 0
        assert (tmp / "off").exists()       # Wi-Fi was let go
    finally:
        if ui.process.poll() is None:
            ui.process.terminate()   # the app lets its player go
            ui.process.wait(10)
    opened = tmp / "opened.m3u"
    opened.write_text(f"#EXTM3U\n#EXTINF:-1,Opened\nhttp://127.0.0.1:{port}/3\n")
    ui = App([str(app), str(opened)], env=env)
    try:
        time.sleep(1.5)                 # no button: it plays by itself
        assert (home / "last.m3u").read_text().endswith("/3\n")
        ui.press("b")
        assert ui.end(8) == 0
    finally:
        if ui.process.poll() is None:
            ui.process.terminate()
            ui.process.wait(10)
    print("ok - screen: country, play, favorite, next station, search, leave")


def main() -> None:
    words_before("apps/radio/network-test.py")
    cc = shutil.which("clang") or shutil.which("gcc")
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        flags = [cc, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", f"-I{APP}"]
        cli = tmp / "bird-radio"
        subprocess.run(flags + [APP / "radio-data.c", APP / "radio-player.c", APP / "radio-cli.c", "-o", cli], check=True)
        (tmp / "start.c").write_text(START)
        subprocess.run(flags + [APP / "radio-data.c", APP / "radio-player.c", tmp / "start.c",
                                "-o", tmp / "start"], check=True)
        subprocess.run([tmp / "start"], cwd=tmp, timeout=5, check=True)

        def run(*args: object) -> str:
            return subprocess.run([cli, *map(str, args)], check=True, capture_output=True, text=True).stdout

        (tmp / "s.csv").write_text(CSV)
        assert run("parse", "stations", tmp / "s.csv").splitlines() == [
            'Jazz, "Live"|http://a/stream|FR|jazz,swing|MP3|128',
            "Twolines[31m|https://b/s?x=1&y=2|DE||AAC|64",
        ]
        (tmp / "c.csv").write_text('name,iso_3166_1,stationcount\nFrance,FR,900\nNowhere,,3\nEmpty,EM,0\n')
        assert run("parse", "countries", tmp / "c.csv") == "France|FR|900\n"
        (tmp / "cache.c").write_text(CACHE)
        cache = tmp / "cache-test"
        subprocess.run(flags + ["-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                                f"-I{ROOT / 'apps/kit'}", tmp / "cache.c", APP / "radio-data.c",
                                APP / "radio-player.c", "-o", cache],
                       check=True)
        # A final field at a page boundary, and a row beyond the download limit.
        for size in (4096, 4000000):
            data = b"name,iso_3166_1,stationcount\nFrance,FR,9\n"
            tail = b"\nAnother,XX,2\n" if size == 4000000 else b""
            (tmp / "directory.csv").write_bytes(data.ljust(size, b"x") + tail)
            subprocess.run([cache], cwd=tmp, check=True, timeout=5)
        assert run("query", "name", "rock & roll/é").startswith(
            "/csv/stations/search?name=rock%20%26%20roll%2F%C3%A9&hidebroken=true")

        station = tmp / "in.m3u"
        station.write_text("#EXTM3U\n#BIRDRADIO:u1\n#EXTINF:-1,AC/DC: \"24h\"?\nhttp://a/stream\n")
        favorites = tmp / "Radio"
        run("favorite", favorites, station)
        saved = favorites / "AC-DC- -24h--.m3u"
        assert saved.read_text() == station.read_text()
        assert subprocess.run([cli, "favorite", favorites, station]).returncode == 1
        other = tmp / "other.m3u"
        other.write_text(station.read_text().replace("a/stream", "b/stream"))
        run("favorite", favorites, other)
        assert len(list(favorites.glob("*.m3u"))) == 2
        run("unfavorite", favorites, station)
        assert [p.read_text() for p in favorites.glob("*.m3u")] == [other.read_text()]
        print("ok - station data and files")

        mpv, ffmpeg = shutil.which("mpv"), shutil.which("ffmpeg")
        if not mpv or not ffmpeg:
            print("skip - player: needs mpv and ffmpeg")
            return
        subprocess.run([ffmpeg, "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=10",
                        "-b:a", "128k", tmp / "tone.mp3"], check=True)
        sound = (tmp / "tone.mp3").read_bytes()
        quiet = tmp / "mpv"
        quiet.write_text(f'#!/bin/sh\nexec {mpv} "$@" --ao=null\n')
        quiet.chmod(0o755)
        (tmp / "harness.c").write_text("#include <signal.h>\n#include <stdio.h>\n" + HARNESS)
        harness = tmp / "harness"
        subprocess.run(flags + [APP / "radio-data.c", APP / "radio-player.c", tmp / "harness.c", "-o", harness], check=True)
        urls = [f"http://127.0.0.1:{serve(sound)}/" for _ in range(2)]
        urls.append(f"http://127.0.0.1:{serve(sound, stall_after=1.0)}/")
        out = subprocess.run([harness, quiet, tmp / "ipc", "unused", tmp / "lock", *urls],
                             check=True, capture_output=True, text=True, timeout=60).stdout
        print("ok - player: start, station change, pause, crashed player, silent stream;", out.strip())
        screen(tmp, quiet, sound)


if __name__ == "__main__":
    main()
