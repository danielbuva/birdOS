#!/usr/bin/env python3
"""The menu while the game that was left still closes (launcher/bird-closing.h), and its small
message, the toast (launcher/bird-toast.h): the real menu on a computer, pressed by a script. It
works as always, a toast names the game when it takes long, what would leave the menu waits and
can be taken back, and without such a game nothing waits. The toast slides up, touches nothing
but its own box, never covers the chosen row, and says what other programs tell it once."""
from pathlib import Path
import os
import re
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
if not shutil.which("clang") or sys.platform != "linux":
    print("SKIP: the film runner needs clang and Linux")
    sys.exit(77)
make_card = runpy.run_path(str(ROOT/"tools/look/demo.py"))["make_card"]
SIZE = 720 * 480 * 4
GAME = "/storage/roms/GBA/Celeste Classic.gba"
# To a system's list of games, or to the page Quit, then the picture before the press.
LIST = "600 .\n900 a\n900 a\n700 a\n1500 p before\n"
QUIT = "600 .\n600 u\n700 a\n1500 p before\n"


def box(shown, usual):
    """The smallest box that holds every pixel in which two screens differ, or None."""
    if shown == usual:
        return None
    rows = [y for y in range(480) if shown[y * 2880:y * 2880 + 2880] != usual[y * 2880:y * 2880 + 2880]]
    columns = [x for x in range(720) for y in rows
               if shown[y * 2880 + x * 4:y * 2880 + x * 4 + 4] != usual[y * 2880 + x * 4:y * 2880 + x * 4 + 4]]
    return min(columns), rows[0], max(columns) + 1, rows[-1] + 1


def movie_file():
    """Let the film write straight to memory until it tells us which frames to read."""
    if hasattr(os, "memfd_create"):
        try:
            return os.fdopen(os.memfd_create("bird-film"), "w+b")
        except OSError:
            pass  # Some Linux hosts do not allow memory files.
    return tempfile.TemporaryFile()


def run(tmp, film, name, script, closing=GAME, many=0, ready=True, watched=True, whole=False, asleep=False, jobs=None, notifications=None):
    """Keep the named pictures. Five tours also need every frame in order."""
    at = tmp/name
    shutil.copytree(tmp/"card", at/"storage", symlinks=True)
    if notifications:
        state = at/"storage/bird-data/Bird/state"
        state.mkdir(parents=True, exist_ok=True)
        (state/"notifications").write_text(notifications)
    if many:
        for number in range(many):
            (at/f"storage/roms/FC/Zz {number:02}.nes").write_bytes(b"\0" * 512)
        subprocess.run([sys.executable, "-B", ROOT/"bird-library-index.py", "--no-normalize", at/"storage/bird-data"],
                       check=True, stdout=subprocess.DEVNULL)
    (at/"run/bird").mkdir(parents=True)
    if ready:
        (at/"run/bird/application-contract-ready").touch()
    if asleep:
        (at/"run/bird/standby.state").touch()
    if jobs:                                             # what the job runner last said
        (at/"run/bird/jobs").write_text(jobs)
    file = at/"run/bird/content-runner-closing.state"
    if closing == "unreadable":
        file.symlink_to("content-runner-closing.state")     # neither there nor missing
    elif closing:
        file.write_text(f"version=2\npath={closing}\n")
    (at/"script").write_text(script)
    frames, pictures = [], {}
    with movie_file() as movie:
        done = subprocess.run([film, at, at/"script"], stdout=movie if watched else subprocess.DEVNULL,
                              stderr=subprocess.PIPE, check=True, timeout=60)
        said = done.stderr.decode(errors="replace")
        left = re.search(r"menu left with (\d+) after (\d+) frames", said)
        marks = {label: int(number) for number, label in re.findall(r"^frame (\d+) (\S+)", said, re.M)}
        count, extra = divmod(movie.seek(0, os.SEEK_END), SIZE)
        if watched:
            assert not extra and all(number < count for number in marks.values()), (name, count, extra, marks)
            if whole:
                movie.seek(0)
                for _ in range(count):
                    frame = movie.read(SIZE)
                    # The clock keeps running while the picture stands still.
                    # Share equal bytes and keep each frame's place in the list.
                    frames.append(frames[-1] if frames and frames[-1] == frame else frame)
            for label, number in marks.items():
                pictures[label] = frames[number] if whole else os.pread(movie.fileno(), SIZE, number * SIZE)
    request = at/"run/bird/bird-launch-request"
    return {"action": int(left[1]) if left else 0, "end": int(left[2]) if left else count, "frames": frames, "marks": marks,
            "at": pictures.__getitem__, "request": request.read_text() if request.exists() else ""}


