"""Run whole game sessions through bird-scope with a stand-in frontend.

Use only in a disposable root: it binds a script over /usr/bin/retroarch."""
import os
import faulthandler
import fcntl
import re
import shutil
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
# Under bird-init (PID 1) bird-scope talks to it directly, not to systemd.
NATIVE = Path("/run/bird/init.sock").exists()
FRONTEND = r'''#!/bin/bash
[ "$1" = @FIRST@ ] || exit 99
exec >>/var/log/exec.log 2>&1
cat /proc/$$/environ | tr '\0' '\n' >/run/bird/check-run/env
printf '%s\n' "$@" >/run/bird/check-run/args
readlink /proc/self/fd/* >/run/bird/check-run/fds
cat /proc/self/cgroup >/run/bird/check-run/group
cp /run/bird/content-session.pid /run/bird/check-run/record
if [ -S /var/run/0-runtime-dir/wayland-1 ]; then
    python3 -I -c 'import socket; socket.socket(socket.AF_UNIX).connect("/var/run/0-runtime-dir/wayland-1"); print("connected")' >/run/bird/check-run/display
fi
echo "frontend output"
. /run/bird/check-run/mode
'''

KIOSK_READY = RUN / "kiosk-ready"
DISPLAY_SOCKET = Path("/var/run/0-runtime-dir/wayland-1")
STAY = "trap 'echo saved >/run/bird/check-run/saved; exit 0' TERM; " \
       "echo $$ >/run/bird/check-run/r; mv /run/bird/check-run/r /run/bird/check-run/ready; " \
       "while :; do sleep .05; done"
KIOSK = r'''#!/bin/bash
# The real one stops on a signal, removes its file and keeps the lock.
trap 'rm -f /run/bird/kiosk-ready; exit 0' TERM
echo $$ >/run/bird/check-run/kiosk
tr '\0' '\n' </proc/$$/environ >/run/bird/check-run/kiosk-env
[ ! -e /run/bird/check-run/kiosk-fails ] || exit 1
sleep .1
echo ready >/run/bird/kiosk-ready.tmp
mv /run/bird/kiosk-ready.tmp /run/bird/kiosk-ready
while :; do sleep .05; done
'''
PSP_GAME = "/storage/roms/PSP/A (B) & C.cso"
PSP_INI = Path("/storage/.config/ppsspp/PSP/SYSTEM/ppsspp.ini")
SYSTEM_CFG = Path("/storage/.config/system/configs/system.cfg")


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
    assert not RECORD.exists() and not leases() and not OSD.exists() and not KIOSK_READY.exists()
    if (WORK / "kiosk").exists():
        assert not alive(int((WORK / "kiosk").read_text()))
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
    # In the intact seed guest, a first launch must work without a
    # previous script run. Only the installer selects the save profile.
    if not (RUN / "check-fresh").exists():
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


def check_packs(client):
    """Direct split guest only. The small fake flash stands in for post-flash."""
    import hashlib
    flash = Path("/flash/bird")
    release = "v6.23-source"
    root = flash.parent / "bird-releases" / release
    source = flash / "core-gambatte.birdpack"
    pack = DATA / "Bird/runtime" / release / "packs" / source.name
    mounted = RUN / "packs/core-gambatte"
    provider = mounted / "usr/lib/libretro"
    routes = flash / "core-routes.tsv"
    manifest = root / "deploy-manifest.tsv"
    (root / "bird").mkdir(parents=True)
    assert not mounted.exists()
    prepare()
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    rows = (flash / "check-pack.tsv").read_text().splitlines()
    assert rows[:3] == ["birdpack\t1", "id\tcore-gambatte", f"release\t{release}"]
    info, binary = [x.split("\t")[2] for x in rows[3:]]
    header = f"bird-core-routes\t1\t{release}\n"
    row = f"GB\tgambatte\tcore-gambatte\t{digest}\t{binary}\t{info}\n"
    title = GAME.removeprefix("/storage/roms/")
    (WORK / "mode").write_text("exit 0")
    stand_in = WORK / "frontend"
    stand_in.write_text(FRONTEND.replace("@FIRST@", "--bird-session"))
    stand_in.chmod(0o755)
    target = "/usr/bin/retroarch"

    def run(code, stage=None, game=GAME):
        for name in ("record", "args", "env", "group"):
            (WORK / name).unlink(missing_ok=True)
        REQUEST.write_text(f"1\ngambatte_libretro.so\nTest\n{game}\n")
        status = subprocess.run([client, "run", REQUEST], timeout=25).returncode
        assert status == code, (status, code, LATEST.exists() and LATEST.read_text())
        assert REQUEST.exists() == (code == 75)
        assert not leases() and not RECORD.exists()
        if code:
            assert not (WORK / "args").exists() and not (WORK / "record").exists()
            return
        clean()
        log = LATEST.read_text()
        assert f"stage=pack-{stage} " in log, log
        record = dict(x.split("=", 1) for x in (WORK / "record").read_text().splitlines())
        assert record["state"] == "active" and record["control_group"] in (WORK / "group").read_text()
        args = (WORK / "args").read_text().splitlines()
        assert args == ["--bird-session", "gb", "gambatte", game,
                        str(DATA / "Saves/gambatte_p2" / title), str(DATA / "States/gambatte_p2_s1" / title)], args
        env = dict(x.split("=", 1) for x in (WORK / "env").read_text().splitlines())
        assert env["BIRD_PROVIDER_ID"] == binary + "_" + info
        assert env["BIRD_PROVIDER_DIR"] == env["LIBRETRO_DIRECTORY"] == str(provider)
        assert env["BIRD_PROVIDER_SAVES"] == args[4] and env["BIRD_PROVIDER_STATES"] == args[5]
        assert env["INVOCATION_ID"] == record["invocation_id"]
        for ext, sha in (("so", binary), ("info", info)):
            leaf = provider / ("gambatte_libretro." + ext)
            assert leaf.samefile(Path("/usr/lib/libretro") / leaf.name)
            assert hashlib.sha256(leaf.read_bytes()).hexdigest() == sha

    def table(text):
        routes.write_text(text)
        sha = hashlib.sha256(routes.read_bytes()).hexdigest()
        manifest.write_text(f"file\tbird/core-routes.tsv\t644\t{routes.stat().st_size}\t{sha}\n")

    subprocess.run(["mount", "--bind", stand_in, target], check=True)
    try:
        shutil.copyfile(source, pack)
        manifest.touch()
        run(75)  # legacy verified shell
        routes.write_text(header + row)
        os.link(routes, root / "bird" / routes.name)
        run(1)  # stray table absent from the signed inventory
        for invalid in (header, header + row * 2, header + row[:-1], header + row + "extra\n",
                        header + row.replace("core-gambatte", "../core-gambatte"),
                        header + row.replace(info, info.upper()), header.replace("source", "old") + row,
                        header + row.replace("GB", "GBC") + row,
                        header + row + row.replace("GB", "GBC").replace(info, binary),
                        header + row + "\x00", "x" * 16384):
            table(invalid)
            run(1)
        table(header + row)
        pack.unlink()
        run(1)
        pack.symlink_to(source)
        run(1)
        pack.unlink()
        pack.write_bytes(b"bad")
        run(1)
        assert not mounted.is_mount()
        shutil.copyfile(source, pack)
        run(1, game=GAME.replace("/GB/", "/GBC/"))
        assert not mounted.is_mount()
        run(0, "verified")
        table(header + row + row.replace("GB", "GBC"))
        run(0, "reused")
        # The archive digest is a permission even for a mounted core.
        table(header + row.replace(digest, binary))
        run(1)
        table(header + row)
        run(1, game=GAME.replace("/GB/", "/GBC/"))
        # Neither a changed pair nor a bind over one verified leaf is usable.
        table(header + row.replace(binary, info))
        run(1)
        table(header + row)
        leaf = provider / "gambatte_libretro.info"
        subprocess.run(["mount", "--bind", stand_in, leaf], check=True)
        try:
            run(1)
        finally:
            subprocess.run(["umount", leaf], check=True)
        # A different mount of the same archive has a new mount ID.
        subprocess.run(["umount", mounted], check=True)
        subprocess.run(["mount", "-t", "squashfs", "-o", "loop,ro,nodev,nosuid", pack, mounted], check=True)
        run(0, "verified")
        run(0, "reused")
        print("PASS selected split core, cold and warm, private scope and matching save owner")
    finally:
        subprocess.run(["umount", target], check=True)


