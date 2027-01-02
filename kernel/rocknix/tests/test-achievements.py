#!/usr/bin/env python3
"""Offline achievements (apps/achievements) against a made-up RetroAchievements.

The real rcheevos plays, the real app hands in. The server checks what the site
checks (RAWeb 82569f3): token, checksum, and an age of 14 days at most."""
import base64
import hashlib
import http.server
import json
import os
import random
import shutil
import signal
import struct
import subprocess
from host_wait import process_wait
import sys
import tempfile
import threading
import time
import urllib.parse
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from email.utils import formatdate
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/apps"))
import app as birdapp  # noqa: E402

APP = ROOT / "apps" / "achievements"
DAY = 86400


def skip(why):
    print("SKIP: " + why)
    sys.exit(77)


if not sys.platform.startswith("linux"):
    skip("the achievements app builds against Linux only")
if not shutil.which("cc") or subprocess.run(
        ["cc", "-E", "-x", "c", "-"], input=b"#include <curl/curl.h>\n", capture_output=True).returncode:
    skip("needs a C compiler and libcurl's headers")

work = Path(tempfile.mkdtemp(prefix="bird-achievements-"))


def sources():
    """The pinned rcheevos and libchdr. BIRD_ACHIEVEMENTS_SOURCES may hold them unpacked."""
    ready = os.environ.get("BIRD_ACHIEVEMENTS_SOURCES")
    out = {}
    stamp = hashlib.sha256((APP / "upstream.tsv").read_bytes())
    for source in birdapp.upstream("achievements"):
        name = source["name"]
        folder = work / name
        if ready:
            clean = Path(ready) / name
            folder = shutil.copytree(clean, folder) if source["patches"] else clean
        else:
            try:
                birdapp.fetch(source, folder)
            except OSError as e:
                skip(f"can't fetch {name} ({e})")
        for patch, _ in source["patches"]:
            stamp.update((APP / patch).read_bytes())
        failed = birdapp.apply("achievements", source, folder)
        assert not failed, failed
        if name == "rcheevos":
            # What RetroArch's patch changes in the library itself: long lists (docs/ACHIEVEMENTS.md).
            parts = (APP / "emulator/retroarch.patch").read_text().split("diff --git ")
            quick = "".join("diff --git " + p for p in parts if p.startswith("a/deps/rcheevos/"))
            assert quick, "the patch no longer changes the library"
            stamp.update(quick.encode())
            subprocess.run(["patch", "-s", "-p3", "--fuzz=0", "-d", str(folder)], input=quick, text=True, check=True)
        out[name] = folder
    return out, stamp.hexdigest()[:16]


# ---- The site ----

CART, OTHER, NEWGAME = b"cartridge" * 1000, b"unknown" * 1000, b"second" * 999
md5 = lambda data: hashlib.md5(data).hexdigest()