def check(tmp, look):
    film = tmp/f"film-{look}"
    subprocess.run(["clang", "-std=gnu11", "-O1", "-w", "-DFILM_PLAIN" if look == "plain" else f'-DBIRD_LOOK="{look}/look.h"',
                    "-o", film, ROOT/"tools/look/film.c"], check=True)
    go = lambda name, *rest, **more: run(tmp, film, f"{look}-{name}", *rest, **more)
    # Nothing closes: the game starts at the press.
    none = go("none", LIST + "300 a\n2000 .\n", closing=None, whole=True)
    before = none["marks"]["before"]
    assert none["action"] and none["request"] and none["end"] - before <= 11, none["end"] - before

    # A game that closes in time is never spoken of.
    quick = go("quick", "500 G\n" + LIST.replace("600", "100") + "300 a\n2000 .\n", whole=True)
    assert quick["frames"] == none["frames"], "a game that closed at once was told"
    del quick

    # One that takes longer: one toast that slides up, stays three seconds and slides down. The
    # rest of the screen is the menu's as ever, and so is all of it afterward.
    alone = go("alone", LIST + "300 d\n600 u\n1500 p again\n100 G\n1000 p gone\n", whole=True)
    assert not alone["action"]
    boxes = [box(shown, usual) for shown, usual in zip(alone["frames"], none["frames"][:before])]
    del alone["frames"], none["frames"]
    seen = [number for number, at in enumerate(boxes) if at]
    assert 28 <= seen[0] <= 38 and 95 <= len(seen) <= 105 and seen[-1] - seen[0] + 1 == len(seen), (seen[0], len(seen))
    heights = [boxes[number][3] - boxes[number][1] for number in seen]
    top = max(heights)
    assert heights == sorted(heights[:50]) + sorted(heights[50:], reverse=True), heights
    assert heights[6] == heights[-7] == top <= 48, heights
    x0, y0, x1, y1 = boxes[seen[20]]
    assert x0 >= 16 and x1 <= 704 and y1 < 445, boxes[seen[20]]

    # A game picked meanwhile waits, says so, and starts when the other has gone.
    held = go("held", LIST + "300 a\n1500 p held\n1000 p still\n100 G\n2000 .\n")
    assert held["action"] == none["action"] and held["request"] == none["request"]
    assert held["at"]("still") != alone["at"]("again"), "nothing says what is opening"
    assert 0 <= held["end"] - held["marks"]["still"] - 3 <= 3, "the game didn't start when the other had gone"

    # B takes it back, and so does moving on. Another pick takes its place.
    back = go("back", LIST + "300 a\n700 b\n1500 p after\n100 G\n1500 .\n")
    assert not back["action"] and not back["request"]
    if look == "plain":
        assert back["at"]("after") == none["at"]("before")
    moved = go("moved", LIST + "300 a\n700 d\n500 G\n1500 .\n", watched=False)
    assert not moved["action"] and not moved["request"]
    other = go("other", LIST + "300 a\n700 d\n700 a\n1000 G\n2000 .\n", watched=False)
    assert other["action"] == none["action"] and other["request"] and other["request"] != none["request"]

    # Only "no such file" means that nothing closes.
    assert not go("unreadable", LIST + "300 a\n3000 .\n", closing="unreadable", watched=False)["action"]
    if look == "waxbill":
        # The last row of a long list is down where the toast is: it goes above that row.
        low = go("low", "600 .\n900 a\n900 a\n700 a\n600 u\n1200 p before\n300 a\n1200 p held\n100 b\n600 .\n", many=60)
        usual, above = box(held["at"]("still"), none["at"]("before")), box(low["at"]("held"), low["at"]("before"))
        assert above[3] <= usual[1] - 20 and above[3] - above[1] == usual[3] - usual[1], (usual, above)
    if look != "plain":
        return look

    # Settings > Applications has Downloads only while the runner lists a job, and the top bar a
    # mark only while one runs, filled by quarters.
    page = "600 .\n600 u\n600 l\n900 a\n" + "200 d\n" * 6 + "400 a\n600 p page\n"
    screens = {name: go(f"jobs-{name}", page, closing=None, jobs=said)["at"]("page") for name, said in (
        ("none", None), ("ready", "update\tready\t100\n"), ("waiting", "update\twaiting\t60\n"),
        ("early", "update\trunning\t10\n"), ("late", "update\trunning\t60\n"))}
    usual = screens["none"]
    assert screens["ready"] == usual, "a downloaded update left something on screen"
    x0, y0, x1, y1 = box(screens["waiting"], usual)
    assert 130 <= y0 and y1 <= 172 and x1 <= 560, (x0, y0, x1, y1)        # the second row alone
    bar = box(screens["early"], screens["waiting"])
    assert bar[3] <= 80 and bar[2] - bar[0] <= 16, bar                    # the mark alone
    fill = box(screens["late"], screens["early"])
    assert fill[0] >= bar[0] and fill[3] - fill[1] <= 4, (bar, fill)

    # The exit buttons pressed a second time are the game's: for two seconds they do nothing.
    fast = "100 .\n200 a\n200 a\n200 a\n"
    quiet = go("quiet", fast + "300 .\n300 .\n1500 .\n600 p after\n", whole=True)
    again = go("again", fast + "300 t\n300 s\n1500 .\n600 p after\n", whole=True)
    assert again["frames"] == quiet["frames"], "leaving a game twice opened a page of the menu"
    del again, quiet["frames"]
    later = go("later", fast + "300 .\n300 .\n1500 s\n600 p after\n")
    assert later["at"]("after") != quiet["at"]("after"), "Start stayed dead"
    usual = go("usual", fast + "300 .\n300 s\n1500 .\n600 p after\n", closing=None)
    assert usual["at"]("after") != quiet["at"]("after"), "Start does nothing without a closing game either"
    # The line for a choice comes after 0.3 s, not at once.
    soon = go("soon", "300 u\n50 a\n50 d\n50 a\n200 p early\n200 p said\n")
    assert soon["at"]("early") != soon["at"]("said"), "no line 0.3 s after the choice"
    # Restart waits too. Moving on and other choices leave it, B takes it back. Sleep never waits.
    off = go("restart", QUIT + "300 d\n300 a\n1500 p held\n100 G\n2000 .\n", watched=False)
    assert off["action"] and off["end"] - off["marks"]["held"] <= 8
    stays = go("restart-stays", QUIT + "300 d\n300 a\n500 d\n500 a\n500 G\n2000 .\n", watched=False)
    assert stays["action"] == off["action"]
    kept = go("restart-back", QUIT + "300 d\n300 a\n1000 b\n500 G\n1500 .\n", watched=False)
    assert not kept["action"]
    sleep = go("sleep", QUIT + "300 a\n1500 .\n", watched=False)
    assert sleep["action"] and sleep["end"] - sleep["marks"]["before"] <= 11

    # One that never goes: what waits is let out after 28 s, the supervisor asks once more. Nothing else is.
    for what, words, done in (("game", LIST + "300 a\n", none), ("restart", QUIT + "300 d\n300 a\n", off)):
        stuck = go(f"stuck-{what}", words + "100 p asked\n27500 p waits\n3000 .\n", watched=False)
        assert stuck["action"] == done["action"] and 0 < stuck["end"] - stuck["marks"]["waits"] <= 30, stuck
    assert not go("stuck", LIST + "60000 .\n", watched=False)["action"]

    # What another program says: once until the handheld is switched off, and not to a child.
    said = "600 .\n400 N notice 3000 box-art-finished\n1000 p first\n4000 p over\n"
    told = go("told", said + "100 N notice 3000 box-art-finished\n1000 p twice\n100 N notice 3000 no-such-word\n1000 p unknown\n",
              closing=None)
    assert told["at"]("first") != told["at"]("over") == told["at"]("twice") == told["at"]("unknown")
    # A save that isn't on the card is said each time, and behind a closed lid it waits for the lid.
    failed = "100 N warning 1000 save-not-on-card\n700 p {0}\n1200 p {0}-over\n"
    save = go("save", "600 .\n400 .\n" + failed.format("one") + failed.format("two"), closing=None)
    assert save["at"]("one") == save["at"]("two") != save["at"]("one-over") == save["at"]("two-over") == told["at"]("over")
    shut = go("shut", "600 .\n400 .\n100 N warning 1000 save-not-on-card\n1500 p dark\n100 W\n700 p light\n", closing=None, asleep=True)
    assert shut["at"]("dark") == save["at"]("one-over") and shut["at"]("light") == save["at"]("one")
    refuses = go("refuses", "600 .\n400 .\n100 N warning 1000 saves-may-be-lost\n700 p {0}\n1200 p {0}-over\n".format("card"), closing=None)
    assert save["at"]("one") != refuses["at"]("card") != refuses["at"]("card-over") == save["at"]("one-over")
    # Settings > System > Notifications, off: nothing is said, but for a save that isn't on the card.
    silent = go("silent", said, closing=None, notifications="off")
    assert silent["at"]("first") == silent["at"]("over") == told["at"]("over")
    still = go("still", "600 .\n400 .\n100 N warning 1000 save-not-on-card\n700 p one\n", closing=None, notifications="off")
    assert still["at"]("one") == save["at"]("one")
    # A notice doesn't push a warning out, it comes after it. The other way round it does.
    first = go("first", "600 .\n400 N warning 3000 wifi-disconnected\n700 p warning\n100 N notice 3000 update-available\n"
               "700 p still\n3500 p next\n4000 p over\n", closing=None)
    assert first["at"]("warning") == first["at"]("still") != first["at"]("next") != first["at"]("over")
    # While a game closes, and before applications are ready, it waits.
    waits = go("waits", "600 .\n100 N notice 3000 update-available\n1200 p closing\n3500 p quiet\n100 G\n1200 p said\n4000 p over\n")
    assert waits["at"]("closing") != waits["at"]("quiet") == waits["at"]("over") != waits["at"]("said") == first["at"]("next")
    early = go("early", "600 .\n100 N notice 3000 update-available\n4000 p before\n100 .\n", closing=None, ready=False)
    assert early["at"]("before") == told["at"]("over"), "a message during the start"
    return look


