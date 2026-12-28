#!/usr/bin/env python3
"""A port or a PSP game that closes behind the menu (tools/system/bird-behind.h): the real owner
and the real exit program, with a compositor and games that stand in. Each case has its own files,
sockets and groups, so they run beside each other. Root on Linux with cgroup2."""
import ctypes
import fcntl
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUN = Path("/run/bird")
CLOSING = RUN / "content-runner-closing.state"
RECORD = RUN / "content-session.pid"
CHECK = RUN / "check"
PORT = Path("/storage/roms/ports/Port (A) & B.sh")
LATEST = Path("/storage/bird-data/Bird/log/stock-root-content-latest.log")
EXIT_LOG = LATEST.with_name("content-exit-latest.log")
PSP = Path("/storage/roms/PSP/Game (A) & B.iso")
PPSSPP = Path("/usr/bin/ppsspp")
SNES = Path("/storage/roms/SNES/Game (A) & B.sfc")
RETROARCH = Path("/usr/bin/retroarch")
NDS = Path("/storage/roms/NDS/Game (A) & B.nds")
DRASTIC = [Path("/usr/bin/start_drastic.sh"), Path("/usr/lib/libdrastouch.so")]
CORES = [Path("/usr/lib/libretro"), Path("/usr/lib/bird")]
TOLD = 76
CGROUP = next((p for p in map(Path, ("/sys/fs/cgroup", "/sys/fs/cgroup/unified"))
               if (p / "cgroup.controllers").exists()), None)


def until(what, why, seconds=10):
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end, f"{why}: {log()}"
        time.sleep(.002)


def log():
    return "\n".join(p.read_text(errors="replace") for p in LATEST.parent.glob("*.log"))


# ---- what stands in ---------------------------------------------------------------

GAME = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
static volatile sig_atomic_t asked;
static void ask(int s) { (void)s; asked++; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
int main(int argc, char **argv)
{
    /* The key mapper sleeps three seconds after it was asked, as PortMaster's. */
    signal(SIGTERM, ask);
    if (strstr(argv[0], "gptokeyb")) { while (!asked) pause(); sleep(3); return 0; }
    int seconds = argc > 2 ? atoi(argv[2]) : 0;
    close(open("/run/bird/check/ready", O_CREAT | O_WRONLY, 0644));
    while (!asked || !strcmp(argv[1], "deaf")) usleep(1000);
    int fd = open("/run/bird/check/save", O_CREAT | O_TRUNC | O_WRONLY, 0644);
    double end = now() + seconds;
    while (now() < end)
        if (strcmp(argv[1], "packs")) { if (write(fd, "x", 1) != 1) return 1; puts("saving"); fflush(stdout); usleep(50000); }
    if (dprintf(fd, "end asked=%d", (int)asked) < 0 || close(fd)) return 1;
    puts("saved");
    return 0;
}
"""
# A file stands in for a controller: event98. It answers a mask as the kernel does
# (bits_from_user in evdev.c), and says so when it was told to be silent.
CONTROLLER = r"""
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
    char name[32], link[64] = "";
    snprintf(name, sizeof(name), "/proc/self/fd/%d", fd);
    if (readlink(name, link, sizeof(link) - 1) < 0)
        return __real_ioctl(fd, request, to);
    /* The display and the panel are files too, and note what was asked of them. */
    if (!strcmp(link, DISPLAY_CARD) || !strcmp(link, PANEL)) {
        const char *what = request == DRM_DROP_MASTER ? "taken\n" : request == DRM_SET_MASTER ? "given back\n" :
                           request == FBIOPAN_DISPLAY ? "menu\n" : "";
        FILE *said = fopen("/run/bird/check/panel", "a");
        if (request == DRM_DROP_MASTER && !access("/run/bird/check/not-master", F_OK))
            what = NULL;
        if (request == FBIOPAN_DISPLAY && !unlink("/run/bird/check/looked-at"))
            what = "somebody looks\n";
        fputs(what ? what : "refused\n", said);
        fclose(said);
        errno = what ? EBUSY : EINVAL;
        return !what || *what == 's' ? -1 : 0;
    }
    if (strcmp(link, "/dev/input/event98"))
        return __real_ioctl(fd, request, to);
    if (request == EVIOCSMASK) {
        const struct input_mask *mask = to;
        const unsigned char *codes = (const void *)(uintptr_t)mask->codes_ptr;
        if (mask->codes_size % sizeof(long)) { errno = EINVAL; return -1; }
        bool none = mask->type == EV_SYN;
        for (unsigned i = 0; i < mask->codes_size; i++)
            none = none && !codes[i];
        if (none)
            close(creat("/run/bird/check/deafened", 0600));
    }
    return 0;
}
int main(int argc, char **argv) { return scope_main(argc, argv); }
"""
KIOSK = r"""#!/usr/bin/python3 -I
import ctypes, os, signal, socket
os.chdir("/run/bird")
def end(*_):
    os.unlink("kiosk-ready")
    os._exit(0)
