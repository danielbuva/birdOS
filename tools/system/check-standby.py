"""Exercise the built standby worker in an empty, disposable chroot.

Never expose the real manager, power supplies, panel, proc or input devices
to timer and cancellation tests. The parent observes ordinary files only.
"""
from contextlib import contextmanager
import fcntl
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import time


def check(root, binary, wrapper, powerstate=None):
    run = root / "run"
    bird = run / "bird"
    ready = bird / "bird-suspend-resume-ready"
    state = bird / "standby.state"
    lid = run / "lid-closed.flag"
    power = run / "power-fake-suspend-active.flag"
    session = bird / "content-session.pid"
    app = bird / "application-contract-ready"
    pending = bird / "boot-volume-pending"
    supply = root / "sys/class/power_supply"
    usb = supply / "axp20x-usb/online"
    status = supply / "battery/status"
    native = run / "bird-powerstate/charge-ready"
    panel = root / "sys/class/backlight/backlight"
    light = panel / "bl_power"
    level = panel / "brightness"
    hdmi = root / "sys/module/bird_tv/parameters/picture"
    cpu = root / "sys/devices/system/cpu"
    cpu_gov = cpu / "cpufreq/policy0/scaling_governor"
    gpu_gov = root / "sys/devices/platform/soc/1800000.gpu/devfreq/1800000.gpu/governor"
    cores = [cpu / f"cpu{i}/online" for i in (1, 2, 3)]
    led = root / "sys/class/leds/green:power/brightness"
    config = root / "storage/.config/system/configs/system.cfg"
    log = root / "storage/bird-data/Bird/log/suspend-latest.log"
    sleep = root / "sys/power"
    alarm = root / "sys/class/rtc/rtc0/wakealarm"
    charger = supply / "battery/charge_behaviour"
    capacity = supply / "battery/capacity"
    calls = run / "calls"
    boot_config = ("system.suspendmode=off\nsystem.suspend.enable=1\n"
                   "system.suspend.park_cores=1\nsystem.suspend.enable_timed_shutdown=1\n"
                   "system.shutdown_delay=900\nsystem.shutdown_delay_running_game=900\n"
                   "other.settings=keep\n")

    def put(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{value}\n")

    def read(path):
        return path.read_text().strip()

    def install(source, target):
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        target.chmod(0o755)

    for lib in ("ld-linux-aarch64.so.1", "libc.so.6", "libm.so.6", "libresolv.so.2"):
        for parent in (Path("/lib"), Path("/usr/lib")):
            if (parent / lib).exists():
                install(parent / lib, root / "lib" / lib)
                break
    install("/usr/bin/busybox", root / "usr/bin/busybox")
    (root / "usr/lib").symlink_to("../lib")
    # The independent glibc searches the lib64 aliases, the installed
    # reference uses lib. Neither has its normal cache inside the test.
    (root / "lib64").symlink_to("lib")
    (root / "usr/lib64").symlink_to("lib")
    (root / "bin").mkdir()
    (root / "bin/sh").symlink_to("../usr/bin/busybox")
    install(binary, root / "usr/bin/bird-standby")
    install(wrapper, root / "flash/bird/bird-suspend.sh")
    install("/usr/bin/rocknix-fake-suspend", root / "usr/bin/rocknix-fake-suspend")
    # Use shell builtins throughout. Even the stalled command has no
    # grandchildren to outlive cancellation.
    for cmd in ("bird-gain", "swaymsg", "systemctl", "bird-scope", "bird-fixed-control-exit.sh", "supervisor.sh"):
        stub = root / ("flash/bird" if cmd.endswith(".sh") else "usr/bin") / cmd
        stub.write_text("""#!/bin/sh
echo "${0##*/} $*" >>/run/calls
# A step a test holds open until it writes to the pipe.
if [ -p "/run/slow-${0##*/}" ]; then read -r line <"/run/slow-${0##*/}"; fi
[ "${0##*/}" != supervisor.sh ] || [ ! -e /run/card-full ] || exit 1
[ "${0##*/}" != systemctl ] || [ "$1" = is-active ] || [ ! -e /run/no-poweroff ] || exit 1
if [ -f /run/cut ]; then
    IFS= read -r at </run/cut
    [ "$at" != "${0##*/} $1" ] || { /usr/bin/busybox rm /run/cut; kill -9 $PPID; exit 0; }
fi
case "$1" in
    audible)
        if [ -p /run/stall ]; then read -r line </run/stall; fi
        [ ! -f /run/muted ] || exit 1
        printf '7:codec:speaker' ;;
    mute|wake)
        [ "$2" = 7:codec:speaker ] || exit 1
        if [ "$1" = mute ] && [ -f /run/switched ]; then exit 1; fi ;;
    is-active) [ -f /run/legacy ] || exit 3 ;;
    pause) : >/run/bird/standby.scope ;;
    resume) /usr/bin/busybox rm -f /run/bird/standby.scope ;;
esac
if [ "$0" = /flash/bird/bird-fixed-control-exit.sh ] && [ ! -e /run/failed ]; then
    /usr/bin/busybox rm -f /run/bird/content-session.pid
fi
""")
        stub.chmod(0o755)

    (root / "dev/input").mkdir(parents=True)
    log.parent.mkdir(parents=True)
    put(root / "dev/random", "X")
    put(panel / "max_brightness", 2499)
    put(light, 0)
    put(level, 25)
    put(led, 1)
    put(cpu_gov, "performance")
    put(gpu_gov, "simple_ondemand")
    for core, on in zip(cores, (1, 0, 1)):
        put(core, on)
    put(usb, 1)
    put(status, "Not charging")
    put(hdmi, "disconnected")
    put(app, "")
    put(calls, "")
    put(config, boot_config)
    put(run / "legacy", "")

    def isolate():
        os.chroot(".")
        os.chdir("/")

    @contextmanager
    def action(policy, *args):
        program = (["/flash/bird/bird-suspend.sh"] if policy == "wrapper"
                   else ["/usr/bin/bird-standby", policy])
        with subprocess.Popen([*program, *args], cwd=root, preexec_fn=isolate,
                              env={"PATH": "/usr/bin:/bin"}, stdin=subprocess.DEVNULL) as child:
            try:
                yield child
            finally:
                if child.poll() is None:
                    child.kill()

    def run_action(*args):
        with action(*args) as child:
            assert child.wait(timeout=6) == 0, args

    def until(fn):
        deadline = time.monotonic() + 6
        while not fn():
            if time.monotonic() >= deadline:
                raise AssertionError((read(light), read(cpu_gov), read(calls), list(bird.iterdir())))
            time.sleep(.01)

    def asleep():
        # The governors are written after the cores: wait for all of it.
        until(lambda: state.exists() and read(light) == "4" and read(cores[2]) == "0"
              and read(cpu_gov) == read(gpu_gov) == "powersave" and read(led) == "0")
        assert not ready.exists()

    def awake(child):
        assert child.wait(timeout=6) == 0 and ready.is_file()
        assert read(light) == "0" and read(level) == "25" and read(led) == "1"
        assert read(cpu_gov) == "performance" and read(gpu_gov) == "simple_ondemand"
        assert list(map(read, cores)) == ["1", "0", "1"]
        assert not any(p.exists() for p in (state, power, lid, bird / "standby.wake"))
        assert "poweroff.target" not in read(calls)
        assert "wake-strike raw=250" in read(log) and "restored raw=25" in read(log)
        assert not (bird / "standby.scope").exists()
        calls.write_text("")

    mute = "bird-gain mute 7:codec:speaker"
    release = "bird-gain wake 7:codec:speaker"
    before = config.read_bytes()
    with action("wrapper", "lid", "close") as child:
        asleep()
        assert lid.exists() and not power.exists()
        run_action("wrapper", "lid", "close")
        run_action("wrapper", "power")
        assert child.poll() is None
        run_action("wrapper", "lid", "open")
        assert mute in read(calls) and release in read(calls)
        awake(child)
    assert config.read_bytes() == before
    # Fixed controls can enter the native recovery path directly.
    # A late provider change must not create a second sleeper.
    for close, wake in ((("power",), ("power",)), (("lid", "close"), ("lid", "open"))):
        with action("native", *close) as child:
            asleep()
            run_action("stock", *wake)
            awake(child)
    put(level, 0)
    put(run / "muted", "")
    with action("guard", "power") as child:
        asleep()
        assert power.exists()
        run_action("guard", "lid", "close")
        run_action("guard", "power")
        assert power.exists() and lid.exists() and child.poll() is None
        run_action("guard", "lid", "open")
        assert mute not in read(calls) and release not in read(calls)
        awake(child)
    (run / "muted").unlink()
    # A new selection can arrive between inspection and mute.
    put(run / "switched", "")
    with action("guard", "power") as child:
        asleep()
        run_action("guard", "power")
        assert mute in read(calls) and release not in read(calls)
        awake(child)
    (run / "switched").unlink()
    put(hdmi, "connected")
    run_action("guard", "power")
    run_action("guard", "lid", "close")
    assert lid.exists() and not state.exists() and not power.exists()
    run_action("guard", "lid", "open")
    assert not lid.exists() and ready.exists() and read(light) == "0"
    put(hdmi, "disconnected")
    # A lid closed over a dimmed menu opens at the level before dimming.
    dim = bird / "menu-dim"
    put(level, 3)
    put(dim, 25)
    with action("native", "lid", "close") as child:
        asleep()
        run_action("native", "lid", "open")
        awake(child)
    assert not dim.exists()
    print("PASS panel, audio, power toggle, HDMI, duplicate and mixed lid actions", flush=True)

    # Reopen before the volume marker and during a stuck client. Ensure
    # a late mute cannot outlive the sleeper and affect the awake panel.
    for slow in (False, True):
        if slow:
            os.mkfifo(run / "stall")
        else:
            pending.touch()
        with action("stock", "lid", "close") as child:
            until(lambda: read(light) == "4" and (not slow or "bird-gain audible" in read(calls)))
            run_action("stock", "lid", "open")
            assert mute not in read(calls) and release not in read(calls)
            awake(child)
        (run / "stall" if slow else pending).unlink()

    with action("native", "power") as child:
        asleep()
        put(session, "active")
        until(lambda: (bird / "standby.scope").exists())
        child.kill()
        assert child.wait(timeout=3) < 0
        run_action("wrapper", "power")
        assert ready.is_file() and not state.exists() and not power.exists()
        assert read(light) == "0" and read(level) == "25" and read(cpu_gov) == "performance"
        assert "bird-scope resume" in read(calls) and release in read(calls)
        session.unlink()
    print("PASS boot race, stalled audio, delayed session and worker loss", flush=True)

    immediate = boot_config.replace("=900", "=0")
    put(config, immediate)
    put(native, "")
    for policy, battery, online in (("stock", "Charging", "1"), ("guard", "Not charging", "1"),
                                    ("native", "Not charging", "1"), ("native", "Unknown", "0"),
                                    ("native", "Discharging", "invalid")):
        put(status, battery)
        put(usb, online)
        calls.write_text("")
        with action(policy, "lid", "close") as child:
            asleep()
            if policy == "guard":
                until(lambda: "is-active --quiet bird-charge-limit.service" in read(calls))
            time.sleep(.08)
            assert child.poll() is None
            run_action(policy, "lid", "open")
            awake(child)
    put(usb, 0)
    put(status, "Discharging")
    put(session, "active")
    put(config, boot_config.replace("_running_game=900", "_running_game=0"))
    put(run / "failed", "")
    with action("native", "lid", "close") as child:
        until(lambda: "bird-fixed-control-exit.sh" in read(calls))
        asleep()
        run_action("native", "lid", "open")
        awake(child)
    (run / "failed").unlink()
    assert session.exists()
    # TERM succeeded and removed the foreground record. A failed writer
    # still owns its RAM recovery across wake and the next empty timer.
    incomplete = bird / ("unsaved-" + "ab" * 16)
    incomplete.mkdir()
    for active in (True, False):
        calls.write_text("")
        put(config, immediate)
        with action("native", "lid", "close") as child:
            asleep()
            until(lambda: not session.exists())
            time.sleep(.1)
            assert ("bird-fixed-control-exit.sh" in read(calls)) == active
            assert "poweroff.target" not in read(calls) and child.poll() is None
            run_action("native", "lid", "open")
            awake(child)
    incomplete.rmdir()
    # Deep sleep takes the place of the timed shutdown when the loader offers
    # it. These are ordinary files, so the unit "wakes" at once each time.
    put(config, immediate)
    put(status, "Discharging")
    put(supply / "axp20x-usb/power/wakeup", "disabled")

    def offer(online=0, percent=50, modes="s2idle [deep]"):
        put(usb, online)
        put(capacity, percent)
        put(sleep / "mem_sleep", modes)
        put(sleep / "wakeup_count", 7)
        put(sleep / "state", "")
        put(charger, "[auto] inhibit-charge")
        put(alarm, "")
        calls.write_text("")

    offer()
    with action("native", "lid", "close") as child:
        until(lambda: read(sleep / "state") == "mem" and read(alarm) == "0")
        assert read(charger) == "inhibit-charge" and read(sleep / "mem_sleep") == "deep"
        assert read(supply / "axp20x-usb/power/wakeup") == "enabled"
        # A cable woke it. The charge owner needs software standby from here.
        put(usb, 1)
        put(sleep / "state", "")
        time.sleep(3.5)
        assert not read(sleep / "state") and child.poll() is None
        run_action("native", "lid", "open")
        assert "bird-suspend deep=1 " in read(log)
        awake(child)
    # Nothing woke it for good: it sleeps again.
    offer()
    with action("native", "power") as child:
        until(lambda: read(sleep / "state") == "mem" and read(alarm) == "0")
        put(sleep / "state", "")
        until(lambda: read(sleep / "state") == "mem" and read(alarm) == "0")
        run_action("native", "power")
        awake(child)
    offer(online=1)
    with action("native", "lid", "close") as child:
        asleep()
        time.sleep(.1)
        assert not read(sleep / "state") and read(charger).startswith("[auto]")
        run_action("native", "lid", "open")
        awake(child)
    # Without all of these the unit powers off after saving, as before.
    for off in ("loader", "reserve", "setting", "owner"):
        offer(percent=10 if off == "reserve" else 50, modes="[s2idle]" if off == "loader" else "s2idle [deep]")
        put(config, immediate + "system.suspend.deep=0\n" if off == "setting" else immediate)
        if off == "owner":
            native.unlink()
        run_action("native", "lid", "close")
        assert not read(sleep / "state") and read(charger).startswith("[auto]"), off
        assert "start poweroff.target" in read(calls), off
        run_action("native", "lid", "open")
        put(native, "")
    put(sleep / "mem_sleep", "[s2idle]")
    print("PASS deep sleep, cable wake, repeat, reserve and off switch", flush=True)

    calls.write_text("")
    put(session, "active")
    run_action("native", "lid", "close")
    steps = read(calls)
    order = ["bird-scope pause", "bird-scope resume", "bird-fixed-control-exit.sh",
             release, "systemctl --no-block start poweroff.target"]
    positions = [steps.index(name) for name in order]
    assert sorted(positions) == positions and not session.exists()
    run_action("native", "lid", "open")
    # The rows in the menu win over the config, which says at once.
    chosen = root / "storage/bird-data/Bird/state"
    note = chosen / "resume"
    osd = bird / "osd-target"
    game = "/storage/roms/GBA/A game & more.gba"

    def play(line=game, target="retroarch"):
        put(chosen / "recent.txt", "/storage/roms/NES/before.nes\n" + line)
        put(osd, target)
        put(session, "active")
        note.unlink(missing_ok=True)
        calls.write_text("")

    # Held at a cable, with a TV and a day of standby still to go: the first
    # press sleeps, the hold saves, notes the game and switches off.
    put(config, boot_config.replace("=900", "=0"))
    put(chosen / "off-after", 1440)
    put(usb, 1)
    play()
    with action("native", "power") as child:
        asleep()
        time.sleep(.1)
        assert child.poll() is None and "poweroff.target" not in read(calls)
        put(hdmi, "connected")
        run_action("wrapper", "power", "hold")
        assert child.wait(timeout=6) == 0
        steps = read(calls)
        order = ["bird-fixed-control-exit.sh", release, "start poweroff.target"]
        positions = [steps.index(name) for name in order]
        assert sorted(positions) == positions and not session.exists()
        assert note.read_text() == game + "\n" and note.stat().st_mode & 0o777 == 0o600
    run_action("native", "power")
    # With sleep switched off in the settings the press alone did nothing.
    put(config, boot_config.replace("suspend.enable=1", "suspend.enable=0"))
    play()
    run_action("native", "power", "hold")
    assert "start poweroff.target" in read(calls) and note.read_text() == game + "\n"
    run_action("native", "power")
    put(hdmi, "disconnected")
    # A PSP game goes on too.
    psp = "/storage/roms/PSP/A game.cso"
    play(psp, "kiosk")
    run_action("native", "power", "hold")
    assert "start poweroff.target" in read(calls) and note.read_text() == psp + "\n"
    run_action("native", "power")
    # Nothing to go on with: the menu, a port, a film, DOS, and the row.
    for line, target, choice in ((None, "", "on"), (game, "kiosk", "on"),
                                 ("/storage/videos/a.mkv", "retroarch", "on"),
                                 ("/storage/roms/DOS/a.zip", "retroarch", "on"),
                                 (game, "retroarch", "off")):
        play(line or game, target)
        put(chosen / "resume-game", choice)
        if not line:
            session.unlink()
        run_action("native", "power", "hold")
        assert "start poweroff.target" in read(calls) and not note.exists(), line
        run_action("native", "power")
    (chosen / "resume-game").unlink()
    # A game that could not be saved keeps running, and the screen shows it.
    put(run / "failed", "")
    play()
    with action("native", "power", "hold") as child:
        assert child.wait(timeout=6) == 0
    assert "poweroff.target" not in read(calls) and not note.exists() and session.exists()
    assert read(light) == "0" and not power.exists() and not state.exists()
    (run / "failed").unlink()
    # A state that is still only in RAM: the unit stays on and says so.
    incomplete.mkdir()
    play()
    run_action("native", "power", "hold")
    assert "poweroff.target" not in read(calls) and not note.exists() and read(light) == "0"
    # The power goes at every step. Until all saves are on the card there is no
    # note, so the next start can't open a game that has none.
    for at in ("bird-scope pause", "bird-scope resume", "bird-fixed-control-exit.sh ",
               "bird-scope save", "systemctl --no-block"):
        if at == "bird-scope save":
            incomplete.rmdir()
        play()
        put(run / "cut", at)
        with action("native", "power", "hold") as child:
            assert child.wait(timeout=6) == -9, at
        late = at == "systemctl --no-block"
        assert note.exists() == late and session.exists() == (at in (
            "bird-scope pause", "bird-scope resume", "bird-fixed-control-exit.sh ")), at
        assert not late or note.read_text() == game + "\n"
        run_action("native", "power")
    # A lid that closed during the hold only sleeps.
    put(config, boot_config)
    play()
    with action("native", "lid", "close") as child:
        asleep()
        run_action("native", "power", "hold")
        time.sleep(.1)
        assert child.poll() is None and "poweroff.target" not in read(calls)
        run_action("native", "lid", "open")
        awake(child)
    session.unlink()
    print("PASS held power button, note for the next start and menu rows", flush=True)

    # "power empty" (docs/LOW_BATTERY.md). Nothing sends it yet.
    slow = run / "slow-bird-fixed-control-exit.sh"

    def off_after(child):
        assert child.wait(timeout=6) == 0
        assert "start poweroff.target" in read(calls), read(calls)
        (bird / "standby.going").unlink(missing_ok=True)
        run_action("native", "power")

    def release_step():
        # Returns once the stub has the pipe open for reading.
        with open(slow, "w") as pipe:
            pipe.write("\n")
        slow.unlink()

    def in_the_exit():
        until(lambda: "bird-fixed-control-exit.sh" in read(calls))

    put(config, boot_config)
    # A TV, sleep switched off and a shut lid do not hold it up.
    put(hdmi, "connected")
    put(config, boot_config.replace("suspend.enable=1", "suspend.enable=0"))
    play()
    put(lid, "")
    with action("native", "power", "empty") as child:
        off_after(child)
    assert note.read_text() == game + "\n"
    lid.unlink(missing_ok=True)
    put(hdmi, "disconnected")
    put(config, boot_config)
    # Charging cancels it; a cable with a weak supply does not.
    put(status, "Charging")
    play()
    with action("native", "power", "empty") as child:
        assert child.wait(timeout=6) == 0
    assert "poweroff.target" not in read(calls) and "exit.sh" not in read(calls) and session.exists()
    put(status, "Discharging")
    put(usb, 1)
    play()
    with action("native", "power", "empty") as child:
        off_after(child)
    put(usb, 0)
    # A cable that goes in while asleep, then the word: cancelled, the file the
    # word came with is gone, and the handheld sleeps on behind its lid.
    asked = bird / "empty-asked"
    with action("native", "lid", "close") as child:
        asleep()
        put(status, "Charging")
        calls.write_text("")
        put(asked, "")
        with action("native", "power", "empty") as other:
            until(lambda: not asked.exists())
            time.sleep(.3)
            assert "poweroff.target" not in read(calls)
            put(status, "Discharging")
        run_action("native", "lid", "open")
        assert child.wait(timeout=6) == 0
    run_action("native", "lid", "open")
    # A game that ignores the exit, an older failed save and a card that takes
    # no copy: it goes off all the same, and says what was not kept.
    put(run / "failed", "")
    put(run / "card-full", "")
    incomplete.mkdir()
    kept_log = root / "storage/bird-data/Bird/log/empty-battery.log"
    note.unlink(missing_ok=True)
    play()
    with action("native", "power", "empty") as child:
        off_after(child)
    # Its newest save may lie in Bird/unsaved: the next start opens no game.
    assert not note.exists()
    assert "supervisor.sh --keep-saves" in read(calls) and "could not be kept" in read(kept_log)
    (run / "card-full").unlink()
    kept_log.unlink()
    note.unlink(missing_ok=True)
    play()
    with action("native", "power", "empty") as child:
        off_after(child)
    assert not note.exists()
    assert "supervisor.sh --keep-saves" in read(calls) and not kept_log.exists()
    (run / "failed").unlink()
    incomplete.rmdir()
    # The lid opened, the button pressed and a cable put in while it saves.
    os.mkfifo(slow)
    play()
    with action("native", "power", "empty") as child:
        in_the_exit()
        # Both wait for the sleeper to end, as at a held button.
        with action("native", "lid", "open") as other, action("native", "power") as press:
            put(status, "Charging")
            time.sleep(.1)
            release_step()
            assert child.wait(timeout=6) == 0 and other.wait(timeout=6) == 0 and press.wait(timeout=6) == 0
    assert "start poweroff.target" in read(calls)
    (bird / "standby.going").unlink(missing_ok=True)
    put(status, "Discharging")
    # "empty" in the middle of a held button's save: a press no longer cancels.
    os.mkfifo(slow)
    play()
    with action("native", "power", "hold") as child:
        in_the_exit()
        with action("native", "power", "empty") as other:
            time.sleep(.2)
            release_step()
            assert child.wait(timeout=6) == 0 and other.wait(timeout=6) == 0
    assert "start poweroff.target" in read(calls)
    (bird / "standby.going").unlink(missing_ok=True)
    # Asleep with the lid shut, and music playing behind a shut lid.
    for music in (False, True):
        stay = open(bird / "stay-awake", "w") if music else None
        if stay:
            fcntl.flock(stay, fcntl.LOCK_EX)
        play()
        with action("native", "lid", "close") as child:
            until(lambda: read(light) == "4")
            time.sleep(.2)
            assert child.poll() is None
            with action("native", "power", "empty") as other:
                assert child.wait(timeout=6) == 0 and other.wait(timeout=6) == 0
        assert "start poweroff.target" in read(calls), music
        (bird / "standby.going").unlink(missing_ok=True)
        run_action("native", "lid", "open")
        if stay:
            stay.close()
            (bird / "stay-awake").unlink()
    # A switch-off that systemd refuses: the file goes, so it is said again.
    put(run / "no-poweroff", "")
    put(asked, "")
    play()
    run_action("native", "power", "empty")
    assert not asked.exists()
    (run / "no-poweroff").unlink()
    (bird / "standby.going").unlink(missing_ok=True)
    # The timer's own switch-off is saving when the word comes, and a TV goes in.
    put(config, boot_config.replace("=900", "=1"))
    (chosen / "off-after").unlink(missing_ok=True)
    os.mkfifo(slow)
    play()
    with action("native", "lid", "close") as child:
        in_the_exit()
        put(asked, "")
        with action("native", "power", "empty") as other:
            time.sleep(.2)
            put(hdmi, "connected")
            release_step()
            assert child.wait(timeout=6) == 0 and other.wait(timeout=6) == 0
    assert "start poweroff.target" in read(calls), read(calls)
    put(hdmi, "disconnected")
    put(config, boot_config)
    (bird / "standby.going").unlink(missing_ok=True)
    run_action("native", "lid", "open")
    session.unlink(missing_ok=True)
    print("PASS empty battery: cable, hung game, full card, words during a save, closed lid", flush=True)
    if powerstate:
        # From a reading to the switch-off, both programs as built: powerstate
        # built with the switch on, under a game, on a battery that is empty.
        install(powerstate, root / "usr/bin/bird-powerstate")
        # The wrapper's own choice of provider is checked above.
        (root / "flash/bird/bird-suspend.sh").write_text(
            '#!/bin/sh\nexec /usr/bin/bird-standby native "$@"\n')
        put(usb, 0)
        put(status, "Discharging")
        put(capacity, 4)
        put(supply / "battery/voltage_now", 3500000)
        calls.write_text("")
        note.unlink(missing_ok=True)
        play()
        mark = bird / "battery-empty"
        began = time.monotonic()
        with subprocess.Popen(["/usr/bin/bird-powerstate"], cwd=root, preexec_fn=isolate,
                              env={"PATH": "/usr/bin:/bin"}) as worker:
            try:
                until(mark.exists)
                assert "poweroff.target" not in read(calls) and session.exists()
                while "start poweroff.target" not in read(calls):
                    assert time.monotonic() - began < 90 and worker.poll() is None, read(calls)
                    time.sleep(.2)
                took = time.monotonic() - began
                assert took > 35, took
                until(lambda: (bird / "standby.going").exists())
                assert not session.exists() and note.read_text() == game + "\n"
                assert "bird-scope save" in read(calls)
            finally:
                worker.kill()
        print(f"PASS a battery run down under a game: saved and off after {took:.0f} s", flush=True)
    print("PASS powered delay, uncertain telemetry, failed save and ordered mock shutdown", flush=True)


if __name__ == "__main__":
    if not __debug__ or os.geteuid() or len(sys.argv) not in (3, 4):
        raise SystemExit("use the disposable AArch64 guest with the worker, the wrapper"
                         " and, for the empty battery, bird-powerstate built with its switch on")
    with tempfile.TemporaryDirectory(prefix="standby-") as directory:
        check(Path(directory), *map(Path, sys.argv[1:]))
