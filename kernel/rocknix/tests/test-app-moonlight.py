#!/usr/bin/env python3
"""Moonlight app (apps/moonlight): what comes from the network, the files, the Wi-Fi
verdict and the button maps, then its screens with a pretend PC and a pretend client."""
import http.server
import os
import re
import shutil
import subprocess
from host_wait import process_wait
import sys
import tempfile
import threading
import time
from pathlib import Path

from host_words import words_before

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "apps" / "moonlight"
KIT = ROOT / "apps" / "kit"

if not sys.platform.startswith("linux"):
    print("SKIP: the Moonlight app builds against Linux only")
    sys.exit(77)

HARNESS = r'''
#include "pc.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* What Sunshine answers through Avahi: PTR, then SRV on port 48089 */
static const uint8_t reply[] =
    "\0\0\x84\0\0\1\0\1\0\0\0\1" "\11_nvstream\4_tcp\5local\0\0\14\0\1"
    "\xc0\14\0\14\0\1\0\0\0\12\0\5\2pc\xc0\14"
    "\2pc\xc0\14\0\41\0\1\0\0\0\12\0\13\0\0\0\0\xbb\xd9\2pc\xc0\x21";

static struct second quiet(void)
{
    return (struct second){ .rtt_ms = 3, .jitter_ms = 1, .packets = 600, .shown = 60, .host_us = 4000, .receive_us = 500,
                            .wait_us = 100, .decode_us = 5000, .display_us = 8000 };
}

static enum verdict after(struct judge *j, struct second s, int seconds, int dbm, int mhz)
{
    enum verdict v = ALL_WELL;
    while (seconds--)
        v = judge(j, &s, dbm, mhz, 60);
    return v;
}

int main(int argc, char **argv)
{
    static struct pc pc, back, all[4];
    uint8_t packet[512];
    char path[600];
    assert(argc == 2);

    /* mDNS */
    assert(pc_parse_mdns(reply, sizeof(reply) - 1) == 48089);
    assert(pc_mdns_question(packet) == 38 && !pc_parse_mdns(packet, 38));
    memcpy(packet, reply, sizeof(reply));
    packet[7] = 1, packet[11] = 0;
    assert(pc_parse_mdns(packet, sizeof(reply) - 1) == PC_PORT);     /* only the name: the usual port */
    packet[14] = 'x';
    assert(!pc_parse_mdns(packet, sizeof(reply) - 1));               /* some other service */
    static const uint8_t loop[] = "\0\0\x84\0\0\0\0\1\0\0\0\0\xc0\14\0\14\0\1\0\0\0\12\0\0";
    assert(!pc_parse_mdns(loop, sizeof(loop) - 1));
    srand(7);
    for (int i = 0; i < 300000; i++) {
        size_t size = (size_t)rand() % sizeof(reply);
        uint8_t *exact = malloc(size ? size : 1);                    /* so that one byte too far is caught */
        memcpy(exact, reply, size);
        for (int k = rand() % 6; k && size; k--)
            exact[(size_t)rand() % size] = (uint8_t)rand();
        int port = pc_parse_mdns(exact, size);
        assert(port >= 0 && port <= 65535);
        free(exact);
    }

    /* /serverinfo */
    assert(pc_parse_info("<root><hostname>Tom &amp; Jo\n\x1b[1m</hostname><appversion>7.1</appversion><uniqueid>AB-12</uniqueid></root>", &pc));
    assert(!strcmp(pc.name, "Tom & Jo  [1m") && !strcmp(pc.id, "AB-12"));
    assert(!pc_parse_info("<uniqueid>../../x</uniqueid><appversion>7</appversion>", &pc));
    assert(!pc_parse_info("<html>a printer</html>", &pc));

    /* A line of the finder, and the file of a PC */
    char line[] = "pc\tAB-12\t10.0.0.7\t47989\tTom & Jo", bad[] = "pc\tAB\t10.0.0\t47989\tx", cut[] = "pc\tAB";
    assert(pc_parse_line(line, &pc) && pc.port == 47989 && pc.answers && !strcmp(pc.address, "10.0.0.7"));
    assert(!pc_parse_line(bad, &back) && !pc_parse_line(cut, &back));
    snprintf(pc.last, sizeof(pc.last), "Hades");
    strcpy(pc.mac, "02:00:00:00:00:01");
    pc.app[0] = (struct pc_app){ 5, false, "Hades" };
    pc.app[1] = (struct pc_app){ -9, true, "A  b" };
    pc.apps = 2;
    assert(pc_save(argv[1], &pc));
    snprintf(path, sizeof(path), "%s/AB-12", argv[1]);
    assert(pc_load(path, &back) && back.known && !back.answers && back.apps == 2 && back.app[1].id == -9 &&
           !back.app[1].running && !strcmp(back.app[1].name, "A  b") && !strcmp(back.last, "Hades") &&
           !strcmp(back.mac, pc.mac) && !strcmp(back.name, "Tom & Jo"));
    assert(pc_load_all(argv[1], all, 4) == 1);
    strcpy(back.id, "../x");
    assert(!pc_save(argv[1], &back) && !pc_forget(argv[1], &back));
    assert(pc_forget(argv[1], &pc) && !pc_load_all(argv[1], all, 4));
    assert(!pc_wake("nonsense"));

    /* The two lines of a second */
    struct second s;
    assert(!second_parse(&s, "network rtt_ms=4 jitter_ms=1 packets=500 repaired=2 lost=1 bytes=700000"));
    assert(!second_parse(&s, "app 1 0 network"));
    assert(second_parse(&s, "video shown=59 dropped=1 host_us=6000 receive_us=200 wait_us=300 decode_us=4100 display_us=8200 total_us=12800 worst_us=20000"));
    assert(s.rtt_ms == 4 && s.lost == 1 && s.shown == 59 && s.decode_us == 4100 && s.worst_us == 20000);

    /* The verdict: one bad second says nothing, a lasting one names its cause, and it goes away */
    struct judge j = { 0 };
    struct second q = quiet(), lossy = quiet(), slow = quiet(), pcs = quiet(), idle = { .rtt_ms = 3 };
    lossy.lost = 2;
    slow.decode_us = 18000;
    pcs.host_us = 40000;
    assert(after(&j, q, 10, -50, 5180) == ALL_WELL);
    assert(after(&j, lossy, 1, -50, 5180) == ALL_WELL && after(&j, q, 5, -50, 5180) == ALL_WELL);
    assert(after(&j, lossy, 4, -75, 2412) == WIFI_WEAK);
    assert(after(&j, q, 2, -75, 2412) == WIFI_WEAK && after(&j, q, 4, -75, 2412) == ALL_WELL);
    j = (struct judge){ 0 };
    assert(after(&j, lossy, 4, -50, 2412) == WIFI_CROWDED);
    j = (struct judge){ 0 };
    assert(after(&j, lossy, 4, -50, 5180) == WIFI_SLOW);
    j = (struct judge){ 0 };
    assert(after(&j, slow, 4, -50, 5180) == DECODER_SLOW);
    j = (struct judge){ 0 };
    assert(after(&j, pcs, 4, -50, 5180) == PC_SLOW);
    j = (struct judge){ 0 };
    assert(after(&j, idle, 30, -50, 5180) == ALL_WELL);              /* a still desktop sends no pictures */

    /* Every button and stick once, in every layout */
    for (int c = 0; c < CONTROLS; c++) {
        const char *map = controls_mapping((enum controls)c);
        for (int b = 0; b < 17; b++) {
            char key[16];
            snprintf(key, sizeof(key), ":b%d,", b);
            const char *at = strstr(map, key);
            assert(c == RACING && (b == 6 || b == 7) ? !at : at && !strstr(at + 1, key));
        }
        assert(strstr(map, "leftx:a0,") && strstr(map, "lefty:a1,"));
    }
    assert(strstr(controls_mapping(BY_LETTER), "a:b1,b:b0,") && strstr(controls_mapping(BY_PLACE), "a:b0,b:b1,"));
    assert(strstr(controls_mapping(RACING), "righttrigger:-a3,lefttrigger:+a3,"));
    puts("ok");
}
'''