signal.signal(signal.SIGTERM, end)
open("check/kiosk", "w").write(str(os.getpid()))
s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
s.bind("\0bird-kiosk-osd")
open("ready.tmp", "w").close()
os.rename("ready.tmp", "kiosk-ready")
drawn = 0
while True:
    text, who = s.recvfrom(64)
    if text != b"LEAVE\n" or os.path.exists("check/silent"):
        continue
    ctypes.CDLL(None).prctl(1, 0, 0, 0, 0)
    drawn += 15 * os.path.exists("check/draws")
    s.sendto(f"left {os.getpid()} {drawn} {os.environ['BIRD_GAME']}\n".encode(), who)
"""
SCRIPT = """#!/bin/bash
exec > >(tee /run/bird/check/log.txt) 2>&1
/storage/roms/ports/PortMaster/gptokeyb -1 game -c x &
%s
/run/bird/check/bin/game %s
"""

# PPSSPP leaves its position in memory as it ends, and is started again to write it. So does
# RetroArch, which has the display open itself. A game
# goes on from the newest one, in memory or on the card (bird-psp-resume.h).
PSP_GAME = """#!/bin/bash
cd /run/bird
if [ "$1" = --bird-write-save ]; then
    sleep $(cat check/slow 2>/dev/null || echo 0)
    read -rd "" point <"unsaved-$2/0.path"
    echo "$2 $(cat "unsaved-$2/0.data") $PWD/$(echo content-runner-*)" >>check/writes
    cp "unsaved-$2/0.data" "$point.new" && mv "$point.new" "$point" || { rm -f "$point.new"; exit 74; }
    for other in unsaved-*/failed; do
        [ ! -e "$other" ] || [ "$(cat "${other%/*}/0.path")" != "$point" ] || : >"${other%/*}/superseded"
    done
    mv "unsaved-$2" "done-$2"
    exit 0
fi
trap : TERM
[ ! -e check/card1 ] || exec 7<>check/card1
point=/storage/$(basename "${!#}").point
from=$point
for claim in $(ls -tr); do
    [[ $claim == unsaved-* && -s $claim/0.data && ! -e $claim/superseded ]] || continue
    [ "$(cat "$claim/0.path")" != "$point" ] || from=$claim/0.data
done
room=$(cat "$from" 2>/dev/null)
echo "${from%/*} ${room:-0}" >check/from
check/bin/game saves $(cat check/saves 2>/dev/null || echo 2) &
while kill -0 $! 2>/dev/null; do wait $!; done
claim=unsaved-$INVOCATION_ID
mkdir "$claim"
if [ -e check/battery ]; then   # the card refuses the game's own save, and there is no position
    printf /storage/battery.srm >"$claim/1.path"
    echo battery >"$claim/1.data"
    exit
fi
printf %s "$point" >"$claim/0.path"
echo $((${room:-0} + 1)) >"$claim/0.data"
[ ! -e check/large ] || head -c 300000 /dev/zero | tr '\\0' '\\n' >>"$claim/0.data"
[[ $0 != *ppsspp ]] && echo job >"$claim/.job" || printf BIRDPSP1 >"$claim/.job"
mv "$claim/.job" "$claim/job"
"""


def init_socket():
    """bird-init, as far as a port asks it: the sound service runs."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.bind(str(RUN / "init.sock"))
    if os.fork():
        return
    os.closerange(0, s.fileno())
    ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0)
    while True:
        text, who = s.recvfrom(256)
        s.sendto(b"done" if b"bird-mounts" in text else b"running", who)


def place(tools, game, extra=""):
    for path in ("/storage", "/flash", "/run/bird", "/var/log", "/run/0-runtime-dir", *CORES):
        os.makedirs(path, exist_ok=True)
        subprocess.run(["mount", "-t", "tmpfs", "tmpfs", path], check=True)
    if not os.path.exists("/var/run/0-runtime-dir"):
        raise AssertionError("/var/run isn't /run here")
    group = CGROUP / f"bird-menu-first-{os.getpid()}"
    group.mkdir()
    subprocess.run(["mount", "--bind", group, CGROUP / "system.slice"], check=True)
    for path in (CHECK, PORT.parent / "PortMaster", LATEST.parent, "/flash/bird", "/storage/bird-data/Bird/state",
                 "/storage/.config/profile.d", "/storage/.config/system/configs"):
        os.makedirs(path)
    shutil.copytree(tools, CHECK / "bin")
    (CHECK / "view").symlink_to(f"/proc/{os.getpid()}/ns/mnt")
    shutil.copy(CHECK / "bin/game", PORT.parent / "PortMaster/gptokeyb")
    for path, text in {
            PORT: SCRIPT % (extra, game), "/flash/bird/bird-kiosk": KIOSK,
            "/flash/bird/bird-volume.sh": "#!/bin/sh\n",
            CHECK / "gain": '#!/bin/sh\necho "$*" >>/run/bird/check/gain-asked\n'}.items():
        Path(path).write_text(text)
        os.chmod(path, 0o755)
    for path in (PORT.parent / "PortMaster/.bird-release-complete", RUN / "ports-ready"):
        path.write_text("bird-portmaster-v3:test\n")
    Path("/storage/.config/system/configs/system.cfg").write_text("")
    Path("/storage/bird-data/Bird/state/save-profile").write_text("bird-saves-v1\n")
    (RUN / "application-contract-ready").write_text("contract_revision=bird-application-v1\npublished_uptime=1.0\n")
    init_socket()
    return group


def program(*args):
    """The exit buttons' program has mounts of its own, from before any emulator was mounted."""
    old = ["unshare", "-m", "--propagation", "private", "sh", "-c",
           f'umount {PPSSPP} {RETROARCH} 2>/dev/null; exec "$@"', "sh"] if args == ("exit",) else []
    return subprocess.Popen([*old, CHECK / "bin/bird-scope", *args], env={"PATH": "/usr/bin:/bin"})


def start(tools, game, extra="", first=True, request=f"3\nx\nTest\n{PORT}\n"):
    group = place(tools, game, extra)
    if str(PSP) in request:
        for path in (PSP, Path("/storage/.config/ppsspp/PSP/SYSTEM/ppsspp.ini"), CHECK / "ppsspp"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(PSP_GAME)
            path.chmod(0o755)
        subprocess.run(["mount", "--bind", CHECK / "ppsspp", PPSSPP], check=True)
    if str(SNES) in request:
        for path, text in {
                SNES: "game", "/storage/.config/retroarch/retroarch.cfg":
                'video_fullscreen_x = "0"\nvideo_fullscreen_y = "0"\nnetwork_cmd_enable = "true"\n'
                'network_cmd_port = "55355"\nconfig_save_on_exit = "false"\n',
                "/usr/lib/libretro/snes9x_libretro.so": "x", "/usr/lib/libretro/snes9x_libretro.info": "x",
                "/usr/lib/bird/core-id/snes9x": "0" * 64 + "_" + "0" * 64 + "\n",
                "/storage/bird-data/Bird/state/saves-p2": "", CHECK / "card1": "", CHECK / "fb0": "",
                CHECK / "retroarch": PSP_GAME}.items():
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(text)
        (CHECK / "retroarch").chmod(0o755)
        subprocess.run(["mount", "--bind", CHECK / "retroarch", RETROARCH], check=True)
    if str(NDS) in request:
        # As much of the person's own copy as bird-drastic.h looks at.
        head = bytearray(4096)
        head[40:48], head[58:62] = (2048).to_bytes(8, "little"), bytes((64, 0, 1, 0))
        head[2100:2120] = bytes.fromhex("7a5e0e5fc6e52e6e8f5499c3d4d667ef51db0748")
        for name, data in {"drastic": bytes(head), "system/drastic_bios_arm7.bin": bytes(16384),
                           "system/drastic_bios_arm9.bin": bytes(4096), "drastic_logo_0.raw": bytes(120000),
                           "drastic_logo_1.raw": bytes(120000), "game_database.xml": b"<a/>"}.items():
            path = Path("/storage/bird-data/DraStic") / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(0o755)
        for path in (NDS, CHECK / "start_drastic.sh", CHECK / "libdrastouch.so"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("#!/bin/bash\n/run/bird/check/bin/game saves 2\n")
            path.chmod(0o755)
        for path in DRASTIC:
            subprocess.run(["mount", "--bind", CHECK / path.name, path], check=True)
    dev = Path("/storage/bird-data/Bird/dev")
    dev.mkdir(exist_ok=True)
    (dev / "menu-waits").unlink(missing_ok=True)
    if not first:
        (dev / "menu-waits").touch()    # the card says no
        (RUN / "menu-first").touch()    # a port before it left this
    (RUN / "request").write_text(request)
    owner = program("run", RUN / "request")
    until(lambda: (CHECK / "ready").exists() or owner.poll() is not None, "the port did not start", 20)
    assert owner.poll() is None, log()
    # A port waits for the compositor, a PSP game starts beside it.
    if str(SNES) not in request:
        until((RUN / "kiosk-ready").exists, "no compositor")
    until(lambda: (RUN / "menu-first").exists() == first, "menu-first")
    time.sleep(.1)
    return owner, group


def leases():
    return [p for p in RUN.glob("content-runner-*.state")]


def in_front(owner, game=PORT):
    """The supervisor may start the menu: what it looks for is gone, but the port isn't."""
    code = owner.wait(5)
    assert code == TOLD, (code, log())
    assert leases() == [CLOSING] and not RECORD.exists() and not (RUN / "osd-target").exists(), leases()
    text = CLOSING.read_text()
    assert re.fullmatch(r"version=4\nstate=closing\nunit=bird-content-\S+\.scope\ninvocation_id=[0-9a-f]{32}\n"
                        r"asked=\d+\npath=" + re.escape(str(game)) + "\n", text), text
    with CLOSING.open() as f:
        try:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            raise AssertionError("nobody holds the port's file")
        except BlockingIOError:
            pass


def all_gone(group, whole=True, logged=True):
    assert not leases() and not RECORD.exists() and not (RUN / "kiosk-ready").exists(), leases()
    assert not Path("/run/0-runtime-dir/wayland-1").exists()
    if (CHECK / "kiosk").exists():
        kiosk = int((CHECK / "kiosk").read_text())
        assert not Path(f"/proc/{kiosk}").exists() or "\nState:\tZ" in Path(f"/proc/{kiosk}/status").read_text()
    until(lambda: not list(group.glob("bird-content-*")), "the port's group stayed", 3)
    if whole:
        assert (CHECK / "save").read_text().endswith("end asked=1"), (CHECK / "save").read_text()[-40:]
    if logged:
        assert "Bird game closed behind the menu" in LATEST.read_text(), LATEST.read_text()
        assert not whole or "\nsaved\n" in LATEST.read_text(), LATEST.read_text()


# ---- the cases --------------------------------------------------------------------

def saves(tools):
    """The menu may come at once, and the save goes on to its end."""
    owner, group = start(tools, "saves 3")
    begin = time.monotonic()
    leaving = program("exit")
    in_front(owner)
    menu = time.monotonic() - begin
    assert menu < 1 and leaving.poll() is None and "end" not in (CHECK / "save").read_text(), menu
    assert "bird-closing.scope" in Path(f"/proc/{leaving.pid}/cgroup").read_text()
    until((CHECK / "gain-asked").exists, "nobody silenced the port")
    assert re.fullmatch(r"silence \S+/bird-content-\S+\.scope/cgroup\.procs\n", (CHECK / "gain-asked").read_text())
    # Pressed again, in the menu. Then something that has to wait: a game, a restart.
    assert program("exit").wait(2) == 0 and leaving.poll() is None and CLOSING.exists()
    waits = program("closed")
    assert waits.wait(8) == 0 and time.monotonic() - begin > 3
    all_gone(group)
    assert leaving.wait(2) == 0 and time.monotonic() - begin < 5.5  # not the mapper's three seconds
    assert program("closed").wait(2) == 0
    assert EXIT_LOG.read_text().endswith("state=empty\n"), EXIT_LOG.read_text()
    # The next game finds everything free.
    for name in ("ready", "save"):
        (CHECK / name).unlink()
    (RUN / "request").write_text(f"3\nx\nTest\n{PORT}\n")
    owner = program("run", RUN / "request")
    until((CHECK / "ready").exists, "the next game did not start")
    time.sleep(.1)
    leaving = program("exit")
    in_front(owner)
    assert leaving.wait(8) == 0
    all_gone(group)
    return f"the owner was back after {menu * 1000:.0f} ms"


def point(game=PSP):
    path = Path(f"/storage/{game.name}.point")
    return path.read_text().split()[0] if path.exists() else ""


def left():
    return [p for p in RUN.glob("unsaved-*") if not (p / "superseded").exists()]


def psp_next(game):
    """What the supervisor does with a game that is chosen while one closes."""
    begin = time.monotonic()
    assert program("closed").wait(8) == 0 and not leases()
    assert (CHECK / "save").read_text().endswith("end asked=1")  # what the game itself saved
    for name in ("ready", "save", "from"):
        (CHECK / name).unlink()
    (RUN / "request").write_text(f"1\n{'snes9x' if game == SNES else 'x'}\nTest\n{game}\n")
    owner = program("run", RUN / "request")
    until((CHECK / "ready").exists, "the next game did not start", 20)
    if game != SNES:
        until((RUN / "kiosk-ready").exists, "no compositor")
    time.sleep(.1)
    return owner, time.monotonic() - begin


def psp(tools):
    """A PSP game too. Its position is in memory when the menu is told that it has gone."""
    owner, group = start(tools, "", request=f"1\nx\nTest\n{PSP}\n")
    begin = time.monotonic()
    leaving = program("exit")
    in_front(owner, PSP)
    menu = time.monotonic() - begin
    assert menu < 1 and not left(), menu
    # A power off: first the game, then what it left.
    assert program("closed").wait(8) == 0 and time.monotonic() - begin > 1.9
    assert program("save").wait(5) == 0 and leaving.wait(2) == 0
    all_gone(group)
    assert not left() and list(RUN.glob("done-*")) and point() == "1", log()
    assert "content-runner-*" in (CHECK / "writes").read_text()  # no game was open any more
    return f"the owner was back after {menu * 1000:.0f} ms, and the position was written"


def psp_again(tools):
    """The same game at once, before its position is on the card: it goes on from there."""
    owner, group = start(tools, "", request=f"1\nx\nTest\n{PSP}\n")
    (CHECK / "slow").write_text("1.5")
    for room in ("1", "2"):
        leaving = program("exit")
        in_front(owner, PSP)
        owner, _ = psp_next(PSP)
        assert (CHECK / "from").read_text().split() == [left()[0].name, room], (CHECK / "from").read_text()
        assert leaving.wait(2) == 0
    leaving = program("exit")
    in_front(owner, PSP)
    assert program("closed").wait(8) == 0 and program("save").wait(10) == 0 and leaving.wait(2) == 0
    all_gone(group)
    assert not left() and point() == "3" and not (RUN / "menu-notice").exists(), (point(), log())
    return "three times in a row, each from the last position"


def psp_another(tools):
    """Another game at once, and left again while the first position is still written."""
    owner, group = start(tools, "", request=f"1\nx\nTest\n{PSP}\n")
    (CHECK / "slow").write_text("3")
    (CHECK / "saves").write_text("1")
    other = PSP.with_name("Other.iso")
    other.write_text("")
    leaving = [program("exit")]
    in_front(owner, PSP)
    owner, _ = psp_next(other)
    assert (CHECK / "from").read_text() == "/storage 0\n" and not point()
    leaving.append(program("exit"))
    in_front(owner, other)
    assert not point()
    assert program("closed").wait(8) == 0 and program("save").wait(10) == 0
    assert [one.wait(2) for one in leaving] == [0, 0]
    all_gone(group)
    assert not left() and point() == point(other) == "1" and len((CHECK / "writes").read_text().split("\n")) == 3, log()
    return "both positions are on the card"


def psp_full(tools):
    """No room on the card for the position: it stays in memory, a power off is told so, the
    game goes on from there, and it is written once there is room."""
    owner, group = start(tools, "", request=f"1\nx\nTest\n{PSP}\n")
    (CHECK / "large").touch()
    subprocess.run(["mount", "-o", "remount,size=2m", "/storage"], check=True)
    fill = Path("/storage/fill")
    with fill.open("wb") as f:
        f.write(bytes(os.statvfs("/storage").f_bavail * 4096 - 200000))
    leaving = program("exit")
    in_front(owner, PSP)
    assert program("closed").wait(8) == 0
    # The menu that the person came back to says it, from the writer in the background. A
    # power off that is quicker than the writer says it itself, so it comes second here.
    until((RUN / "menu-notice").exists, "nobody says that the save isn't on the card")
    program("save").wait(5)
    assert leaving.wait(2) == 0
    # What stays there makes a power off refuse, and say why (select_shutdown_mode()).
    assert (RUN / "menu-notice").read_text() == "warning 8000 save-not-on-card\n"
    assert [(p / "failed").exists() for p in left()] == [True] and not point(), log()
    owner, _ = psp_next(PSP)
    assert (CHECK / "from").read_text().split() == [left()[0].name, "1"]
    fill.unlink()
    leaving = program("exit")
    in_front(owner, PSP)
    assert program("closed").wait(8) == 0 and program("save").wait(5) == 0 and leaving.wait(2) == 0
    all_gone(group)
    assert not left() and point() == "2" and not (RUN / "menu-notice").exists(), (point(), log())
    return "kept in memory, and written when there was room"


def ds(tools):
    """A DS game has the same compositor and saves itself. What ran before it doesn't count."""
    owner, group = start(tools, "", request=f"1\nx\nTest\n{NDS}\n")
    leaving = program("exit")
    in_front(owner, NDS)
    assert leaving.poll() is None and "end" not in (CHECK / "save").read_text()
    assert program("closed").wait(8) == 0 and leaving.wait(2) == 0
    all_gone(group)
    assert not left()
    return "its save is whole"


PANEL_GAME = f"1\nsnes9x\nTest\n{SNES}\n"


def panel():
    path = CHECK / "panel"
    return path.read_text().split("\n")[:-1] if path.exists() else []


def psp_waits(tools):
    """A card that says no: the menu waits for a PSP game as before."""
    owner, group = start(tools, "", first=False, request=f"1\nx\nTest\n{PSP}\n")
    leaving = program("exit")
    assert owner.wait(8) == 0 and leaving.wait(2) == 0, log()
    assert not leases() and "closed behind the menu" not in log()
    return "the menu waited for the game"


def retroarch(tools):
    """A game in RetroArch, which has the panel to itself: it is taken from it, and the game
    goes on saving. Then the same game at once, and another start of the same."""
    owner, group = start(tools, "", request=PANEL_GAME)
    (CHECK / "slow").write_text("1.5")
    begin = time.monotonic()
    leaving = program("exit")
    in_front(owner, SNES)
    menu = time.monotonic() - begin
    assert menu < 1 and not left() and leaving.poll() is None, menu
    until(lambda: panel() == ["taken", "menu"], f"the panel: {panel()}")
    until((CHECK / "gain-asked").exists, "nobody silenced the game")
    owner, _ = psp_next(SNES)
    assert (CHECK / "from").read_text().split() == [left()[0].name, "1"], (CHECK / "from").read_text()
    assert leaving.wait(2) == 0
    (CHECK / "looked-at").touch()   # another program has the display open for a moment
    leaving = program("exit")
    in_front(owner, SNES)
    assert program("closed").wait(8) == 0 and program("save").wait(10) == 0 and leaving.wait(2) == 0
    all_gone(group)
    assert panel()[2:] == ["taken", "somebody looks", "menu"], panel()
    assert not left() and point(SNES) == "2" and not (RUN / "menu-notice").exists(), log()
    return f"the owner was back after {menu * 1000:.0f} ms, and both positions were written"


def retroarch_full(tools):
    """The card refuses the game's own save. It lies in memory without a writer, and the menu is
    long up: it is said at once, and a game that saves well afterwards doesn't take it back."""
    owner, group = start(tools, "", request=PANEL_GAME)
    notice = RUN / "menu-notice"
    (CHECK / "battery").touch()
    leaving = program("exit")
    in_front(owner, SNES)
    assert not notice.exists()
    assert program("closed").wait(8) == 0 and program("save").wait(5) == 0 and leaving.wait(2) == 0
    assert notice.read_text() == "warning 8000 save-not-on-card\n", log()
    kept = left()
    assert [sorted(p.name for p in claim.iterdir()) for claim in kept] == [["1.data", "1.path"]]
    (CHECK / "battery").unlink()
    owner, _ = psp_next(SNES)
    leaving = program("exit")
    in_front(owner, SNES)
    assert program("closed").wait(8) == 0 and program("save").wait(5) == 0 and leaving.wait(2) == 0
    all_gone(group)
    assert point(SNES) == "1" and left() == kept and notice.exists(), log()
    # Once nothing is left that the card refused, an unread message goes too.
    shutil.rmtree(kept[0])
    assert program("save").wait(5) == 0 and not notice.exists()
    return "said at once, and as long as it is true"


def retroarch_waits(tools):
    """On a card that says no, and with a game that doesn't own the display."""
    owner, group = start(tools, "", request=PANEL_GAME)
    (CHECK / "not-master").touch()
    leaving = program("exit")
    time.sleep(1)
    assert owner.poll() is None and not CLOSING.exists() and RECORD.exists() and panel() == ["refused"]
    assert owner.wait(5) == 0 and leaving.wait(2) == 0 and program("save").wait(5) == 0, log()
    assert point(SNES) == "1" and not leases()
    (CHECK / "not-master").unlink()
    Path("/storage/bird-data/Bird/dev/menu-waits").touch()
    owner, _ = psp_next(SNES)
    assert not (RUN / "menu-first").exists()
    leaving = program("exit")
    time.sleep(1)
    assert owner.poll() is None and not CLOSING.exists() and panel() == ["refused"]
    assert owner.wait(5) == 0 and leaving.wait(2) == 0 and program("save").wait(5) == 0, log()
    assert point(SNES) == "2" and not leases() and "closed behind the menu" not in log()
    return "the menu waited for the game"


def retroarch_closer_dies(tools):
    """Who takes over needs nothing of the display. The game saves to its end."""
    owner, group = start(tools, "", request=PANEL_GAME)
    leaving = program("exit")
    in_front(owner, SNES)
    leaving.kill()
    leaving.wait()
    assert program("closed").wait(8) == 0 and program("save").wait(5) == 0
    all_gone(group, logged=False)
    assert point(SNES) == "1", log()
    return "somebody else saw it out"


def waits_as_before(tools, first, extra="", silent=False):
    owner, group = start(tools, "saves 2", extra, first)
    if silent:
        (CHECK / "silent").touch()
    begin = time.monotonic()
    leaving = program("exit")
    time.sleep(1)
    assert owner.poll() is None and not CLOSING.exists() and RECORD.exists()
    assert owner.wait(5) == 0 and leaving.wait(2) == 0, log()
    assert time.monotonic() - begin > 1.9 and not leases()
    assert (CHECK / "save").read_text().endswith("end asked=1")
    assert "closed behind the menu" not in log()
    return "the menu waited for the port"


def off(tools):
    """A card that says no: nothing changes."""
    return waits_as_before(tools, False)


def silent(tools):
    """A compositor that doesn't answer still shows the port."""
    return waits_as_before(tools, True, silent=True)


def old_buttons(tools):
    """The old kind of controller file can't be made silent: it would go on hearing them."""
    Path("/dev/input/js7").touch()
    return waits_as_before(tools, True, "exec 7</dev/input/js7")


def buttons(tools):
    """Nearly every port has a program that turns buttons into keys. It hears no more of them."""
    Path("/dev/input/event98").touch()
    owner, group = start(tools, "saves 1", "exec 7</dev/input/event98")
    leaving = program("exit")
    in_front(owner)
    assert (CHECK / "deafened").exists()
    assert leaving.wait(8) == 0, log()
    all_gone(group)
    return "the port heard no more buttons"


def refuses(tools):
    """The same with one that says no. Here it isn't a controller at all."""
    Path("/dev/input/event97").touch()
    return waits_as_before(tools, True, "exec 7</dev/input/event97")


def deaf(tools):
    """It goes on with its pictures instead of ending: four seconds, as always."""
    owner, group = start(tools, "deaf")
    (CHECK / "draws").touch()
    begin = time.monotonic()
    leaving = program("exit")
    in_front(owner)
    assert leaving.wait(12) == 0 and 4 <= time.monotonic() - begin < 8, log()
    assert "action=kill" in EXIT_LOG.read_text()
    all_gone(group, whole=False)
    return "ended after its limit"


def packs(tools):
    """It computes for six seconds before it writes its save. Behind the menu it may."""
    owner, group = start(tools, "packs 6")
    leaving = program("exit")
    in_front(owner)
    assert leaving.wait(15) == 0
    all_gone(group)
    return "its save is whole"


def closer_dies(tools):
    """Who waits next takes over. The port isn't asked twice."""
    owner, group = start(tools, "saves 3")
    leaving = program("exit")
    in_front(owner)
    leaving.kill()
    leaving.wait()
    begin = time.monotonic()
    waits = [program("closed") for _ in range(2)]
    time.sleep(.3)
    with CLOSING.open() as f:
        try:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            raise AssertionError("nobody took over")
        except BlockingIOError:
            pass
    assert [w.wait(8) for w in waits] == [0, 0] and time.monotonic() - begin > 2
    all_gone(group, logged=False)
    return "somebody else saw it out"


def nobody_closes(tools):
    """The same with a person in the menu: only the file's end lets the game they chose
    start. The supervisor's own loop, and its menu is a program that waits like ours."""
    owner, group = start(tools, "saves 3")
    leaving = program("exit")
    in_front(owner)
    text = (ROOT / "kernel/rocknix/stock-root/supervisor.sh").read_text()
    parts = [re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", text, re.M | re.S)[0]
             for name in ("closing_wait", "closing_watch", "reap_launcher")]
    menu = CHECK / "menu"
    menu.write_text(f"#!/bin/sh\ntouch {CHECK}/menu-there\nwhile [ -e {CLOSING} ]; do sleep .02; done\nexit 10\n")
    menu.chmod(0o755)
    begin = time.monotonic()
    shell = subprocess.Popen(["bash", "-c", "".join((
        "command_not_found_handle() { :; }\n", *parts, f"CLOSING={CLOSING}\nCONTENT_CLIENT={CHECK}/bin/bird-scope\n",
        f"LAUNCHER={menu}\nFIRST_FRAME=/none\nrun_games() {{ exit 0; }}\n", text[text.rindex("\nwhile :; do\n"):]))],
                             start_new_session=True)
    until((CHECK / "menu-there").exists, "no menu")
    time.sleep(.2)
    leaving.kill()
    leaving.wait()
    try:
        assert shell.wait(8) == 0 and 1 < time.monotonic() - begin < 5
    except subprocess.TimeoutExpired:
        os.killpg(shell.pid, signal.SIGKILL)
        raise
    all_gone(group, logged=False)
    return "the chosen game was let go"


def owner_dies(tools):
    """The game's owner is gone before it hears. What cleans up after it leaves the port alone."""
    owner, group = start(tools, "saves 3")
    owner.send_signal(signal.SIGSTOP)
    leaving = program("exit")
    until(CLOSING.exists, "the port did not close behind the menu")
    until(lambda: not RECORD.exists(), "its record stayed")
    owner.kill()
    owner.wait()
    assert len(leases()) == 2
    program("recover").wait(5)
    assert leases() == [CLOSING] and leaving.poll() is None and "end" not in (CHECK / "save").read_text()
    assert leaving.wait(8) == 0
    all_gone(group)
    return "the port went on saving"


def another_closes(tools):
    """One at a time. The second one's end is waited for."""
    owner, group = start(tools, "saves 1")
    CLOSING.write_text("version=4\nstate=closing\nunit=bird-content-00000000-1-1.scope\n")
    held = CLOSING.open()
    fcntl.flock(held, fcntl.LOCK_EX)
    # The chord means the menu while one closes, so whoever ends this one names it.
    assert program("exit").wait(2) == 0 and owner.poll() is None and RECORD.exists()
    held.close()
    assert program("closed").wait(5) == 0 and not CLOSING.exists()  # a file that says nothing useful
    assert program("exit").wait(8) == 0 and owner.wait(5) == TOLD
    all_gone(group)
    return "the first file was never replaced"


def switches(tools):
    """Straight to another game: that one comes next, not the menu, and only this one's
    owner can say that it ended well."""
    owner, group = start(tools, "saves 2")
    other = PORT.with_name("Other.sh")
    other.write_text("")
    (CHECK / "pad").touch()
    invocation = re.search(r"[0-9a-f]{32}", RECORD.read_text()).group()
    (LATEST.parents[1] / "state/recent.txt").write_text(f"{other}\n{PORT}\n")
    now = time.clock_gettime(time.CLOCK_BOOTTIME)
    (RUN / "switch-pick").write_text(f"{invocation}\n{int(now * 1000)}\n{other}\n")
    leaving = program("switch")
    time.sleep(1)
    assert owner.poll() is None and not CLOSING.exists() and (RUN / "switch-wanted").exists(), log()
    code = owner.wait(5)
    assert code != TOLD and leaving.wait(2) == 0, (code, log())
    assert (RUN / "switch-next").read_text() == f"3\nportmaster\nOTHER\n{other}\n", repr((RUN / "switch-next").read_text())
    assert not leases() and not (RUN / "switch-wanted").exists()
    assert (CHECK / "save").read_text().endswith("end asked=1")
    return "the next game was confirmed"


CASES = [saves, psp, psp_again, psp_another, psp_full, psp_waits, ds, retroarch, retroarch_full, retroarch_waits, retroarch_closer_dies, off, silent, buttons, old_buttons, refuses, deaf, packs, closer_dies, nobody_closes, owner_dies,
         another_closes, switches]


def main():
    def skip(reason):
        print(f"SKIP: {reason}")
        sys.exit(77)
    if sys.platform != "linux" or os.getuid() or not CGROUP:
        skip("needs root on Linux and cgroup2")
    if subprocess.run(["unshare", "-mn", "mount", "-t", "tmpfs", "tmpfs", "/mnt"], stderr=subprocess.DEVNULL).returncode:
        skip("mounts of one's own aren't allowed here")
    # The compositor lets go of every game that has a kind, and the owner marks just those. The
    # stand-in below can't see it: a list of kinds there once left DS games out.
    kiosk = (ROOT / "kernel/rocknix/stock-root/bird-kiosk.c").read_text()
    leave = kiosk[kiosk.index("static void leave("):]
    leave = leave[:leave.index("\n}\n")]
    assert "!*kiosk->game_kind" in leave and 'game_kind, "' not in leave
    owner = (ROOT / "tools/system/bird-run.h").read_text()
    kinds = re.findall(r'g->app == (\w+) \? "BIRD_GAME_KIND=(\w+)"', owner)
    marks = owner[owner.index("static void menu_may_come_first("):]
    marks = re.findall(r"g->app == (\w+)", marks[:marks.index("\n}\n")])
    assert sorted(app for app, _ in kinds) == sorted(marks) == ["DS", "PORT", "PSP"], (kinds, marks)
    probe = CGROUP / f"bird-menu-first-{os.getpid()}"
    try:
        probe.mkdir()
        probe.rmdir()
    except OSError as error:
        skip(f"needs a writable cgroup2: {error}")
    from systemd_fixture import systemd_flags
    cc, flags, libs = systemd_flags()
    made = [p for p in map(Path, ("/dev/input", "/storage", "/flash", "/run/bird", "/run/0-runtime-dir",
                                CGROUP / "system.slice", *CORES)) if not p.exists()]
    for path in made:
        path.mkdir()
    programs_made = [p for p in (PPSSPP, RETROARCH, *DRASTIC) if not p.exists()]
    for path in programs_made:
        path.touch()
    try:
        with tempfile.TemporaryDirectory() as name:
            tools = Path(name, "tools")
            tools.mkdir()
            Path(name, "content-tuples.h").write_text(subprocess.run(
                ["bash", ROOT / "tools/system/content-tuples.sh", ROOT / "kernel/rocknix/stock-root/run-content.sh"],
                check=True, capture_output=True, text=True).stdout)
            Path(name, "game.c").write_text(GAME)
            Path(name, "scope.c").write_text(CONTROLLER)
            subprocess.run([cc, "-O1", "-Wall", "-Wextra", "-Werror", "-o", tools / "game", Path(name, "game.c")], check=True)
            subprocess.run([cc, *flags, "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-format-truncation",
                            f'-DCGROUP_SLICE="{CGROUP}/system.slice/"', '-DGAIN_PROGRAM="/run/bird/check/gain"',
                            '-DDISPLAY_CARD="/run/bird/check/card1"', '-DPANEL="/run/bird/check/fb0"',
                            '-DSAVE_VOLUMES="/storage"', '-DSWITCH_PAD="/run/bird/check/pad"',
                            '-DSWITCH_VIEW="/run/bird/check/view"', "-Wl,--wrap=ioctl", f"-I{name}", f"-I{ROOT}",
                            "-o", tools / "bird-scope", Path(name, "scope.c"), *libs], check=True)
            wanted = [c for c in CASES if len(sys.argv) < 2 or c.__name__ in sys.argv[1:]]
            runs = [(c, subprocess.Popen(["unshare", "-mn", "--propagation", "private", sys.executable, "-B", __file__,
                                          "--case", c.__name__, tools], stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True)) for c in wanted]
            failed = 0
            for case, run in runs:
                text = run.communicate(timeout=120)[0]
                failed += run.returncode != 0
                print(f"{'ok' if not run.returncode else 'FAILED'} - {case.__name__}: {text.strip()}", flush=True)
            if failed:
                sys.exit(1)
    finally:
        for path in programs_made:
            path.unlink()
        for path in made:
            for left in path.iterdir() if path == Path("/dev/input") else ():
                left.unlink()
            path.rmdir()
    print("a game that closes behind the menu: PASS")


def one(name, tools):
    before = set(CGROUP.glob("bird-menu-first-*"))
    try:
        print(globals()[name](tools))
    finally:
        subprocess.run(["umount", CGROUP / "system.slice"], stderr=subprocess.DEVNULL)
        group = CGROUP / f"bird-menu-first-{os.getpid()}"
        assert group not in before or not group.exists()
        if group.exists():
            (group / "cgroup.kill").write_text("1")
            for _ in range(200):
                for path in (*group.glob("*/"), group):
                    try:
                        path.rmdir()
                    except OSError:
                        pass
                if not group.exists():
                    break
                time.sleep(.02)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--case"]:
        one(sys.argv[2], sys.argv[3])
    else:
        main()
