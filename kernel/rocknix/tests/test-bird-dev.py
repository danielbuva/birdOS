#!/usr/bin/env python3
"""bird-dev: the generated table is current, matching records are written
with their tags and links, a record that no longer matches falls back to
udevd and its trigger, and the watcher hands USB devices to udevd.

Linux only. On other hosts it runs inside the local bird-source Docker
image when present, otherwise skips (the table check still runs)."""
import os
import platform
import shutil
import socket
import subprocess
from host_wait import process_read, process_wait
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SOURCE = REPO / "tools/system/bird-dev.c"
TABLE = Path(__file__).resolve().parent / "bird-dev/table.h"
IMAGE = "bird-source:2025.02.21"


def skip(reason):
    print(f"SKIP: {reason}")
    sys.exit(77)


def outside_linux():
    if not shutil.which("docker"):
        skip("needs Linux, or Docker with the bird-source image")
    if subprocess.run(["docker", "run", "--rm", "--network", "none", "--pull", "never", IMAGE, "true"],
                      capture_output=True).returncode:
        skip(f"needs Linux, or the local {IMAGE} image")
    here = Path(__file__).resolve()
    sys.exit(subprocess.run(["docker", "run", "--rm", "--network", "none", "--pull", "never",
                             "-v", f"{REPO}:/src:ro", IMAGE,
                             "python3", "-B", f"/src/{here.relative_to(REPO)}"]).returncode)


def fake(bin_dir, name, log, extra=""):
    path = bin_dir / name
    path.write_text(f'#!/bin/sh\necho "{name} $*" >>{log}\n{extra}')
    path.chmod(0o755)


def build_root(tmp):
    root = tmp / "root"
    (root / "sys/dev/char").mkdir(parents=True)
    (root / "sys/devices/virtual/mem/null").mkdir(parents=True)
    (root / "sys/devices/platform/soc/5096000.codec/sound/card0").mkdir(parents=True)
    (root / "sys/dev/char/1:3").symlink_to("../../devices/virtual/mem/null")
    (root / "dev").mkdir()
    (root / "dev/null").symlink_to("/dev/null")
    (root / "run").mkdir()
    (root / "flash/bird").mkdir(parents=True)
    return root


def check_second_card(binary, env, root, log):
    disk = "/devices/platform/soc/4022000.mmc/mmc_host/mmc1/mmc1:aaaa/block/mmcblk1"
    log.write_text("")
    calls = lambda: [c for c in log.read_text().splitlines() if "is-active" not in c and "modprobe" not in c]  # noqa: E731
    watcher = subprocess.Popen([binary, "watch"], env=env)
    try:
        with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 15) as kernel:
            def event(verb, path, subsystem, kind="", *more):
                kernel.sendto("\0".join([f"{verb}@{path}", f"ACTION={verb}", f"DEVPATH={path}", f"SUBSYSTEM={subsystem}",
                                         f"DEVTYPE={kind}", *more, ""]).encode(), (0, 1))

            def wait(count):
                end = time.monotonic() + 20
                while len(calls()) < count:
                    assert time.monotonic() < end and watcher.poll() is None, calls()
                    time.sleep(0.02)
            end = time.monotonic() + 20
            while not calls():      # until it listens
                assert time.monotonic() < end
                event("add", disk, "block", "disk")
                time.sleep(0.1)
            assert set(calls()) == {"systemctl --no-block restart bird-second-card"}, calls()
            time.sleep(0.3)
            log.write_text("")
            event("add", disk, "block", "disk", "SYNTH_UUID=0")     # the coldplug's replay
            event("remove", disk + "/mmcblk1p1", "block", "partition")
            event("remove", "/devices/virtual/bdi/179:32", "bdi")
            event("remove", disk, "block", "disk")
            event("change", disk, "block", "disk")
            event("add", disk.split("/block")[0], "mmc")
            event("add", disk, "block", "disk")
            wait(2)
            time.sleep(0.3)
            # Only the card itself is news, and udevd stays off for it.
            assert calls() == ["systemctl --no-block restart bird-second-card"] * 2, calls()

            # The picture left the TV: a lid that is still shut says so.
            log.write_text("")
            tv = "/devices/platform/bird-tv/drm/card2"
            event("change", tv, "drm", "drm_minor", "HOTPLUG=1")
            time.sleep(0.3)
            assert calls() == [], calls()
            (root / "run/lid-closed.flag").touch()
            event("change", tv, "drm", "drm_minor", "SYNTH_UUID=0")
            event("change", tv, "drm", "drm_minor", "HOTPLUG=1")
            wait(1)
            time.sleep(0.3)
            assert calls() == ["bird-suspend.sh lid still"], calls()
            (root / "run/lid-closed.flag").unlink()
    finally:
        watcher.kill()
        process_wait(watcher, "killed device watcher exit")


