#!/usr/bin/env python3
"""Playtime totals from the journal (docs/PLAYTIME.md)."""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
# 2026-12-22 12:00:00 UTC
NOON = 1797940800
GBA = "/storage/roms/GBA/A Game.gba"
PSX = "/storage/roms/PSX/Other.chd"


def line(kind, boot, up, epoch, rest=""):
    return f"\n{kind} {boot} {up} {epoch}{' ' + rest if rest else ''}\n"


class Card:
    def __init__(self, binary, directory):
        self.binary, self.state = binary, Path(directory)

    def log(self, *lines):
        with open(self.state / "play-log", "a") as log:
            log.write("".join(lines))

    def run(self, *verb, boot="ffffffff", up=0, epoch=NOON):
        env = dict(os.environ, TZ="UTC", BIRD_PLAYTIME_STATE=str(self.state), BIRD_HOME=str(self.state),
                   BIRD_PLAYTIME_BOOT=boot, BIRD_PLAYTIME_UPTIME=str(up),
                   BIRD_PLAYTIME_EPOCH=str(epoch))
        return subprocess.run([self.binary, *verb], env=env, text=True, capture_output=True)

    def lines(self, *verb, **now):
        result = self.run(*verb, **now)
        assert result.returncode == 0, result.stderr
        return [row.split("\t") for row in result.stdout.splitlines()]

    def history(self, by, **now):
        periods = []
        for field in self.lines("history", by, **now):
            if field[0] == "period":
                periods.append((int(field[1]), int(field[2]), {}))
            else:
                periods[-1][2][field[2]] = int(field[1])
        return periods

    def report(self, **now):
        result = self.run("report", **now)
        assert result.returncode == 0, result.stderr
        games, days = {}, {}
        for row in result.stdout.splitlines():
            field = row.split("\t")
            if field[0] == "day":
                days[int(field[1])] = (int(field[2]), int(field[3]))
            else:
                total, today, week, sessions, last = map(int, field[1:6])
                games[field[7]] = dict(total=total, today=today, week=week,
                                       sessions=sessions, last=last, system=field[6])
        return games, days


