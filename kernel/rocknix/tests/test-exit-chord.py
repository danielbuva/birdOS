#!/usr/bin/env python3
"""`bird-scope exit`, what Select+Start starts: the game on record gets TERM and
is waited for without a shell. Whatever is in doubt goes to the script. Uses
real cgroup2 groups, so it needs root on Linux with a writable cgroup2."""
import os
import re
import shutil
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

    # What a port's own program does when it is asked: it says so, which needs its
    # log's reader, then takes its time to save.
    (tmp / "game.c").write_text("""
#define _DEFAULT_SOURCE
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
static volatile sig_atomic_t asked;
static void ask(int s) { asked = s; }
int main(int argc, char **argv)
{
    if (strstr(argv[0], "gptokeyb")) for (;;) pause();
    int seconds = atoi(argv[2]), again = argc > 3 && !strcmp(argv[3], "again"), loops = argc > 3 && !strcmp(argv[3], "hangs");
    int waits = argc > 3 && !strcmp(argv[3], "waits");
    static char block[4096];
    signal(SIGTERM, ask);
    if (!strcmp(argv[1], "-")) signal(SIGTERM, SIG_DFL);
    if (*argv[1] == '/') { int r = open(argv[1], O_CREAT | O_WRONLY, 0644); close(r); }
    while (!asked) usleep(100);
    if (again) {
        pid_t next = fork();
        if (next) return waitpid(next, NULL, 0) != next;
        for (asked = 0; !asked;) usleep(5000);
    }
    puts("saving"); fflush(stdout); usleep(100000);
    puts("saving"); fflush(stdout);
    char name[256]; snprintf(name, sizeof(name), "%s.save", argv[1]);
    int fd = open(name, O_CREAT | O_TRUNC | O_WRONLY, 0644);
    for (int i = 0; i < seconds * 10 || loops; i++) {
        if (!loops && write(fd, block, sizeof(block)) != sizeof(block)) return 1;
        if (waits && lseek(fd, 0, SEEK_SET)) return 1; /* over the same place: the file doesn't grow */
        usleep(100000);
    }
    /* A parent waits for vfork's child as fsync waits for the card: nothing can end it. */
    if (waits && !vfork()) { nanosleep(&(struct timespec){ .tv_sec = 2 }, NULL); _exit(0); }
    if (write(fd, "end", 3) != 3 || close(fd)) return 1;
    puts("saved");
    return 0;
}
""")
    # On the handheld every small command is one program, coreutils, and no game (bird-ask.h).
    # Where sleep is a program of its own it would now and then be taken for one.
    pause = Path(shutil.which("sleep")).resolve()
    pause = "sleep" if pause.name in ("coreutils", "busybox") else shutil.copy(pause, tmp / "coreutils")

    program = tmp / "game"
    subprocess.run([CC, "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-format-truncation", "-o", program, tmp / "game.c"],
                   check=True)

    def chord(on_term, change=lambda text: text, owner=True, port=None):
        """Start a game that runs on_term at TERM, or a port's script, press the chord."""
        asked.unlink(missing_ok=True)
        log.unlink(missing_ok=True)
        (tmp / "governor").write_text("ondemand\n")
        group.mkdir()
        ready = tmp / "ready"
        ready.unlink(missing_ok=True)
        if port:
            game = subprocess.Popen(["bash", "-c", f'read -r _; exec > >(tee "{tmp}/log.txt") 2>&1\n' + port],
                                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
            (group / "cgroup.procs").write_text(str(game.pid))
            game.stdin.write(b"go\n")
            game.stdin.close()
        else:
            game = subprocess.Popen(["/bin/sh", "-c", f"trap '{on_term}' TERM; echo >{ready}; "
                                     f"while :; do {pause} .02; done"])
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
        result = subprocess.run([client, "exit"], timeout=30, stdout=subprocess.PIPE, text=True)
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

        # A port: its script, its game and the log's reader. Only the game is asked. It
        # can still write to its log, finishes its save, and the script does its rest.
        rest = tmp / "rest"
        save = tmp / "ready.save"
        code, took, _ = chord("", port=f'"{program}" "{tmp}/ready" 0\necho done >"{rest}"\n')
        assert (code, save.read_text(), rest.read_text()) == (0, "end", "done\n") and took < 2, (code, took)
        assert (tmp / "log.txt").read_text() == "saving\nsaving\nsaved\n" and "action=kill" not in log.read_text()
        save.unlink()
        rest.unlink()
        # Six seconds of saving are no reason to kill it.
        code, took, _ = chord("", port=f'"{program}" "{tmp}/ready" 6\n')
        assert (code, save.stat().st_size) == (0, 60 * 4096 + 3) and took > 6 and "action=kill" not in log.read_text(), (code, took)
        save.unlink()
        # Nor is a file that is written over in place, or a wait for the card at the end.
        code, took, _ = chord("", port=f'"{program}" "{tmp}/ready" 5 waits\n')
        assert code == 0 and save.read_bytes()[:3] == b"end" and took > 7 and "action=kill" not in log.read_text(), (code, took)
        save.unlink()
        # The name its gptokeyb got says which program is the game. Another one, such as
        # the display program a port brings, is left alone until the game has gone.
        other = tmp / "weston"
        other.write_bytes(program.read_bytes())
        keys = tmp / "gptokeyb"
        keys.write_bytes(program.read_bytes())
        for each in (other, keys):
            each.chmod(0o755)
        for called in ("game", "nobody"):
            (tmp / "other.save").unlink(missing_ok=True)
            code, took, _ = chord("", port=f'"{other}" "{tmp}/other" 0 &\n"{keys}" -1 {called} -c x &\n'
                                  f'"{program}" "{tmp}/ready" 0\nsleep 0.5\n[ -e "{tmp}/other.save" ] || echo alone >"{rest}"\n')  # asked at once, either may be first
            assert code == 0 and save.read_text() == "end" and "action=kill" not in log.read_text(), (called, code, took)
            assert (rest.exists(), took > 1) == ((True, True) if called == "game" else (False, True)), (called, took)
            save.unlink()
            rest.unlink(missing_ok=True)
        # One that hangs after it was asked is, although it has a file open for writing.
        code, took, _ = chord("", port=f'"{program}" "{tmp}/ready" 0 hangs\n')
        assert code == 0 and 4 <= took < 6 and "action=kill" in log.read_text(), (code, took)
        save.unlink()
        # A script that starts its game again, or something else after it, is asked again.
        code, took, _ = chord("", port=f'"{program}" "{tmp}/ready" 0\n"{program}" - 0\necho done >"{rest}"\n')
        assert code == 0 and 1 < took < 4 and save.read_text() == "end" and rest.exists(), (code, took)
        assert "action=kill" not in log.read_text()
        rest.unlink()
        # One that starts while the others are being asked is asked a second later.
        code, took, _ = chord("", port=f'"{program}" "{tmp}/ready" 0 again\n')
        assert code == 0 and 1 < took < 4 and save.read_text() == "end", (code, took)
        assert "action=kill" not in log.read_text()
        save.unlink()
        # One that waits for a press nobody can give.
        os.mkfifo(tmp / "press")
        code, took, _ = chord("", port=f'"{program}" "{tmp}/ready" 0\nread -r _ <>"{tmp}/press"\necho done >"{rest}"\n')
        assert code == 0 and 1 < took < 4 and not rest.exists() and "action=kill" not in log.read_text(), (code, took)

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
                game = subprocess.Popen(["/bin/sh", "-c", f"while :; do {pause} .02; done"])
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
