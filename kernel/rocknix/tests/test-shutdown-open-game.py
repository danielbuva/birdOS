#!/usr/bin/env python3
"""A restart or power off asked for while a game is open (docs/POWER_OFF.md).

The real bird-init as PID 1 of its own namespaces, the real supervisor's request,
exit script and bird-scope. Only the game and its owner are stand-ins: the game
takes a second TERM as RetroArch does without our patch, by leaving at once in
the middle of its save, and the owner passes TERM on with `bird-scope stop`.
Everything lives in a tmpfs. Needs root on Linux and a writable cgroup2.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
STOCK = ROOT / "kernel/rocknix/stock-root"


def skip(reason):
    print(f"SKIP: {reason}")
    sys.exit(77)


CGROUP = next((p for p in map(Path, ("/sys/fs/cgroup", "/sys/fs/cgroup/unified"))
               if (p / "cgroup.controllers").exists()), None)
if sys.platform != "linux" or os.getuid() or not CGROUP:
    skip("needs root on Linux and cgroup2")
MINE = CGROUP / f"bird-open-game-{os.getpid()}"
UNSHARE = ["unshare", "--mount", "--propagation", "private", "--uts", "--net", "--cgroup"]
try:
    MINE.mkdir()
    MINE.rmdir()
except OSError as error:
    skip(f"needs a writable cgroup2: {error}")
if subprocess.run([*UNSHARE, "--pid", "--fork", "true"], capture_output=True).returncode:
    skip("needs its own namespaces")
from systemd_fixture import systemd_flags  # noqa: E402

CC, CFLAGS, LIBS = systemd_flags()
PROGRAMS = ("bash", "sh", "flock", "timeout", "sleep", "mkdir", "cat", "rm", "cp", "mv", "sync")

TABLE = r'''
#define ARGV(...) ((const char *const[]){ __VA_ARGS__, NULL })
static const char *const common_env[] = { "PATH=/usr/bin", NULL };
static const struct { const char *what, *where, *type, *opts; unsigned long flags; } mounts[] = { { 0 } };
static const struct { const char *path; mode_t mode; unsigned uid, gid; } directories[] = {
    { "/run/bird", 0755 }, { "/run/bird/log", 0750 } };
static const struct { const char *path; unsigned major, minor; mode_t mode; } nodes[] = { { "/dev/uhid", 10, 239, 0600 } };
static const struct { const char *path, *target; } links[] = { { "/run/var-run", "run" } };
static const struct { const char *file, *value; } sysctls[] = { { 0 } };
static const struct { const char *where, *options; } overlays[] = { { 0 } };
static const struct service services[] = {
    { .name = "menu", .kind = SIMPLE, .argv = ARGV("/usr/bin/session") },
    { .name = "asks", .kind = SIMPLE, .after = "menu", .argv = ARGV("/usr/bin/bash", "/asks") },
};
'''

SESSION = r'''
#define _GNU_SOURCE
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
static volatile sig_atomic_t terms;
static void term(int sig) { (void)sig; if (++terms == 2) _exit(1); }
static void put(const char *path, const char *text)
{
    char new[200];
    snprintf(new, sizeof new, "%s.new", path);
    int fd = open(new, O_CREAT | O_TRUNC | O_WRONLY, 0644);
    if (fd < 0 || write(fd, text, strlen(text)) < 0) perror(path);
    close(fd);
    rename(new, path);
}
int main(void)
{
    char kind[16] = "", boot[40] = "", unit[80], group[200], path[300], id[17], text[900];
    int fd = open("/kind", O_RDONLY);
    if (read(fd, kind, sizeof kind - 1) < 0) return 1;
    close(fd);
    fd = open("/proc/sys/kernel/random/boot_id", O_RDONLY);
    if (read(fd, boot, 36) != 36) return 1;
    snprintf(unit, sizeof unit, "bird-content-%.8s-77-12345.scope", boot);
    snprintf(group, sizeof group, "/sys/fs/cgroup/system.slice/%s", unit);
    mkdir("/sys/fs/cgroup/system.slice", 0755);
    if (mkdir(group, 0755)) perror(group);
    struct stat st;
    stat(group, &st);
    snprintf(id, sizeof id, "%016llx", (unsigned long long)st.st_ino);
    sigset_t set;
    sigemptyset(&set);
    sigaddset(&set, SIGTERM);
    sigprocmask(SIG_BLOCK, &set, NULL);
    pid_t game = 0;
    if (strncmp(kind, "stale", 5) && !(game = fork())) {
        snprintf(path, sizeof path, "%s/cgroup.procs", group);
        fd = open(path, O_WRONLY);
        if (write(fd, "0", 1) != 1) perror(path);
        signal(SIGTERM, strcmp(kind, "deaf") ? term : SIG_IGN);
        sigprocmask(SIG_UNBLOCK, &set, NULL);
        /* As RetroArch: its claim, given back only after a save. */
        snprintf(path, sizeof path, "/run/bird/unsaved-%s%s", id, id);
        mkdir(path, 0700);
        put("/run/game", "up\n");
        while (!terms) pause();
        for (int i = 0; i < 100; i++) usleep(10000);
        put("/storage/save", "whole\n");
        /* As PPSSPP: its position stays in memory, for a writer. */
        if (!strcmp(kind, "leaves") && !chdir(path)) {
            put("0.path", "/storage/point");
            put("0.data", "written\n");
            put("job", "BIRDPSP1");
        }
        rmdir(path);
        _exit(0);
    }
    while (game && access("/run/game", F_OK)) usleep(1000);
    if (!game) rmdir(group);
    snprintf(text, sizeof text, "version=2\nboundary=systemd-scope\nstate=active\nsession_token=%.8s-77-1\n"
             "boot_id=%s\nunit=%s\ninvocation_id=%s%s\ncontrol_group=/system.slice/%s\n",
             boot, strcmp(kind, "stale-boot") ? boot : "00000000-0000-0000-0000-000000000000", unit, id, id, unit);
    if (!strcmp(kind, "stale-torn")) text[strlen(text) - 9] = 0;
    if (!strcmp(kind, "closes") || !strcmp(kind, "leaves")) {
        /* It was asked and closes behind the menu. Whoever saw to that has died. */
        struct timespec now;
        clock_gettime(CLOCK_BOOTTIME, &now);
        kill(game, SIGTERM);
        snprintf(text, sizeof text, "version=4\nstate=closing\nunit=%s\ninvocation_id=%s%s\nasked=%lld\npath=/x\n",
                 unit, id, id, now.tv_sec * 100LL + now.tv_nsec / 10000000);
        put("/run/bird/content-runner-closing.state", text);
        sigprocmask(SIG_UNBLOCK, &set, NULL);
        waitpid(game, NULL, 0);
        for (;;) pause();
    }
    put("/run/bird/content-session.pid", text);
    if (!game) { sigprocmask(SIG_UNBLOCK, &set, NULL); for (;;) pause(); }
    /* As bird-scope run: TERM ends the game, and the record goes after it. */
    pid_t stop = 0;
    for (;;) {
        int status;
        if (waitpid(game, &status, WNOHANG) == game) break;
        struct timespec t = { .tv_nsec = 5000000 };
        if (sigtimedwait(&set, NULL, &t) == SIGTERM && !stop && !(stop = fork())) {
            char both[33];
            snprintf(both, sizeof both, "%s%s", id, id);
            execl("/usr/bin/bird-scope", "bird-scope", "stop", unit, both, (char *)NULL);
            _exit(127);
        }
    }
    unlink("/run/bird/content-session.pid");
    if (stop) return 143;
    sigprocmask(SIG_UNBLOCK, &set, NULL);
    for (;;) pause();
}
'''

# Started as `ppsspp --bird-write-save ID`.
WRITER = r'''#!/bin/sh
cd /run/bird || exit 74
[ ! -e content-runner-closing.state ] || echo early >>/storage/reply
sleep 1
cat "unsaved-$2/0.data" >"$(cat "unsaved-$2/0.path")" && mv "unsaved-$2" "done-$2"
'''

ASKS = r'''
while [ ! -e /run/bird/content-session.pid ] && [ ! -e /run/bird/content-runner-closing.state ]; do sleep 0.02; done
read -r how </how
IFS=' ' read -r start _ </proc/uptime
echo "$start" >/storage/asked
export BIRD_SAVE_CONFIG_PROGRAM=/none BIRD_EXIT_PROGRAM=/flash/bird/bird-fixed-control-exit.sh
for try in 1 2; do
	case "$how" in
		direct) systemctl --force reboot ;;
		*) bash /flash/bird/supervisor.sh "--request-$how" >>/storage/reply 2>&1 ;;
	esac
	echo "try=$try result=$?" >>/storage/reply
	sleep 1
done
'''


def install(top, program, name=None):
    """A program and the libraries it loads, at their own paths."""
    target = top / "usr/bin" / (name or Path(program).name)
    shutil.copy(program, target)
    for word in subprocess.run(["ldd", program], capture_output=True, text=True).stdout.split():
        if word.startswith("/"):
            (top / word[1:]).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(word, top / word[1:])


with tempfile.TemporaryDirectory() as name:
    tmp = Path(name)
    top = tmp / "files"
    for folder in ("usr/bin", "flash/bird", "storage/bird-data/Bird/log", "storage/.config", "proc", "sys", "dev", "run", "etc"):
        (top / folder).mkdir(parents=True)
    (top / "bin").symlink_to("usr/bin")
    (tmp / "table.h").write_text(TABLE)
    (tmp / "session.c").write_text(SESSION)
    (tmp / "content-tuples.h").write_text(
        '{"GB", "gb", "gambatte", "retroarch", "gambatte_p2", "gambatte_p2_s1"},\n')
    for out, source, flags in (
            ("bird-init", ROOT / "tools/system/bird-init.c", [f'-DBIRD_INIT_TABLE="{tmp / "table.h"}"']),
            ("bird-scope", ROOT / "tools/system/bird-scope.c", [f"-I{tmp}", *CFLAGS]),
            ("session", tmp / "session.c", [])):
        subprocess.run([CC, "-O1", "-w", "-std=gnu11", *flags, "-o", tmp / out, source,
                        *(LIBS if out == "bird-scope" else [])], check=True)
        install(top, tmp / out)
    for program in PROGRAMS:
        install(top, shutil.which(program))
    (top / "usr/bin/systemctl").symlink_to("bird-init")
    (top / "usr/bin/usleep").write_text('#!/bin/sh\nexec sleep "$(printf "0.%06d" "$1")"\n')
    (top / "usr/bin/usleep").chmod(0o755)
    (top / "usr/bin/ppsspp").write_text(WRITER)
    (top / "usr/bin/ppsspp").chmod(0o755)
    for script in ("supervisor.sh", "bird-fixed-control-exit.sh"):
        shutil.copy(STOCK / script, top / "flash/bird")
        (top / "flash/bird" / script).chmod(0o755)
    (top / "asks").write_text(ASKS)
    # Its own /dev: no device of this computer can be reached from inside.
    (tmp / "inside").write_text(f'''set -e
r={tmp}/r
mkdir -p $r
mount -t tmpfs -o size=128m tmpfs $r
cp -a {top}/. $r
echo "$1" >$r/how
printf %s "$2" >$r/kind
mount -t tmpfs tmpfs $r/dev
mknod -m 666 $r/dev/null c 1 3
mknod -m 666 $r/dev/urandom c 1 9
: >$r/dev/kmsg
unshare --pid --fork --kill-child sh -c "mount -t proc proc $r/proc; mount --bind $r/kind $r/proc/sysrq-trigger
exec chroot $r /usr/bin/bird-init" >/dev/null 2>&1 || :
IFS=' ' read -r now _ </proc/uptime
echo "end=$now"
cd $r/storage
for f in asked save point reply; do [ ! -e $f ] || sed "s/^/$f=/" $f; done
cat $r/storage/bird-data/Bird/log/content-exit-latest.log 2>/dev/null || :
''')

    def end(how, kind):
        MINE.mkdir()
        try:
            shown = subprocess.run(
                ["sh", "-c", f'echo $$ >{MINE}/cgroup.procs; exec "$@"', "sh", *UNSHARE, "sh", tmp / "inside", how, kind],
                capture_output=True, text=True, timeout=60)
        finally:
            subprocess.run(["find", MINE, "-depth", "-type", "d", "-exec", "rmdir", "{}", ";"], capture_output=True)
        text = shown.stdout
        assert "end=" in text and "asked=" in text, (how, kind, text, shown.stderr)
        value = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
        return "save=whole" in text, float(value["end"]) - float(value["asked"]), text

    print("asked of PID 1 alone, a game that a second TERM ends:",
          "save whole" if end("direct", "game")[0] else "save lost")
    for how in ("reboot", "poweroff"):
        whole, took, text = end(how, "game")
        assert whole and 1 <= took < 4, (how, took, text)
        # One that closes behind the menu was asked already, and a second time would end it.
        whole, took, text = end(how, "closes")
        assert whole and .8 <= took < 4 and "action=term" not in text, (how, took, text)
        # So does a PSP game, and then its position has to reach the card.
        whole, took, text = end(how, "leaves")
        assert whole and "point=written" in text and 1.8 <= took < 5, (how, took, text)
        assert "early" not in text and "try=2" not in text, text
    # One that never listens is killed after its four seconds, and the way out goes on.
    whole, took, text = end("poweroff", "deaf")
    assert not whole and 4 <= took < 9 and "action=kill" in text, (took, text)
    # A record nobody owns any more holds nothing up.
    for kind in ("stale", "stale-boot", "stale-torn"):
        _, took, text = end("poweroff", kind)
        assert took < 3 and "try=2" not in text, (kind, took, text)
print("open game at shutdown tests: PASS")