def sends(tmp):
    """bird-notice.h, as another program uses it: the file, and a word to the menu, also when there is no menu."""
    file, program = tmp/"menu-notice", tmp/"notice"
    (tmp/"notice.c").write_text('#include "bird-notice.h"\nint main(int n, char **a) { (void)n; return bird_notice(a[1], 3000, a[2]) != 0; }\n')
    subprocess.run(["clang", "-std=gnu11", "-Wall", "-Wextra", "-Werror", f'-DBIRD_NOTICE_FILE="{file}"', "-I", ROOT/"launcher",
                    "-o", program, tmp/"notice.c"], check=True)
    say = lambda *words: subprocess.run([program, *words]).returncode
    assert say("notice", "box-art-finished") == 0 and file.read_text() == "notice 3000 box-art-finished\n"
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as menu:
        menu.bind("\0bird-menu-level")
        menu.settimeout(5)
        assert say("warning", "wifi-disconnected") == 0 and menu.recv(64) == b"Notice"
    assert say("notice", "box-art-finished") == 0 and file.read_text() == "warning 3000 wifi-disconnected\n"
    assert say("notice", "x" * 80) != 0 and sorted(at.name for at in tmp.iterdir()) == ["menu-notice", "notice", "notice.c"]


with tempfile.TemporaryDirectory() as tmp:
    sends(Path(tmp))
with tempfile.TemporaryDirectory() as tmp:
    make_card(Path(tmp)/"card")
    done = [check(Path(tmp), look) for look in ("plain", "waxbill", "finch", "condor")]
print(f"closing game: PASS ({', '.join(done)})")