# Says what Moonlight Embedded says with our patches, and notes how it was called.
CLIENT = r'''#!/usr/bin/env python3
import os, select, signal, sys, time
def say(*lines):
    os.write(3, "".join(l + "\n" for l in lines).encode())
work = os.environ["BIRD_FAKE"]
args = sys.argv[1:]
with open(work + "/calls", "a") as f:
    f.write(" ".join(args) + "\n")
paired = os.path.exists(work + "/paired")
if args[0] == "pair":
    say("pin " + args[args.index("-pin") + 1])
    while not os.path.exists(work + "/typed"):
        time.sleep(0.02)
    open(work + "/paired", "w").close()
    say("paired")
elif args[0] == "unpair":
    pass
elif not paired:
    say("unpaired")
elif args[0] == "list":
    say("app 11 0 Desktop", "app 12 %d Hades" % os.path.exists(work + "/running"))
elif args[0] == "quit":
    os.unlink(work + "/running")
elif args[0] == "stream":
    assert os.environ["SDL_GAMECONTROLLERCONFIG"].startswith("190000004b48")
    say("app 11 0 Desktop")
    if args[args.index("-app") + 1] != "Hades":
        say("failed start -1")
        sys.exit(1)
    open(work + "/running", "w").close()
    say("started")
    got = b""
    end = time.time() + 1.2
    while time.time() < end:
        if select.select([3], [], [], 0.2)[0]:
            got += os.read(3, 4096)
        say("network rtt_ms=3 jitter_ms=1 packets=500 repaired=0 lost=9 bytes=700000",
            "video shown=60 dropped=0 host_us=1 receive_us=2 wait_us=3 decode_us=4 display_us=5 total_us=6 worst_us=7")
    with open(work + "/notices", "wb") as f:
        for line in got.decode().splitlines():
            word = line.split()
            if len(word) == 4:
                size = int(word[1]) * int(word[2])
                mask = open(word[3], "rb").read()
                assert len(mask) >= size and max(mask[:size]) == 255 and int(word[2]) <= 64
            f.write(line.encode() + b"\n")
    say("ended -100")
'''


