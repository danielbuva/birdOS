"""Run whole game sessions through bird-scope with a stand-in frontend.

Use only in a disposable root: it binds a script over /usr/bin/retroarch."""
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

RUN = Path("/run/bird")
REQUEST = RUN / "bird-launch-request"
RECORD = RUN / "content-session.pid"
OSD = RUN / "osd-target"
DATA = Path("/storage/bird-data")
LATEST = DATA / "Bird/log/stock-root-content-latest.log"
GAME = "/storage/roms/GB/It's a \"test\" (A & B).gb".replace('"', "")
WORK = RUN / "check-run"
FRONTEND = r'''#!/bin/bash
[ "$1" = --bird-session ] || exit 99
exec >>/var/log/exec.log 2>&1
cat /proc/$$/environ | tr '\0' '\n' >/run/bird/check-run/env
printf '%s\n' "$@" >/run/bird/check-run/args
readlink /proc/self/fd/* >/run/bird/check-run/fds
cat /proc/self/cgroup >/run/bird/check-run/group
cp /run/bird/content-session.pid /run/bird/check-run/record
echo "frontend output"
. /run/bird/check-run/mode
'''


def leases():
    return list(RUN.glob("content-runner-*.state"))


def until(condition, what, limit=10):
    end = time.monotonic() + limit
    while not condition():
        assert time.monotonic() < end, what
        time.sleep(.01)


