#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The first game of a start (tools/system/bird-first.h): when `bird-scope
first` takes it, when it leaves it to supervisor.sh, and that of the two only
one ever starts it. Its own code and the shell's own functions, with a
stand-in for the menu and for the game."""
import os
import platform
import re
import shutil
import subprocess
from host_wait import process_wait, wait_until
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
cc = shutil.which("cc") or shutil.which("clang")
bash = shutil.which("bash")
if platform.system() != "Linux" or not cc or not bash:
    print("SKIP: needs Linux and a C compiler")
    sys.exit(77)

run_h = (ROOT / "tools/system/bird-run.h").read_text()
shell = (ROOT / "kernel/rocknix/stock-root/supervisor.sh").read_text()
helpers = "".join(re.search(rf"^static [^\n]*\b{name}\(.*?^}}\n", run_h, re.M | re.S)[0]
                  for name in ("load", "store", "present", "start_ticks", "missing"))
SOURCE = r'''
#define _GNU_SOURCE
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#define pidfd_open(pid, flags) (int)syscall(434, pid, flags)
#define BIRD_RUN "."
#define FIRST_PID "./pid"
#define FIRST_APPS "./apps"
#define FIRST_HOMES "./homes"
#define FIRST_STATE "./state"
#define FIRST_PSP "./psp"
#define FIRST_BOOT_ID "./boot-id"
#define GOVERNOR BIRD_RUN "/governor"
''' + helpers + r'''
#define DECLINED 75
#define SECOND_MARK "/.sd2/"
/* The game: says that it ran, with the governor it found. */
static int run_game(const char *request)
{
    char text[64] = "";
    load(GOVERNOR, text, sizeof(text));
    int fd = open(BIRD_RUN "/ran", O_WRONLY | O_CREAT | O_APPEND, 0600);
    dprintf(fd, "first %s", text);
    close(fd);
    unlink(request);
    if (getenv("WAIT_FOR_JOIN")) {
        char byte;
        alarm(10);
        if (read(0, &byte, 1) != 1 || byte != '.') return 125;
        alarm(0);
    }
    return atoi(getenv("STATUS"));
}
#include "bird-first.h"
int main(void) { return first_game(); }
'''
BENCH = """set -u
FIRST_GAME=$RUN/first-game FIRST_GAME_LOG=$RUN/log REQUEST=$RUN/bird-launch-request
PIDWAIT=$RUN/../pidwait PROCESS_PROC_ROOT=/proc
uptime_now() { echo 1.00; }
HANDOFF_ACTION=$RUN/bird-launch-action CONTENT_CLIENT=$RUN/../client BACKGROUND_NETWORK_CLEANUP_STATE=
usleep() { sleep 0.02; }
systemctl() { echo "$*" >>"$RUN/asked"; sleep 0.3; kill -"${ENDS:-TERM}" "$(cut -d' ' -f1 "$FIRST_GAME")"; }
content_cleanup_pending() { [ -e "$RUN/lease" ]; }
""" + "".join(re.search(rf"^{name}\(\) {{\n.*?^}}\n", shell, re.M | re.S)[0]
              for name in ("content_process_identity_status", "wait_content_cleanup", "stop_first_game",
                           "first_game", "join_first_game", "run_games")) + """
SWITCH_NEXT=$RUN/switch-next SWITCH_STOP=$RUN/switch-stop
take_switch() { : >"$SWITCH_NEXT"; echo switched >>"$RUN/ran"; }
run_content() {
	if [ -n "${2-}" ]; then join_first_game; else echo shell >>"$RUN/ran"; return 0; fi
}
"""


with tempfile.TemporaryDirectory(prefix="bird-first.") as tmp:
    tmp = Path(tmp).resolve()
    (tmp / "first.c").write_text(SOURCE)
    (tmp / "shell.sh").write_text(BENCH + "first_game\n")
    # A shell that starts again, and one that is told to end.
    first_lines = re.search(r"^\[ ! -s \"\$FIRST_GAME\" \].*?^wait_content_cleanup$", shell, re.M | re.S)[0]
    (tmp / "again.sh").write_text(BENCH + first_lines + "\n")
    (tmp / "ended.sh").write_text(BENCH + "stop_first_game\n")
    (tmp / "client").write_text('#!/bin/sh\necho "$1" >>"$RUN/client"\nrm -f "$RUN/lease"\n')
    (tmp / "client").chmod(0o755)
    # first_menu_left reads at most 63 bytes of /proc/PID/exe. Use sleep
    # in place so a long temporary path cannot change the menu's identity.
    menu = Path(shutil.which("sleep"))
    assert len(os.fsencode(menu.resolve())) < 64, "the path to sleep is too long for the test menu"
    other = tmp / "other"
    shutil.copy(menu, other)

    # Each child runs the same program in its own folder. Only the menu needs
    # an absolute path because the program compares it with /proc/PID/exe.
    binary = tmp / "first"
    subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-o", binary, tmp / "first.c",
                    f"-I{ROOT / 'tools/system'}", f'-DFIRST_LAUNCHER="{menu.resolve()}"'], check=True, timeout=300)

    def scene(name, action="10\n", kind=1, frame="", apps=None, claim=None, pid=None, program=menu,
              menu_s=0.2, join=False, status=0, shells=0, there=None, switch=None,
              game="/storage/roms/GB/a.gb", black=None):
        run = tmp / name
        (run / "state").mkdir(parents=True)
        if there:
            (run / there).parent.mkdir(parents=True, exist_ok=True)
            (run / there).symlink_to("nowhere")
        if switch is not None:
            (run / "switch-next").write_text(switch)
        if frame is not None:
            (run / "bird-first-frame-ready").write_text(frame)
        if black is not None:
            (run / "bird-black-ready").write_text(black)
        if apps is not None:
            (run / "apps").write_text(apps)
        if claim is not None:
            (run / "first-game").write_text(claim)
        (run / "governor").write_text("ondemand\n")
        (run / "boot-id").write_text("0badcafe-1111-2222-3333-444455556666\n")
        if action is not None:
            (run / "bird-launch-action").write_text(action)
        (run / "bird-launch-request").write_text(f"{kind}\n-\nGame\n{game}\n")
        early = subprocess.Popen([program, str(menu_s)])
        (run / "pid").write_text(f"{early.pid}\n" if pid is None else pid)
        env = dict(os.environ, RUN=str(run), STATUS=str(status))
        if join:
            env["WAIT_FOR_JOIN"] = "1"
        started = time.monotonic()
        ours = subprocess.Popen([binary], cwd=run, env=env, stdin=subprocess.PIPE if join else subprocess.DEVNULL)
        results = []
        try:
            if shells or join:
                process_wait(early, f"{name} early menu exit")
                notify = ()
                if join:
                    # Only these cases require the C program to win. Let the
                    # game end once the shell asks pidwait to wait for it.
                    wait_until((run / "ran").exists, f"{name} game start", 5)
                    notify = (ours.stdin.fileno(),)
                    env["JOIN_FD"] = str(notify[0])
                results = [subprocess.run([bash, tmp / "shell.sh"], env=env, capture_output=True,
                                          pass_fds=notify, text=True, timeout=60)]
            assert process_wait(ours, f"{name} first-game owner exit", 20) == 0
            took = time.monotonic() - started
        finally:
            if ours.stdin:
                ours.stdin.close()
            if ours.poll() is None:
                ours.kill()
                process_wait(ours, f"{name} failed first-game owner exit")
            early.kill()
            process_wait(early, f"{name} early menu cleanup")
        ran = (run / "ran").read_text().split("\n")[:-1] if (run / "ran").exists() else []
        record = run / "first-game"
        assert not list(run.glob("first-game.*")), "a temporary record stayed"
        return ran, record.read_text().split() if record.exists() else None, took, results

    (tmp / "pidwait").write_text('#!/usr/bin/env bash\n[ "$1" = --wait-exact ] || exit 2\n'
                                 'if [ -n "${JOIN_FD:-}" ]; then printf . >&"$JOIN_FD"; fi\n'
                                 'while [ -e "/proc/$2/stat" ] && ! grep -q ") Z " "/proc/$2/stat"; do sleep 0.01; done\n')
    (tmp / "pidwait").chmod(0o755)

    def taken(name, **more):
        ran, record, took, _ = scene(name, **more)
        assert ran == ["first performance"], (name, ran)
        assert len(record) == 4 and record[3] == str(more.get("status", 0)), (name, record)
        return took

    def left(name, **more):
        ran, record, took, _ = scene(name, **more)
        assert not ran and record == (more["claim"].split() if "claim" in more else None), (name, ran, record)
        return took

    # An app that keeps playtime gets the shell's two lines; without one, none.
    def declined():
        taken("declined", status=75, apps="use\tplaytime\tplay-log\n")
        lines = (tmp / "declined/state/play-log").read_text().split("\n")
        assert [line.split(" ")[0] for line in lines] == ["", "g", ""], lines

    def journal():
        taken("journal", status=3, apps="use\tplaytime\tplay-log\n")
        lines = (tmp / "journal/state/play-log").read_text().split("\n")
        assert [line.split(" ")[0] for line in lines] == ["", "g", "", "e", ""], lines
        assert re.fullmatch(r"g 0badcafe \d+\.\d\d \d+ /storage/roms/GB/a\.gb", lines[1]), lines
        assert re.fullmatch(r"e 0badcafe \d+\.\d\d \d+ 3", lines[3]), lines
        assert (tmp / "journal/playing").read_text() == ""
        assert not (tmp / "waits/state/play-log").exists()

    jobs = [
        # Chosen while we wait, chosen before we were there, and a menu that is long gone.
        lambda: taken("waits"), lambda: taken("status", status=75), lambda: taken("gone", pid="4194303\n"),
        lambda: taken("apps", apps="bird-apps 1\napp\tclock\t1\t1.0\t1\tCLOCK\nend\t1\n"),
        # The shell's work.
        lambda: left("song", kind=6, game="/storage/media/LISTEN/a.song"), lambda: left("book", kind=7),
        lambda: left("second-card", game="/storage/roms/GB/.sd2/a.gb"), lambda: left("no-kind", kind=12),
        *(lambda t=t: left("has-" + t.replace("/", "-"), there=t) for t in (
            "state/player", "state/play-limit", "player", "netplay", "state/link-resume", "state/link-bt-was-off", "psp", "battery-empty", "card-refuses")),
        lambda: left("port", kind=3), lambda: left("settings", action="15\n"), lambda: left("torn", action="10"),
        lambda: left("crashed", action=None), lambda: left("no-frame", frame=None),
        # A start straight into a game never drew a menu.
        lambda: taken("black", frame=None, black=""),
        lambda: left("theme", frame="carousel\n"), lambda: journal(), declined,
        lambda: left("sync", apps="bird-apps 1\non\tnone\tafter-game\tauto\tx\non\tsync\tafter-game\tauto\tx\n",
                             there="homes/sync/auto"),
        # Its app isn't set up, or the line is from before flags.
        lambda: taken("not-set-up", apps="bird-apps 1\non\tsync\tafter-game\tauto\tx\n"),
        lambda: taken("no-flag", apps="on\tsync\tafter-game\tauto\n", there="homes/sync/auto"),
        lambda: left("large", apps="x" * 70000),
        lambda: left("claimed", claim=""), lambda: left("claimed-by-other", claim="1 2 3.00\n"),
        lambda: left("not-the-menu", program=other, menu_s=10),
        lambda: left("bad-pid", pid="12x\n"), lambda: left("no-pid", pid=""),
    ]
    with ThreadPoolExecutor(8) as pool:
        for index, job in enumerate([pool.submit(j) for j in jobs]):
            try:
                job.result(timeout=120)
            except TimeoutError as error:
                raise AssertionError(f"timed out waiting for first-game scene {index}") from error
    # A menu that stays open: we go, and do not take what comes later.
    assert 2.9 < left("open", menu_s=5) < 4.5

    # The shell waits for a game that runs and gets its result.
    ran, _, _, (joined,) = scene("joined", join=True, status=3)
    assert ran == ["first performance"] and joined.returncode == 3 and "joined uptime=" in joined.stdout, (ran, joined)
    # It asked for the next game before the shell was there. That one is the shell's, and
    # what an earlier game left is no such wish when the shell starts the game itself.
    assert scene("switch", join=True, switch="next")[0] == ["first performance", "switched", "shell"]
    assert scene("old-switch", shells=1, kind=3, switch="old")[0] == ["shell"]
    # Its owner died without a result.
    run = tmp / "died"
    run.mkdir()
    (run / "first-game").write_text("4194303 5 0.57\n")
    result = subprocess.run([bash, tmp / "shell.sh"], env=dict(os.environ, RUN=str(run)), capture_output=True, text=True, timeout=60)
    assert result.returncode == 137 and not (run / "ran").exists() and not result.stderr, result

    # The shell ends the line of a first game that nobody else ends: a declined one, which it
    # then plays itself, and one whose owner was killed. Its own code, with the rest standing in.
    real = "".join(re.search(rf"^{name}\(\) {{\n.*?^}}\n", shell, re.M | re.S)[0]
                   for name in ("play_enabled", "play_note", "run_content"))
    (tmp / "content.sh").write_text("""set -u
PLAYER= PLAYER_LOST= REQUEST=$RUN/request CONTENT_DECLINED=75 CONTENT_CLIENT=$RUN/none AFTER_GAME=
LIBRARY_CHANGED=$RUN/none CLIP_SAVED=$RUN/none PLAY_LOG=$RUN/play-log PLAYING=$RUN/playing BOOT_ID=0badcafe
APPS_TEXT=$'\\tplay-log\\n'
for stub in read_apps art_stop transition_boost wait_content_cleanup dpad_reset play_limit_end classify_exit_status \
        uptime_now save_notice game_notice port_notice; do eval "$stub() { :; }"; done
CONTENT_EXIT_CLASS=
join_first_game() { return "$JOINED"; }
runner() { return 4; }
RUNNER=runner
""" + real + 'run_content "$REQUEST" first\n')
    for joined, ends in ((75, "4"), (137, "137"), (0, None), (3, None)):
        run = tmp / f"ends{joined}"
        run.mkdir()
        done = subprocess.run([bash, tmp / "content.sh"], env=dict(os.environ, RUN=str(run), JOINED=str(joined)),
                              capture_output=True, text=True, timeout=60)
        assert not done.stderr, done
        log = (run / "play-log").read_text().split() if (run / "play-log").exists() else []
        assert (log[:1], log[-1:]) == ((["e"], [ends]) if ends else ([], [])), (joined, log)

    # The rest of the shell's life with a game that is on record. `owner` runs for
    # `seconds`, then its lease goes; its result comes only from itself.
    def life(name, script, seconds, action=False, result="", **env):
        run = tmp / name
        run.mkdir()
        (run / "lease").touch()
        if action:
            (run / "bird-launch-action").write_text("10\n")
        # One owner can release its own lease. Keep it in the test's group
        # so a canceled test also stops the owner.
        owner = subprocess.Popen([sys.executable, "-c",
                                  "import os, sys, time; time.sleep(float(sys.argv[1])); os.unlink(sys.argv[2])",
                                  str(seconds), run / "lease"])
        ticks = Path(f"/proc/{owner.pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
        (run / "first-game").write_text(f"{owner.pid} {ticks} 0.57{result}\n")
        (run / "log").write_text("from the owner\n")
        began = time.monotonic()
        try:
            done = subprocess.run([bash, tmp / script], env=dict(os.environ, RUN=str(run), **env),
                                  capture_output=True, text=True, timeout=60)
            took = time.monotonic() - began
            alive = owner.poll() is None
        finally:
            if owner.poll() is None:
                owner.kill()
            process_wait(owner, f"{name} first-game owner exit")
        assert not done.stderr.replace("Terminated", "").strip(), done
        read = lambda file: (run / file).read_text().split("\n")[:-1] if (run / file).exists() else []
        return took, alive, read("asked"), read("client"), done.stdout

    # Started again in mid-game: it waits for the owner, without a single `recover`.
    took, alive, _, recovered, out = life("again", "again.sh", 0.6)
    assert took > 0.5 and not alive and not recovered and "from the owner" in out, (took, alive, recovered, out)
    # Its first start, with the game still to be answered for: no waiting here, either.
    took, alive, _, recovered, _ = life("answer", "again.sh", 3, action=True)
    assert took < 0.5 and alive and not recovered
    # The owner is gone but its lease stayed: recovered once.
    run = tmp / "leftover"
    run.mkdir()
    (run / "lease").touch()
    (run / "first-game").write_text("4194303 5 0.57\n")
    subprocess.run([bash, tmp / "again.sh"], env=dict(os.environ, RUN=str(run)), check=True, capture_output=True, timeout=60)
    assert (run / "client").read_text() == "recover\n"
    # Told to end before it has joined, also with an owner that only a kill ends.
    for ends in ("TERM", "KILL"):
        took, alive, asked, _, _ = life("end" + ends, "ended.sh", 5, action=True, ENDS=ends)
        assert not alive and asked == ["--no-block stop bird-first-game"] and 0.25 < took < 2, (took, alive, asked)
    # Long over: nothing to end.
    assert life("over", "ended.sh", 2, result=" 0")[2] == []

    # Both at the same moment, many times: one start, whoever wins.
    def race(i):
        ran, record, _, _ = scene(f"race{i}", shells=1, menu_s=0.05 + i % 7 / 1000)
        assert len(ran) == 1, ran
        assert bool(record) == ran[0].startswith("first"), (ran, record)
        return ran[0].split()[0]
    with ThreadPoolExecutor(8) as pool:
        try:
            winners = list(pool.map(race, range(60), timeout=3600))
        except TimeoutError as error:
            raise AssertionError("timed out waiting for first-game race batch") from error
    # Whatever may refuse a game or takes part in it stands in run_content before its start. A
    # line that is new here is one that bird-first.h has to know: then leave the game to the
    # shell there (first_shells), or say why it needn't, and renew this list.
    # art_stop needn't: it ends a fetch that could only have begun after a menu.
    body = re.search(r"^run_content\(\) \{\n(.*?)\tif \[ -n \"\$first\" \]; then\n\t\tjoin_first_game", shell, re.M | re.S)[1]
    ours = set(re.findall(r"^([a-z_]+)\(\) \{", shell, re.M))
    asks = {word for word in re.findall(r"[a-z_]+", re.sub(r"^\s*#.*", "", body, flags=re.M)) if word in ours}
    assert asks == {"art_stop", "uptime_now", "battery_may_start", "card_may_start", "player_may_start", "read_apps", "play_limit_begin", "play_note",
                    "transition_boost"}, asks
    assert set(re.findall(r'"\$\{?([A-Z_]+)[^"]*"(?= [a-z])', body)) == {"CONTENT_CLIENT", "LINK"}
    before = re.search(r"^wait_content_cleanup\n(.*?)^$", shell, re.M | re.S)[1].split()
    assert before == ["player_enter", "tidy_link", "start_save_adoption", "start_library_index", "start_app_hooks",
                      "show_start_picture"], before
    # What starts the shell's part must not start a game that is on record.
    assert '10) consume_handoff_action && first_game ;;' in shell
print(f"PASS first game: {len(jobs) + 9} cases, 60 races ({winners.count('first')} to the program, {winners.count('shell')} to the shell)")