def check_missed(binary, env, root, log):
    """Reports from before udevd listens reach it, and the Wi-Fi chip waits for the coldplug."""
    soc = "/devices/platform/soc"
    radio, usb, net, light = (f"{soc}/4021000.mmc/mmc_host/mmc2/mmc2:0001/mmc2:0001:1", f"{soc}/5100000.usb/gadget.0",
                              f"{soc}/5100000.usb/gadget.0/net/usb0", f"{soc}/leds/red")
    hub = f"{soc}/5101000.usb/usb1"
    for path in radio, net, light, hub:
        (root / f"sys{path}").mkdir(parents=True)
    add = "udevadm trigger --action=add"
    calls = lambda: [c for c in log.read_text().splitlines()  # noqa: E731
                     if "is-active" not in c and "--ping" not in c]
    subprocess.run(["systemctl", "stop", "systemd-udevd"], env=env, check=True)
    (root / "run/udev/control").unlink()
    log.write_text("")
    watcher = subprocess.Popen([binary, "watch"], env=env)
    try:
        with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 15) as kernel:
            def event(verb, path, subsystem, *more):
                kernel.sendto("\0".join([f"{verb}@{path}", f"ACTION={verb}", f"DEVPATH={path}",
                                         f"SUBSYSTEM={subsystem}", *more, ""]).encode(), (0, 1))

            def settle(count):
                end = time.monotonic() + 20
                while len(calls()) < count:
                    assert time.monotonic() < end and watcher.poll() is None, calls()
                    time.sleep(0.02)
                time.sleep(0.4)
                return calls()
            while not log.read_text():      # it asks for udevd, then listens
                time.sleep(0.02)
            time.sleep(0.3)
            log.write_text("")
            event("add", radio, "sdio")
            # The USB ports' drivers and their own hubs wait too. A device at one doesn't.
            event("add", "/bus/platform/drivers/ehci-platform", "drivers")
            event("add", hub, "usb", "DEVTYPE=usb_device")
            event("add", f"{hub}/1-0:1.0", "usb", "DEVTYPE=usb_interface")
            time.sleep(0.4)
            assert calls() == [], calls()
            # udevd listens 0.2 s after its start. What comes until then is replayed once,
            # with what is below it, without a device that left again or somebody's replay.
            event("add", usb, "gadget")
            event("add", net, "net")
            event("add", f"{soc}/gone", "leds")
            event("add", "/module/ncm", "module")
            event("add", "/bus/platform/drivers/x", "drivers")
            event("add", f"{soc}/other", "leds", "SYNTH_UUID=0")
            event("add", light, "leds")
            both = f"{add} --parent-match=/sys{hub} --parent-match=/sys{usb} --parent-match=/sys{light}"
            assert settle(2) == ["systemctl start systemd-udevd", both], calls()
            # From then on udevd hears everything itself.
            event("add", light, "leds")
            event("add", radio, "sdio")
            assert settle(2) == ["systemctl start systemd-udevd", both], calls()
    finally:
        watcher.kill()
        process_wait(watcher, "killed device watcher exit")
    # A pad that was plugged in all along, seen before the coldplug: with its hub, once.
    subprocess.run(["systemctl", "stop", "systemd-udevd"], env=env, check=True)
    (root / "run/udev/control").unlink()
    log.write_text("")
    watcher = subprocess.Popen([binary, "watch"], env=env)
    try:
        with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 15) as kernel:
            while not log.read_text():
                time.sleep(0.02)
            time.sleep(0.3)
            log.write_text("")
            for path in hub, f"{hub}/1-0:1.0", f"{hub}/1-1", f"{hub}/1-1/1-1:1.0":
                kernel.sendto(f"add@{path}\0ACTION=add\0DEVPATH={path}\0SUBSYSTEM=usb\0".encode(), (0, 1))
            end = time.monotonic() + 20
            while len(calls()) < 2:
                assert time.monotonic() < end, calls()
                time.sleep(0.02)
            time.sleep(0.4)
            assert calls() == ["systemctl start systemd-udevd", f"{add} --parent-match=/sys{hub}"], calls()
    finally:
        watcher.kill()
        process_wait(watcher, "killed device watcher exit")
    # A radio that comes back once udevd has run, though it stopped since. And a device
    # that leaves during the replay must not cost the others theirs.
    subprocess.run(["systemctl", "stop", "systemd-udevd"], env=env, check=True)
    assert (root / "run/udev/control").exists()
    (root / "udevadm-fails").touch()        # when it is asked for more than one device
    log.write_text("")
    watcher = subprocess.Popen([binary, "watch"], env=env)
    try:
        with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 15) as kernel:
            while not log.read_text():
                time.sleep(0.02)
            time.sleep(0.3)
            log.write_text("")
            for path in radio, light:
                kernel.sendto(f"add@{path}\0ACTION=add\0DEVPATH={path}\0SUBSYSTEM=x\0".encode(), (0, 1))
            end = time.monotonic() + 20
            while len(calls()) < 4:
                assert time.monotonic() < end, calls()
                time.sleep(0.02)
            assert calls() == ["systemctl start systemd-udevd",
                               f"{add} --parent-match=/sys{radio} --parent-match=/sys{light}",
                               f"{add} --parent-match=/sys{radio}", f"{add} --parent-match=/sys{light}"], calls()
    finally:
        watcher.kill()
        process_wait(watcher, "killed device watcher exit")