class Site:
    def __init__(self):
        self.lock = threading.Lock()
        self.tokens = {"Made_Up": "tok-1", "Somebody": "tok-2"}
        self.earned = {}            # (user, achievement) -> when
        self.gone = set()
        self.log, self.agents = [], []
        self.fault = None           # called with the request, returns (status, body)
        self.clock = 0              # how far the site's clock is from ours
        self.games = {md5(CART): 7, md5(NEWGAME): 8}

    def sets(self, game):
        cheevo = lambda i: {
            "ID": i, "Title": f"Number {i}", "Description": "x", "Flags": 3, "Points": 5,
            "MemAddr": f"0xH{i:04x}=1", "Author": "a", "BadgeName": "0", "Created": 1, "Modified": 1}
        first = game * 100
        return {"Success": True, "GameId": game, "Title": "Made up", "ConsoleId": 4,
                "ImageIconUrl": "http://x/i.png", "RichPresenceGameId": game, "RichPresencePatch": "",
                "Sets": [{"AchievementSetId": game, "GameId": game, "Title": None, "Type": "core",
                          "ImageIconUrl": "http://x/i.png", "Leaderboards": [], "Achievements":
                          [cheevo(first + n) for n in range(1, 5)] +
                          [dict(cheevo(101000001), Title="Unknown client", MemAddr="1=1")]}]}

    def answer(self, q, agent):
        r = q["r"]
        now = time.time() + self.clock
        if r == "login2":
            if q.get("p") == "pass&word=1" and q["u"].lower() == "made_up":
                return 200, {"Success": True, "User": "Made_Up", "Token": "tok-1", "Score": 10,
                             "SoftcoreScore": 20, "Messages": 0}
            if q.get("p") == "second" and q["u"] == "Somebody":
                return 200, {"Success": True, "User": "Somebody", "Token": "tok-2", "Score": 0,
                             "SoftcoreScore": 0, "Messages": 0}
            return 401, {"Success": False, "Error": "Invalid user/password combination.",
                         "Code": "invalid_credentials", "Status": 401}
        if self.tokens.get(q.get("u")) != q.get("t"):
            return 401, {"Success": False, "Error": "Invalid user/token combination.",
                         "Code": "invalid_credentials", "Status": 401}
        user = q["u"]
        if r == "achievementsets":
            game = self.games.get(q["m"])
            if not game:
                return 404, {"Success": False, "Error": "Unknown game", "Code": "not_found", "Status": 404}
            return 200, self.sets(game)
        if r == "unlocks":
            ids = [a for (u, a) in self.earned if u == user and a // 100 == int(q["g"])]
            return 200, {"Success": True, "GameID": int(q["g"]), "HardcoreMode": False,
                         "UserUnlocks": ids + [101000001]}
        if r == "awardachievement":
            a, h, o = int(q["a"]), q["h"], int(q.get("o", 0))
            want = f"{a}{user}{h}" + (f"{a}{o}" if o else "")
            assert h == "0", "never hardcore"
            assert 0 <= o <= 14 * DAY
            assert q["v"] == md5(want.encode()), "checksum"
            assert q["m"] in self.games and self.games[q["m"]] == a // 100
            if a in self.gone:
                return 404, {"Success": False, "Error": "Achievement not found", "Code": "not_found",
                             "Status": 404}
            if (user, a) in self.earned:
                return 200, {"Success": False, "Error": "User already has this achievement unlocked.",
                             "Score": 10, "SoftcoreScore": 20, "AchievementID": a, "AchievementsRemaining": 1}
            self.earned[user, a] = now - o
            self.agents.append(agent)
            return 200, {"Success": True, "Score": 10, "SoftcoreScore": 25, "AchievementID": a,
                         "AchievementsRemaining": 1}
        raise AssertionError("asked for " + r)


site = Site()
broken = []


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def date_time_string(self, timestamp=None):
        return formatdate(time.time() + site.clock, usegmt=True)

    def do_POST(self):
        q = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode()))
        with site.lock:
            site.log.append(q)
            try:
                reply = site.fault and site.fault(q)
                status, body = reply or site.answer(q, self.headers["User-Agent"])
            except Exception as e:
                broken.append(repr(e))
                status, body = 500, {}
        if status is None:                      # the line goes dead
            self.close_connection = True
            return
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


# ---- Building ----

def build(url):
    src, stamp = sources()
    r, c = src["rcheevos"], src["chdr"]
    flags = ["-std=gnu11", "-O0", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=undefined",
             "-ffunction-sections", "-DRC_DISABLE_LUA", "-DRC_CLIENT_SUPPORTS_HASH", f"-I{r}/include",
             f"-I{r}/src", f"-I{r}/src/rapi", f"-I{c}", f"-I{c}/include", f"-I{c}/deps/lzma-26.02/include",
             f"-I{c}/deps/miniz-3.1.2", f"-I{c}/deps/zstd-1.6.0"]
    theirs = [*r.glob("src/rapi/*.c"), *r.glob("src/rhash/*.c"), *r.glob("src/rcheevos/*.c"),
              *(r / "src" / f for f in ("rc_util.c", "rc_compat.c", "rc_version.c", "rc_client.c")),
              c / "unity.c"]
    shutil.copy(APP / "store.h", work / "bird-cheevos-store.h")
    kit = ROOT / "apps" / "kit"
    ours = [kit / "bird-kit.c", kit / "qrcodegen.c", APP / "achievements.c", APP / "screen.c",
            APP / "hash.c", APP / "disc.c", APP / "emulator" / "play.c"]
    strict = ["-Wall", "-Wextra", "-Werror", f'-DSITE="{url}"', "-DGAP_MS=0", f"-I{work}", f"-I{APP}/emulator",
              f"-I{kit}", f"-I{ROOT}/tools/phone", f'-DBIRD_PHONE="{work}/phone"', "-Wno-unused-function"]

    def one(item):
        file, extra = item
        # Given sources are used again and again: keep what they compile to.
        keep = os.environ.get("BIRD_ACHIEVEMENTS_SOURCES") if extra == ["-w"] else None
        out = Path(keep or work) / ((f"their-{stamp}-" if extra == ["-w"] else "our-") + file.stem + ".o")
        if keep and out.exists():
            return str(out)
        done = subprocess.run(["cc", *flags, *extra, "-c", str(file), "-o", str(out)],
                              capture_output=True, text=True)
        assert not done.returncode, done.stderr
        return str(out)

    with ThreadPoolExecutor(os.cpu_count()) as pool:
        objects = list(pool.map(one, [(f, ["-w"]) for f in theirs] + [(f, strict) for f in ours]))
    # PPSSPP takes the same two files as C++, which is stricter about pointers.
    plus = subprocess.run(["c++", "-std=gnu++17", *flags[7:], f"-I{work}", f"-I{APP}/emulator", "-w",
                           "-x", "c++", "-fsyntax-only", "-"], text=True, capture_output=True,
                          input="#define _GNU_SOURCE\n#include <stdint.h>\n#include <stdio.h>\n#include <string.h>\n"
                                "#include <time.h>\n#include <unistd.h>\n#include <rc_client.h>\n"
                                "#define BIRD_CHEEVOS_BODY\n#include \"bird-cheevos.h\"\n")
    assert not plus.returncode, plus.stderr
    theirs, app, play = objects[:len(theirs)], objects[len(theirs):-1], objects[-1]
    link = ["cc", *flags[:5], "-Wl,--gc-sections"]
    subprocess.run([*link, *app, *theirs, "-lcurl", "-lpthread", "-lm",
                    "-o", str(work / "achievements")], check=True)
    subprocess.run([*link, play, *theirs, "-lpthread", "-lm", "-o", str(work / "play")], check=True)