def main():
    if not sys.platform.startswith("linux"):
        print("SKIP: builds against Linux's clocks and headers")
        sys.exit(77)
    with tempfile.TemporaryDirectory() as work:
        binary = os.path.join(work, "bird-playtime")
        subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall",
                        "-Wextra", "-Werror", "-O1", "-o", binary,
                        str(ROOT / "apps/playtime/playtime.c")], check=True)

        def card(name):
            path = os.path.join(work, name)
            os.mkdir(path)
            return Card(binary, path)

        # Keep one reader alive through a trim and repeated counts. The running
        # boot borrows names from the journal until the last record is counted.
        c = card("recount")
        c.log(line("g", "aaaaaaaa", 0, NOON, GBA), line("e", "aaaaaaaa", 60, NOON + 60, "0"),
              line("a", "aaaaaaaa", 60, NOON + 60) * 1500, line("g", "ffffffff", 0, NOON, PSX))
        recount = Path(work, "recount-program")
        cc = os.environ.get("CC", "cc")
        san = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
        if subprocess.run([cc, *san, "-x", "c", "-", "-o", os.devnull],
                          input=b"int main(void){return 0;}", capture_output=True).returncode:
            print("skip - no sanitizer runtime for the repeated counts")
            san = []
        subprocess.run([cc, "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror", *san,
                        "-I", ROOT / "apps/playtime", "-o", recount,
                        Path(__file__).with_name("check-playtime-recount.c")], check=True)
        subprocess.run([recount], check=True, timeout=30, env=dict(
            os.environ, TZ="UTC", BIRD_PLAYTIME_STATE=str(c.state), BIRD_HOME=str(c.state),
            BIRD_PLAYTIME_BOOT="ffffffff", BIRD_PLAYTIME_UPTIME="20", BIRD_PLAYTIME_EPOCH=str(NOON + 20)))
        assert (c.state / "play-log").read_text().strip() == line("g", "ffffffff", 0, NOON, PSX).strip()

        # A game with a sleep inside it, then a clean power-off.
        c = card("sleep")
        c.log(line("g", "aaaaaaaa", 100, NOON, GBA), line("s", "aaaaaaaa", 400, NOON + 300),
              line("w", "aaaaaaaa", 1000, NOON + 900), line("e", "aaaaaaaa", 1100, NOON + 1000, "0"),
              line("q", "aaaaaaaa", 1200, NOON + 1100))
        games, days = c.report()
        assert games[GBA]["total"] == 400 and games[GBA]["sessions"] == 1, games
        assert games[GBA]["system"] == "GBA" and games[GBA]["today"] == 400
        assert days[20261222] == (600, 400), days
        # Read again: the boot is in the totals once, not twice.
        assert c.report() == (games, days)

        # Builds 25 and 26 wrote a fraction for the first game of a start.
        c = card("fraction")
        c.log(f"\ng aaaaaaaa 5.07 {NOON} {GBA}\n", f"\ne aaaaaaaa 65.90 {NOON + 60} 0\n",
              line("g", "aaaaaaaa", 100, NOON + 95, PSX), line("e", "aaaaaaaa", 130, NOON + 125, "0"))
        games, _ = c.report()
        assert games[GBA]["total"] == 60 and games[PSX]["total"] == 30, games

        # An empty battery: the game lasts until the last mark.
        c = card("cut")
        c.log(line("g", "aaaaaaaa", 100, NOON, GBA), line("a", "aaaaaaaa", 700, NOON + 600),
              "\ng aaaaaaaa 900 17979")
        games, days = c.report()
        assert games[GBA]["total"] == 600 and days[20261222] == (700, 600), (games, days)

        # Lid closed and never opened again: no time after the sleep.
        c = card("asleep")
        c.log(line("g", "aaaaaaaa", 100, NOON, GBA), line("s", "aaaaaaaa", 160, NOON + 60),
              line("e", "aaaaaaaa", 1060, NOON + 960, "0"))
        games, _ = c.report()
        assert games[GBA]["total"] == 60, games

        # The clock starts wrong and is set during the boot: all of it moves.
        c = card("clock")
        c.log(line("g", "aaaaaaaa", 100, 100, GBA), line("e", "aaaaaaaa", 400, 400, "0"),
              line("g", "aaaaaaaa", 500, NOON, PSX), line("e", "aaaaaaaa", 600, NOON + 100, "0"))
        games, days = c.report()
        assert games[GBA]["today"] == 300 and 0 not in days, (games, days)
        # A clock that is never right still counts, without a day.
        c = card("noclock")
        c.log(line("g", "aaaaaaaa", 100, 100, GBA), line("e", "aaaaaaaa", 400, 400, "0"))
        games, days = c.report()
        assert games[GBA]["total"] == 300 and games[GBA]["today"] == 0 and days[0] == (400, 300)

        # Across midnight.
        c = card("midnight")
        start = NOON + 12 * 3600 - 100
        c.log(line("g", "aaaaaaaa", 100, start, GBA), line("e", "aaaaaaaa", 400, start + 300, "0"))
        _, days = c.report(epoch=start + 3600)
        assert days[20261222][1] == 100 and days[20261223][1] == 200, days

        # The running boot counts up to now and stays in the journal.
        c = card("live")
        c.log(line("g", "ffffffff", 100, NOON, GBA))
        games, _ = c.report(up=160, epoch=NOON + 60)
        assert games[GBA]["total"] == 60, games
        games, _ = c.report(up=220, epoch=NOON + 120)
        assert games[GBA]["total"] == 120 and games[GBA]["sessions"] == 1, games

        # Books and apps are screen time, not playtime.
        c = card("media")
        c.log(line("g", "aaaaaaaa", 0, NOON, "/storage/media/READ/a.epub"),
              line("e", "aaaaaaaa", 60, NOON + 60, "0"),
              line("g", "aaaaaaaa", 60, NOON + 60, "app:portmaster"),
              line("e", "aaaaaaaa", 90, NOON + 90, "0"))
        games, days = c.report()
        assert games == {} and days[20261222] == (90, 0), (games, days)

        # A long journal is cut down to the running boot.
        c = card("trim")
        for i in range(600):
            c.log(line("g", f"{i:08x}", 0, NOON, GBA), line("e", f"{i:08x}", 10, NOON + 10, "0"))
        c.log(line("g", "ffffffff", 0, NOON, PSX))
        games, _ = c.report(up=10)
        assert games[GBA]["total"] == 6000 and games[GBA]["sessions"] == 600
        assert (c.state / "play-log").stat().st_size < 200
        games, _ = c.report(up=10)
        assert games[GBA]["total"] == 6000 and games[PSX]["total"] == 10, games

        # Unknown totals are never overwritten.
        c = card("unknown")
        (c.state / "playtime-totals").write_text("bird-playtime 9\n")
        assert c.run("report").returncode == 1
        assert (c.state / "playtime-totals").read_text() == "bird-playtime 9\n"

        # History by day, week and month, and a year. 21 December 2027 is a
        # Tuesday: the Sunday before it belongs to the week before.
        c = card("history")
        day = 86400
        late = NOON + 364 * day
        def session(boot, when, path, seconds):
            return (line("g", boot, 0, when, path), line("e", boot, seconds, when + seconds, "0"))
        c.log(*session("00000001", late - 400 * day, PSX, 50),   # November 2026
              *session("00000002", late - 2 * day, GBA, 100),    # Sunday
              *session("00000003", late - day, GBA, 200),        # Monday
              *session("00000004", late, PSX, 300))
        assert c.history("day", epoch=late) == [(20271221, 300, {PSX: 300}), (20271220, 200, {GBA: 200}),
                                    (20271219, 100, {GBA: 100}), (20261116, 50, {PSX: 50})]
        assert c.history("week", epoch=late)[:2] == [(20271220, 500, {PSX: 300, GBA: 200}),
                                         (20271213, 100, {GBA: 100})]
        assert c.history("month", epoch=late) == [(20271201, 600, {GBA: 300, PSX: 300}),
                                      (20261101, 50, {PSX: 50})]
        # Kept after the app folded it and long after it happened.
        assert c.history("month", epoch=late + 900 * day)[1][1] == 50
        rows = c.lines("year", "2027", epoch=late)
        assert rows[0] == ["year", "2027", "600", "2", "3", "1", "3", "GBA"], rows[0]
        assert rows[12] == ["month", "12", "600"] and rows[13] == ["game", "300", GBA]
        # PSX was first played in 2026, so it is not new in 2027.
        assert c.lines("year", "2026")[0] == ["year", "2026", "50", "1", "1", "1", "1", "PSX"]
        assert c.lines("year", "2025")[0][2:4] == ["0", "0"]

        # Two people: "u" names who the next start is, only that one, and each
        # reads their own. Screen time is the handheld's.
        c = card("people")
        c.log("\nu aaaaaaaa 0 %d 2\n\ng aaaaaaaa 0 %d %s\n" % (NOON, NOON, GBA),
              line("e", "aaaaaaaa", 100, NOON + 100, "0"),
              line("g", "aaaaaaaa", 100, NOON + 100, PSX), line("e", "aaaaaaaa", 130, NOON + 130, "0"))
        games, days = c.report()
        assert list(games) == [PSX] and games[PSX]["total"] == 30 and days[20261222] == (130, 130)
        (c.state / "player").write_text("2\n")
        games, _ = c.report()
        assert list(games) == [GBA] and games[GBA]["total"] == 100, games
        assert c.history("day") == [(20261222, 100, {GBA: 100})]
        (c.state / "player").write_text("1\n")
        assert list(c.report()[0]) == [PSX]

        # Many short starts, more than the totals used to remember: read again
        # and again, each still counts once. Also after the journal is cut.
        c = card("many")
        for i in range(200):
            boot, then = "%08x" % (i + 1), NOON - (200 - i) * 7200
            c.log(line("g", boot, 20, then, GBA), line("e", boot, 80, then + 60, "0"), line("q", boot, 90, then + 70))
        for _ in range(3):
            games, _days = c.report()
            assert (games[GBA]["total"], games[GBA]["sessions"]) == (200 * 60, 200), games
        for i in range(200, 400):
            boot, then = "%08x" % (i + 1), NOON + i * 60
            c.log(line("g", boot, 20, then, GBA), line("e", boot, 80, then + 60, "0"), line("q", boot, 90, then + 70))
        for _ in range(3):
            games, _days = c.report(epoch=NOON + 90000)
            assert games[GBA]["sessions"] == 400, games
        assert (c.state / "play-log").stat().st_size < 200

        # A game that starts while the journal is being cut is not forgotten.
        c = card("late")
        start = line("g", "ffffffff", 1, NOON, GBA)
        for wait in range(30):
            (c.state / "play-log").write_text("".join(line("q", "%06x%02x" % (i, wait), 3000, NOON, "0" * 60) for i in range(400)))
            reader = subprocess.Popen([binary, "report"], stdout=subprocess.DEVNULL, env=dict(
                os.environ, TZ="UTC", BIRD_PLAYTIME_STATE=str(c.state), BIRD_HOME=str(c.state), BIRD_PLAYTIME_BOOT="ffffffff",
                BIRD_PLAYTIME_UPTIME="9", BIRD_PLAYTIME_EPOCH=str(NOON)))
            time.sleep(wait / 3000)
            c.log(start)
            assert reader.wait() == 0
            assert (c.state / "play-log").read_text().count(start.strip()) == 1, wait
        # Nor one whose writer had the old journal open and writes only after the swap.
        for wait in (0, 0.02):
            (c.state / "play-log").write_text("".join(line("q", "%08x" % i, 3000, NOON, "0" * 60) for i in range(400)))
            before = (c.state / "play-log").stat().st_ino
            with open(c.state / "play-log", "a") as writer:
                reader = subprocess.Popen([binary, "report"], stdout=subprocess.DEVNULL, env=dict(
                    os.environ, TZ="UTC", BIRD_PLAYTIME_STATE=str(c.state), BIRD_HOME=str(c.state), BIRD_PLAYTIME_BOOT="ffffffff",
                    BIRD_PLAYTIME_UPTIME="9", BIRD_PLAYTIME_EPOCH=str(NOON)))
                while (c.state / "play-log").stat().st_ino == before:
                    assert reader.poll() is None
                time.sleep(wait)
                writer.write(start)
            assert reader.wait() == 0
            assert (c.state / "play-log").read_text().count(start.strip()) == 1, wait

        # Limits.
        c = card("limits")
        assert c.run("left").stdout == "-1\n"
        (c.state / "play-limit").write_text("daily=60\n")
        c.log(line("q", "aaaaaaaa", 3000, NOON))
        assert c.run("left", up=100).stdout == "500\n"
        result = c.run("left", up=700)
        assert result.stdout == "0\n" and result.returncode == 10, result
        (c.state / "play-limit").write_text("bedtime=2100\nmorning=0700\n")
        assert c.run("left", epoch=NOON + 8 * 3600).stdout == "3600\n"
        for night in (9 * 3600, 12 * 3600, 18 * 3600):
            assert c.run("left", epoch=NOON + night).returncode == 10, night
        assert c.run("left", epoch=NOON + 19 * 3600).returncode == 0
        # A wrong clock never locks anyone out at bedtime.
        assert c.run("left", epoch=100).stdout == "-1\n"
    print("playtime ok")


if __name__ == "__main__":
    main()
