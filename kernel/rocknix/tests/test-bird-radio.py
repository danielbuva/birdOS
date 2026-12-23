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


def main() -> None:
    cc = shutil.which("clang") or shutil.which("gcc")
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        flags = [cc, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", f"-I{APP}"]
        cli = tmp / "bird-radio"
        subprocess.run(flags + [APP / "radio-data.c", APP / "radio-player.c", APP / "radio-cli.c", "-o", cli], check=True)

        def run(*args: object) -> str:
            return subprocess.run([cli, *map(str, args)], check=True, capture_output=True, text=True).stdout

        (tmp / "s.csv").write_text(CSV)
        assert run("parse", "stations", tmp / "s.csv").splitlines() == [
            'Jazz, "Live"|http://a/stream|FR|jazz,swing|MP3|128',
            "Twolines[31m|https://b/s?x=1&y=2|DE||AAC|64",
        ]
        (tmp / "c.csv").write_text('name,iso_3166_1,stationcount\nFrance,FR,900\nNowhere,,3\nEmpty,EM,0\n')
        assert run("parse", "countries", tmp / "c.csv") == "France|FR|900\n"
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


if __name__ == "__main__":
    main()