# ---- A card ----

class Card:
    def __init__(self, name):
        self.top = work / name
        self.home = self.top / "home"
        self.roms = self.top / "roms"
        self.state = self.top / "state"
        for d in (self.home, self.roms / "GB", self.state):
            d.mkdir(parents=True)
        self.rom = self.roms / "GB" / "Made up (EU).gb"
        self.rom.write_bytes(CART)
        (self.top / "installed.tsv").write_text(
            "bird-apps 1\napp\tachievements\t1\t0.1\t1\tACHIEVEMENTS\nend\t1\n")
        (self.state / "recent.txt").write_text(f"{self.rom}\n")
        self.env = dict(os.environ, BIRD_HOME=str(self.home), BIRD_ROMS=str(self.roms),
                        BIRD_STATE=str(self.state))
        for proxy in ("http_proxy", "https_proxy", "all_proxy", "HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY"):
            self.env.pop(proxy, None)

    def app(self, *words, give="", status=0):
        run = subprocess.run([work / "achievements", *words], env=self.env, input=give, text=True,
                             capture_output=True, timeout=60)
        assert run.returncode == status and not run.stderr, (words, run)
        return run.stdout

    def play(self, *words, rom=None):
        run = subprocess.run([work / "play", self.home, rom or self.rom, *map(str, words)],
                             text=True, capture_output=True, timeout=60)
        assert not run.returncode and not run.stderr, run
        return run.stdout.split("\n")[:-1]

    def sign_in(self):
        self.app("signin", give="user\tmade_up\npassword\tpass&word=1\n")

    def ready(self):
        self.sign_in()
        self.app("sync")
        return self

    def status(self):
        return dict(l.split("\t", 1) for l in self.app("status").splitlines())

    def queue(self):
        try:
            return (self.home / "queue").read_bytes()
        except FileNotFoundError:
            return b""

    def change(self, **new):
        """Rewrite the waiting unlocks, as if they had been earned at another time."""
        names = ["kind", "id", "game", "hash", "wall", "boot", "uptime", "user", "agent"]
        out = b""
        for line in self.queue().decode().splitlines():
            columns = dict(zip(names, line.split("\t")[:-1]))
            columns.update({k: str(v) for k, v in new.items()})
            text = "\t".join(columns.values())
            out += f"{text}\t{zlib.crc32(text.encode()):08x}\n".encode()
        (self.home / "queue").write_bytes(out)


def fresh():
    site.earned.clear()
    site.gone.clear()
    site.log.clear()
    site.agents.clear()
    site.fault, site.clock = None, 0


def near(a, b, by=5):
    assert abs(a - b) <= by, (a, b)


# ---- What must hold ----

def test_whole_way():
    card = Card("whole")
    assert card.play() == ["off"], "nothing happens before a sign-in"
    assert not list(card.home.iterdir())
    card.sign_in()
    assert (card.home / "account").stat().st_mode & 0o777 == 0o600
    assert not any(b"pass&word" in f.read_bytes() for f in card.home.rglob("*") if f.is_file())
    # A game before its list is here: it runs, and asks for the list.
    assert card.play()[0].startswith("not loaded"), "no list yet"
    assert str(card.rom) in (card.home / "wanted").read_text()
    card.app("sync")
    assert not (card.home / "wanted").exists()
    assert card.status()["ready"] == "1"
    site.log.clear()
    out = card.play("earn", 701, "earn", 703)
    assert out == ["loaded 0 of 4", "earned 701", "earned 703"], out
    before = time.time()
    assert not site.log, "a game never talks to the site"
    assert card.status()["waiting"] == "2"
    assert b"tok-1" not in card.queue()
    # They count at once, also in the next session, and are not earned twice.
    assert "earned 701" not in card.play("earn", 701)
    out = card.app("sync")
    assert "handed\t2\t0" in out, out
    near(site.earned["Made_Up", 701], before)
    assert not card.queue() and not (card.home / "queue").exists()
    assert site.agents[0] == "Play/1.0 (Linux) test_core/1.2 birdOS-Offline/0.1", site.agents
    assert "earned 701" not in card.play("earn", 701)
    assert card.status()["score"] == "25"
    # Nothing new: two quiet minutes later there is nothing to ask.
    site.log.clear()
    card.app("sync")
    assert not site.log
    # Off again: today's way.
    card.app("signout")
    assert card.play() == ["off"]
    # The app is gone, its folder stays.
    card.sign_in()
    (card.top / "installed.tsv").write_text("bird-apps 1\nend\t0\n")
    assert card.play() == ["off"]