def check_late_volume(sink, identity, pulse, inspect):
    """Hold the original controller read after the preference snapshot."""
    assert "rootfstype=ramfs" in Path("/proc/cmdline").read_text()
    script = "/flash/bird/check-volume.sh"
    owner = Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()[19]
    token = f"deadbeef-{os.getpid()}-{owner}"
    lease = RUN / f"content-runner-{token}.state"
    mixer, waiting, hold = (RUN / f"volume-{s}" for s in ("mixer", "waiting", "hold"))
    mixer.write_text("""#!/bin/sh
case "$*" in
    *Jack*)
        : >/run/bird/volume-waiting
        while [ -e /run/bird/volume-hold ]; do sleep .01; done
        echo '  : values=off' ;;
    *Switch*) echo '  : values=on' ;;
esac
""")
    mixer.chmod(0o755)
    original = SYSTEM_CFG.read_bytes()
    assert not lease.exists()
    subprocess.run(["mount", "--bind", mixer, "/usr/bin/amixer"], check=True)
    try:
        for header in ("version=2\narmed=1", "version=3"):
            for expired, key in ((True, False), (False, True), (True, True)):
                SYSTEM_CFG.write_text("audio.volume=30\n")
                pulse("set-sink-mute", sink, "1")
                pulse("set-sink-volume", sink, "80%")
                assert inspect(sink) == (identity, 80, "yes")
                lease.write_text(f"{header}\nsession_token={token}\n")
                waiting.unlink(missing_ok=True)
                hold.touch()
                with subprocess.Popen([script, "restore", token]) as worker:
                    try:
                        until(waiting.exists, "restore never reached mixer", 3)
                        if expired:
                            lease.unlink()
                        if key:
                            subprocess.run([script, "up"], check=True, timeout=4)
                        stamp = SYSTEM_CFG.stat().st_mtime_ns
                    finally:
                        hold.unlink()
                    assert worker.wait(timeout=5) == 0
                assert inspect(sink) == (identity, 35 if key else 80, "no" if key else "yes")
                assert SYSTEM_CFG.read_text().strip() == f"audio.volume={35 if key else 30}"
                assert SYSTEM_CFG.stat().st_mtime_ns == stamp
                lease.unlink(missing_ok=True)
    finally:
        subprocess.run(["umount", "/usr/bin/amixer"], check=True)
        for path in (lease, mixer, waiting, hold):
            path.unlink(missing_ok=True)
        SYSTEM_CFG.write_bytes(original)
    print("PASS delayed restore, expired lease and newer key on both owner formats", flush=True)


