#!/usr/bin/env python3
"""Play > Multiplayer (docs/NETPLAY.md): the link script, what the runner adds to
a linked game, and the screen, driven with the pad against a stand-in helper."""
import atexit
import fcntl
import os
import pathlib
import re
import shutil
import signal
import socket
import struct
import subprocess
from host_requirements import bash_has_mapfile, kit_requirement, missing_headers
from host_wait import process_wait, socket_read_until
import sys
import tempfile
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
LINK = ROOT/"tools/system/bird-link.sh"
RUNNER = ROOT/"kernel/rocknix/stock-root/run-content.sh"


def program(path, text):
    path.write_text("#!/bin/bash\n" + text)
    path.chmod(0o755)
    return path


def check(value, message):
    if not value:
        sys.exit(f"FAIL: {message}")


def stopped(pid):
    if pathlib.Path("/proc/self/stat").exists():
        try:
            return pathlib.Path(f"/proc/{pid}/stat").read_text().split()[2] == "Z"
        except FileNotFoundError:
            return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def link_script(at):
    calls, run = at/"calls", at/"run"
    stub = 'echo "${0##*/} $*" >>"%s"\n' % calls
    for name in ("systemctl", "rfkill", "network"):
        program(at/name, stub)
    program(at/"systemctl", stub + '[ "$1" != is-active ] || [ -e "%s" ]\n' % (at/"nm"))
    program(at/"udhcpd", stub + "exec sleep 30\n")
    program(at/"iwctl", stub + 'case "$*" in\n"device list") echo "  wlan0  station" ;;\n'
            '*get-networks*) [ ! -e "%s" ] || echo "  birdOS-link  psk" ;;\n*connect*) [ -e "%s" ] ;;\nesac\n'
            % (at/"there", at/"right"))
    program(at/"ip", stub + 'case "$*" in *"-o addr show"*) echo "3: wlan0    inet 192.168.7.23/24 brd x" ;; esac\n')
    program(at/"btlink", stub + 'case "$1:$2" in\nguard:*) exit "$(cat "%s" 2>/dev/null || echo 0)" ;;\n'
            'host:*) : >"$3/up" ;;\nguest:4821) : >"$3/up"; : >"$3/ready-netplay" ;;\n*) : >"$3/refused" ;;\nesac\nexec sleep 30\n'
            % (at/"verdict"))
    (at/"net/wlan0").mkdir(parents=True)
    env = {**os.environ, "BIRD_NETPLAY_DIR": str(run), "BIRD_NETWORK_FLAG": str(at/"flag"),
           "BIRD_WIFI_WANTED": str(at/"wifi-on"),
           "BIRD_NETWORK_PROGRAM": str(at/"network"), "BIRD_SYSTEMCTL_PROGRAM": str(at/"systemctl"),
           "BIRD_IWCTL_PROGRAM": str(at/"iwctl"), "BIRD_IP_PROGRAM": str(at/"ip"),
           "BIRD_RFKILL_PROGRAM": str(at/"rfkill"),
           "BIRD_UDHCPD_PROGRAM": str(at/"udhcpd"), "BIRD_SYS_CLASS_NET": str(at/"net"),
           "BIRD_LINK_LOG": str(at/"log"), "BIRD_LINK_TRIES": "3",
           "BIRD_GAMBATTE_OPTIONS": str(at/"Gambatte.opt"),
           "BIRD_SAVES_RUN": str(at/"claims"),
           "BIRD_PSP_CONFIG": str(at/"ppsspp.ini"), "BIRD_LINK_GRACE": "0",
           "BIRD_LINKD_PROGRAM": str(at/"btlink"), "BIRD_BLUETOOTH_PROGRAM": str(at/"bluetooth"),
           "BIRD_SYS_CLASS_BLUETOOTH": str(at/"bt"), "BIRD_LINK_BT_MARK": str(at/"bt-mark"),
           "BIRD_SETTINGS": str(at/"settings")}

    def link(*words):
        calls.write_text("")
        result = subprocess.run(["bash", LINK, *words], env=env)
        return result.returncode, calls.read_text()

    direct = shutil.which("flock") and subprocess.run(
        ["bash", "-c", "exec {turn}>/dev/null"], capture_output=True).returncode == 0
    if direct:
        wifi(at, run, calls, env, link)
    else:
        print("skip - direct Wi-Fi needs flock and Bash descriptor allocation")
        # Normally left by radio_up, and needed to exercise forget on stop.
        (at/"flag").touch()
    shared_network(run, link)
    if direct:
        wifi_restore(at, calls, env, link)
    sessions(at, run, env, link, stub)


def wifi(at, run, calls, env, link):
    code, did = link("host", "4821")
    check(code == 0, f"host failed: {(at/'log').read_text()}")
    for line in ("systemctl start dbus.service iwd.service", "iwctl device wlan0 set-property Mode ap",
                 "iwctl ap wlan0 start birdOS-link birdlink-4821", "ip addr add 10.42.42.1/24 dev wlan0"):
        check(line in did, f"host did not run: {line}\n{did}")
    check("start NetworkManager" not in did and "network stop" not in did, "the link started NetworkManager")
    check((at/"flag").exists(), "iwd needs the network request flag")

    check(link("join", "4821")[0] == 1, "joined a network that is not there")
    (at/"there").write_text("")
    code, did = link("join", "4821")
    check(code == 1 and did.count("--passphrase") == 2, f"a wrong code may be tried twice only: {did}")
    (at/"right").write_text("")
    code, did = link("join", "4821")
    check(code == 0 and "ip addr add 10.42.42.2/24 dev wlan0" in did, f"join: {did}")
    check(link("join", "48; rm")[0] == 2, "a code that is not four digits got through")

    link("stop")
    check(link("host", "4821")[0] == 0, "host")
    server = int((run/"udhcpd.pid").read_text())
    link("stop")
    time.sleep(0.2)
    check(stopped(server), "the address server stayed after stop")

    def guarded(verdict):
        link("stop")
        (at/"verdict").write_text(verdict)
        calls.write_text("")
        subprocess.run(["bash", LINK, "host", "4821"], env=env, check=True)
        time.sleep(0.5)
        return "ap wlan0 stop" in calls.read_text()

    check(not guarded("0") and guarded("3"), "the guard's verdict and the access point")


