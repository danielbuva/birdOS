"""Leave a real game while the card is stuck, then restart the menu's service.

Real bird-scope, RetroArch and writer under bird-init, in the disposable guest."""
import fcntl
import os
import runpy
import shutil
import subprocess
import sys
import time
from pathlib import Path

RUN = Path("/run/bird")
MENU = "bird-check-menu"
GAME = Path("/storage/roms/GB/Behind menu.gb")
WORK = RUN / "check-menu"
REQUEST = RUN / "bird-launch-request"
RECORD = RUN / "content-session.pid"
CONFIG = Path("/storage/.config/retroarch/retroarch.cfg")
LATEST = Path("/storage/bird-data/Bird/log/stock-root-content-latest.log")
SAVES = Path("/sys/fs/cgroup/system.slice/bird-save.scope")
FREEZE, THAW = 0xC0045877, 0xC0045878
# What the supervisor does: finish for a dead owner, show the menu, run a game.
SERVICE = """#!/bin/bash
@CLIENT@ recover
while :; do
    echo up >>/run/bird/check-menu/menu
    until [ -e /run/bird/check-menu/go ]; do sleep .02; done
    rm /run/bird/check-menu/go
    @CLIENT@ run /run/bird/bird-launch-request >>/run/bird/check-menu/log 2>&1
    echo $? >>/run/bird/check-menu/results
done
"""


def until(condition, what, limit=20):
    end = time.monotonic() + limit
    while not condition():
        if time.monotonic() > end:
            log = WORK / "log"
            raise AssertionError((what, lines("results"), log.exists() and log.read_text()[-2500:],
                                  LATEST.exists() and LATEST.read_text()[-3500:], sorted(map(str, RUN.iterdir()))))
        time.sleep(.01)


def lines(name):
    path = WORK / name
    return path.read_text().split() if path.exists() else []


def claims():
    return list(RUN.glob("unsaved-*"))


def writers():
    found = []
    for path in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            if b"--bird-write-save" in path.read_bytes():
                found.append(int(path.parent.name))
        except OSError:
            pass
    return found


def born(pid):
    return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]


