#!/usr/bin/env python3
"""`bird-scope switch`, what Menu held and Select tapped starts, and the owner's
word that the game left behind ended well (docs/GAME_SWITCH.md). Uses real
cgroup2 groups, so it needs root on Linux with a writable cgroup2."""
import os
import shutil
import signal
import socket
import struct
import subprocess
from host_wait import process_read, process_wait, wait_until
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def skip(reason):
    print(f"SKIP: {reason}")
    sys.exit(77)


CGROUP = next((p for p in map(Path, ("/sys/fs/cgroup", "/sys/fs/cgroup/unified"))
               if (p / "cgroup.controllers").exists()), None)
if sys.platform != "linux" or os.getuid() or not CGROUP:
    skip("needs root on Linux and cgroup2")
SLICE = CGROUP / "system.slice"
MADE = not SLICE.exists()
try:
    SLICE.mkdir(exist_ok=True)
except OSError as error:
    skip(f"needs a writable cgroup2: {error}")
from systemd_fixture import systemd_flags  # noqa: E402

CC, CFLAGS, LIBS = systemd_flags()
BOOT = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
SYN, KEY = 0, 1
A, SELECT, START, MENU = 0x130, 0x13a, 0x13b, 0x13c

# The pad is a pipe. It can't say which buttons are down, so this does, and
# leaves a mark: from then on the program under test reads the presses.
PROBE = r'''
#include <stdarg.h>
#define main scope_main
#include "tools/system/bird-scope.c"
#undef main
int __real_ioctl(int, unsigned long, ...);
int __wrap_ioctl(int fd, unsigned long request, ...)
{
    va_list more;
    va_start(more, request);
    void *to = va_arg(more, void *);
    va_end(more);
    if (request == EVIOCSMASK) { /* as the kernel: whole longs only */
        if (((struct input_mask *)to)->codes_size % sizeof(long))
            creat(BIRD_RUN "/mask-refused", 0600);
        return 0;
    }
    if (_IOC_TYPE(request) != 'E')
        return __real_ioctl(fd, request, to);
    int held = open(BIRD_RUN "/held", O_RDONLY), done = creat(BIRD_RUN "/asked", 0600);
    (void)!read(held, to, _IOC_SIZE(request));
    close(held);
    close(done);
    return 0;
}
int main(int argc, char **argv)
{
    if (argc == 4 && !strcmp(argv[1], "confirm")) {
        confirm_switch(argv[2], *argv[3] == '1');
        return 0;
    }
    return scope_main(argc, argv);
}
'''

