#!/usr/bin/env python3
"""`bird-scope exit`, what Select+Start starts: the game on record gets TERM and
is waited for without a shell. Whatever is in doubt goes to the script. Uses
real cgroup2 groups, so it needs root on Linux with a writable cgroup2."""
import os
import re
import signal
import subprocess
from host_wait import process_wait, wait_until
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def skip(reason):
    print(f"SKIP: {reason}")
    sys.exit(77)


# bird-scope looks for a frozen game at these two places only.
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

with tempfile.TemporaryDirectory() as name:
    tmp = Path(name)
    run, data, asked = tmp / "run", tmp / "data", tmp / "script-asked"
    run.mkdir()
    log = data / "Bird/log/content-exit-latest.log"
    log.parent.mkdir(parents=True)
    (tmp / "init.sock").touch()
    (tmp / "governor").write_text("ondemand\n")
    script = tmp / "script"
    script.write_text(f'#!/bin/sh\necho asked >>{asked}\nexit 7\n')
    script.chmod(0o755)
    (tmp / "content-tuples.h").write_text(
        '{"GB", "gb", "gambatte", "retroarch", "gambatte_p2", "gambatte_p2_s1"},\n')
    client = tmp / "bird-scope"
    subprocess.run([CC, *CFLAGS, "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-format-truncation",
                    f'-DBIRD_RUN="{run}"', f'-DDATA="{data}"', f'-DBIRD_INIT_SOCKET="{tmp}/init.sock"',
                    f'-DCGROUP_SLICE="{SLICE}/"', f'-DGOVERNOR="{tmp}/governor"', f'-DEXIT_SCRIPT="{script}"',
                    f'-DSAVE_VOLUMES="{tmp}/run"',
                    f"-I{tmp}", "-o", client, ROOT / "tools/system/bird-scope.c", *LIBS], check=True)
    record = run / "content-session.pid"
    unit = f"bird-content-{BOOT[:8]}-{os.getpid()}-12345.scope"
    group = SLICE / unit

    def chord(on_term, change=lambda text: text, owner=True):
        """Start a game that runs on_term at TERM, press the chord."""
        asked.unlink(missing_ok=True)
        log.unlink(missing_ok=True)
        (tmp / "governor").write_text("ondemand\n")
        group.mkdir()
        ready = tmp / "ready"
        ready.unlink(missing_ok=True)
        game = subprocess.Popen(["/bin/sh", "-c", f"trap '{on_term}' TERM; echo >{ready}; "
                                 "while :; do sleep .02; done"])
        (group / "cgroup.procs").write_text(str(game.pid))
        try:
            wait_until(ready.exists, "exit-chord game ready marker", 20, interval=.005)
        except AssertionError:
            if game.poll() is None:
                game.kill()
            process_wait(game, "unready exit-chord game exit")
            raise
        inode = f"{group.stat().st_ino:016x}"
        record.write_text(change(
            f"version=2\nboundary=systemd-scope\nstate=active\nsession_token={BOOT[:8]}-{os.getpid()}-1\n"
            f"boot_id={BOOT}\nunit={unit}\ninvocation_id={inode * 2}\ncontrol_group=/system.slice/{unit}\n"))

        finish_errors = []

        def finish():  # as bird-scope run: collect the game, drop its record
            try:
                process_wait(game, "exit-chord owner waiting for game", 30)
                time.sleep(.03)
                record.unlink()
            except Exception as error:
                finish_errors.append(error)
        owner_thread = threading.Thread(target=finish) if owner else None
        if owner_thread:
            owner_thread.start()
        start = time.monotonic()
        result = subprocess.run([client, "exit"], timeout=20, stdout=subprocess.PIPE, text=True)
        took = time.monotonic() - start
        assert not result.stdout, result.stdout
        alive = game.poll() is None and not owner
        if game.poll() is None:
            game.send_signal(signal.SIGKILL)
        process_wait(game, "exit-chord game exit")
        if owner_thread:
            owner_thread.join(timeout=5)
            assert not owner_thread.is_alive(), "timed out waiting for exit-chord owner thread"
            if finish_errors:
                raise finish_errors[0]
        for _ in range(100):
            if not group.exists():
                break
            try:
                group.rmdir()
            except OSError:
                time.sleep(.01)
        return result.returncode, took, alive

    try:
        code, took, _ = chord("exit 0")
        text = log.read_text()
        assert (code, asked.exists(), record.exists()) == (0, False, False), (code, text)
        assert text.startswith("Bird foreground exit request uptime=") and "action=term" in text
        assert text.endswith("state=empty\n") and "action=kill" not in text and took < 2
        assert (tmp / "governor").read_text().startswith("performance\n")

        # One that ignores TERM is killed, no sooner than after four seconds.
        code, took, _ = chord("")
        assert code == 0 and took >= 4 and "action=kill" in log.read_text(), (code, took)
        assert not asked.exists()

        # The owner is dead: the game still ends, its record is the script's.
        code, _, alive = chord("exit 0", owner=False)
        assert code == 7 and not alive and asked.read_text() == "asked\n" and record.exists()
        record.unlink()

        # Nothing here names one running game for certain: no signal from us.
        for what, change in {
            "still starting": lambda t: t.replace("state=active", "state=starting"),
            "another boot": lambda t: t.replace(BOOT, "9" * 8 + BOOT[8:]),
            "another group": lambda t: t.replace("/system.slice/", "/other.slice/"),
            "torn": lambda t: t[:-1],
            "empty": lambda t: "",
        }.items():
            code, _, alive = chord("exit 0", change, owner=False)
            assert code == 7 and alive and asked.read_text() == "asked\n" and not log.exists(), (what, code, alive)
            assert (tmp / "governor").read_text() == "ondemand\n", what
            record.unlink()
        # A record of an earlier run under the same name: gone already, no signal.
        code, _, alive = chord("exit 0", owner=False, change=lambda t: re.sub(
            "(?<=invocation_id=).*", ("0" * 15 + "1") * 2, t))
        assert alive and "action=term" not in log.read_text(), code
        record.unlink()
        # The game's owner died. Its game is ended, on record or not, and with it goes
        # the folder RetroArch could not give back, unless something is in it.
        for recorded in (True, False):
            for left in (False, True):
                group.mkdir()
                game = subprocess.Popen(["/bin/sh", "-c", "while :; do sleep .02; done"])
                (group / "cgroup.procs").write_text(str(game.pid))
                inode = f"{group.stat().st_ino:016x}"
                token = f"{BOOT[:8]}-{os.getpid()}-1"
                if recorded:
                    record.write_text(
                        f"version=2\nboundary=systemd-scope\nstate=active\nsession_token={token}\nboot_id={BOOT}\n"
                        f"unit={unit}\ninvocation_id={inode * 2}\ncontrol_group=/system.slice/{unit}\n")
                lease = run / f"content-runner-{token}.state"
                lease.write_text(f"version=3\nsession_token={token}\n")
                claim = run / f"unsaved-{inode * 2}"
                claim.mkdir()
                if left:
                    (claim / "0.data").write_text("state")
                recovering = subprocess.Popen([client, "recover"], stdout=subprocess.DEVNULL)
                game.wait(10)
                recovering.wait(10)
                assert not lease.exists() and not record.exists() and not group.exists(), (recorded, left)
                assert claim.exists() == left, (recorded, left)
                if left:
                    (claim / "0.data").unlink()
                    claim.rmdir()
        # No game at all.
        assert subprocess.run([client, "exit"], timeout=20).returncode == 7
    finally:
        if group.exists():
            subprocess.run(["sh", "-c", f'kill -9 $(cat "{group}/cgroup.procs"); sleep .1; rmdir "{group}"'], check=False)
        # What recovered the game also syncs the card, a second later.
        saves = SLICE / "bird-save.scope"
        for _ in range(500):
            if not MADE or not saves.exists():
                break
            try:
                saves.rmdir()
            except OSError:
                time.sleep(.02)
        if MADE:
            SLICE.rmdir()
print("exit chord tests: PASS")