def main(client, helper):
    fixture = next(x for x in ("check-cartridge.py", "check-saves.py") if Path(__file__).with_name(x).exists())
    cartridge = runpy.run_path(str(Path(__file__).with_name(fixture)), run_name="x")["cartridge"]
    runpy.run_path(str(Path(__file__).with_name("check-run.py")), run_name="x")["prepare"]()
    WORK.mkdir()
    GAME.parent.mkdir(parents=True, exist_ok=True)
    GAME.write_bytes(cartridge())
    original = CONFIG.read_bytes()
    keys = dict(video_driver="null", audio_driver="null", input_driver="null", input_joypad_driver="null")
    text = "\n".join(x for x in original.decode().splitlines() if x.split(" ")[0] not in keys)
    CONFIG.write_text(text + "\n" + "".join(f'{k} = "{v}"\n' for k, v in keys.items()))
    # RetroArch asks for full speed first. A guest has no CPU clock.
    clock = Path("/sys/devices/system/cpu/cpufreq")
    subprocess.run(["mount", "-t", "tmpfs", "tmpfs", clock], check=True)
    (clock / "policy0").mkdir()
    (clock / "policy0/scaling_governor").touch()
    # A card of its own for the states, so that only it can be stuck.
    card, states = WORK / "card", Path("/storage/bird-data/States")
    states.mkdir(parents=True, exist_ok=True)
    with card.open("wb") as f:
        f.truncate(32 << 20)
    subprocess.run(["mkfs.ext4", "-q", card], check=True)
    subprocess.run(["mount", "-o", "loop", card, states], check=True)
    service = WORK / "service"
    service.write_text(SERVICE.replace("@CLIENT@", client))
    service.chmod(0o755)
    frozen = os.open(states, os.O_RDONLY)
    stuck = False

    def play(hold=False):
        """Start the game, let it run, leave it as the exit button does."""
        nonlocal stuck
        LATEST.unlink(missing_ok=True)
        results = len(lines("results"))
        REQUEST.write_text(f"1\ngambatte_libretro.so\nTest\n{GAME}\n")
        (WORK / "go").touch()
        until(lambda: RECORD.exists() and "state=active" in RECORD.read_text(), "game did not start")
        time.sleep(3)
        if hold:
            fcntl.ioctl(frozen, FREEZE, 0)
            stuck = True
        begin = time.monotonic()
        assert subprocess.run(["/bin/sh", helper], timeout=20).returncode == 0
        until(lambda: len(lines("results")) > results, "menu did not return")
        assert lines("results")[-1] == "0", LATEST.read_text()[-3000:]
        return time.monotonic() - begin, LATEST.read_text()

    def state():
        found = list(states.rglob("*.state.auto"))
        assert len(found) < 2
        return found[0].read_bytes() if found else None

    try:
        subprocess.run(["systemd-run", "--no-block", f"--unit={MENU}", service], check=True)
        until(lambda: lines("menu"), "no menu")
        _, log = play()
        assert "Resume applied" not in log
        until(lambda: not claims(), "first save did not land")
        first = state()
        assert first

        # The card stops taking writes just before the exit.
        took, log = play(hold=True)
        assert "Resume applied" in log, log[-3000:]
        [claim] = claims()
        waiting = (claim / "0.data").read_bytes()
        until(writers, "no writer")
        [writer] = writers()
        same = born(writer)
        group = Path(f"/proc/{writer}/cgroup").read_text()
        assert "bird-save.scope" in group and MENU not in group, group
        # It waits in its first change to the card. Stop it right after that
        # change, so that the card works again for the next game.
        until(lambda: "\nState:\tD" in Path(f"/proc/{writer}/status").read_text(), "writer never met the card")
        (SAVES / "cgroup.freeze").write_text("1")
        fcntl.ioctl(frozen, THAW, 0)
        stuck = False
        until(lambda: "frozen 1" in (SAVES / "cgroup.events").read_text(), "writer still runs")
        menus = len(lines("menu"))
        subprocess.run(["systemctl", "restart", MENU + ".service"], check=True, timeout=20)
        until(lambda: len(lines("menu")) > menus, "menu did not come back")
        assert writers() == [writer] and born(writer) == same and (claim / "job").exists()

        # The next game starts from the state still in RAM.
        _, log = play()
        assert "Resume applied" in log, log[-3000:]
        assert writers() == [writer] and born(writer) == same
        assert len(claims()) == 2
        [second] = [x for x in claims() if x != claim]
        last = (second / "0.data").read_bytes()
        assert last != waiting and state() == first

        (SAVES / "cgroup.freeze").write_text("0")
        until(lambda: not claims() and not writers(), "saves did not land")
        assert not list(RUN.glob("done-*")) and not list(RUN.glob("saving-*"))
        landed = state()
        assert landed != first
        assert not [x for x in states.rglob("*") if x.name.startswith(".bird-save")]
        _, log = play()
        assert "Resume applied" in log
        until(lambda: not claims(), "last save did not land")
        # A restart asked for with the game open, and a second TERM right
        # behind the supervisor's own, as PID 1 or the owner would send.
        stub = WORK / "stub"
        stub.mkdir()
        (stub / "systemctl").write_text('#!/bin/sh\ncase "$*" in *reboot.target*) echo "$*" >>' + str(WORK / "rebooted")
                                        + '; exit 0 ;; esac\nexec /usr/bin/systemctl "$@"\n')
        (stub / "systemctl").chmod(0o755)
        (WORK / "ordered").touch()
        env = dict(os.environ, PATH=f"{stub}:{os.environ['PATH']}", BIRD_ORDERED_SHUTDOWN_FLAG=str(WORK / "ordered"))
        exits = Path("/storage/bird-data/Bird/log/content-exit-latest.log")
        for delay in (0, .05, .5):
            before, results = state(), len(lines("results"))
            exits.unlink(missing_ok=True)
            LATEST.unlink(missing_ok=True)
            REQUEST.write_text(f"1\ngambatte_libretro.so\nTest\n{GAME}\n")
            (WORK / "go").touch()
            until(lambda: RECORD.exists() and "state=active" in RECORD.read_text(), "game did not start")
            time.sleep(3)
            unit = [x for x in RECORD.read_text().split() if x.startswith("unit=")][0][5:]
            members = Path("/sys/fs/cgroup/system.slice") / unit / "cgroup.procs"
            def games():
                found = []
                try:
                    pids = members.read_text().split()
                except OSError:    # the game's scope ended, also between opening and reading
                    pids = []
                for pid in pids:
                    try:
                        if b"retroarch" in Path(f"/proc/{pid}/cmdline").read_bytes():
                            found.append(int(pid))
                    except OSError:
                        pass
                return found
            assert games(), (unit, members.exists())
            asked = time.monotonic()
            ask = subprocess.Popen(["/bin/bash", str(Path(helper).with_name("check-supervisor.sh")), "--request-reboot"],
                                   env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            until(lambda: exits.exists() or ask.poll() is not None, "the request never reached the game")
            assert exits.exists(), (ask.returncode, ask.stdout.read().decode(errors="replace")[-3000:])
            time.sleep(delay)
            again = 0
            for pid in games():
                try:
                    os.kill(pid, 15)
                    again += 1
                except OSError:
                    pass
            while games():
                time.sleep(.005)
            gone = time.monotonic() - asked
            said = ask.communicate(timeout=40)[0].decode(errors="replace")
            assert ask.returncode == 0 and (WORK / "rebooted").exists(), (ask.returncode, said, exits.read_text())
            assert "refused" not in said, said
            (WORK / "rebooted").unlink()
            until(lambda: len(lines("results")) > results, "menu did not return")
            until(lambda: not claims() and not writers(), "save did not land")
            assert state() and state() != before
            assert not [x for x in states.rglob("*") if x.name.startswith(".bird-save")]
            assert not list(RUN.glob("done-*")) and not list(RUN.glob("saving-*"))
            left = LATEST.read_text()
            _, log = play()
            assert "Resume applied" in log, log[-3000:]
            until(lambda: not claims(), "save after a restart request did not land")
            print(f"PASS restart request with the game open, second TERM after {delay} s reached {again} "
                  f"process(es), game gone {gone:.2f} s after the request, game result {lines('results')[-2]}, {' '.join(x for x in said.split(chr(10)) if 'closed the open game' in x)}",
                  flush=True)
        print(f"PASS real exit with a stuck card in {took:.2f} s, menu service restarted, resume from RAM, both saves landed",
              flush=True)
    finally:
        if stuck:
            fcntl.ioctl(frozen, THAW, 0)
        os.close(frozen)
        if SAVES.exists():
            (SAVES / "cgroup.freeze").write_text("0")
        subprocess.run(["systemctl", "stop", MENU + ".service"], timeout=20)
        subprocess.run(["umount", states])
        subprocess.run(["umount", clock])
        CONFIG.write_bytes(original)
        GAME.unlink()
        shutil.rmtree(WORK)


if __name__ == "__main__":
    if len(sys.argv) != 3 or not __debug__ or os.geteuid() or RECORD.exists() or claims() \
            or not (RUN / "init.sock").exists() or not Path("/flash/bird/check").is_file():
        raise SystemExit("use the disposable guest with bird-init and no active content")
    main(*sys.argv[1:])