def shared_network(run, link):
    code, did = link("lan")
    check(code == 0 and "network start" in did and (run/"address").read_text() == "192.168.7.23\n", did)
    check(link("session", "join", "netplay", "/g", "192.168.7.5")[0] == 0 and
          (run/"args").read_text() == "--connect\n192.168.7.5\n", "join on a shared network")
    check(link("session", "join", "cable", "/g", "192.168.7.5")[0] == 0, "cable on a shared network")
    options = dict(re.findall(r'^(\S+) = "(.*)"$', (run/"core.opt").read_text(), re.M))
    check("".join(options[f"gambatte_gb_link_network_server_ip_{i}"] for i in range(1, 13)) ==
          "192168007005", "shared server address")
    check(link("session", "join", "netplay", "/g", "x; rm")[0] == 2, "not an address")
    code, did = link("stop")
    check("ap wlan0" not in did and "set-property" not in did and "network stop" in did, did)


def wifi_restore(at, calls, env, link):
    # Wi-Fi switched on: the link takes the radio, and gives it back.
    link("stop")
    (at/"wifi-on").write_text("")
    (at/"nm").write_text("")
    check("network stop force" in link("host", "4821")[1], "the link's radio is not shared")
    (at/"nm").unlink()
    code, did = link("stop")
    time.sleep(0.3)
    did = calls.read_text()
    check(code == 0 and "network stop force" in did and "network wifi-start kept" in did, f"Wi-Fi comes back: {did}")
    (at/"wifi-on").unlink()
    (at/"nm").write_text("")        # a download's, with Wi-Fi not switched on
    check("network stop force" in link("host", "4821")[1], "a download shares the link's radio")
    link("stop")
    (at/"nm").unlink()

    # A Wi-Fi stop still running holds the lock: the link's radio comes after it.
    link("stop")
    with open(at/"network.lock", "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        calls.write_text("")
        waiting = subprocess.Popen(["bash", LINK, "host", "4821"], env=env)
        time.sleep(0.5)
        check("iwd.service" not in calls.read_text() and "rfkill" not in calls.read_text(), "the radio came up under a stop")
    check(waiting.wait(timeout=20) == 0 and "iwd.service" in calls.read_text(), "and comes up after it")
    link("stop")


def sessions(at, run, env, link, stub):
    ini = at/"ppsspp.ini"
    before = ("[General]\nFirstRun = False\n[Network]\nEnableWlan = False\nproAdhocServer = socom.cc\n"
              "NickName = Me\n[Graphics]\nVSync = True\n")
    ini.write_text(before)
    check(link("session", "host", "adhoc", "/storage/roms/PSP/G.iso", "10.42.42.1")[0] == 0, "psp host")
    text = ini.read_text()
    for line in ("EnableWlan = True", "EnableAdhocServer = True", "proAdhocServer = 10.42.42.1",
                 "MacAddress = 02:62:69:72:64:01", "NickName = Me", "VSync = True"):
        check(line in text.splitlines(), f"psp settings lack {line}: {text}")
    check(text.count("EnableWlan") == 1 and not (run/"args").exists(), text)
    ini.write_text(ini.read_text().replace("VSync = True", "VSync = False"))  # changed in the game
    link("stop")
    check(sorted(ini.read_text().splitlines()) == sorted(before.replace("VSync = True", "VSync = False").splitlines())
          and not (at/"ppsspp.ini.bird-link").exists(), ini.read_text())
    ini.write_text("[General]\nA = 1\n")
    check(link("session", "join", "adhoc", "/g", "10.42.42.1")[0] == 0 and
          "EnableAdhocServer = False" in ini.read_text(), "psp guest without a network section")
    link("tidy")
    check("EnableWlan" not in ini.read_text(), "tidy left the settings")

    program(at/"bluetooth", stub + 'case "$1" in on) mkdir -p "%s/hci0" ;; off) rm -rf "%s/hci0" ;; esac\n'
            % (at/"bt", at/"bt"))
    link("stop")
    check(link("bt-host", "4821")[0] == 0, f"bt host: {(at/'log').read_text()}")
    check((at/"bt-mark").exists(), "Bluetooth was off and nothing says so")
    relay_id = int((run/"btlink.pid").read_text())
    code, did = link("stop")
    check("bluetooth off" in did and not (at/"bt-mark").exists(), did)
    time.sleep(0.2)
    check(stopped(relay_id), "the relay stayed after stop")
    check(link("bt-join", "0000")[0] == 1, "a refused join passed")
    check(link("bt-join", "4821")[0] == 0 and link("bt-wait", "netplay")[0] == 0, "bt join")
    check(link("bt-wait", "cable")[0] == 1, "waited for nothing")
    os.kill(int((run/"btlink.pid").read_text()), signal.SIGKILL)
    time.sleep(0.2)
    env["BIRD_LINK_TRIES"] = "100"
    before = time.monotonic()
    check(link("bt-wait", "cable")[0] == 1, "waited for a link that is gone")
    works = (at/"btlink").read_text()
    program(at/"btlink", "exit 1\n")
    check(link("bt-host", "4821")[0] == 1 and time.monotonic() - before < 10, "a relay that ended was waited for")
    program(at/"btlink", works.split("\n", 1)[1])
    env["BIRD_LINK_TRIES"] = "3"
    link("stop")
    (at/"bt/hci0").mkdir(parents=True, exist_ok=True)
    check("bluetooth on" not in link("bt-host", "4821")[1] and "bluetooth off" not in link("stop")[1],
          "a Bluetooth that was on must stay on")
    # Left on, but its adapter is not there yet.
    (at/"bt/hci0").rmdir()
    (at/"settings").write_text("controllers.bluetooth.enabled=1\n")
    check("bluetooth on" in link("bt-host", "4821")[1] and not (at/"bt-mark").exists()
          and "bluetooth off" not in link("stop")[1], "a Bluetooth that was left on was switched off")
    (at/"settings").unlink()
    (at/"bt-mark").write_text("")
    check("bluetooth off" in link("tidy")[1], "a cut-off session left Bluetooth on")

    check(link("session", "host", "netplay", "/storage/roms/FC/A b.nes")[0] == 0, "session")
    check((run/"args").read_text() == "--host\n", "host args")
    config = (run/"append.cfg").read_text()
    for line in ('netplay_public_announce = "false"', 'netplay_nat_traversal = "false"',
                 'netplay_use_mitm_server = "false"', 'savestate_auto_load = "false"',
                 'rewind_enable = "false"', 'run_ahead_enabled = "false"'):
        check(line in config, f"netplay config lacks {line}")
    check(link("session", "join", "netplay", "/g")[0] == 0 and
          (run/"args").read_text() == "--connect\n10.42.42.1\n", "join args")

    (at/"Gambatte.opt").write_text('gambatte_gb_colorization = "auto"\ngambatte_gb_link_mode = "Not Connected"\n')
    check(link("session", "join", "cable", "/g")[0] == 0, "cable session")
    options = dict(re.findall(r'^(\S+) = "(.*)"$', (run/"core.opt").read_text(), re.M))
    digits = "".join(options[f"gambatte_gb_link_network_server_ip_{i}"] for i in range(1, 13))
    check(".".join(str(int(digits[i:i+3])) for i in range(0, 12, 3)) == "10.42.42.1", "server address")
    check(options["gambatte_gb_link_mode"] == "Network Client" and
          options["gambatte_gb_colorization"] == "auto" and
          (run/"core.opt").read_text().count("gambatte_gb_link_mode") == 1, "core options")
    check((run/"args").read_text().strip() == "", "a cable game got netplay arguments")
    check(link("session", "host", "cable", "/g")[0] == 0 and
          'gambatte_gb_link_mode = "Network Server"' in (run/"core.opt").read_text(), "cable host")

    # The last game's progress is still in memory: waited for, or refused.
    claim = at/"claims/unsaved-0123456789abcdef0123456789abcdef"
    claim.mkdir(parents=True)
    (claim/"0.path").write_text("/storage/bird-data/States/gambatte/GB/A b.gb/A b.state.auto")
    check(link("session", "host", "cable", "/storage/roms/GB/A b.gb")[0] == 1 and not (run/"args").exists(),
          "a link over a save that the card refused")
    check(link("session", "host", "cable", "/storage/roms/GB/C.gb")[0] == 0 and
          link("session", "join", "netplay", "/storage/roms/GB/A b.gb")[0] == 0, "another game's save, or a guest")
    (claim/"job").write_text("")
    writer = threading.Timer(0.4, lambda: shutil.rmtree(claim))
    writer.start()
    check(link("session", "host", "cable", "/storage/roms/GB/A b.gb")[0] == 0 and not claim.exists(),
          "the writer was not waited for")

    code, did = link("stop")
    check(code == 0 and not run.exists() and "network stop" in did and
          "iwctl known-networks birdOS-link forget" in did, f"stop: {did}")


def runner(at):
    """netplay_for, retroarch_netplay and its end, as run-content.sh holds them."""
    text = RUNNER.read_text()
    functions = "".join(re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", text, re.M | re.S).group()
                        for name in ("netplay_for", "retroarch_netplay"))
    link = {**os.environ, "BIRD_NETPLAY_DIR": str(at/"no-run"), "BIRD_LINK_CARD": str(at/"data/Bird"), "BIRD_PLAYER_NOW": str(at/"player"),
            "BIRD_NETWORK_PROGRAM": "true", "BIRD_NETWORK_FLAG": str(at/"no-flag"), "BIRD_LINK_LOG": str(at/"log"),
            "BIRD_WIFI_WANTED": str(at/"no-wifi"),
            "BIRD_PSP_CONFIG": str(at/"no.ini"), "BIRD_LINK_BT_MARK": str(at/"no-mark")}
    run, data = at/"run2", at/"data"
    save = data/"Saves/nestopia_p2/FC/A.nes"
    save.mkdir(parents=True)
    (save/"A.srm").write_text("mine")

    state = data/"States/nestopia/FC/A.nes"
    state.mkdir(parents=True)

    def apply(role, kind, args, rom="/storage/roms/FC/A.nes", asked=None, save_dir=save, played="", after="stop"):
        run.mkdir(exist_ok=True)
        for name, value in (("game", rom), ("role", role), ("kind", kind)):
            (run/name).write_text(value + "\n")
        (run/"args").write_text(args)
        script = functions + f'''
BIRD_NETPLAY_DIR="{run}" RAD_ROM="{asked or rom}" RAD_DATA="{data}" RAD_SAVE="{save_dir or ''}"
RAD_STATE="{state}" RAD_CORE=nestopia RAD_TITLE=FC/A.nes RAD_APPEND=/tmp/a.cfg BIRD_PROVIDER_DIR=/usr/lib/libretro
export BIRD_PROVIDER_SAVES="$RAD_SAVE" BIRD_PROVIDER_STATES=/states
retroarch_netplay || exit 9
{played}
printf '%s\\n' "$RAD_APPEND" "${{RAD_NET[*]:-}}" "$BIRD_PROVIDER_SAVES" "$BIRD_PROVIDER_STATES"
'''
        result = subprocess.run(["bash", "-u", "-c", script], stdout=subprocess.PIPE, text=True, env=link)
        if after:
            subprocess.run(["bash", LINK, after], env=link, check=True)
        return result.returncode, result.stdout.split("\n")

    code, (append, args, saves, states, _) = apply("join", "netplay", "--connect\n10.42.42.1\n")
    check(code == 0 and append == f"/tmp/a.cfg|{run}/append.cfg|{run}/guest.cfg", append)
    check(args == "--connect 10.42.42.1 --sram-mode noload-nosave", args)
    check(saves == f"{run}/guest/saves" and states == f"{run}/guest/states",
          "the guest's game still sees its own saves")
    check(f'savefile_directory = "{run}/guest/saves"' in (run/"guest.cfg").read_text(), "guest.cfg")

    code, (append, args, saves, states, _) = apply("host", "netplay", "--host\n")
    copy = data/"Bird/link-backup/nestopia/FC/A.nes/A.srm"
    check(code == 0 and args == "--host" and saves == str(save), "host")
    check(copy.read_text() == "mine", "no copy of the host's save")
    (save/"A.srm").write_text("newer")
    code, (append, args, saves, _, _) = apply("join", "cable", "")
    check(code == 0 and args == "" and saves == str(save) and copy.read_text() == "newer", "cable")

    code, (append, args, saves, _, _) = apply("host", "netplay", "--host\n", asked="/storage/roms/FC/B.nes")
    check(code == 0 and append == "/tmp/a.cfg" and args == "" and saves == str(save),
          "another game was linked")
    check(apply("join", "netplay", "--connect\nx\n", save_dir="")[0] == 9, "no save profile must refuse")

    # The resume point holds the old save: it returns only if the save stayed.
    auto = state/"A.state.auto"
    auto.write_text("old")
    check(apply("host", "netplay", "--host\n", played=f'[ ! -e "{auto}" ] || exit 7')[0] == 0,
          "the resume point was there during the link")
    check(auto.read_text() == "old", "an untouched save lost its resume point")
    # Even a partial list can contain real names. Stop on its error
    # instead of dropping a state whose name did not come through.
    broken = at/"broken-list"
    broken.mkdir()
    program(broken/"find", 'printf "%s\\0" "$1/A.state.auto"\nexit 1\n')
    original_path = link["PATH"]
    link["PATH"] = f"{broken}:{original_path}"
    check(apply("host", "cable", "", after=None)[0] == 9 and auto.read_text() == "old",
          "an incomplete list moved the original")
    link["PATH"] = original_path
    # A failed comparison says nothing about a trade. The next tidy can try again.
    check(apply("host", "cable", "", after=None)[0] == 0, "link before a read error")
    record = data/"Bird/state/link-resume"
    aside = data/"Bird/link-backup/nestopia/FC/A.nes.resume/A.state.auto"
    program(broken/"find", f'case "$1" in *.resume/.) exit 1;; esac\nexec "{shutil.which("find")}" "$@"\n')
    subprocess.run(["bash", LINK, "tidy"], env={**link, "PATH": f"{broken}:{original_path}"}, check=True)
    check(record.exists() and not auto.exists() and aside.read_text() == "old", "a failed list ended recovery")
    hidden = aside.parent.with_name("unavailable")
    aside.parent.rename(hidden)
    subprocess.run(["bash", LINK, "tidy"], env=link, check=True)
    check(record.exists() and not auto.exists(), "a missing folder ended recovery")
    hidden.rename(aside.parent)
    failing = at/"unreadable"
    failing.mkdir()
    program(failing/"cmp", "exit 2\n")
    subprocess.run(["bash", LINK, "tidy"], env={**link, "PATH": f"{failing}:{link['PATH']}"}, check=True)
    check(record.exists() and not auto.exists() and aside.read_text() == "old", "a failed comparison ended recovery")
    subprocess.run(["bash", LINK, "tidy"], env=link, check=True)
    check(auto.read_text() == "old" and not record.exists(), "no retry after the card could be read")
    check(apply("host", "cable", "", after=None)[0] == 0, "link before a missing save")
    (save/"A.srm").unlink()
    subprocess.run(["bash", LINK, "tidy"], env=link, check=True)
    check(record.exists() and not auto.exists() and aside.read_text() == "old", "a missing save looked unchanged")
    (save/"A.srm").write_bytes(copy.read_bytes())
    subprocess.run(["bash", LINK, "tidy"], env=link, check=True)
    check(auto.read_text() == "old" and not record.exists(), "no retry after the save came back")
    (save/"A.srm").unlink()
    check(apply("host", "cable", "", played=f'echo first >"{save}/A.srm"')[0] == 0 and
          not record.exists() and not auto.exists(), "a resume point would undo the first save")
    auto.write_text("old")
    check(apply("host", "cable", "", played=f'echo traded >"{save}/A.srm"')[0] == 0 and not auto.exists(),
          "a resume point would undo the trade")
    check((data/"Bird/link-backup/nestopia/FC/A.nes.resume/A.state.auto").read_text() == "old",
          "the resume point was not kept")
    # A power cut in a session: the next start gives it back.
    (save/"A.srm").write_text("mine")
    auto.write_text("only copy")
    check(apply("host", "cable", "", after=None)[0] == 0 and not auto.exists(), "the cut")
    subprocess.run(["bash", LINK, "tidy"], env=link, check=True)
    check(auto.read_text() == "only copy" and not (data/"Bird/state/link-resume").exists(),
          "a power cut lost the resume point")
    # A cut while it went back: a part of it lies there, and the whole one is still aside.
    (state/"A.state.auto.png").write_text("picture")
    check(apply("host", "cable", "", after=None)[0] == 0 and not list(state.iterdir()), "all of it goes aside")
    (state/".bird-link").write_text("only")
    # Linked again before it is back: the only copy isn't cleared for a new one.
    check(apply("host", "cable", "", after=None)[0] == 9, "a link threw away a resume point")
    subprocess.run(["bash", LINK, "tidy"], env=link, check=True)
    check({p.name: p.read_text() for p in state.iterdir()} ==
          {"A.state.auto": "only copy", "A.state.auto.png": "picture"}, "a cut on the way back")
    (state/"A.state.auto.png").unlink()
    # A cut on the way out: both places have it, and it stays.
    record.write_text(f"{data}/Bird/link-backup/nestopia/FC/A.nes\n{save}\n{state}\n")
    subprocess.run(["bash", LINK, "tidy"], env=link, check=True)
    check(auto.read_text() == "only copy" and not record.exists(), "a cut on the way out")
    # Played on from the save before that: the newer one stays.
    apply("host", "cable", "", after=None)
    auto.write_text("newer")
    subprocess.run(["bash", LINK, "tidy"], env=link, check=True)
    check(auto.read_text() == "newer", "an old resume point landed on a newer one")
    # Cut off in player 2's link. The paths are the first person's now, who has
    # the same save and no resume point: nothing moves, whatever they play.
    who = pathlib.Path(link["BIRD_PLAYER_NOW"])
    who.write_text("2\n")
    auto.write_text("player 2")
    aside = data/"Bird/players/2/link-backup/nestopia/FC/A.nes.resume/A.state.auto"
    check(apply("host", "cable", "", after=None)[0] == 0 and aside.read_text() == "player 2", "player 2's copy")
    for now in (None, "-\n"):
        who.unlink() if now is None else who.write_text(now)
        subprocess.run(["bash", LINK, "tidy"], env=link, check=True)
        check(not auto.exists() and aside.exists(), "somebody else got a player's resume point")
    check(apply("host", "cable", "")[0] == 9, "a link with nobody's saves in place")
    who.unlink()
    check(apply("host", "cable", "")[0] == 0 and not auto.exists() and aside.exists(),
          "the first person's link threw away player 2's copy")
    who.write_text("2\n")
    subprocess.run(["bash", LINK, "tidy"], env=link, check=True)
    check(auto.read_text() == "player 2", "player 2's resume point stayed away")

    # Losing the record is not proof that an earlier session finished. Its
    # resume point can be the only copy. Keep its save beside it, too.
    record = data/"Bird/players/2/link-resume"
    kept = []
    for n, damage in enumerate(("cut", "missing", "zero")):
        text = f"only copy {n}"
        auto.write_text(text)
        (save/"A.srm").write_text(text)
        check(apply("host", "cable", "", after=None)[0] == 0, "link before damage")
        old = pathlib.Path(record.read_text().splitlines()[0])
        kept.append((old, text))
        if damage == "missing":
            record.unlink()
        else:
            record.write_bytes(record.read_bytes()[:13] if damage == "cut" else b"\0" * 16)
        subprocess.run(["bash", LINK, "tidy"], env=link, check=True, timeout=5)
        check(not auto.exists(), "a broken record restored a position")
        (save/"A.srm").write_text("playing again")
        check(apply("host", "cable", "")[0] == 0, "a damaged record prevented another link")
        for prev, contents in kept:
            point = prev.with_name("A.nes.resume")/"A.state.auto"
            check(point.exists() and point.read_text() == contents, "another link lost the only resume point")
            check((prev/"A.srm").read_text() == contents, "another link replaced the matching save")

    # A real trade can replace the previous backup at the following link.
    for n in range(2):
        auto.write_text("earlier")
        check(apply("host", "cable", "", after=None)[0] == 0, "link for a trade")
        chosen = record.read_text().splitlines()[0]
        if n:
            check(chosen == earlier, "a trade left a backup at every link")
        earlier = chosen
        (save/"A.srm").write_text(f"trade {n}")
        subprocess.run(["bash", LINK, "tidy"], env=link, check=True)
        check(not auto.exists(), "a trade brought the earlier state back")

    # The same game and cartridge save can belong to two people. A misplaced
    # record still must not bring the other person's saved position over.
    auto.write_text("only for player 2")
    check(apply("host", "cable", "", after=None)[0] == 0, "link before a player change")
    original = record.read_bytes()
    other = data/"Bird/players/3/link-resume"
    other.parent.mkdir()
    other.write_bytes(original)
    who.write_text("3\n")
    subprocess.run(["bash", LINK, "tidy"], env=link, check=True, timeout=5)
    check(not auto.exists() and record.read_bytes() == original, "somebody else's record restored their position")
    check(other.with_suffix(".damaged").read_bytes() == original, "the misplaced record was discarded")
    who.write_text("2\n")
    subprocess.run(["bash", LINK, "tidy"], env=link, check=True, timeout=5)
    check(auto.read_text() == "only for player 2", "the right player lost their position")

    # The provider puts a version on its state folder. Match every part of
    # a nested title, even when two systems have the same folder and name.
    who.unlink()
    record = data/"Bird/state/link-resume"
    title = "FC/Favorites/È [US].nes"
    other_title = "GB/Favorites/È [US].nes"
    provider_save = data/"Saves/nestopia_p2"/title
    provider_state = data/"States/nestopia_p2_s1"/title
    wrong_state = data/"States/nestopia_p2_s1"/other_title
    backup = data/"Bird/link-backup/nestopia"/title
    aside = backup.with_name(backup.name + ".resume")
    for folder in (provider_save, provider_state, wrong_state, backup, aside):
        folder.mkdir(parents=True)
    (aside/"game.state.auto").write_text("nested")
    for target in (wrong_state, provider_state):
        record.write_text(f"{backup}\n{provider_save}\n{target}\n")
        subprocess.run(["bash", LINK, "tidy"], env=link, check=True, timeout=5)
        check(not list(wrong_state.iterdir()), "a matching folder and name in another system took the position")
    check((provider_state/"game.state.auto").read_text() == "nested", "a nested game lost its position")

    # A note that looks whole after removing a zero byte or dropping the end
    # of the file is still damaged. Keep each note with the files it names.
    (provider_state/"game.state.auto").unlink()
    aside.mkdir()
    (aside/"game.state.auto").write_text("torn")
    whole = f"{backup}\n{provider_save}\n{provider_state}\n".encode()
    for bad in (whole[:-1], whole + b"\n", whole[:12] + b"\0" + whole[12:],
                whole + b"\0", whole + b"x" * 30000):
        record.write_bytes(bad)
        subprocess.run(["bash", LINK, "tidy"], env=link, check=True, timeout=5)
        check(not list(provider_state.iterdir()), "a torn note restored a position")
        check(not record.exists() and any(p.read_bytes() == bad for p in record.parent.glob("link-resume.damaged*")),
              "a torn note was discarded")
    os.mkfifo(record)
    subprocess.run(["bash", LINK, "tidy"], env=link, check=True, timeout=5)
    check(record.is_fifo() and (aside/"game.state.auto").read_text() == "torn", "a pipe changed recovery")
    record.unlink()
    record.write_bytes(whole)
    (aside/"other").write_text("keep")
    subprocess.run(["bash", LINK, "tidy"], env=link, check=True, timeout=5)
    check((provider_state/"game.state.auto").read_text() == "torn" and (aside/"other").read_text() == "keep",
          "retiring a restored state removed unrelated files")


def guard(at):
    """bird-linkd guard against a stand-in nl80211: it counts new stations on
    our device and closes only if none of them finished the handshake."""
    binary = at/"btlink"  # built by relay()

    def attr(kind, value):
        return struct.pack("=HH", 4 + len(value), kind) + value + bytes(-len(value) % 4)

    def message(command, attributes, kind=0x20):
        body = struct.pack("=BBH", command, 1, 0) + attributes
        return struct.pack("=IHHII", 16 + len(body), kind, 0, 0, 0) + body

    index = lambda n: attr(3, struct.pack("=I", n))
    station = lambda authorized: message(19, attr(21, attr(17, struct.pack("=II", 2, 2 if authorized else 0))))
    path = str(at/"nl")

    def run(events, authorized):
        folder = at/f"guard{len(events)}{authorized}"
        folder.mkdir()
        pathlib.Path(path).unlink(missing_ok=True)
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as server:
            server.bind(path)
            server.listen()
            server.settimeout(5)
            process = subprocess.Popen([binary, "guard", "wlan0", folder],
                                       env={**os.environ, "BIRD_GUARD_UNIX": path, "BIRD_LINK_GRACE": "0"})
            end = server.accept()[0]
            end.settimeout(2)
            for event in events:
                end.send(event)
            try:
                end.recv(4096)  # the question for the stations
                end.send(station(authorized))
                end.send(struct.pack("=IHHII", 16, 3, 0, 0, 0))
                status = process.wait(5)
            except OSError:
                process.kill()
                process_wait(process, "killed netplay guard exit")
                status = None
            end.close()
        return status, (folder/"locked").exists()

    knock = message(19, index(1))
    elsewhere = message(19, index(7))
    gone = message(20, index(1))
    check(run([knock] * 5, False) == (3, True), "five wrong tries did not close")
    check(run([knock] * 5 + [elsewhere], True) == (0, False), "closed on the handheld that got in")
    check(run([knock] * 4 + [elsewhere, gone, gone], False) == (None, False), "four tries closed")


def relay(at):
    """bird-linkd, with a Unix socket in place of the radio: a guest's game
    reaches the host's, both ways, and only with the right code."""
    binary = at/"btlink"
    subprocess.run([os.environ.get("CC", "clang"), "-O1", "-g", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    "-fsanitize=address,undefined", "-o", binary, ROOT/"tools/system/bird-linkd.c"], check=True)
    base = 41000 + os.getpid() % 15000
    env = {**os.environ, "BIRD_BTLINK_UNIX": str(at/"radio"), "BIRD_BTLINK_GAME": f"{base},{base + 1}",
           "BIRD_BTLINK_LOCAL": f"{base + 2},{base + 3}"}
    started = []
    atexit.register(lambda: [p.kill() for p in started if p.poll() is None])

    def start(side, code, **more):
        folder = at/f"bt-{side}-{len(started)}"
        folder.mkdir()
        started.append(subprocess.Popen([binary, side, code, folder], env={**env, **more}, stderr=subprocess.DEVNULL))
        return folder

    def await_file(path, there=True):
        for _ in range(200):
            if path.exists() == there:
                return True
            time.sleep(0.02)
        return False

    def refused(code, message, **more):
        guest = start("guest", code, **more)
        # The marker precedes exit. The next guest needs the same two
        # listeners, which are still open during sanitizer teardown.
        check(process_wait(started[-1], "refused guest exit") == 1
              and (guest/"refused").exists(), message)

    hosting = start("host", "4821")
    check(await_file(hosting/"up"), "the host did not listen")
    for _ in range(4):
        refused("0000", "a wrong code got in")
    check(not (hosting/"locked").exists(), "four tries closed the host")
    # One that leaves, or is lost, before its game came may come again.
    leaving = start("guest", "4821")
    check(await_file(leaving/"up") and await_file(hosting/"linked"), "the first join")
    started[-1].send_signal(signal.SIGKILL)
    check(await_file(hosting/"linked", False), "the host still says linked")
    process_wait(started[-1], "killed guest exit")
    joining = start("guest", "4821")
    check(await_file(joining/"up"), "the right code did not get in")
    time.sleep(0.5)
    check(not (joining/"ready-netplay").exists(), "ready before the host's game was there")
    with socket.create_server(("127.0.0.1", base)) as game:
        game.settimeout(8)
        check(await_file(joining/"ready-netplay") and not (joining/"ready-cable").exists(), "the wait")
        guest = socket.create_connection(("127.0.0.1", base + 2), timeout=8)
        server = game.accept()[0]
        server.settimeout(8)
        big = os.urandom(1 << 20)  # a large first state, against answers coming back
        got = {}

        errors = []

        def read(end, size, name):
            try:
                got[name] = socket_read_until(
                    end, lambda data: (len(data) >= size, bytes(data) if len(data) >= size else None),
                    f"{name} relay socket bytes", 30)
            except Exception as error:
                errors.append(error)

        def send(end, data):
            try:
                end.sendall(data)
            except Exception as error:
                errors.append(error)

        readers = [threading.Thread(target=read, args=(guest, len(big), "guest")),
                   threading.Thread(target=read, args=(server, len(big), "server"))]
        for thread in readers:
            thread.start()
        sender = threading.Thread(target=send, args=(server, big))
        sender.start()
        guest.sendall(big[::-1])
        for label, thread in zip(("relay sender", "guest relay reader", "server relay reader"), [sender, *readers]):
            thread.join(30)
            check(not thread.is_alive(), f"timed out waiting for {label}")
        if errors:
            raise errors[0]
        check(got.get("guest") == big and got.get("server") == big[::-1], "bytes were lost on the way")
        # The guest's game leaves and connects again while the host's bytes are
        # still in the air: none of them may reach the new connection.
        os.kill(started[6].pid, signal.SIGSTOP)
        server.sendall(b"late" * 1000)
        guest.close()
        guest = socket.create_connection(("127.0.0.1", base + 2), timeout=8)
        time.sleep(0.2)
        os.kill(started[6].pid, signal.SIGCONT)
        again = game.accept()[0]
        again.settimeout(8)
        again.sendall(b"new")
        check(guest.recv(4) == b"new", "bytes of the old connection reached the new one")
        server.close()
        guest.close()
        check(again.recv(1) == b"", "the host's game was not told")
        again.close()
    for process in started:
        process.terminate()
        process.wait(5)
    check(all(p.returncode in (0, 1, -9, -15) for p in started), [p.returncode for p in started])

    closed = start("host", "1111")
    check(await_file(closed/"up"), "the second host")
    for _ in range(5):
        refused("2222", "refusal")
    check(await_file(closed/"locked") and started[-6].wait(5) == 0, "five wrong codes left the host open")

    # Two pairs in one room: the other pair's host is asked once, however often it is heard.
    hosts = [start("host", code, BIRD_BTLINK_UNIX=f"{at}/radio.{n}") for n, code in ((1, "5555"), (2, "7777"))]
    check(all(await_file(h/"up") for h in hosts), "two hosts")
    lines = "".join(f"00:00:00:00:00:0{n}\tother\tnew\tbirdOS-link\n" for n in (1, 1, 2))
    air = program(at/"air", f"printf '%s' '{lines}'\nsleep 0.3\n")
    search = {"BIRD_BLUETOOTH_PROGRAM": str(air)}
    check(await_file(start("guest", "7777", **search)/"up") and await_file(hosts[1]/"linked"),
          "another pair's host ended the search")
    started[-1].terminate()
    started[-1].wait(5)
    for _ in range(3):
        refused("0000", "a wrong code beside two hosts", **search)
    check(not (hosts[0]/"locked").exists(), "one search cost a host more than one try")
    # Stopped in the middle of a search, it leaves nothing behind that searches on.
    program(air, "echo $$ >\"$0.pid\"\nexec sleep 20\n")
    start("guest", "7777", **search)
    check(await_file(at/"air.pid"), "no search")
    started[-1].terminate()
    check(started[-1].wait(3) == 1 and not os.path.exists(f"/proc/{(at/'air.pid').read_text().strip()}"),
          "the search went on")
    for process in started:
        if process.poll() is None:
            process.kill()


def screen(at):
    sys.path.insert(0, str(ROOT/"apps/kit"))
    from try_app import App
    binary = at/"together"
    subprocess.run([os.environ.get("CC", "clang"), "-O1", "-g", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    "-DKIT_PAGE", f"-I{ROOT/'apps/kit'}", f"-I{ROOT/'launcher'}", "-o", binary, ROOT/"tools/system/bird-together.c",
                    ROOT/"apps/kit/bird-kit.c", ROOT/"apps/kit/qrcodegen.c"], check=True)
    roms = at/"roms"
    for name in ("FC/Old.nes", "GB/Cable Game.gb", "PS/No.chd"):
        (roms/name).parent.mkdir(parents=True, exist_ok=True)
        (roms/name).write_text("x")
    recent = at/"recent.txt"
    recent.write_text("".join(f"\n{roms}/{name}\n" for name in
                              ("GB/Cable Game.gb", "FC/Old.nes", "PS/No.chd", "GB/Gone.gb")) + "app:x\n")
    calls = at/"screen-calls"
    folder = at/"session"
    folder.mkdir()
    helper = program(at/"helper", 'echo "$*" >>"%s"\n[ "$1" != lan ] || echo 127.0.0.1 >"%s/address"\n'
                     % (calls, folder))

    port = 40000 + os.getpid() % 20000

    def drive(*presses, games=recent, peer=None):
        calls.write_text("")
        request = at/"request"
        request.unlink(missing_ok=True)
        app = App([str(binary)], env={"BIRD_ROMS": f"{roms}/", "BIRD_RECENT": str(games),
                                     "BIRD_LINK": str(helper), "BIRD_REQUEST": str(request),
                                     "BIRD_NETPLAY_DIR": str(folder), "BIRD_LINK_PORT": str(port),
                                     "BIRD_LINK_PEER": "127.0.0.1", "BIRD_LINK_STEADY_MS": "600"})
        app.settle(0.4)
        for press in presses:
            if callable(press):
                press(app)
            else:
                app.press(press, settle=0.35)
        shots = os.environ.get("NETPLAY_SHOTS")
        if shots:
            app.shot(f"{shots}/{'-'.join(p if isinstance(p, str) else p.__name__ for p in presses) or 'list'}.png")
        status = app.end(3)
        return status, calls.read_text().splitlines(), request.read_text() if request.exists() else None

    # Newest first: the NES game. A, Host, then A on the code screen.
    status, did, request = drive("a", "a", "a")
    check(status == 23, f"host did not start the game: {status}")
    check(did[0] == "tidy" and re.fullmatch(r"host \d{4}", did[1]) and did[2] == f"session host netplay {roms}/FC/Old.nes 10.42.42.1", did)
    check(request == f"1\nnestopia\nOld\n{roms}/FC/Old.nes\n", repr(request))

    # Join the link cable game, code 9100: waits for no server.
    status, did, request = drive("down", "a", "down", "a", "down", "right", "up", "a")
    check(status == 23, f"join did not start the game: {status}")
    check(did == ["tidy", "join 9100", f"session join cable {roms}/GB/Cable Game.gb 10.42.42.1"], did)
    check(request.startswith("1\ngambatte\nCable Game\n"), repr(request))

    # Join a two-player game: the guest waits for the host's game.
    status, did, _ = drive("a", "down", "a", "a")
    check(status == 23 and did == ["tidy", "join 0000", "wait 10.42.42.1", f"session join netplay {roms}/FC/Old.nes 10.42.42.1"], did)

    # Back out of the code screen: nothing starts and the link is closed.
    status, did, request = drive("a", "a", "b", "b")
    check(status == 0 and request is None and did[-1] == "stop", (status, did))

    (at/"empty").write_text("")
    status, did, _ = drive("a", "b", games=at/"empty")
    check(status == 0 and did == ["tidy"], "an empty list did something")

    status, did, _ = drive("a", "down", "down", "a", "a")
    check(status == 23 and re.fullmatch(r"bt-host \d{4}", did[1]) and did[2].endswith("Old.nes 127.0.0.1"), did)
    status, did, _ = drive("a", "down", "down", "down", "a", "a")
    check(status == 23 and did[1:3] == ["bt-join 0000", "bt-wait netplay"], did)

    # The host's screen closes when bird-link's guard says so.
    def knocked_out(app):
        (folder/"locked").write_text("")
        time.sleep(0.5)

    status, did, request = drive("a", "a", knocked_out, "b", "b")
    check(request is None and "stop" in did, f"a closed link: {did}")
    (folder/"locked").unlink()

    # Shared Wi-Fi: five wrong codes close it, the right one is answered.
    def ask(code):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(1)
            s.sendto(f"BIRDLINK1 {code}".encode(), ("127.0.0.1", port))
            try:
                return s.recv(64).decode()
            except OSError:
                return None

    heard = []

    def guesses(app):
        heard.extend(ask("----") for _ in range(6))
        time.sleep(0.5)

    status, did, request = drive("a", "down", "down", "down", "down", "a", guesses, "b", "b")
    check(heard == ["BIRDLINK1 NO"] * 5 + [None] and request is None, (heard, did))
    check(did[1] == "lan" and did[2] == f"session host netplay {roms}/FC/Old.nes 127.0.0.1", did)

    heard.clear()

    # A guest finds a stand-in host by its code and goes to its address.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
        server.bind(("127.0.0.1", port))
        server.settimeout(8)

        answer_errors = []

        def answer():
            server.settimeout(8)
            deadline = time.monotonic() + 30
            try:
                while time.monotonic() < deadline:
                    text, who = server.recvfrom(64)
                    heard.append(text.decode())
                    server.sendto(b"BIRDLINK1 OK", who)
                    server.settimeout(1)
                else:
                    answer_errors.append(AssertionError("timed out waiting for discovery requests to end"))
            except OSError:
                pass

        thread = threading.Thread(target=answer, daemon=True)
        thread.start()
        status, did, request = drive("a", "down", "down", "down", "down", "down", "a", "up", "a", lambda app: time.sleep(1))
        thread.join(30)
        check(not thread.is_alive(), "timed out waiting for discovery socket listener")
        if answer_errors:
            raise answer_errors[0]
    check(status == 23 and set(heard) == {"BIRDLINK1 1000"} and len(heard) > 1, (status, heard, did))
    check(did[1:] == ["lan", "wait 127.0.0.1", f"session join netplay {roms}/FC/Old.nes 127.0.0.1"], did)


def main():
    with tempfile.TemporaryDirectory(prefix="bird-netplay-") as temp:
        at = pathlib.Path(temp)
        link_script(at)
        print("ok - shared network, Bluetooth, session files and cleanup")
        if bash_has_mapfile():
            runner(at)
            print("ok - a linked game: guest saves in RAM, a copy of every real save, other games untouched")
        else:
            print("skip - linked game saves need Bash mapfile -d and process substitution waits")
        cc = os.environ.get("CC", "clang")
        missing = missing_headers(cc, "linux/genetlink.h", "linux/netlink.h", "linux/nl80211.h")
        if missing:
            print(f"skip - relay and guard need netlink headers ({missing})")
        else:
            relay(at)
            guard(at)
            print("ok - the Bluetooth relay: code, guesses, the wait and a megabyte each way")
        missing = kit_requirement(cc)
        if missing:
            print(f"skip - app kit {missing}")
        else:
            screen(at)
            print("ok - host, join and back out from the screen")


if __name__ == "__main__":
    main()