def alive(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


def scopes():
    return subprocess.run(["systemctl", "list-units", "--all", "--plain", "--no-legend",
                           "bird-content-*.scope"], capture_output=True, text=True, check=True).stdout


def clean():
    assert not RECORD.exists() and not leases() and not OSD.exists()
    try:
        until(lambda: not scopes(), "scope left behind")
    except AssertionError:
        for unit in scopes().split()[:1]:
            group = Path("/sys/fs/cgroup/system.slice", unit)
            print(scopes(), subprocess.run(["systemctl", "show", unit], capture_output=True, text=True).stdout,
                  subprocess.run(["systemctl", "list-jobs"], capture_output=True, text=True).stdout,
                  group.exists() and [(x, (group / x).read_text()) for x in ("cgroup.events", "cgroup.procs")],
                  flush=True)
        raise


def prepare():
    """What an earlier game through the script leaves behind."""
    config = Path("/storage/.config/retroarch/retroarch.cfg")
    keys = {"video_fullscreen_x": "0", "video_fullscreen_y": "0", "network_cmd_enable": "true",
            "network_cmd_port": "55355", "config_save_on_exit": "false"}
    lines = [x for x in config.read_text().splitlines() if x.split(" ")[0] not in keys
             and not re.match(r"input_player\d", x)]
    config.write_text("\n".join(lines + [f'{k} = "{v}"' for k, v in keys.items()]) + "\n")
    options = config.with_name("config") / "Gambatte/Gambatte.opt"
    options.parent.mkdir(parents=True, exist_ok=True)
    options.write_text('gambatte_up_down_allowed = "disabled"\n')
    state = DATA / "Bird/state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "save-profile").write_text("bird-saves-v1\n")
    (DATA / "Bird/log").mkdir(exist_ok=True)


def check(client, helper):
    def start(mode, request=None):
        for p in WORK.iterdir():
            p.unlink()
        (WORK / "mode").write_text(mode)
        REQUEST.write_text(request or f"1\ngambatte_libretro.so\nTest\n{GAME}\n")
        return subprocess.Popen([client, "run", REQUEST], env={"PATH": "/usr/bin", "ODD": "1"})

    def playing():
        until((WORK / "ready").exists, "frontend did not start")
        pid = int((WORK / "ready").read_text())
        assert alive(pid) and RECORD.exists() and len(leases()) == 1
        return pid

    stay = "trap 'echo saved >/run/bird/check-run/saved; exit 0' TERM; " \
           "echo $$ >/run/bird/check-run/r; mv /run/bird/check-run/r /run/bird/check-run/ready; " \
           "while :; do sleep .05; done"

    # An ordinary exit, its status, arguments, environment and log.
    for code in (0, 3, 75):
        status = start(f"exit {code}").wait(30)
        assert status == (1 if code == 75 else code), (status, LATEST.exists() and LATEST.read_text())
        clean()
        assert not REQUEST.exists()
    args = (WORK / "args").read_text().splitlines()
    owner = re.fullmatch(r"/storage/bird-data/Saves/(gambatte_p1_[0-9a-f]{64}_[0-9a-f]{64})/(GB/.*)", args[4])
    assert args[:4] == ["--bird-session", "gb", "gambatte", GAME] and owner, args
    assert owner[2] == GAME.removeprefix("/storage/roms/")
    assert args[5] == f"/storage/bird-data/States/{owner[1]}/{owner[2]}"
    assert Path(args[4]).is_dir() and Path(args[5]).is_dir()
    record = dict(x.split("=", 1) for x in (WORK / "record").read_text().splitlines())
    assert record["state"] == "active" and record["control_group"] in (WORK / "group").read_text()
    env = dict(x.split("=", 1) for x in (WORK / "env").read_text().splitlines())
    assert env.pop("INVOCATION_ID") == record["invocation_id"]
    assert env.pop("BIRD_PROVIDER_SAVES") == args[4] and env.pop("BIRD_PROVIDER_STATES") == args[5]
    assert "gambatte_p1_" + env.pop("BIRD_PROVIDER_ID") == owner[1]
    assert (env.pop("BIRD_PROVIDER_CORE"), env.pop("BIRD_PROVIDER_DIR"), env.pop("LIBRETRO_DIRECTORY")) \
        == ("gambatte", "/usr/lib/libretro", "/usr/lib/libretro")
    assert env.pop("DRIRC_CONFIGDIR") == "/dev/null"
    for name in ("PWD", "SHLVL", "_", "OLDPWD"):
        env.pop(name, None)
    # Only names and paths that the script path would have given the game.
    text = subprocess.run(["env", "-i", "bash", "-c", ". /etc/profile; env -0"],
                          capture_output=True, text=True, check=True).stdout
    expected = dict(x.split("=", 1) for x in text.split("\0") if x)
    for name in list(expected):
        if name.startswith(("BOX64_", "BOX86_")) or name in (
                "PWD", "SHLVL", "_", "OLDPWD", "PS1", "OS_VERSION", "OS_BUILD", "HOSTNAME",
                "EDITOR", "SYSTEMD_COLORS"):
            del expected[name]
    expected.update(LANG="C.UTF-8", USER="root", TERM="linux")
    # The guest is not an RG34XX-SP.
    expected["QUIRK_DEVICE"] = env["QUIRK_DEVICE"]
    assert env == expected, sorted(set(env.items()) ^ set(expected.items()))
    log = LATEST.read_text()
    stages = re.findall(r"^Bird content stage=([\w-]+) uptime=\d+\.\d\d$", log, re.M)
    assert stages == ["session-start", "guard-ready", "contract-ready", "kms-direct",
                      "services-start", "services-ready", "provider-start",
                      "provider-returned", "cleanup-start", "cleanup-complete"], log
    assert "frontend output\n--- end" in log and "class=exit-75" in log
    print("PASS session, status, arguments, environment and log", flush=True)

    # The exit control ends the game through the published record.
    job = start(stay)
    pid = playing()
    assert OSD.read_text() == "retroarch\n"
    assert subprocess.run(["/bin/sh", helper], timeout=12).returncode == 0
    assert job.wait(10) == 0 and (WORK / "saved").exists() and not alive(pid)
    clean()

    # A stopping supervisor gives the game its save, then reports the signal.
    job = start(stay)
    pid = playing()
    job.send_signal(signal.SIGTERM)
    assert job.wait(10) == 143 and (WORK / "saved").exists() and not alive(pid)
    clean()

    # A process that outlives RetroArch still owns the panel.
    job = start("setsid sleep 1.5 & exit 0")
    begin = time.monotonic()
    assert job.wait(10) == 0 and time.monotonic() - begin > 1.3
    clean()
    print("PASS exit control, signal and descendant", flush=True)

    # A killed owner leaves one exact scope. Nobody touches a live one.
    job = start(stay)
    pid = playing()
    subprocess.run([client, "recover"], check=True, timeout=10)
    assert alive(pid) and RECORD.exists() and job.poll() is None
    job.kill()
    job.wait()
    assert alive(pid) and len(leases()) == 1
    subprocess.run([client, "recover"], check=True, timeout=10)
    assert (WORK / "saved").exists() and not alive(pid)
    clean()

    # Kill the owner throughout a launch. The game either never runs or is
    # on record. Nothing survives recovery.
    begin = time.monotonic()
    job = start(stay)
    playing()
    span = (time.monotonic() - begin) * 1.3
    job.send_signal(signal.SIGTERM)
    job.wait(10)
    started, points = 0, 24
    for step in range(points):
        job = start(stay)
        time.sleep(step * span / points)
        job.kill()
        job.wait()
        # An exec already authorized finishes in this time.
        time.sleep(span)
        started += (WORK / "args").exists()
        subprocess.run([client, "recover"], check=True, timeout=10, stdout=subprocess.DEVNULL)
        clean()
        if (WORK / "ready").exists():
            assert not alive(int((WORK / "ready").read_text()))
    assert 0 < started < points, started
    print(f"PASS recovery after a kill at {points} points, {started} with a game", flush=True)

    # Everything else is the script's. Declining leaves no trace.
    config = Path("/storage/.config/retroarch/retroarch.cfg")
    saved = config.read_text()
    flag, extra = DATA / "Bird/dev/retroarch-sway", Path("/storage/.config/profile.d/500-mine")
    flag.parent.mkdir(parents=True, exist_ok=True)

    def declined(request=None):
        before = LATEST.read_bytes()
        job = start("exit 0", request)
        assert job.wait(10) == 75 and REQUEST.exists() and not (WORK / "args").exists()
        assert LATEST.read_bytes() == before
        clean()

    for request in ("1\nx\nx\n/storage/roms/GB/a.gb", "1\nx\nx\n/storage/roms/GB/a.gb\nmore\n",
                    "3\nx\nx\n/storage/roms/Ports/a.sh\n", "1\nx\nx\n/storage/roms/GB/../a.gb\n",
                    "1\nx\nx\n/storage/roms/NDS/a.nds\n", "1\nx\nx\n/storage/roms/GB/a.sh\n",
                    "1\nx\nx\n/storage/roms/MSX/a.rom\n", "6\nx\nx\n/storage/media/a.mkv\n",
                    "1\nx\nx\n/storage/roms/GBX/a.gb\n", "1\nx\nx\n/storage/roms/GB\n", "--portmaster\n"):
        declined(request)
    for path in (flag, extra):
        path.write_text("")
        declined()
        path.unlink()
    try:
        for text in (saved.replace('video_fullscreen_x = "0"', 'video_fullscreen_x = "640"'),
                     saved + '\ninput_player1_a = "3"\n', saved + '\nconfig_save_on_exit = "true"\n',
                     saved + '\n#include "/tmp/x"\n'):
            config.write_text(text)
            declined()
    finally:
        config.write_text(saved)
    link = DATA / "Saves" / owner[1]
    link.rename(str(link) + ".real")
    link.symlink_to(str(link) + ".real")
    assert start("exit 0").wait(10) == 1 and not (WORK / "args").exists()
    clean()
    link.unlink()
    Path(str(link) + ".real").rename(link)
    print("PASS declined requests, settings and a linked save folder", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 3 or not __debug__ or os.geteuid() or RECORD.exists() or leases():
        raise SystemExit("use a disposable root with no active content and checks enabled")
    WORK.mkdir()
    prepare()
    stand_in = RUN / "check-frontend"
    stand_in.write_text(FRONTEND)
    stand_in.chmod(0o755)
    subprocess.run(["mount", "--bind", stand_in, "/usr/bin/retroarch"], check=True)
    try:
        check(*sys.argv[1:])
    finally:
        subprocess.run(["umount", "/usr/bin/retroarch"], check=True)