class PC(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = (b"<?xml version='1.0'?><root status_code='200'><hostname>Den</hostname>"
                b"<appversion>7.1.431.-1</appversion><uniqueid>D1-22</uniqueid></root>")
        self.send_response(200)
        self.end_headers()
        # In two parts, as a network may do
        self.wfile.write(body[:40])
        self.wfile.flush()
        time.sleep(0.02)
        self.wfile.write(body[40:])

    def log_message(self, *_):
        pass


def wait_for(what, limit=6.0):
    end = time.time() + limit
    while time.time() < end:
        got = what()
        if got:
            return got
        time.sleep(0.02)
    raise AssertionError("waited in vain")


def main():
    words_before("apps/moonlight/network-test.py")
    work = Path(tempfile.mkdtemp(prefix="bird-moonlight-"))
    try:
        flags = ["-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                 "-fno-sanitize-recover=all", f"-I{APP}", f"-I{KIT}", f"-I{ROOT / 'launcher'}"]
        cc = os.environ.get("CC", "cc")
        (work / "harness.c").write_text(HARNESS)
        builds = [
            subprocess.Popen([cc, *flags, "-o", work / "harness", work / "harness.c", APP / "pc.c"]),
            subprocess.Popen([cc, *flags, "-o", work / "app", APP / "app.c", APP / "pc.c", KIT / "bird-kit.c", KIT / "qrcodegen.c"]),
        ]
        assert not any([process_wait(b, "moonlight host fixture build", 300) for b in builds])
        (work / "pcs").mkdir()
        subprocess.run([work / "harness", work / "pcs"], check=True, timeout=50)

        # Its screens
        sys.path.insert(0, str(KIT))
        from try_app import App
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), PC)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        home, fake, tools = work / "home", work / "fake", work / "bin"
        for folder in (home / "pcs", fake, tools):
            folder.mkdir(parents=True)
        port = server.server_address[1]
        client = tools / "client"
        client.write_text(CLIENT)
        # Wi-Fi comes after half a second: the press before that must not be lost
        phone = tools / "bird-phone"
        phone.write_text("#!/bin/sh\nsleep 0.5\necho 'ready 127.0.0.1 locked'\ncat >/dev/null\necho off >\"$BIRD_FAKE/wifi\"\n")
        client.chmod(0o755)
        phone.chmod(0o755)
        (home / "pcs" / "D1-22").write_text(f"pc\t127.0.0.1\t\t{port}\tOld name\nlast\tHades\napp\t11\tDesktop\napp\t12\tHades\n")
        env = {"BIRD_HOME": str(home), "BIRD_MOONLIGHT_CLIENT": str(client), "BIRD_FAKE": str(fake),
               "PATH": f"{tools}:{os.environ['PATH']}"}
        calls = lambda: (fake / "calls").read_text().splitlines() if (fake / "calls").exists() else []
        did = lambda word: [c for c in calls() if c.split()[0] == word]
        app = App([str(work / "app")], env=env, stdout=(work / "log").open("w"))
        try:
            wait_for(lambda: any(app.pixels()))
            app.press("a")                                  # Hades, from the list of last time, before Wi-Fi
            assert not calls()
            # The PC forgot this handheld, so it asks for a code by itself and then goes on to the game
            pair = wait_for(lambda: did("pair"))[0]
            assert re.search(r"-pin \d{4}$", pair) and f"127.0.0.1 -port {port} " in pair
            (fake / "typed").touch()
            # How to leave, and the network. The file is there before its lines are.
            wait_for(lambda: (fake / "notices").exists() and (fake / "notices").read_bytes().count(b"\n") >= 2, 10)
            stream = did("stream")[-1]
            assert "-app Hades -platform drm -width 720 -height 480 -fps 60 -bitrate 6000 -nosops" in stream
            time.sleep(0.5)
            app.press("a")                                  # "No picture arrived"
            wait_for(lambda: did("list"))
            time.sleep(0.4)
            app.press("up")
            app.press("a")                                  # Desktop, while Hades runs: asks first
            time.sleep(0.2)
            assert not did("quit")
            app.press("a")
            wait_for(lambda: did("quit") and len(did("stream")) > len([stream]) + 1)
            assert "-app Desktop" in did("stream")[-1]
            time.sleep(0.3)
            app.press("a")                                  # "couldn't start it"
            app.press("b")
            app.press("b")
            assert app.end(5) == 0
        finally:
            if app.process.poll() is None:
                app.end(0)
        saved = (home / "pcs" / "D1-22").read_text()
        assert "\tDen\n" in saved and "last\tDesktop" in saved, saved
        assert re.fullmatch("[0-9A-F]{16}", (home / "keys" / "uniqueid.dat").read_text())
        wait_for(lambda: (fake / "wifi").exists())          # Wi-Fi is let go
        log = (work / "log").read_text()
        assert "stream seconds=" in log and "Den" not in log and "127.0.0.1" not in log
        print("ok screens")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