def test_times():
    card = Card("times").ready()
    now = int(time.time())
    here = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    up = int(time.clock_gettime(time.CLOCK_BOOTTIME))
    old = "00000000-0000-0000-0000-000000000000"
    cases = [
        # The same start counts by running time, whatever the clock said.
        (dict(boot=here, uptime=up - 3, wall=5), 3, 0),
        # Another start needs the clock, against the site's.
        (dict(boot=old, uptime=9, wall=now - 3600), 3600, 0),
        (dict(boot=old, uptime=9, wall=now - 3600), 7200, 3600),
        # A clock that was lost, one from the future, and one too old: no time at all.
        (dict(boot=old, uptime=9, wall=1000), 0, 0),
        (dict(boot=old, uptime=9, wall=now + 9000), 0, 0),
        (dict(boot=old, uptime=9, wall=now - 15 * DAY), 0, 0),
        (dict(boot=old, uptime=9, wall=now - 13 * DAY), 13 * DAY, 0),
    ]
    for change, want, clock in cases:
        site.earned.clear()
        shutil.rmtree(card.home / "done")
        card.play("earn", 701)
        card.change(**change)
        # The last visit was long ago in all of these.
        (card.home / "visited").write_text(f"{now - 20 * DAY}\n")
        site.clock = clock
        site.log.clear()
        floor = change["wall"] < BORN and change["boot"] == old
        card.app("sync")
        sent = [int(q.get("o", 0)) for q in site.log if q["r"] == "awardachievement"]
        assert len(sent) == 1, site.log
        near(sent[0], 0 if floor else want)
        assert (sent[0] == 0) == (want == 0 or floor), (change, sent)
        site.clock = 0
    # A clock behind the last visit was set back since.
    site.earned.clear()
    shutil.rmtree(card.home / "done")
    card.play("earn", 701)
    card.change(boot=old, wall=now - 3600)
    (card.home / "visited").write_text(f"{now - 60}\n")
    site.log.clear()
    card.app("sync")
    assert ["o" in q for q in site.log if q["r"] == "awardachievement"] == [False]


def test_power_cut():
    """The queue cut off at every byte: what was whole stays, what comes next is kept."""
    card = Card("cut").ready()
    card.play("earn", 701, "earn", 702)
    whole = card.queue()
    first = whole.index(b"\n") + 1
    # The app's own reading, for every length.
    for cut in range(0, len(whole) + 1):
        (card.home / "queue").write_bytes(whole[:cut])
        if cut % 7 and abs(cut - first) > 2 and cut < len(whole) - 2:
            continue
        want = (cut >= first) + (cut == len(whole))
        assert card.status()["waiting"] == str(want), cut
    for cut in (1, first - 1, first, first + 1, len(whole) - 1):
        for tail in (b"", b"\0" * 40):          # some filesystems leave zeros
            (card.home / "queue").write_bytes(whole[:cut] + tail)
            card.play("earn", 703)
            # A line that only lost its end of line is whole again.
            old = (cut >= first - (not tail)) + (cut == len(whole) - 1 and not tail)
            assert card.status()["waiting"] == str(old + 1), (cut, tail)
    # The power went after the last answer, or in the only line: nothing waits, so no file does.
    done = b"".join(f"{t}\t{zlib.crc32(t.encode()):08x}\n".encode() for t in ("S\t701\tMade_Up", "S\t702\tMade_Up"))
    for left in (whole + done, whole[:first - 9], b""):
        (card.home / "queue").write_bytes(left)
        card.app("sync")
        assert not (card.home / "queue").exists(), left
    # Killed at any moment of a hand-in: nothing is lost, nothing stays.
    for n in range(int(os.environ.get("CUTS", 12))):
        site.earned.clear()
        shutil.rmtree(card.home / "done", ignore_errors=True)
        (card.home / "queue").write_bytes(whole)
        p = subprocess.Popen([work / "achievements", "sync"], env=card.env, stdout=subprocess.DEVNULL)
        time.sleep(random.random() * 0.12)
        p.send_signal(signal.SIGKILL)
        process_wait(p, "killed achievements sync exit")
        left = {int(l.split("\t")[1]) for l in card.queue().decode().splitlines() if l[0] == "U"}
        assert left | {a for _, a in site.earned} >= {701, 702}
        card.app("sync")
        assert {a for _, a in site.earned} == {701, 702}
        assert not card.queue(), card.queue()