def check_held_gain(sink, identity, pulse, inspect):
    """The owner can leave while Pulse still holds the gain reply."""
    for action in ("live", "disarm", "exit", "replace", "remove"):
        pulse("set-sink-mute", sink, "1")
        pulse("set-sink-volume", sink, "80%")
        with subprocess.Popen(["sleep", "9"]) as owner:
            start = Path(f"/proc/{owner.pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
            token = f"deadbeef-{owner.pid}-{start}"
            lease = RUN / f"content-runner-{token}.state"

            def publish(header, name=token):
                new = lease.with_suffix(".new")
                new.write_text(f"{header}\nsession_token={name}\n")
                new.replace(lease)

            publish("version=2\narmed=1" if action == "disarm" else "version=3")
            try:
                with subprocess.Popen(["/flash/bird/check-gain", "30", identity, lease], text=True,
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      env=dict(os.environ, BIRD_GAIN_FAULT="held")) as helper:
                    assert helper.stdout.readline() == "held\n"
                    if action == "disarm":
                        publish("version=2\narmed=0")
                    elif action == "exit":
                        owner.kill()
                        owner.wait()
                    elif action == "replace":
                        publish("version=3", "deadbeef-1-22")
                    elif action == "remove":
                        lease.unlink()
                    helper.communicate("\n", timeout=5)
                expected = (0, "no") if action == "live" else (1, "yes")
                assert (helper.returncode, inspect(sink)[2]) == expected, action
            finally:
                lease.unlink(missing_ok=True)
                owner.kill()
    print("PASS a gain reply after the owner left keeps the output muted", flush=True)


def check_gain():
    # Real Pulse protocol on disposable outputs. Never change the gain
    # of a physical output, even if the default changes under the test.
    tool = "/usr/bin/bird-gain"
    one, two = "bird_check_a", "bird_check_b"
    modules = []

    def pulse(*args):
        return subprocess.check_output(["pactl", *args], timeout=5, text=True).strip()

    def select(name):
        pulse("set-default-sink", name)
        until(lambda: pulse("get-default-sink") == name, "default sink did not change")
        return inspect(name)[0]

    def inspect(name):
        actual, identity, volume, mute = subprocess.check_output([tool], text=True, timeout=5).split()
        assert actual == name, (name, actual)
        return identity, int(volume), mute

    def change(*args, status=0, stdin=None):
        rc = subprocess.run([tool, *args], stdin=stdin, timeout=5).returncode
        assert rc == status, (args, rc)

    old = pulse("get-default-sink")
    try:
        for name in (one, two):
            modules.append(pulse("load-module", "module-null-sink", f"sink_name={name}", "channels=2"))
            pulse("set-sink-mute", name, "1")
            pulse("set-sink-volume", name, "80%", "30%")
        a = select(one)
        assert inspect(one) == (a, -1, "yes")
        b = select(two)
        change("30", a, "", status=1)
        change("30", b, "/run/bird/expired", status=1)
        assert inspect(two) == (b, -1, "yes")
        assert pulse("get-sink-mute", one) == "Mute: yes"
        # Only a confirmed write on the original output can release mute.
        # Give the other output the requested gain to catch wrong readback.
        pulse("set-sink-volume", one, "30%")
        pulse("set-sink-volume", two, "80%")
        for fault in ("failed", "ignored", "switched"):
            assert inspect(two) == (b, 80, "yes")
            result = subprocess.run(["/flash/bird/check-gain", "30", b, ""], timeout=5,
                                    text=True, stdout=subprocess.PIPE, env=dict(os.environ, BIRD_GAIN_FAULT=fault))
            assert result.returncode == 1 and result.stdout.strip() == fault, (fault, result)
            expected = one if fault == "switched" else two
            until(lambda: pulse("get-default-sink") == expected, "unexpected output after gain fault")
            assert select(one) == a and inspect(one) == (a, 30, "yes")
            assert select(two) == b and inspect(two) == (b, 80, "yes")
        check_held_gain(two, b, pulse, inspect)
        pulse("set-sink-volume", one, "80%", "30%")
        print("PASS failed, ignored and redirected gain writes leave both outputs muted", flush=True)
        change("101", status=2)
        change("30x", status=2)
        for level in (0, 30, 35, 100):
            pulse("set-sink-mute", two, "1")
            change(str(level), b, "")
            assert inspect(two) == (b, level, "no")
        # A software standby may release only its own mute. Run the
        # real wake helper with a mock state file, without entering standby.
        state = RUN / "standby.state"
        settings = SYSTEM_CFG.read_bytes()
        state.touch(exist_ok=False)
        try:
            SYSTEM_CFG.write_text("audio.volume=30\n")
            with state.open("rb") as receipt:
                assert subprocess.check_output([tool, "audible"], text=True, timeout=5) == b
                change("mute", a, stdin=receipt, status=1)
                assert inspect(two) == (b, 100, "no")
                change("mute", b, stdin=receipt)
                change("audible", status=1)
                assert inspect(two) == (b, 100, "yes")
                # An already admitted restore can release mute after the
                # first observation. Model its final write under the same lock.
                with (RUN / "volume.lock").open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    with subprocess.Popen([tool, "audible"], stdin=receipt, stdout=subprocess.PIPE,
                                          text=True) as observer:
                        syscall = Path(f"/proc/{observer.pid}/syscall")
                        until(lambda: observer.poll() is not None or
                              syscall.read_text().startswith("32 "), "observer did not join flock")
                        pulse("set-sink-mute", two, "0")
                        fcntl.flock(lock, fcntl.LOCK_UN)
                        result, _ = observer.communicate(timeout=3)
                        assert observer.returncode == 0 and result == b, "missed late unmute"
                    # Already audible must not wait for an unrelated writer.
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    assert subprocess.check_output([tool, "audible"], stdin=receipt,
                                                   timeout=1.5, text=True) == b
                    change("mute", b, stdin=receipt)
                assert inspect(two) == (b, 100, "yes")
                # A later close invalidates the open snapshot.
                state.unlink()
                state.touch(exist_ok=False)
                change("wake", b, stdin=receipt, status=1)
                assert inspect(two) == (b, 100, "yes")
            with state.open("rb") as receipt:
                # Without a usable setting the sound comes back at 50, as in bird-volume.sh.
                for setting in ("", "-1", "101", "7.5", "20=30", "40\x00", "x"):
                    SYSTEM_CFG.write_text(f"audio.volume={setting}\n")
                    before = SYSTEM_CFG.read_bytes()
                    change("wake", b, stdin=receipt)
                    assert inspect(two) == (b, 50, "no")
                    assert SYSTEM_CFG.read_bytes() == before
                    pulse("set-sink-mute", two, "1")
                    pulse("set-sink-volume", two, "100%")
                SYSTEM_CFG.write_text("audio.volume=30\nsystem.audio.volume=35\n")
                # Another output is in use by now: only the one standby muted is released.
                assert select(one) == a
                change("wake", b, stdin=receipt)
                assert inspect(one) == (a, -1, "yes")
                assert select(two) == b
                assert inspect(two) == (b, 35, "no")
                for setting, percent in (("system.audio.volume=35\naudio.volume=30", 35),
                                         ("audio.volume=30\naudio.volume=00025\nglobal.audio.volume=0", 25),
                                         ("global.audio.volume=0\naudio.volume=", 0)):
                    pulse("set-sink-mute", two, "1")
                    SYSTEM_CFG.write_text(setting + "\n")
                    before = SYSTEM_CFG.read_bytes()
                    change("wake", b, stdin=receipt)
                    assert inspect(two) == (b, percent, "no")
                    assert SYSTEM_CFG.read_bytes() == before
        finally:
            state.unlink()
            SYSTEM_CFG.write_bytes(settings)
        print("PASS expired standby snapshot, route change and verified wake gain", flush=True)
        check_late_volume(two, b, pulse, inspect)
        pulse("unload-module", modules.pop())
        until(lambda: two not in pulse("list", "short", "sinks"), "output still attached")
        # Policy may choose the codec again. Explicitly select the surviving fixture.
        assert select(one) == a
        change("35", b, "", status=1)
        assert inspect(one) == (a, -1, "yes")
    finally:
        if old and old != "auto_null" and not old.startswith("@"):
            pulse("set-default-sink", old)
        for module in reversed(modules):
            pulse("unload-module", module)
    print("PASS gain, channel mismatch, expired owner, removed and changed outputs", flush=True)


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
        # The kernel must pick the game before anything else when memory ends.
        assert Path(f"/proc/{pid}/oom_score_adj").read_text() == "500\n"
        return pid

    # Hold a real service job. The supervisor must be able to withdraw
    # the launch before the job completes, even with no other bus traffic.
    holding, release = WORK / "waiting", WORK / "release"

    def systemctl(*args):
        subprocess.run(["systemctl", *args], check=True, timeout=15)

    if NATIVE:
        # bird-init has no unit overrides. Hold the one audio process before
        # its Pulse socket (its readiness) through a wrapper over its binary.
        hold = RUN / "check-hold"  # outside WORK, which clean() empties
        hold.mkdir(exist_ok=True)
        real, wrapper = hold / "pipewire", hold / "pipewire-hold"
        shutil.copy2("/usr/bin/pipewire", real)
        wrapper.write_text(f"#!/bin/sh\ntouch {holding}\nwhile ! test -f {release}; do sleep .05; done\n"
                           f'exec -a "$0" {real} "$@"\n')
        wrapper.chmod(0o755)
        systemctl("stop", "pipewire.service")
        subprocess.run(["mount", "--bind", wrapper, "/usr/bin/pipewire"], check=True)
        try:
            job = start("exit 0")
            until(holding.exists, "pipewire was not started")
            job.terminate()
            assert job.wait(2) == 143 and not REQUEST.exists()
            assert not (WORK / "args").exists() and not (WORK / "record").exists()
            clean()
        finally:
            release.touch()
            subprocess.run(["umount", "-l", "/usr/bin/pipewire"], check=True)  # the waiting wrapper may still hold it
            systemctl("start", "pipewire.service")
            shutil.rmtree(hold)
            holding.unlink(missing_ok=True)
            release.unlink(missing_ok=True)
    else:
        override = Path("/run/systemd/system/pipewire.service.d/bird-check.conf")
        systemctl("stop", "pipewire.service")
        override.parent.mkdir(exist_ok=True, parents=True)
        override.write_text(f"[Service]\nExecStartPre=/bin/sh -c 'touch {holding} && "
                            f"while ! test -f {release}; do sleep .05; done'\n")
        try:
            systemctl("daemon-reload")
            job = start("exit 0")
            until(holding.exists, "pipewire was not started")
            job.terminate()
            assert job.wait(2) == 143 and not REQUEST.exists()
            assert not (WORK / "args").exists() and not (WORK / "record").exists()
            clean()
        finally:
            release.touch()
            override.unlink()
            systemctl("start", "pipewire.service")
            systemctl("daemon-reload")
    assert not (WORK / "args").exists()
    print("PASS cancelled while waiting for audio, no frontend", flush=True)

    # Force the early-selection path. Waiting for audio and creating the
    # foreground scope use JobRemoved on the same system bus connection.
    subprocess.run(["systemctl", "stop", "pipewire.service"], check=True, timeout=15)
    assert subprocess.run(["systemctl", "is-active", "-q", "pipewire.service"]).returncode == 3
    status = start("exit 0").wait(30)
    if not (status == 0 and (WORK / "record").is_file()):
        print(LATEST.read_text(), flush=True)  # one short line each for the guest journal
        if NATIVE:
            print(Path("/run/bird/log/init").read_text()[-3000:], flush=True)
    assert status == 0 and (WORK / "record").is_file(), status
    subprocess.run(["systemctl", "is-active", "-q", "pipewire.service"], check=True)
    clean()

    # An ordinary exit, its status, arguments, environment and log.
    for code in (0, 3, 75):
        status = start(f"exit {code}").wait(30)
        assert status == (1 if code == 75 else code), (status, LATEST.exists() and LATEST.read_text())
        clean()
        assert not REQUEST.exists()
    args = (WORK / "args").read_text().splitlines()
    owner = re.fullmatch(r"/storage/bird-data/Saves/(gambatte_p2)/(GB/.*)", args[4])
    assert args[:4] == ["--bird-session", "gb", "gambatte", GAME] and owner, args
    assert owner[2] == GAME.removeprefix("/storage/roms/")
    assert args[5] == f"/storage/bird-data/States/gambatte_p2_s1/{owner[2]}"
    assert Path(args[4]).is_dir() and Path(args[5]).is_dir()
    record = dict(x.split("=", 1) for x in (WORK / "record").read_text().splitlines())
    assert record["state"] == "active" and record["control_group"] in (WORK / "group").read_text()
    env = dict(x.split("=", 1) for x in (WORK / "env").read_text().splitlines())
    assert env.pop("INVOCATION_ID") == record["invocation_id"]
    assert env.pop("BIRD_PROVIDER_SAVES") == args[4] and env.pop("BIRD_PROVIDER_STATES") == args[5]
    assert re.fullmatch("[0-9a-f]{64}_[0-9a-f]{64}", env.pop("BIRD_PROVIDER_ID"))
    assert (env.pop("BIRD_PROVIDER_CORE"), env.pop("BIRD_PROVIDER_DIR"), env.pop("LIBRETRO_DIRECTORY")) \
        == ("gambatte", "/usr/lib/libretro", "/usr/lib/libretro")
    assert env.pop("DRIRC_CONFIGDIR") == "/dev/null"
    assert env.pop("BIRD_SAVE_WRITER", None) == ("1" if NATIVE else None)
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
    # The menu inside the game reads the power mode chosen for it here (docs/GAME_MENU.md). None is chosen.
    expected["BIRD_PERF_CHOICE"] = ""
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
    job = start(STAY)
    pid = playing()
    assert OSD.read_text() == "retroarch\n"
    assert subprocess.run(["/bin/sh", helper], timeout=12).returncode == 0
    assert job.wait(10) == 0 and (WORK / "saved").exists() and not alive(pid)
    clean()

    # A slow restore must be cancelled before the next menu or game.
    slow = RUN / "check-volume"
    slow.write_text("""#!/bin/bash
set -eu
test "$1" = restore
grep -Fxq "session_token=$2" /run/bird/content-runner-"$2".state
echo $$ > /run/bird/check-run/restoring.tmp
mv /run/bird/check-run/restoring.tmp /run/bird/check-run/restoring
exec sleep 30
""")
    slow.chmod(0o755)
    volume = "/flash/bird/bird-volume.sh"
    subprocess.run(["mount", "--bind", slow, volume], check=True)
    try:
        job = start(STAY)
        playing()
        until((WORK / "restoring").exists, "restore missing or unbound")
        worker = int((WORK / "restoring").read_text())
        assert alive(worker)
        assert subprocess.run(["/bin/sh", helper], timeout=12).returncode == 0
        assert job.wait(10) == 0 and not alive(worker)
        clean()
    finally:
        subprocess.run(["umount", volume], check=True)
    print("PASS volume restore bound to foreground lifetime", flush=True)

    # A stopping supervisor gives the game its save, then reports the signal.
    job = start(STAY)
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
    job = start(STAY)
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
    job = start(STAY)
    playing()
    span = (time.monotonic() - begin) * 1.3
    job.send_signal(signal.SIGTERM)
    job.wait(10)
    started, points = 0, 24
    for step in range(points):
        job = start(STAY)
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
                    "1\nx\nx\n/storage/roms/GB/a.sh\n",
                    "1\nx\nx\n/storage/roms/MSX/a.rom\n", "6\nx\nx\n/storage/media/a.mkv\n",
                    "1\nx\nx\n/storage/roms/GBX/a.gb\n", "1\nx\nx\n/storage/roms/GB\n", "--portmaster\n"):
        declined(request)
    # No build holds DraStic. Without a copy on the card DSperate plays if the build has
    # it. Without that too the screen has said so, and the script would only fail.
    if not Path("/storage/bird-data/DraStic").exists():
        if Path("/usr/bin/dsperate").exists():
            check_dsperate(start, helper)
        else:
            assert start("exit 0", "1\nx\nx\n/storage/roms/NDS/a.nds\n").wait(10) == 76
            assert not REQUEST.exists() and not (WORK / "args").exists()
            clean()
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