with tempfile.TemporaryDirectory() as name:
    tmp = Path(name)
    run, data, roms = tmp / "run", tmp / "data", tmp / "roms"
    state = data / "Bird/state"
    for path in (run, state, data / "Bird/log", roms / "GB", roms / "SFC", roms / "ports", roms / "odd"):
        path.mkdir(parents=True)
    log = data / "Bird/log/content-exit-latest.log"
    (tmp / "init.sock").touch()
    (tmp / "governor").write_text("ondemand\n")
    (tmp / "script").write_text("#!/bin/sh\nexit 7\n")
    (tmp / "content-tuples.h").write_text(
        '{"GB", "gb", "gambatte", "retroarch", "gambatte_p2", "gambatte_p2_s1"},\n'
        '{"SFC", "snes", "snes9x", "retroarch", "snes9x", "snes9x"},\n'
        '{"Ports", "ports", "-", "bash", "-", "-"},\n')
    (tmp / "probe.c").write_text(PROBE)
    client = tmp / "bird-scope"
    subprocess.run([CC, *CFLAGS, "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-format-truncation",
                    f'-DBIRD_RUN="{run}"', f'-DDATA="{data}"', f'-DROMS="{roms}/"',
                    f'-DBIRD_INIT_SOCKET="{tmp}/init.sock"', f'-DCGROUP_SLICE="{SLICE}/"',
                    f'-DGOVERNOR="{tmp}/governor"', f'-DEXIT_SCRIPT="{tmp}/script"', f'-DSWITCH_PAD="{tmp}/pad"', "-DSWITCH_SECONDS=2",
                    f'-DSWITCH_VIEW="{tmp}/view"',
                    "-Wl,--wrap=ioctl", f"-I{tmp}", f"-I{ROOT}", "-o", client, tmp / "probe.c", *LIBS], check=True)
    (tmp / "view").symlink_to("/proc/self/ns/mnt")
    os.mkfifo(tmp / "pad")
    pad = os.open(tmp / "pad", os.O_RDWR | os.O_NONBLOCK)

    gb, sfc, port = (roms / x for x in ("GB/Bird Quest (USA).gb", "SFC/Pok\u00e9 \u00d1and\u00fa \u65e5.sfc", "ports/Tower.sh"))
    odd = roms / "odd/What.xyz"
    for path in (gb, sfc, port, odd):
        path.write_text("game")
    recent = state / "recent.txt"
    BASE = f"{odd}\n{port}\n{roms}/GB/Gone.gb\n{gb}\n{sfc}\n\n/storage/media/song.mp3\n{gb}\n"
    requests = {
        sfc: f"1\nsnes9x\nPOKE NANDU \n{sfc}\n",
        port: f"3\n-\nTOWER\n{port}\n",
    }

    kiosk = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    kiosk.bind("\0bird-kiosk-osd")
    kiosk.setblocking(False)
    retroarch = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    retroarch.bind(("127.0.0.1", 55355))
    retroarch.setblocking(False)

    def said():
        got = []
        for s in (kiosk, retroarch):
            while True:
                try:
                    got.append(s.recv(256).decode("ascii"))
                except BlockingIOError:
                    break
        return got

    token = f"{BOOT[:8]}-{os.getpid()}-1"
    unit = f"bird-content-{BOOT[:8]}-{os.getpid()}-12345.scope"
    group, record = SLICE / unit, run / "content-session.pid"
    lease, wanted, following = run / f"content-runner-{token}.state", run / "switch-wanted", run / "switch-next"

    def bits(*keys):
        value = bytearray(96)
        for key in keys:
            value[key // 8] |= 1 << key % 8
        return bytes(value)

    def press(*events):
        """The presses in this order. A number alone is a tap or a pause."""
        for event in events:
            if isinstance(event, float):
                time.sleep(event)
                continue
            kind, code, value = event if len(event) == 3 else (KEY, *event)
            os.write(pad, struct.pack("qqHHi", 0, 0, kind, code, value))

    def chord(events, held=(MENU, SELECT), text=BASE, on_term="exit 0", version=3, before=lambda: None, target="retroarch", argv=("switch",)):
        """A game is on; Menu is held and Select tapped; then these presses."""
        for path in (log, wanted, following, run / "asked"):
            path.unlink(missing_ok=True)
        while True:  # what an earlier try left unread
            try:
                os.read(pad, 4096)
            except BlockingIOError:
                break
        said()
        recent.write_text(text)
        (run / "held").write_bytes(bits(*held))
        (run / "osd-target").write_text(target + "\n")
        lease.write_text(f"version={version}\nsession_token={token}\n")
        ready = tmp / "ready"
        ready.unlink(missing_ok=True)
        group.mkdir()
        game = subprocess.Popen(["/bin/sh", "-c", f"trap '{on_term}' TERM; echo >{ready}; while :; do {pause} .02; done"])
        completed = False
        try:
            (group / "cgroup.procs").write_text(str(game.pid))
            wait_until(ready.exists, "game-switch ready marker", 20, interval=.005)
            inode = f"{group.stat().st_ino:016x}" * 2
            record.write_text(f"version=2\nboundary=systemd-scope\nstate=active\nsession_token={token}\n"
                              f"boot_id={BOOT}\nunit={unit}\ninvocation_id={inode}\ncontrol_group=/system.slice/{unit}\n")
            before()
            with open(tmp / "printed", "w") as out:
                client_run = subprocess.Popen([client, *argv], stdout=out)
            for _ in range(200):
                if (run / "asked").exists() or client_run.poll() is not None:
                    break
                time.sleep(.005)
            if client_run.poll() is None:
                press(*events)
            code = process_wait(client_run, "game-switch control command exit", 20)
            ended = game.poll() is not None
            completed = True
        finally:
            if game.poll() is None:
                game.send_signal(signal.SIGKILL)
            process_wait(game, "game-switch fixture exit")
            for _ in range(100):
                try:
                    group.rmdir()
                    break
                except OSError:
                    time.sleep(.01)
            record.unlink(missing_ok=not completed)
            lease.unlink(missing_ok=not completed)
        choice = wanted.read_text() if wanted.exists() else None
        if choice is not None:
            assert choice.startswith(inode + "\n"), choice
            choice = choice[33:]
        return code, ended, choice, said()

    def printed():
        return (tmp / "printed").read_text()

    # On the handheld every small command is one program, coreutils, and no game (bird-ask.h).
    # Where sleep is a program of its own it is now and then taken for one, and never leaves.
    pause = Path(shutil.which("sleep")).resolve()
    pause = "sleep" if pause.name in ("coreutils", "busybox") else shutil.copy(pause, tmp / "coreutils")

    TAP = ((SELECT, 0), (SELECT, 1))
    GO = (MENU, 0)
    try:
        def asked(*args, **change):
            """`chord` for another of the program's words, with the same game on."""
            (run / "game-switch").touch()
            return chord([], argv=args, **change)

        # The switcher's list: what the chord would walk, newest first.
        code, ended, choice, names = asked("switch-list")
        assert (code, ended, choice, names) == (0, False, None, []), (code, names)
        front, listed = printed().split("\n", 1)
        assert len(front) == 32 and listed == f"POKE NANDU \t{sfc}\nTOWER\t{port}\n", printed()
        for what, change in {"kids": {"before": lambda: (state / "lock").write_text("kids")},
                             "an app is open": {"before": (run / "app-open").touch},
                             "no trial file": {"before": (run / "game-switch").unlink}}.items():
            assert asked("switch-list", **change)[0] == 1 and printed() == "", what
            (state / "lock").unlink(missing_ok=True)
            (run / "app-open").unlink(missing_ok=True)

        # What the switcher chose is asked for without a press, once.
        pick = run / "switch-pick"

        def chose(path, age=0.0, over=None):
            """As the menu leaves it, over the game that `chord` is about to start."""
            def write():
                now = time.clock_gettime(time.CLOCK_BOOTTIME) - age
                pick.write_text(f"{over or f'{group.stat().st_ino:016x}' * 2}\n{int(now * 1000)}\n{path}\n")
            return write

        code, ended, choice, names = chord([], before=chose(port))
        assert (code, ended, choice, names) == (0, True, requests[port], []) and not pick.exists(), (code, choice)
        # Not the running game, not one that is no choice, and not past a refusal.
        for path, change in ((gb, {}), (odd, {}), ("/etc/passwd", {}), (port, {"version": 2})):
            code, ended, choice, names = chord([], before=chose(path), **change)
            assert (code, ended, choice, names) == (1, False, None, []) and not pick.exists(), (path, code)
        # The choice made over this game, come too late: the keys behind it are the
        # menu's, so they switch to nothing.
        code, ended, choice, names = chord([GO], before=chose(port, age=3))
        assert (code, ended, choice, names) == (1, False, None, []) and not pick.exists(), (code, choice)
        # One that was left behind, over another game or from the future,
        # changes nothing about an ordinary chord, and is gone.
        for what, left in (("another game", chose(port, over="b" * 32)), ("another, old", chose(port, age=3, over="b" * 32)),
                           ("from the future", chose(port, age=-60)), ("cut short", lambda: pick.write_text("a\n"))):
            code, ended, choice, names = chord([GO], before=left)
            assert (code, ended, choice) == (0, True, requests[sfc]) and not pick.exists(), (what, code, choice)
        # Gone also when the program can't get as far as choosing.
        code, ended, choice, names = chord([GO], before=lambda: (chose(port)(), (tmp / "pad").rename(tmp / "no-pad")))
        assert (code, ended, choice) == (1, False, None) and not pick.exists(), (code, choice)
        (tmp / "no-pad").rename(tmp / "pad")

        # Reading ahead: only games, and it says nothing.
        assert subprocess.run([client, "switch-warm", sfc]).returncode == 0
        assert subprocess.run([client, "switch-warm", "/etc/passwd"]).returncode == 1
        assert subprocess.run([client, "switch-warm", f"{roms}/../etc/passwd"]).returncode == 1

        # Tap, let go: the game before this one. Its name is plain capitals.
        code, ended, choice, names = chord([(SELECT, 0), GO])
        assert (code, ended, choice) == (0, True, requests[sfc]), (code, ended, choice)
        assert names == ["SHOW_MSG NEXT: POKE NANDU"], names
        assert "state=empty" in log.read_text() and (tmp / "governor").read_text().startswith("performance")

        # Both buttons were up again before the program could look.
        assert chord([], held=())[:3] == (0, True, requests[sfc])

        # Another tap goes further back. What is no game, is gone or has nothing
        # here that plays it is passed over, and the round ends where it began.
        code, ended, choice, names = chord([*TAP, (SELECT, 0), GO], target="kiosk")
        assert (code, ended, choice) == (0, True, requests[port]), (code, ended, choice)
        assert names == ["NEXT POKE NANDU\n", "NEXT TOWER\n"], names
        code, ended, choice, names = chord([*TAP, *TAP, GO], target="kiosk")
        assert (code, ended, choice) == (0, False, None)
        assert names == ["NEXT POKE NANDU\n", "NEXT TOWER\n", "STAY BIRD QUEST\n"], names
        assert chord([*TAP, *TAP, *TAP, GO])[:3] == (0, True, requests[sfc])

        # B, Start or lost events leave the game alone, and the text says so.
        for stop in ((A, 1), (START, 1), (SYN, 3, 0)):
            code, ended, choice, names = chord([*TAP, stop, GO])
            assert (code, ended, choice) == (0, False, None) and names[-1] == "SHOW_MSG STAY: BIRD QUEST", (stop, names)
        # A button held in play, or its release, says nothing.
        assert chord([(A, 0), (A, 2), GO])[:3] == (0, True, requests[sfc])

        # A choice of one game is still the last one. A hidden list has none.
        for limit, answer in (("1\n", requests[sfc]), ("9\n", requests[sfc]), ("0\n", None), ("x\n", requests[sfc])):
            (state / "recent-games").write_text(limit)
            code, ended, choice, names = chord([GO])
            assert (choice, ended) == (answer, bool(answer)), (limit, choice)
            assert code == (0 if answer else 1) and bool(names) == bool(answer)
        (state / "recent-games").unlink()
        # Neither do kids, or a lock that nobody can read.
        for lock, answer in (("kiosk", requests[sfc]), ("kids", None), ("", None), ("kids and more", None)):
            (state / "lock").write_text(lock)
            assert chord([GO])[1:3] == (bool(answer), answer), lock
        (state / "lock").unlink()

        # Whatever leaves a doubt about where we are: nothing happens.
        for what, change in {
            "Start is down too": {"held": (MENU, SELECT, START)},
            "a song came last": {"text": BASE + "/storage/media/song.mp3\n"},
            "nothing else was played": {"text": f"{gb}\n{gb}\n"},
            "no list": {"text": ""},
            "damaged list": {"text": BASE + "\0"},
            "run by the script": {"version": 2},
            "an app is open": {"before": (run / "app-open").touch},
            "the other trial is on": {"before": (run / "quick-close").touch},
            "still starting": {"before": lambda: record.write_text(record.read_text().replace("=active", "=starting"))},
        }.items():
            code, ended, choice, names = chord([GO], **change)
            assert (code, ended, choice, names) == (1, False, None, []), (what, code, ended, choice, names)
            for path in ("app-open", "quick-close"):
                (run / path).unlink(missing_ok=True)

        # A second card that was mounted after the button program began: seen
        # through PID 1's mounts, as the next game and as the running one.
        inserted = roms / "SFC/.sd2"
        inserted.mkdir()
        later = inserted / "Later.sfc"
        assert chord([GO], text=f"{sfc}\n{later}\n{gb}\n")[2] == requests[sfc]
        first = subprocess.Popen(["unshare", "-m", "--propagation", "private", "sh", "-c",
                                  'mount -t tmpfs card "$1" && echo game >"$1/Later.sfc" && echo mounted && exec sleep 60',
                                  "sh", str(inserted)], stdout=subprocess.PIPE)
        try:
            assert process_read(first, first.stdout.readline, "inserted mount marker") == b"mounted\n" and not later.exists()
            (tmp / "view").unlink()
            (tmp / "view").symlink_to(f"/proc/{first.pid}/ns/mnt")
            assert chord([GO], text=f"{sfc}\n{later}\n{gb}\n")[2] == f"1\nsnes9x\nLATER\n{later}\n"
            assert chord([GO], text=f"{gb}\n{sfc}\n{later}\n")[2] == requests[sfc]
        finally:
            first.kill()
            process_wait(first, "inserted mount holder exit")
            first.stdout.close()
            (tmp / "view").unlink()
            (tmp / "view").symlink_to("/proc/self/ns/mnt")

        # A list longer than what the menu reads begins in the middle of a line.
        assert chord([GO], text=f"{port}\n" * 400 + f"{sfc}\n{gb}\n")[2] == requests[sfc]

        # A second one has nothing to do while the first is choosing.
        two = []

        def second():
            two.append(subprocess.run([client, "switch"], timeout=9).returncode)
        thread = threading.Timer(.2, second)
        thread.start()
        assert chord([.5, GO])[:3] == (0, True, requests[sfc]) and two == [1]

        # Nobody lets go: the time runs out and the game stays.
        begin = time.monotonic()
        code, ended, choice, names = chord([])
        assert (code, ended, choice) == (0, False, None) and 1.9 < time.monotonic() - begin < 9

        # The owner's word. Only the game that was left, only after a good end,
        # and only with its progress on the card or whole in its claim.
        me = "a" * 32
        claim = run / f"unsaved-{me}"
        for what, first, invocation, ended, kept, answer in (
                ("on the card", me, me, 1, None, True), ("whole", me, me, 1, ("job",), True),
                ("cut short", me, me, 1, (), False), ("failed", me, me, 1, ("failed",), False),
                ("ended badly", me, me, 0, ("job",), False), ("another game", "b" * 32, me, 1, None, False),
                ("no name", me, "", 1, None, False)):
            following.unlink(missing_ok=True)
            wanted.write_text(f"{first}\n{requests[sfc]}")
            if kept is not None:
                claim.mkdir()
                for file in kept:
                    (claim / file).touch()
            subprocess.run([client, "confirm", invocation, str(ended)], check=True, stdout=subprocess.DEVNULL)
            assert not wanted.exists() and following.exists() == answer, what
            assert not answer or following.read_text() == requests[sfc], what
            if kept is not None:
                for file in kept:
                    (claim / file).unlink()
                claim.rmdir()
        following.unlink(missing_ok=True)
        wanted.write_text(me)  # cut short
        subprocess.run([client, "confirm", me, "1"], check=True, stdout=subprocess.DEVNULL)
        assert not following.exists() and not wanted.exists()
        assert not (run / "mask-refused").exists(), "every stick movement would wake it"
    finally:
        if group.exists():
            subprocess.run(["sh", "-c", f'kill -9 $(cat "{group}/cgroup.procs"); sleep .1; rmdir "{group}"'], check=False)
        if MADE:
            SLICE.rmdir()
print("game switch tests: PASS")