def test_trouble():
    card = Card("trouble").ready()
    card.play("earn", 701, "earn", 702)
    kept = card.queue()
    down = lambda status: lambda q: (status, {"Success": False, "Error": "x"})
    for fault in (down(500), down(503), down(429), lambda q: (None, None), lambda q: (200, b""),):
        site.fault = fault
        card.app("sync", status=75)
        assert card.queue() == kept
    # A page of a hotel's network, and an answer about something else.
    for body in (b"<html>Welcome! Log in</html>", {"Success": True}, {"Success": True, "AchievementID": 5}):
        site.fault = lambda q: (200, body)
        card.app("sync", status=1)
        assert card.queue() == kept
    # The sign-in ended. Everything stays, and games go on collecting.
    site.fault = None
    site.tokens["Made_Up"] = "tok-new"
    card.app("sync", status=77)
    assert card.queue() == kept
    assert card.status()["account"] == "again"
    assert "earned 703" in card.play("earn", 703)
    card.app("sync", status=78)
    site.tokens["Made_Up"] = "tok-1"
    card.sign_in()
    # One was withdrawn on the site. It goes, the others count.
    site.gone.add(702)
    assert "handed\t2\t1" in card.app("sync")
    assert {a for _, a in site.earned} == {701, 703}
    assert not card.queue()
    # Handed in, but the answer never came: the second time is fine.
    card.play("earn", 704)

    def lost(q):
        if q["r"] == "awardachievement":
            site.answer(q, "x")
            return None, None
    site.fault = lost
    card.app("sync", status=75)
    site.fault = None
    assert "handed\t1\t0" in card.app("sync")
    out = Card("wrong").app("signin", give="user\tmade_up\npassword\tno\n", status=77)
    assert "Invalid user" in out


def test_players():
    """Somebody else signs in: the first one's unlocks wait for them, under their name."""
    card = Card("players").ready()
    card.play("earn", 701)
    card.app("signin", give="user\tSomebody\npassword\tsecond\n")
    card.app("sync")
    assert not site.earned
    assert card.status()["other"] == "1" and card.status()["waiting"] == "0"
    assert "earned 701" in card.play("earn", 701)
    card.app("sync")
    assert set(site.earned) == {("Somebody", 701)}
    card.sign_in()
    card.app("sync")
    assert set(site.earned) == {("Somebody", 701), ("Made_Up", 701)}


def iso_entry(name, where, size, folder=0):
    n = 33 + len(name) + (len(name) + 1) % 2
    return (struct.pack("<BB", n, 0) + struct.pack("<I", where) + struct.pack(">I", where) +
            struct.pack("<I", size) + struct.pack(">I", size) + bytes(7) + bytes([folder, 0, 0]) +
            struct.pack("<HBBB", 1, 0, 1, len(name)) + name).ljust(n, b"\0")


def volume(root):
    return (b"\1CD001\1".ljust(156, b"\0") + iso_entry(b"\0", root, 2048, 2)).ljust(2048, b"\0")