def check_dsperate(start, helper):
    """It flips its own pages, so no compositor starts, and it gets the save folder of DraStic."""
    stand_in, target = RUN / "check-dsperate", "/usr/bin/dsperate"
    stand_in.write_text(FRONTEND.replace("@FIRST@", "--defaults"))
    stand_in.chmod(0o755)
    DS_GAME.parent.mkdir(parents=True, exist_ok=True)
    DS_GAME.write_text("fixture")
    request = f"1\nx\nTest\n{DS_GAME}\n"
    subprocess.run(["mount", "--bind", stand_in, target], check=True)
    try:
        for code in (0, 3):
            assert start(f"exit {code}", request).wait(10) == code, LATEST.read_text()
            clean()
        args = (WORK / "args").read_text().splitlines()
        given = dict(zip(args[-5:-1:2], args[-4:-1:2]))
        assert args[1] == "/usr/share/dsperate/birdos.ini" and Path(args[1]).is_file() and args[-1] == str(DS_GAME), args
        assert given["--states"] == "/storage/roms/savestates/nds/dsperate" and Path(given["--states"]).is_dir(), args
        assert given["--saves"].startswith("/storage/roms/NDS"), args
        env = (WORK / "env").read_text().splitlines()
        assert "SDL_VIDEODRIVER=kmsdrm" in env and not [x for x in env if x.startswith("WAYLAND_DISPLAY=")]
        assert not (WORK / "kiosk").exists(), "a compositor for DSperate"
        job = start(STAY, request)
        until((WORK / "ready").exists, "DSperate did not start")
        assert subprocess.run(["/bin/sh", helper], timeout=12).returncode == 0
        assert job.wait(10) == 0 and (WORK / "saved").exists()
        clean()
    finally:
        subprocess.run(["umount", target], check=True)
        DS_GAME.unlink()
    print("PASS DSperate session without DraStic, arguments, save folder and exit control", flush=True)