def main():
    subprocess.run([sys.executable, "-B", str(REPO / "tools/system/generate-dev-table.py"), "--check"], check=True)
    if platform.system() != "Linux":
        outside_linux()
    cc = shutil.which(os.environ.get("CC", "cc")) or shutil.which("gcc") or shutil.which("clang")
    if not cc:
        skip("no C compiler")
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as cleanup:
        tmp = Path(tmp)
        binary = tmp / "bird-dev"
        flags = ["-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-missing-field-initializers"]
        subprocess.run([cc, *flags, "-o", tmp / "bird-dev-real", SOURCE], check=True)
        subprocess.run([cc, *flags, f'-DBIRD_DEV_TABLE="{TABLE}"', "-o", binary, SOURCE], check=True)
        subprocess.run([cc, *flags, f'-DBIRD_DEV_TABLE="{TABLE}"', "-DQUIET_MS=300", "-o",
                        tmp / "bird-dev-quick", SOURCE], check=True)
        bin_dir = tmp / "bin"
        bin_dir.mkdir()
        log = tmp / "calls"
        root = build_root(tmp)
        fake(bin_dir, "modprobe", log)
        fake(root / "flash/bird", "bird-suspend.sh", log)
        # As the real ping, refused while nothing listens on the socket.
        fake(bin_dir, "udevadm", log,
             f'[ "$1 $2" != "control --ping" ] || exec {sys.executable} -c "import socket; '
             f's=socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET); s.connect(\'{root}/run/udev/control\')"\n'
             f'[ ! -e {root}/udevadm-fails ] || [ $# -lt 4 ]\n')
        # A service manager with udevd in it: started, udevd listens on its
        # control socket a moment later, as the real one does. Stopped, the
        # socket file stays behind without a listener, also as the real one.
        listener = (f'{sys.executable} -c "import socket,time,os; time.sleep(0.2); '
                    f's=socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET); '
                    f'os.path.exists(\'{root}/run/udev/control\') and os.unlink(\'{root}/run/udev/control\'); '
                    f's.bind(\'{root}/run/udev/control\'); s.listen(8); time.sleep(600)"')
        fake(bin_dir, "systemctl", log,
             f'case "$1 $2 $3" in\n'
             f'"start systemd-udevd ") mkdir -p {root}/run/udev; touch {root}/udevd-active\n'
             f'  [ -s {root}/udevd-pid ] && kill -0 "$(cat {root}/udevd-pid)" 2>/dev/null ||\n'
             f'  {{ {listener} </dev/null >/dev/null 2>&1 & echo $! >{root}/udevd-pid; }};;\n'
             f'"stop systemd-udevd ") kill "$(cat {root}/udevd-pid)" 2>/dev/null; rm -f {root}/udevd-active {root}/udevd-pid;;\n'
             f'"is-active --quiet systemd-udevd") [ -e {root}/udevd-active ];;\n'
             f'esac\n')
        env = {"BIRD_DEV_ROOT": str(root), "PATH": f"{bin_dir}:/usr/bin:/bin"}

        def stop_mock():
            if (root / "udevd-pid").exists():
                subprocess.run(["systemctl", "stop", "systemd-udevd"], env=env, check=True)

        cleanup.callback(stop_mock)

        def run(*args):
            return subprocess.run([binary, *args], env=env, capture_output=True, text=True, timeout=30)

        # Matching records: data with a fresh I: line, tags and links.
        result = run("restore")
        assert result.returncode == 0, result.stderr
        data = (root / "run/udev/data/c1:3").read_text().splitlines()
        assert data[0].startswith("I:") and data[0][2:].isdigit(), data
        assert data[1:] == ["S:input/by-path/platform-test-event", "E:ID_INPUT=1", "G:seat",
                            "G:power-switch", "Q:seat", "V:1"], data
        assert (root / "run/udev/data/+sound:card0").read_text().endswith("E:SOUND_INITIALIZED=1\nV:1\n")
        assert (root / "run/udev/tags/seat/c1:3").exists()
        assert (root / "run/udev/tags/power-switch/c1:3").exists()
        link = root / "dev/input/by-path/platform-test-event"
        assert os.readlink(link) == "../../null", os.readlink(link)
        assert link.resolve() == Path("/dev/null")
        assert not log.exists(), log.read_text()
        # Restoring twice is harmless.
        result = run("restore")
        assert result.returncode == 0, result.stderr

        # The real table builds and refuses an unknown command.
        assert subprocess.run([tmp / "bird-dev-real"], capture_output=True).returncode == 2

        # The remaining checks need the same pathname SEQPACKET listener
        # and client as mock udevd. Probe separately from bird-dev behavior.
        probe = [sys.executable, "-B", str(TABLE.parents[1] / "probe-host-socket.py")]
        status = subprocess.run([*probe, "unix-seqpacket", tmp / "control"]).returncode
        if status == 77:
            print("bird-dev generated table, command rejection and record restore: PASS")
        if status:
            sys.exit(status)

        # A record that no longer matches: udevd and the old boot trigger.
        shutil.rmtree(root / "sys/devices/platform/soc/5096000.codec")
        shutil.rmtree(root / "run/udev")
        result = run("restore")
        assert result.returncode == 0, result.stderr
        assert "no longer matches" in result.stderr
        calls = log.read_text().splitlines()
        assert calls[0] == "systemctl start systemd-udevd", calls
        # The ping repeats until udevd listens, then the trigger goes out.
        pings = [c for c in calls[1:-1]]
        assert pings and set(pings) == {"udevadm control --ping -t 1"}, calls
        assert calls[-1].startswith("udevadm trigger --settle --type=all --action=add --subsystem-match=input"), calls
        assert not (root / "run/udev/data").exists()
        log.unlink()

        # Starting udevd for the deferred coldplug.
        assert run("udevd").returncode == 0
        calls = log.read_text().splitlines()
        assert calls[0] == "systemctl start systemd-udevd" and set(calls[1:]) == {"udevadm control --ping -t 1"}, calls

        # Probe the multicast socket outside the watcher assertions.
        status = subprocess.run([*probe, "uevent"]).returncode
        if status == 77:
            print("bird-dev table, restore, fallback and coldplug: PASS")
        if status:
            sys.exit(status)
        log.unlink()

        # "hosts" loads the host drivers. The watcher starts udevd for a USB
        # device present at boot. It stops udevd once devices are quiet
        # and only built-in ones remain: not while a USB device or an
        # input device outside the table is present.
        host = root / "sys/devices/platform/soc/5101000.usb"
        host.mkdir(parents=True)
        (host / "modalias").write_text("of:NusbT(null)Cgeneric-ehci\n")
        (root / "sys/bus/platform/devices").mkdir(parents=True)
        (root / "sys/bus/platform/devices/5101000.usb").symlink_to(host)
        (root / "sys/bus/usb/devices/usb1").mkdir(parents=True)
        (root / "sys/bus/usb/devices/1-0:1.0").mkdir()
        (root / "sys/bus/usb/devices/1-1").mkdir()
        (root / "sys/class/input/input9").mkdir(parents=True)
        subprocess.run(["systemctl", "stop", "systemd-udevd"], env=env, check=True)
        log.unlink()
        # A stale control socket from the stopped udevd must not count as up.
        assert (root / "run/udev/control").exists()
        assert run("hosts").returncode == 0
        assert log.read_text() == "modprobe -b -a of:NusbT(null)Cgeneric-ehci\n", log.read_text()
        log.unlink()
        watcher = subprocess.Popen([tmp / "bird-dev-quick", "watch"], env=env,
                                   stderr=subprocess.PIPE, text=True)
        try:
            def calls():
                return log.read_text().splitlines() if log.exists() else []

            def wait(what, test, seconds=30):
                end = time.monotonic() + seconds
                while time.monotonic() < end:
                    if test():
                        return
                    assert watcher.poll() is None, process_read(watcher, watcher.stderr.read, "device watcher stderr EOF", 5)
                    time.sleep(0.05)
                raise AssertionError(f"timed out waiting for {what}: {calls()}")

            trigger = "udevadm trigger --action=add --parent-match=/sys/devices/platform/soc/5101000.usb"
            wait("the USB trigger", lambda: trigger in calls())
            assert not any(call.startswith("modprobe") for call in calls()), calls()
            assert "systemctl start systemd-udevd" in calls()
            shutil.rmtree(root / "sys/bus/usb/devices/1-1")
            time.sleep(1.5)
            assert "systemctl stop systemd-udevd" not in calls(), "stopped with a pad present"
            shutil.rmtree(root / "sys/class/input/input9")
            wait("udevd to stop", lambda: "systemctl stop systemd-udevd" in calls())
            assert "udevadm settle -t 0" in calls()
            # The fake writes down the call before it acts.
            wait("its end", lambda: not (root / "udevd-active").exists())
        finally:
            watcher.kill()
            process_wait(watcher, "killed device watcher exit")

        # A card in the second slot, as the kernel reports it.
        if os.geteuid():
            print("skip - uevents of a second card and before udevd listens need root")
        else:
            check_second_card(binary, env, root, log)
            check_missed(binary, env, root, log)
    print("ok")


if __name__ == "__main__":
    main()