def psp_images(card):
    """One UMD as ISO, CSO and CHD."""
    psp = card.roms / "PSP"
    psp.mkdir()
    sfo, eboot = os.urandom(300), os.urandom(5000)
    sectors = {16: volume(20), 20: iso_entry(b"PSP_GAME", 21, 2048, 2),
               21: iso_entry(b"PARAM.SFO", 23, len(sfo)) + iso_entry(b"SYSDIR", 22, 2048, 2),
               22: iso_entry(b"EBOOT.BIN", 24, len(eboot)), 23: sfo}
    for i in range(0, len(eboot), 2048):
        sectors[24 + i // 2048] = eboot[i:i + 2048]
    iso = b"".join(sectors.get(i, b"").ljust(2048, b"\0") for i in range(200))
    (psp / "a.iso").write_bytes(iso)
    index, body, at = [], b"", 24 + 4 * 201
    for i in range(0, len(iso), 2048):
        c = zlib.compressobj(9, zlib.DEFLATED, -15)
        packed = c.compress(iso[i:i + 2048]) + c.flush()
        keep = len(packed) >= 2048
        index.append(at + len(body) | keep << 31)
        body += iso[i:i + 2048] if keep else packed
    index.append(at + len(body))
    (psp / "a.cso").write_bytes(b"CISO" + struct.pack("<IQIBBH", 24, len(iso), 2048, 1, 0, 0) +
                                struct.pack("<201I", *index) + body)
    want = card.app("hash", psp / "a.iso")
    assert card.app("hash", psp / "a.cso") == want
    whole = (psp / "a.cso").read_bytes()
    for cut in (10, 24, 500, 900, 2000):
        (psp / "a.cso").write_bytes(whole[:cut])
        card.app("hash", psp / "a.cso", status=1)
    if shutil.which("chdman"):
        subprocess.run(["chdman", "createdvd", "-i", "a.iso", "-o", "a.chd"], cwd=psp,
                       capture_output=True, check=True)
        assert card.app("hash", psp / "a.chd") == want


def test_long_list():
    """A list that counts a whole collection in each of many achievements.

    Leaving a game waits for its list, and rcheevos as it comes looks through all
    it has for each new part: 45 seconds here, one with the index."""
    card = Card("long").ready()
    file = next((card.home / "sets").iterdir())
    full = json.loads(file.read_text())
    cheevos = full["Sets"][0]["Achievements"]
    for n in range(60):
        bits = [f"0x{'MNOPQRST'[i % 8]}{0x400 + i // 8:04x}" for i in range(n * 500, n * 500 + 500)]
        cheevos.append(dict(cheevos[0], ID=1000 + n, MemAddr="_".join(
            [*("A:d" + b for b in bits), "0=499", *("A:" + b for b in bits), "0=500"])))
    file.write_text(json.dumps(full))
    start = time.monotonic()
    out = card.play("earn", 701)
    took = time.monotonic() - start
    assert out == ["loaded 0 of 64", "earned 701"], out
    assert took < 20, f"{took:.1f} s for a long list"


def test_games():
    """Which files get a list, and which list."""
    card = Card("games")
    gb = card.roms / "GB"
    with zipfile.ZipFile(gb / "Packed.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("readme.txt", "x")
        z.writestr("game.gb", NEWGAME)
    (gb / "Unknown.gb").write_bytes(OTHER)
    (gb / "notes.txt").write_text("x")
    (card.roms / "NDS").mkdir()
    (card.roms / "NDS" / "a.nds").write_bytes(CART)
    card.sign_in()
    card.app("sync", "all")
    lines = {Path(l[0]).name: l[4] for l in
             (x.split("\t") for x in (card.home / "games").read_text().splitlines())}
    assert lines == {"Made up (EU).gb": "7", "Packed.zip": "8", "Unknown.gb": "0"}, lines
    # Unknown to the site: the game runs, quietly.
    assert card.play(rom=gb / "Unknown.gb")[0].startswith("not loaded")
    # No list can ever come for these: a word once, then never again.
    (card.roms / "MAME").mkdir()
    for never in (gb / "Packed.7z", card.roms / "MAME" / "x.zip"):
        never.write_bytes(b"x")
        assert "when you are online" in card.play(rom=never)[0]
        site.log.clear()
        card.app("sync")
        assert not site.log
        assert "when you are online" not in card.play(rom=never)[0]
        card.app("sync")
        assert not (card.home / "wanted").exists()
    # Another file under the same name is another game.
    card.rom.write_bytes(NEWGAME)
    assert card.play()[0].startswith("not loaded")
    card.app("sync")
    assert "earned 801" in card.play("earn", 801)
    for bad in (b"PK\5\6" + b"\xff" * 18, b"PK", b"", os.urandom(4000)):
        (gb / "Packed.zip").write_bytes(bad)
        subprocess.run([work / "achievements", "hash", gb / "Packed.zip"], env=card.env, check=False,
                       capture_output=True)
    psp_images(card)
    chdman = shutil.which("chdman")
    if not chdman:
        print("skip - CHD against CUE needs chdman")
        return
    # A disc has the same identity as CUE and as CHD, for every kind of sector.
    ps = card.roms / "PS"
    ps.mkdir()

    def sector(kind, number, data):
        at = number + 150
        clock = [int(str(n), 16) for n in (at // 4500, at // 75 % 60, at % 75)]
        head = b"\0" + b"\xff" * 10 + b"\0" + bytes([*clock, kind])
        body = data.ljust(2048, b"\0")
        return (head + (b"" if kind == 1 else bytes(8)) + body).ljust(2352, b"\0")

    exe = (b"PS-X EXE" + bytes(20) + struct.pack("<I", 4096)).ljust(2048, b"\0") + os.urandom(4096)
    cnf = b"BOOT = cdrom:\\SLUS_000.01;1\r\n"
    data = {16: volume(20),
            20: iso_entry(b"\0", 20, 2048, 2) + iso_entry(b"SLUS_000.01;1", 22, len(exe)) +
                iso_entry(b"SYSTEM.CNF;1", 21, len(cnf)), 21: cnf}
    for i in range(0, len(exe), 2048):
        data[22 + i // 2048] = exe[i:i + 2048]
    (ps / "disc.bin").write_bytes(b"".join(sector(2, i, data.get(i, b"")) for i in range(601)) +
                                  os.urandom(2352 * 300))
    (ps / "disc.cue").write_text('FILE "disc.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n'
                                 '  TRACK 02 AUDIO\n    INDEX 00 00:08:01\n    INDEX 01 00:10:01\n')
    want = card.app("hash", ps / "disc.cue")
    for codec in ("none", "cdzl,cdfl", "cdlz", "cdzs"):
        (ps / "disc.chd").unlink(missing_ok=True)
        done = subprocess.run([chdman, "createcd", "-i", "disc.cue", "-o", "disc.chd", "-c", codec],
                              cwd=ps, capture_output=True)
        if done.returncode and codec == "cdzs":
            continue
        assert not done.returncode, done.stderr
        assert card.app("hash", ps / "disc.chd") == want, codec
    mega = card.roms / "SEGACD"
    mega.mkdir()
    (mega / "disc.bin").write_bytes(sector(1, 0, b"SEGADISCSYSTEM  " + os.urandom(1800)) + bytes(2352 * 400))
    (mega / "disc.cue").write_text('FILE "disc.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n')
    subprocess.run([chdman, "createcd", "-i", "disc.cue", "-o", "disc.chd"], cwd=mega,
                   capture_output=True, check=True)
    assert card.app("hash", mega / "disc.chd") == card.app("hash", mega / "disc.cue")


def test_full_card():
    """No room: the emulator hears it, tries again, and the older ones stay."""
    card = Card("full").ready()
    card.play("earn", 701)
    kept = card.queue()
    limit = f"ulimit -f 0; trap '' XFSZ; exec {work}/play '{card.home}' '{card.rom}' earn 702"
    # rcheevos forgets to free the retry it had planned. No matter, the game is over.
    out = subprocess.run(["bash", "-c", limit], text=True, stdout=subprocess.PIPE, timeout=60,
                         env=dict(os.environ, ASAN_OPTIONS="detect_leaks=0"))
    assert "earned 702" in out.stdout, out
    assert card.queue() == kept
    assert "earned 702" in card.play("earn", 702), "it can still be earned later"


def test_together():
    """Two hand-ins and a game that ends at the same time."""
    card = Card("together").ready()
    card.play("earn", 701, "earn", 702)
    jobs = [subprocess.Popen([work / "achievements", "sync"], env=card.env, stdout=subprocess.DEVNULL)
            for _ in range(3)]
    card.play("earn", 703, "earn", 704)
    assert not any(process_wait(j, "concurrent achievements sync exit", 120) for j in jobs)
    card.app("sync")
    assert {a for _, a in site.earned} == {701, 702, 703, 704}
    assert len([q for q in site.log if q["r"] == "awardachievement"]) == 4


PHONE = """#!/bin/sh
# Stands in for bird-phone: Wi-Fi is there, or not, and somebody fills in the form.
# Like the real one it keeps its output open: the end of that means Wi-Fi is gone.
case $1 in
online) [ -e "$0-off" ] && exit 75; echo "ready 192.0.2.1 locked"; exec cat ;;
ask) grep -q "^secret	password" && printf 'user\\tmade_up\\npassword\\tpass&word=1\\n' ;;
esac
"""


def test_screens():
    """Sign in on the phone, look at a game, hand in, sign out. SHOTS=folder keeps pictures."""
    sys.path.insert(0, str(ROOT / "apps" / "kit"))
    from try_app import App, KEYS
    card = Card("screens")
    phone = work / "phone"
    phone.write_text(PHONE)
    phone.chmod(0o755)
    app = App([str(work / "achievements")], env=card.env)
    seen = {}

    def until(what, limit=30):
        end = time.time() + limit
        while not what():
            assert time.time() < end, "waited too long"
            time.sleep(0.05)

    def at_work():
        """The screen has its own program at work, for the site or for the phone."""
        out = subprocess.run(["ps", "-o", "args=", "--ppid", str(app.process.pid)], capture_output=True, text=True)
        return any(l.startswith("/proc/self/exe ") or l.endswith((" ask -", "<defunct>"))
                   for l in out.stdout.splitlines())

    last = b""

    def shot(name):
        """A new screen that stays, however slow this computer is."""
        nonlocal last
        old, last, since = last, app.pixels(), time.time()
        end = since + 30
        while last == old or not any(last) or at_work() or time.time() - since < 0.4:
            assert time.time() < end, f"no new screen for {name}"
            time.sleep(0.05)
            now = app.pixels()
            if now != last or at_work():
                last, since = now, time.time()
        if name:
            seen[name] = last
        if os.environ.get("SHOTS"):
            app.shot(f"{os.environ['SHOTS']}/{name}.png")

    time.sleep(0.5)
    shot("first")
    app.press("a")
    shot("ways")
    # The form takes the buttons over, so the app never hears that this one was let go.
    app.send(1, KEYS["a"], 1)
    until(lambda: (card.home / "games").exists() and card.status()["ready"] == "1")
    shot("signed-in")
    app.press("a")
    shot("home")
    card.play("earn", 701, "earn", 702)
    app.press("down")
    app.press("a")
    shot("games")
    app.press("a")
    shot("game")
    app.press("a")
    shot("one")
    for key in "abb":
        app.press(key)
    app.press("up")
    app.press("a")
    until(lambda: len(site.earned) == 2)
    shot("handed-in")
    app.press("a")
    # No Wi-Fi: words, and nothing changes.
    Path(f"{phone}-off").touch()
    app.press("b")
    assert app.end(5) == 0
    card.play("earn", 703)
    kept = card.queue()
    app = App([str(work / "achievements")], env=card.env)
    app.settle(0.5)
    shot("waiting")
    app.press("a")
    shot("no-wifi")
    app.press("a")
    assert card.queue() == kept
    for key in ("down", "down", "down"):
        app.press(key)
    app.press("a")
    shot("what-counts")
    app.press("b")
    app.press("down")
    app.press("a")
    shot("sign-out")
    app.press("a")
    until(lambda: not (card.home / "on").exists())
    shot(None)                      # B would only stop the signing out
    app.press("b")
    assert app.end(5) == 0
    assert card.queue() == kept
    assert len(set(seen.values())) == len(seen), "two screens look the same"

    # The order on disk may change. Keep the same titles, sort order and
    # achievement lists when there are enough games to grow the table.
    card = Card("local")
    (card.home / "on").write_text("Local\t0\t4\n")
    (card.home / "sets").mkdir()
    (card.home / "sets" / f"{0:032x}.json").write_text(json.dumps(site.sets(7)))
    (card.home / "sets" / f"{1:032x}.json").write_text("{")
    lines = [f"{card.roms}/GB/Sample {n:02}.gb\t1\t0\t{n:032x}\t{7 + n}\t4\t0\n" for n in range(40)]
    for order in ("in-order", "reversed"):
        (card.home / "games").write_text("".join(lines) + "ignored\t0\t0\tx\t0\t0\t0\n")
        app = App([str(work / "achievements")], env=card.env)
        shot(order + "-home")
        app.press("down")
        app.press("a")
        shot(order + "-list")
        app.press("a")
        shot(order + "-first")
        app.press("b")
        app.press("down")
        app.press("a")
        shot(order + "-damaged")
        for key in "bbb":
            app.press(key)
        assert app.end(5) == 0
        lines.reverse()
    for page in ("home", "list", "first", "damaged"):
        assert seen["in-order-" + page] == seen["reversed-" + page], page

    # An unreadable queue gives a message and still lets us leave.
    os.mkfifo(card.home / "queue")
    app = App([str(work / "achievements")], env=card.env)
    shot("queue-error")
    assert seen["queue-error"] != seen["in-order-home"]
    app.press("b")
    shot("queue-back")
    assert seen["queue-back"] == seen["in-order-home"]
    app.press("b")
    assert app.end(5) == 0
    (card.home / "queue").unlink()

    # An absent file is normal. A file that cannot be read must not look
    # like a signed-out account or an empty list.
    for name, limit in (("on", 256), ("games", 16 << 20)):
        path = card.home / name
        original = path.read_bytes()
        path.unlink()
        app = App([str(work / "achievements")], env=card.env)
        shot("missing-" + name)
        app.press("b")
        assert app.end(5) == 0
        assert last != seen["queue-error"]
        assert (last == seen["first"]) == (name == "on")
        for kind in ("directory", "pipe", "large"):
            if kind == "directory":
                path.mkdir()
            elif kind == "pipe":
                os.mkfifo(path)
            else:
                with path.open("wb") as f:
                    f.truncate(limit + 1)
            last = b""
            app = App([str(work / "achievements")], env=card.env)
            shot(kind + "-" + name)
            app.press("b")
            assert app.end(5) == 0
            assert last == seen["queue-error"], (kind, name)
            if kind == "directory":
                path.rmdir()
            else:
                path.unlink()
        path.write_bytes(original)


BORN = 1797984000
try:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    build(f"http://127.0.0.1:{server.server_port}")
    only = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not only or any(w in name for w in only)):
            fresh()
            test()
            assert not broken, broken
            print("ok - " + name[5:].replace("_", " "))
finally:
    if os.environ.get("KEEP"):
        print(work)
    else:
        shutil.rmtree(work, ignore_errors=True)