def check_psp(client, helper):
    request = f"1\nx\nTest\n{PSP_GAME}\n"

    def start(mode, fails=False):
        for p in WORK.iterdir():
            p.unlink()
        (WORK / "mode").write_text(mode)
        if fails:
            (WORK / "kiosk-fails").touch()
        REQUEST.write_text(request)
        return subprocess.Popen([client, "run", REQUEST], env={"PATH": "/usr/bin", "ODD": "1"})

    def playing():
        # The game may start before its compositor is ready.
        until(lambda: (WORK / "ready").exists() and KIOSK_READY.exists(), "PSP game did not start")
        pid, kiosk = (int((WORK / x).read_text()) for x in ("ready", "kiosk"))
        assert alive(pid) and alive(kiosk) and RECORD.exists() and len(leases()) == 1
        assert KIOSK_READY.exists() and OSD.read_text() == "kiosk\n"
        return pid, kiosk

    for code in (0, 3, 75):
        status = start(f"exit {code}").wait(30)
        assert status == (1 if code == 75 else code), (status, LATEST.read_text())
        clean()
    assert (WORK / "args").read_text().splitlines() == ["--pause-menu-exit", PSP_GAME]
    env = dict(x.split("=", 1) for x in (WORK / "env").read_text().splitlines())
    fixed = subprocess.run([client, "environment"], capture_output=True, text=True, check=True).stdout
    expected = dict(x.split("=", 1) for x in fixed.splitlines())
    expected["DRIRC_CONFIGDIR"] = "/dev/null"
    # The power mode chosen for the game, and PPSSPP's own SDL goes to the sound process without Pulse between.
    expected.update(BIRD_PERF_CHOICE="", SDL_AUDIO_DRIVER="pipewire,pulseaudio")
    if NATIVE:
        expected["BIRD_SAVE_WRITER"] = "1"      # without it no game goes on where it was left
    for name in ("PWD", "SHLVL", "_", "OLDPWD", "INVOCATION_ID"):
        env.pop(name, None)
    assert env == expected, sorted(set(env.items()) ^ set(expected.items()))
    env = (WORK / "kiosk-env").read_text()
    assert "WLR_BACKENDS=drm,libinput\n" in env and "ODD" not in env
    # A client can connect from the start, and nothing is left afterwards.
    assert re.search(r"^BIRD_KIOSK_LISTEN=\d+$", env, re.M)
    assert (WORK / "display").read_text() == "connected\n" and not DISPLAY_SOCKET.exists()
    stages = re.findall(r"^Bird content stage=([\w-]+) ", LATEST.read_text(), re.M)
    assert stages == ["session-start", "guard-ready", "contract-ready", "kiosk-start",
                      "services-start", "services-ready", "provider-start", "kiosk-ready",
                      "provider-returned", "cleanup-start", "cleanup-complete"], stages

    job = start(STAY)
    pid, _ = playing()
    assert subprocess.run(["/bin/sh", helper], timeout=12).returncode == 0
    assert job.wait(10) == 0 and (WORK / "saved").exists() and not alive(pid)
    clean()

    # Without a compositor the game ends too, and its exit code is no success.
    for mode in ("exit 0", STAY):
        assert start(mode, True).wait(6) == 1
        clean()
    print("PASS PSP session, arguments, exit control and compositor failure", flush=True)

    # The compositor dies with a killed owner. The game still gets its save.
    for delay in (None, 0, .05, .1, .15, .2):
        job = start(STAY)
        pid = None
        if delay is None:
            pid, kiosk = playing()
        else:
            time.sleep(delay)
        job.kill()
        job.wait()
        if pid:
            until(lambda: not alive(kiosk), "compositor outlived its owner", 2)
            assert alive(pid)
        else:
            time.sleep(.5)
        subprocess.run([client, "recover"], check=True, timeout=10, stdout=subprocess.DEVNULL)
        assert not pid or ((WORK / "saved").exists() and not alive(pid))
        clean()
    print("PASS PSP recovery after a kill", flush=True)

    def declined():
        assert start("exit 0").wait(10) == 75 and REQUEST.exists()
        assert not (WORK / "args").exists() and not (WORK / "kiosk").exists()
        assert not leases() and not OSD.exists()

    settings, ini = SYSTEM_CFG.read_text(), PSP_INI.read_text()
    try:
        for line in ("psp.vsync=1", "global.show_fps=1", "cores=big", "psp.cpugovernor=ondemand",
                     'psp["A (B) & C.cso"].clock_speed=222', "global.retroachievements=1", "cloud.backup=1"):
            SYSTEM_CFG.write_text(settings + line + "\n")
            declined()
        SYSTEM_CFG.write_text(settings)
        # Changed in PPSSPP's own menu: bird-run puts it right, or the game would lose its place.
        for old, new in (("VSyncInterval = False", "VSyncInterval = True"), ("CPUSpeed = 0", "CPUSpeed = 222")):
            assert old in ini
            PSP_INI.write_text(ini.replace(old, new))
            assert start("exit 0").wait(10) == 0 and PSP_INI.read_text() == ini
            clean()
        PSP_INI.unlink()
        declined()
    finally:
        SYSTEM_CFG.write_text(settings)
        PSP_INI.write_text(ini)
    # A guide beside the game changes nothing: the in-game menu finds it itself.
    guide = Path(PSP_GAME).with_suffix(".txt")
    guide.parent.mkdir(parents=True, exist_ok=True)
    guide.write_text("")
    assert start("exit 0").wait(10) == 0 and guide.exists()
    clean()
    guide.unlink()
    for path in (KIOSK_READY, RUN / "sway-owner",
                 DATA / "Bird/dev/compositor-sway"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
        declined()
        path.unlink()
    # The same settings with no value mean the default.
    SYSTEM_CFG.write_text(settings + "psp.vsync=\n")
    assert start("exit 0").wait(10) == 0
    SYSTEM_CFG.write_text(settings)
    clean()
    # The first PSP game on a card: no settings and no folder for positions yet.
    folder, places = PSP_INI.parents[2], Path("/storage/roms/savestates/psp/ppsspp-sa")
    folder.rename(str(folder) + ".kept")
    places.rename(str(places) + ".kept")
    assert start("exit 0").wait(10) == 0 and "VSyncInterval = False" in PSP_INI.read_text() and places.is_dir()
    env = (WORK / "env").read_text()
    assert not NATIVE or "\nBIRD_SAVE_WRITER=1\n" in "\n" + env
    clean()
    shutil.rmtree(folder)
    places.rmdir()
    Path(str(folder) + ".kept").rename(folder)
    Path(str(places) + ".kept").rename(places)
    print("PASS PSP declined settings, files and displays, and the first game on a card", flush=True)


DS_GAME = Path("/storage/roms/NDS/A (1) & B.nds")


def check_ds(client, helper):
    """DraStic's own starter is in check-drastic.py. Here it is a stand-in."""
    if not os.access("/usr/bin/start_drastic.sh", os.X_OK):
        print("skip - DraStic session: the optional component is absent", flush=True)
        return
    # No build holds DraStic. Without a copy on the card, files that pass for one:
    # the owner looks at sizes and the build ID, and the starter is a stand-in.
    copy = Path("/storage/bird-data/DraStic")
    made = not copy.exists()
    if made:
        (copy / "system").mkdir(parents=True)
        # The build ID, and a section table inside the file.
        build = (bytes(40) + (64).to_bytes(8, "little") + bytes(10) + (64).to_bytes(2, "little") +
                 (1).to_bytes(2, "little") + bytes(558) + bytes.fromhex("7a5e0e5fc6e52e6e8f5499c3d4d667ef51db0748"))
        for name, size in (("drastic", 1581200), ("system/drastic_bios_arm7.bin", 16384),
                           ("system/drastic_bios_arm9.bin", 4096), ("drastic_logo_0.raw", 120000),
                           ("drastic_logo_1.raw", 120000), ("game_database.xml", 1)):
            (copy / name).write_bytes((build if name == "drastic" else b"").ljust(size, b"\0"))
        (copy / "drastic").chmod(0o755)
    stand_in, target = RUN / "check-ds", "/usr/bin/start_drastic.sh"
    stand_in.write_text(FRONTEND.replace('"$1" = @FIRST@', f'"$1" = "{DS_GAME}"'))
    stand_in.chmod(0o755)
    DS_GAME.parent.mkdir(parents=True, exist_ok=True)
    DS_GAME.write_text("fixture")
    subprocess.run(["mount", "--bind", stand_in, target], check=True)
    settings = SYSTEM_CFG.read_text()

    def start(mode):
        for p in WORK.iterdir():
            p.unlink()
        (WORK / "mode").write_text(mode)
        REQUEST.write_text(f"1\nx\nTest\n{DS_GAME}\n")
        return subprocess.Popen([client, "run", REQUEST], env={"PATH": "/usr/bin"})

    try:
        # The starter resolves these, so the owner must not refuse them.
        SYSTEM_CFG.write_text(settings + "nds.hires_3d=1\nnds.shader=lcd\n")
        for code in (0, 3):
            assert start(f"exit {code}").wait(10) == code, LATEST.read_text()
            clean()
        given = (WORK / "env").read_text().splitlines()
        assert f"J_CONF={SYSTEM_CFG}" in given and "SDL_JOYSTICK_DISABLE_UDEV=1" in given
        job = start(STAY)
        until(lambda: (WORK / "ready").exists() and KIOSK_READY.exists(), "DraStic did not start")
        assert subprocess.run(["/bin/sh", helper], timeout=12).returncode == 0
        assert job.wait(10) == 0 and (WORK / "saved").exists()
        clean()
        for line in ("nds.cpugovernor=ondemand", f'nds["{DS_GAME.name}"].hires_3d=1'):
            SYSTEM_CFG.write_text(settings + line + "\n")
            assert start("exit 0").wait(10) == 75 and REQUEST.exists()
            assert not (WORK / "args").exists() and not leases() and not OSD.exists()
    finally:
        SYSTEM_CFG.write_text(settings)
        subprocess.run(["umount", target], check=True)
        DS_GAME.unlink()
        if made:
            shutil.rmtree(copy)
    print("PASS DraStic session, settings, exit control and declined overrides", flush=True)


PORT = Path("/storage/roms/ports/Port (A) & B.sh")
MAPPER = Path("/storage/roms/ports/PortMaster/gptokeyb")
PORT_PREPARE = Path("/run/bird/check-prepare")
PORT_SCRIPT = """#!/bin/bash
echo "$0" >/run/bird/check-run/args
tr '\\0' '\\n' </proc/$$/environ >/run/bird/check-run/env
/storage/roms/ports/PortMaster/gptokeyb &
echo $! >/run/bird/check-run/mapper
until [ -e /run/bird/check-run/mapping ]; do sleep .01; done
. /run/bird/check-run/mode
"""


def check_port(client, helper):
    def start(mode, path=PORT):
        for p in WORK.iterdir():
            p.unlink()
        (WORK / "mode").write_text(mode)
        REQUEST.write_text(f"3\nx\nTest\n{path}\n")
        return subprocess.Popen([client, "run", REQUEST], env={"PATH": "/usr/bin"})

    def ended():
        assert not alive(int((WORK / "mapper").read_text()))
        clean()

    # The key mapper wants five seconds. A port's own exit must not wait. The
    # menu writes "ports", an old list "Ports".
    for code, path in ((0, PORT), (3, str(PORT).replace("/ports/", "/Ports/"))):
        assert start(f"sleep .3; exit {code}", path).wait(4) == code, LATEST.read_text()
        ended()
    assert (WORK / "args").read_text() == f"{PORT}\n"
    env = (WORK / "env").read_text()
    assert "PYTHONPYCACHEPREFIX=/run/bird/portmaster-pycache\n" in env and "DRIRC_CONFIGDIR" not in env
    assert "SDL_JOYSTICK_DISABLE_UDEV=1\n" in env
    # Anything else that is still running keeps the session, and the mapper.
    begin = time.monotonic()
    assert start("(sleep 2; echo saved >/run/bird/check-run/saved) & exit 0").wait(10) == 0
    assert time.monotonic() - begin > 2 and (WORK / "saved").exists()
    ended()
    job = start("trap 'sleep .5; echo saved >/run/bird/check-run/saved; exit 0' TERM; "
                "touch /run/bird/check-run/ready; while :; do sleep .05; done")
    until((WORK / "ready").exists, "port did not start")
    assert OSD.read_text() == "kiosk\n"
    assert subprocess.run(["/bin/sh", helper], timeout=12).returncode == 0
    assert job.wait(4) == 0 and (WORK / "saved").exists()
    ended()
    print("PASS port session, exit control and key mapper", flush=True)

    def declined(path=PORT):
        assert start("exit 0", path).wait(10) == 75 and REQUEST.exists()
        assert not (WORK / "args").exists() and not leases() and not OSD.exists()

    ready, settings = RUN / "ports-ready", SYSTEM_CFG.read_text()
    marker = ready.read_text()
    try:
        # The first port after a start, or after PortMaster changed, prepares it.
        for old in ("old\n", None):
            ready.write_text(old) if old else ready.unlink()
            assert start("exit 0").wait(10) == 0 and ready.read_text() == marker
            ended()
        ready.unlink()
        provider = MAPPER.parent / ".bird-release-complete"
        provider.rename(provider.with_suffix(".gone"))
        try:
            declined()  # the first copy to a card is the script's
        finally:
            provider.with_suffix(".gone").rename(provider)
        PORT_PREPARE.write_text("#!/bin/sh\nexit 1\n")
        assert start("exit 0").wait(10) == 1 and not (WORK / "args").exists() and not REQUEST.exists()
        clean()
        ready.write_text(marker)
        SYSTEM_CFG.write_text(settings + "ports.cpugovernor=ondemand\n")
        declined()
    finally:
        ready.write_text(marker)
        SYSTEM_CFG.write_text(settings)
    for name in ("StardewValley.sh", "missing.sh", "folder/x.sh"):
        path = PORT.parent / name
        if name != "missing.sh":
            path.parent.mkdir(exist_ok=True)
            path.write_text("exit 0\n")
        declined(path)
    print("PASS port declined providers, settings and files", flush=True)


def check_media(client):
    """A queued selection can start before general services finish."""
    general, profile = RUN / "application-contract-ready", RUN / "profile-contract-ready"
    full = general.read_bytes()
    original = profile.read_bytes() if profile.exists() else None
    album = Path("/storage/media")
    song = album / "LISTEN/A & B.flac"
    movie = album / "WATCH/Two words.mp4"
    book = album / "READ/It's a book.EpUb"
    port = PORT.parent / "KOReader.sh"
    folder = PORT.parent / "koreader"

    def launch(kind, path, decline=False, fail=False, mode="exit 0"):
        for item in WORK.iterdir():
            item.unlink()
        if fail:
            (WORK / "kiosk-fails").touch()
        (WORK / "mode").write_text(mode)
        REQUEST.write_text(f"{kind}\n\nMedia\n{path}\n")
        rc = subprocess.run([client, "run", REQUEST], timeout=10).returncode
        expected = 75 if decline else 1 if fail else 0
        assert rc == expected, (path, rc, LATEST.read_text())
        assert REQUEST.exists() == decline
        clean()
        if decline:
            assert not (WORK / "record").exists()
        if decline or fail:
            return
        args = (WORK / "args").read_text().splitlines()
        env = (WORK / "env").read_text().splitlines()
        assert "WAYLAND_DISPLAY=wayland-1" in env
        assert "boundary=systemd-scope" in (WORK / "record").read_text()
        if kind == 7:
            assert args == ["reader.lua", str(path)] and "KO_MULTIUSER=1" in env
            assert "KO_HOME=/storage/.config/koreader" in env and "SDL_FULLSCREEN=1" in env
        else:
            assert args == [str(path), "kiosk"], args

    for path in (song, movie, book):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture")
    try:
        profile.write_text("contract_revision=bird-profiles-v1\npublished_uptime=1.00\n")
        general.unlink()
        # Stop a real prerequisite of MPV. A book must leave it stopped
        # and must not ask for an unmute. The next song exercises both.
        audio = "pipewire.service"
        volume = "/flash/bird/bird-volume.sh"
        probe, marker = RUN / "check-media-volume", WORK / "restore"
        probe.write_text(f'#!/bin/sh\ntest "$1" = restore && touch {marker}\n')
        probe.chmod(0o755)
        subprocess.run(["mount", "--bind", probe, volume], check=True)
        try:
            subprocess.run(["systemctl", "stop", audio], timeout=15, check=True)
            status = ["systemctl", "is-active", "--quiet", audio]
            assert subprocess.run(status).returncode == 3
            launch(7, book, mode="sleep .25; exit 0")
            assert subprocess.run(status).returncode == 3, "book started audio"
            assert not marker.exists(), "book requested a volume restore"
            launch(6, song, mode=f"for i in {{1..100}}; do test -f {marker} && exit 0; "
                                 "sleep .02; done; exit 1")
            assert subprocess.run(status).returncode == 0 and marker.is_file()
        finally:
            subprocess.run(["umount", volume], check=True)
            subprocess.run(["systemctl", "start", audio], timeout=15, check=True)
            probe.unlink()
        print("PASS book leaves audio stopped without a restore, next song starts audio", flush=True)
        launch(6, movie)
        assert not general.exists()
        launch(7, book, fail=True)
        for path in (port, folder):
            path.symlink_to("incomplete")
            launch(7, book, decline=True)
            path.unlink()
        folder.mkdir()
        launch(7, book, decline=True)
        folder.rmdir()
        for kind, path in ((7, movie), (6, book), (6, album / "LISTEN/missing"),
                           (7, album / "READ/../READ/book.pdf")):
            launch(kind, path, decline=True)
    finally:
        general.write_bytes(full)
        if original is None:
            profile.unlink(missing_ok=True)
        else:
            profile.write_bytes(original)
        for path in (song, movie, book):
            path.unlink(missing_ok=True)
    print("PASS early player and reader, kiosk failure, retained reader port", flush=True)


def prepare_port():
    """What the script's first port launch leaves behind in each boot."""
    folder = Path("/storage/roms/ports")
    folder.parent.joinpath("Ports").mkdir(parents=True, exist_ok=True)
    if not folder.exists():  # the card ignores case
        folder.symlink_to("Ports")
    MAPPER.parent.mkdir(exist_ok=True)
    MAPPER.write_text("#!/bin/bash\ntrap 'sleep 5; exit 0' TERM\ntouch /run/bird/check-run/mapping\n"
                      "while :; do sleep .05; done\n")
    MAPPER.chmod(0o755)
    PORT.write_text(PORT_SCRIPT)
    for path in (MAPPER.parent / ".bird-release-complete", RUN / "ports-ready"):
        path.write_text("bird-portmaster-v3:test\n")
    (RUN / "portmaster-pycache").mkdir(exist_ok=True)


def prepare_psp():
    """What the script's first PSP launch leaves behind."""
    if not Path("/storage/.config/ppsspp").is_dir():
        # Match start_ppsspp.sh.
        # Creating just the INI directory suppresses real first-use setup.
        subprocess.run(["cp", "-rf", "/usr/share/ppsspp-defaults", "/storage/.config/ppsspp"], check=True)
    text = PSP_INI.read_text()
    for line in ("AutoFrameSkip = True", "VSyncInterval = False"):
        text, count = re.subn(rf"(?m)^{line.split()[0]} =.*$", line, text)
        assert count == 1
    PSP_INI.write_text(text)
    Path("/storage/roms/savestates/psp/ppsspp-sa").mkdir(parents=True, exist_ok=True)


if __name__ == "__main__":
    faulthandler.dump_traceback_later(100, exit=True)
    if len(sys.argv) != 3 or not __debug__ or os.geteuid() or RECORD.exists() or leases():
        raise SystemExit("use a disposable root with no active content and checks enabled")
    WORK.mkdir()
    if sys.argv[2] == "--packs":
        check_packs(sys.argv[1])
        raise SystemExit(0)
    check_gain()
    prepare()
    prepare_psp()
    prepare_port()
    for name, text, target in (("frontend", FRONTEND.replace("@FIRST@", "--bird-session"), "/usr/bin/retroarch"),
                               ("ppsspp", FRONTEND.replace("@FIRST@", "--pause-menu-exit"), "/usr/bin/ppsspp"),
                               ("reader", FRONTEND.replace("@FIRST@", "reader.lua"), "/usr/lib/koreader/luajit"),
                               ("player", FRONTEND.replace('[ "$1" = @FIRST@ ]', '[ "$2" = kiosk ]'), "/flash/bird/bird-mpv-player.sh"),
                               ("controls", "#!/bin/sh\nexit 0\n", "/flash/bird/bird-mpv-controls"),
                               ("prepare", "#!/bin/sh\ncp /storage/roms/ports/PortMaster/.bird-release-complete /run/bird/ports-ready\n",
                                "/flash/bird/prepare-ports.sh"),
                               ("kiosk", KIOSK, "/flash/bird/bird-kiosk")):
        stand_in = RUN / ("check-" + name)
        stand_in.write_text(text)
        stand_in.chmod(0o755)
        # The guest's small fake flash has no runtime executables here.
        if name in ("kiosk", "player", "controls", "prepare"):
            Path(target).touch()
        subprocess.run(["mount", "--bind", stand_in, target], check=True)
    try:
        check(*sys.argv[1:])
        check_psp(*sys.argv[1:])
        check_ds(*sys.argv[1:])
        check_port(*sys.argv[1:])
        check_media(sys.argv[1])
    finally:
        for target in ("/usr/bin/retroarch", "/usr/bin/ppsspp", "/usr/lib/koreader/luajit",
                       "/flash/bird/bird-mpv-player.sh", "/flash/bird/bird-mpv-controls", "/flash/bird/prepare-ports.sh", "/flash/bird/bird-kiosk"):
            subprocess.run(["umount", target], check=True)
        # Later checks unpack the real PortMaster here.
        shutil.rmtree(MAPPER.parent)
        PORT.unlink()
        for path in (RUN / "ports-ready", PORT.parent / "StardewValley.sh"):
            path.unlink(missing_ok=True)
        if PORT.parent.is_symlink():
            PORT.parent.unlink()
