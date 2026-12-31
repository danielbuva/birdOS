#!/usr/bin/env python3
"""Twenty first logins on a handheld (tools/system/unit-logins.py, first-login.sh), without one: a try never changes the
saved networks or pairings and never shows the password, a cut off run is undone, and only 20 good ones each way pass."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import signal
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "tools/system/unit-logins.py"
SCRIPT = (ROOT / "tools/system/first-login.sh").read_text()
UUID, OTHER = "0d4c9a5e-7b1f-4c2a-9e3d-5f6a7b8c9d0e", "1d4c9a5e-7b1f-4c2a-9e3d-5f6a7b8c9d0e"
PASSWORD = r' pa"ss\wo rd*$(id)'
BASH = shutil.which("bash")
if int(subprocess.run([BASH, "-c", "echo ${BASH_VERSINFO[0]}"], capture_output=True, text=True).stdout) < 4:
    print("SKIP: needs bash 4 or newer")
    raise SystemExit(77)

STUBS = {
    # The network script, as far as a login sees it.
    "bird-network.sh": r'''
echo "$*" >>$T/network-calls
[ -z "${BIRD_WIFI_WANTED##$T/run/bird-logins/*}" ] || echo "the real switch" >>$T/bad
case $1 in
wifi-start) mkdir -p $T/sys/class/net/wlan0; echo "Bird network step=ipv6 status=0" >>$BIRD_NETWORK_LOG; $(cat $T/proc/sys/kernel/modprobe) -q net-pf-10; $(cat $T/proc/sys/kernel/modprobe) -q netdev-wlan0 || : ;;
wifi-join) IFS= read -r p; printf %s "$p" >$T/typed; ls $T/storage/.config/NetworkManager/system-connections >$T/seen-by-manager
    echo copy >$T/var/lib/iwd/new.psk
    [ ! -e $T/wait ] || { : >$T/waiting; while [ -e $T/wait ]; do sleep 0.05; done; }
    echo "Bird network step=wifi-connection-up status=0 try=1 seconds=5" >>$BIRD_NETWORK_LOG
    [ ! -e $T/refuse ] || { echo "Bird network wifi-join result=failed reason=$(cat $T/refuse) status=4" >>$BIRD_NETWORK_LOG; exit 1; }
    echo connected; echo "02 40 80 10    wlan0" >$T/proc/net/if_inet6 ;;
esac''',
    "nmcli": 'case "$*" in *UUID*) cat $T/active 2>/dev/null ;; *) echo "100 (connected)" ;; esac',
    "ip": 'echo "3: wlan0 inet 10.0.0.9/24"',
    "systemctl": 'case "$*" in is-active*) [ -e "$T/active-${2%.service}" ] ;; esac',
    "mount": '''for d; do :; done; echo "$*" >>$T/mounts; mv "$d" "$d.under"; mkdir "$d"; echo "bird-logins $d tmpfs rw" >>$T/proc/mounts''',
    "umount": '''for d; do :; done; rm -rf "$d"; mv "$d.under" "$d"; grep -v "^bird-logins $d " $T/proc/mounts >$T/m; cat $T/m >$T/proc/mounts''',
    "dmesg": '''echo "[ 9.1] wlan0: deauthenticated from 02:11:22:33:44:55 (Reason: 15=4WAY_HANDSHAKE_TIMEOUT)"''',
    "bluetoothctl": r'''
case "$*" in --agent*) exec cat >/dev/null ;; show) echo "Discoverable: yes" ;; list) echo "Controller 0A:00:00:00:00:01 birdOS" ;;
"devices Paired") [ -e $T/forgotten ] || echo "Device 0B:00:00:00:00:02 x" ;; info*) echo "Connected: no" ;; remove*) echo "$2" >$T/forgotten ;; esac''',
    "uname": "echo 7", "sync": ":",
    "real-modprobe": 'case "$*" in *nothing*|*wlan0*) exit 1 ;; esac',
    "bird-bluetooth": r'''
echo "$*" >>$T/bluetooth-calls
case $1 in
on|off) sed -i "s/^controllers.bluetooth.enabled=.*/controllers.bluetooth.enabled=$([ $1 = on ] && echo 1 || echo 0)/" $T/storage/.config/system/configs/system.cfg
    mkdir -p $T/sys/class/bluetooth/hci0 ;;
pair) [ ! -e $T/nobody ] || { echo "nothing to pair with was found" >&2; exit 1; }
    echo "pairing Dani's pad" >&2; echo bond >$T/storage/.cache/bluetooth/bond; echo "I: Bus=0005" >$T/proc/bus/input/devices ;;
list) [ ! -e $T/storage/.cache/bluetooth/bond ] || printf 'AA:BB:CC:DD:EE:FF\tgamepad\tconnected\tDani pad\n' ;;
esac''',
}


class Unit:
    """A handheld made of folders. The script's paths and programs point there."""

    def __init__(self, folder):
        self.at = Path(folder)
        for name in ("storage/.config/NetworkManager/system-connections", "storage/.cache/bluetooth", "storage/.config/system/configs",
                     "storage/bird-data/Bird/state", "proc/net", "proc/sys/kernel", "proc/bus/input", "sys/class/power_supply/battery",
                     "sys/class/misc/rfkill", "var/lib/iwd", "run/bird/log", "flash/bird", "usr/lib/modules/7", "bin", "usr/bin"):
            (self.at / name).mkdir(parents=True)
        for name, body in STUBS.items():
            path = self.at / ("flash/bird" if name.endswith(".sh") else "bin") / name
            path.write_text(f"#!{BASH}\n{body}\n")
            path.chmod(0o755)
        (self.at / "usr/bin/systemctl").symlink_to(self.at / "bin/systemctl")
        for name, text in {"proc/uptime": "40.12 1.0\n", "proc/mounts": "", "proc/modules": "rtw88 1 0\n", "proc/cmdline": "quiet bird_release=v6.23-itest x\n",
                           "proc/sys/kernel/modprobe": f"{self.at}/bin/real-modprobe\n", "proc/bus/input/devices": "I: Bus=0019\n",
                           "storage/.config/system/configs/system.cfg": "controllers.bluetooth.enabled=0\n",
                           "storage/.cache/bluetooth/real-bond": "key\n",
                           "sys/class/power_supply/battery/capacity": "70\n", "sys/class/power_supply/battery/status": "Charging\n",
                           "usr/lib/modules/7/modules.dep": "kernel/net/ipv6/ipv6.ko:\n",
                           "run/bird/log/NetworkManager": "<info> device (wlan0): Activation: failed for 'Dani home' (reason 'no-secrets', sys)\n"}.items():
            (self.at / name).write_text(text)
        self.save(UUID)
        text = re.sub(r"(?<![\w$}./*])/(?=(run|storage|proc|sys|var|flash|usr/lib/modules|usr/bin/systemctl)\b)", f"{self.at}/", SCRIPT)
        # The clock of a stand-in /proc doesn't run.
        text = text.replace('now() {', 'now() { local t=${EPOCHREALTIME/./}; echo $((10#${t:5:8})); return; ').replace("until_ok 20000", "until_ok 200")
        text = text.replace("until_ok 10000", "until_ok 300").replace("until_ok 5000", "until_ok 300")
        assert "until_ok 200 test" in text and text.count(str(self.at)) > 20
        (self.at / "script").write_text(text)

    def save(self, uuid):
        path = self.at / f"storage/.config/NetworkManager/system-connections/bird-wifi-{uuid}.nmconnection"
        kept = PASSWORD.replace("\\", "\\\\").replace(" ", "\\s", 1)
        path.write_text(f"[connection]\nuuid={uuid}\n\n[wifi]\nssid=68;97;110;105;32;104;111;109;101;\n\n[wifi-security]\nkey-mgmt=wpa-psk\npsk={kept}\n")
        return path

    def saved(self):
        return {str(p.relative_to(self.at)): p.read_bytes() for top in ("storage/.config/NetworkManager", "storage/.cache/bluetooth")
                for p in sorted((self.at / top).rglob("*")) if p.is_file()}

    def start(self, *args):
        env = dict(os.environ, T=str(self.at), PATH=f"{self.at}/bin:{os.environ['PATH']}")
        return subprocess.Popen([BASH, self.at / "script", *args], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)

    def run(self, *args):
        process = self.start(*args)
        out, err = process.communicate(timeout=30)
        self.said = out + err
        for secret in ("pa\"ss", "wo rd", "ani home", "ani's", "ani pad", "AA:BB", "02:11", "10.0.0.9", "68;97"):
            assert secret not in self.said, (secret, self.said)
        return json.loads(out.splitlines()[-1])


with tempfile.TemporaryDirectory() as folder:
    unit = Unit(folder + "/a")
    state, before = unit.at / "storage/bird-data/Bird/state", unit.saved()
    (state / "wifi-on").touch()
    ready = unit.run("ready", "wifi")
    assert ready["ready"] == UUID and ready["way"] == "on" and ready["build"] == "v6.23-itest", ready
    # Nothing joins by itself at the next start, and the person's own switch stays where it is.
    assert (state / "wifi-off").read_text() == "logins\n" and (state / "wifi-on").exists()

    answer = unit.run("wifi", UUID, "early")
    assert answer["ok"] and answer["ipv6"] == 1 and answer["ipv6_before"] == 0 and answer["tries"] == 1, answer
    assert answer["ipv6_step"] == "status=0" and answer["asked"] == ["net-pf-10"] and answer["refused"] == [], answer
    assert answer["manager"] == ["reason no-secrets"] and answer["kernel"] == ["Reason: 15=4WAY_HANDSHAKE_TIMEOUT"], answer
    assert (unit.at / "typed").read_text() == PASSWORD, "the password as it was typed once"
    calls = (unit.at / "network-calls").read_text().splitlines()
    assert calls == ["wifi-start picked", "wifi-join 44616E6920686F6D65 psk", "stop force"], calls
    assert (unit.at / "seen-by-manager").read_text() == "", "NetworkManager knew the network already"
    # All as before, and nothing of the try is left.
    after = lambda u: (u.saved(), (u.at / "proc/mounts").read_text(), (u.at / "proc/sys/kernel/modprobe").read_text(),
                       (u.at / "run/bird-logins").exists(), list((u.at / "var/lib/iwd").iterdir()), (u.at / "bad").exists())
    clean = (before, "", f"{unit.at}/bin/real-modprobe\n", False, [], False)
    assert after(unit) == clean, after(unit)

    (unit.at / "refuse").write_text("no-connection")
    answer = unit.run("wifi", UUID, "early")
    assert not answer["ok"] and answer["reason"] == "no-connection" and after(unit) == clean, answer
    (unit.at / "refuse").unlink()
    # The cable is pulled in the middle of a login.
    (unit.at / "wait").touch()
    cut = unit.start("wifi", UUID, "early")
    while not (unit.at / "waiting").exists():
        time.sleep(.02)
    cut.send_signal(signal.SIGHUP)
    (unit.at / "wait").unlink()
    cut.communicate(timeout=30)
    assert after(unit) == clean, after(unit)
    (unit.at / "active-NetworkManager").touch()
    assert "not a first login" in unit.run("wifi", UUID, "early")["error"] and after(unit) == clean
    (unit.at / "active-NetworkManager").unlink()
    assert "isn't saved" in unit.run("wifi", OTHER, "early")["error"] and "isn't saved" in unit.run("wifi", "../../x", "early")["error"]

    assert unit.run("undo") == {"undone": True} and not (state / "wifi-off").exists() and (state / "wifi-on").exists()
    # A person's own "off" isn't ours to take away.
    (state / "wifi-off").touch()
    unit.run("ready", "wifi")
    unit.run("undo")
    assert (state / "wifi-off").exists()
    (state / "wifi-off").unlink()

    # Two saved: the connected one, or none.
    unit.save(OTHER)
    assert "2 networks are saved" in unit.run("ready", "wifi")["error"] and not (state / "wifi-off").exists()
    for uuid in (UUID, OTHER):
        (unit.at / "active").write_text(uuid + "\n")
        assert unit.run("ready", "wifi")["ready"] == uuid
        unit.run("undo")
    for path in (unit.at / "storage/.config/NetworkManager/system-connections").iterdir():
        path.unlink()
    assert "no network is saved" in unit.run("ready", "wifi")["error"]
    (unit.at / "sys/class/power_supply/battery/capacity").write_text("19\n")
    assert "battery" in unit.run("ready", "wifi")["error"]

    unit = Unit(folder + "/b")
    before = unit.saved()
    settings = unit.at / "storage/.config/system/configs/system.cfg"
    settings.write_text("controllers.bluetooth.enabled=1\n")
    (unit.at / "usr/lib/modules/7/modules.dep").write_text("kernel/net/ipv4/x.ko:\n")
    assert unit.run("ready", "pad")["way"] == "off" and settings.read_text().endswith("=0\n")
    answer = unit.run("pad")
    clean = (before, "", f"{unit.at}/bin/real-modprobe\n", False, [], False)
    assert answer["ok"] and answer["paired"] == answer["buttons"] == 1 and after(unit) == clean, (answer, after(unit))
    (unit.at / "proc/bus/input/devices").write_text("I: Bus=0019\n")
    (unit.at / "nobody").touch()
    answer = unit.run("pad", "AA:BB:CC:DD:EE:FF")
    assert not answer["ok"] and answer["reason"] == "nothing to pair with was found" and after(unit) == clean, answer
    assert (unit.at / "bluetooth-calls").read_text().count("pair AA:BB:CC:DD:EE:FF\n") == 1
    assert "no Bluetooth address" in unit.run("pad", "x; id")["error"]
    unit.run("undo")
    assert settings.read_text().endswith("=1\n") and not (unit.at / "storage/.cache/bird-logins").exists()

    # The second handheld: found, forgets who left, and is as before when it ends.
    settings.write_text("controllers.bluetooth.enabled=0\n")
    unit.run("ready", "pad")
    partner = unit.start("partner")
    assert json.loads(partner.stdout.readline()) == {"partner": "0A:00:00:00:00:01"}
    while not (unit.at / "forgotten").exists():
        time.sleep(.02)
    os.kill(int((unit.at / "run/bird-logins/partner").read_text()), signal.SIGTERM)
    partner.communicate(timeout=30)
    assert after(unit) == clean and (unit.at / "forgotten").read_text() == "0B:00:00:00:00:02\n", after(unit)
    assert not (unit.at / "storage/bird-data/Bird/state/wifi-off").exists()

    # The Mac's part, with a handheld that only answers.
    fake = Path(folder, "unit")
    fake.write_text(f"""#!{BASH}
d={folder}/mac; mkdir -p $d; echo "$1" >>$d/log
case "$1" in
*boot_id) cat $d/boot 2>/dev/null || echo 0 ;;
*reboot) echo $(($(cat $d/boot 2>/dev/null || echo 0) + 1)) >$d/boot ;;
*"cat >"*) cat >$d/script ;;
*" ready "*) cat $d/ready ;;
*" undo") echo '{{"undone": true}}' ;;
*" wifi "*|*" pad"*) n=$(($(cat $d/n 2>/dev/null || echo 0) + 1)); echo $n >$d/n; sed -n "${{n}}p" $d/answers; ! grep -q "^dead $n" $d/dead ;;
esac
""")
    fake.chmod(0o755)
    os.environ.update(BIRD_TRIAL_RUN=str(fake), BIRD_LOGINS=folder + "/logins")
    mac = Path(folder, "mac")
    tool = runpy.run_path(str(TOOL))
    yes = dict(way="on", build="b", when="early", ok=True, status=0, reason="", login_ms=7100, ipv6=1, manager=[], kernel=[], refused=[])
    lost, wrong = dict(yes, ok=False, reason="not-seen"), dict(yes, ok=False, reason="no-connection", refused=["net-pf-10"])

    def mac_run(*args, ready='{"ready": "u-u", "way": "on", "build": "b"}', answers=()):
        shutil.rmtree(mac, ignore_errors=True)
        mac.mkdir()
        (mac / "ready").write_text(ready + "\n")
        (mac / "answers").write_text("".join(json.dumps(a) + "\n" for a in answers))
        (mac / "dead").touch()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                status = tool["main"](list(args))
            except SystemExit as end:
                status = end.code
        return status, out.getvalue(), (mac / "log").read_text().splitlines() if (mac / "log").exists() else []

    status, out, log = mac_run("wifi", "3", answers=[yes, lost, wrong, yes])
    assert status and "2 of 3 worked with on_demand on" in out and "FAILED: no-connection; no driver for net-pf-10" in out, out
    tries = [line.split(".sh ")[1] for line in log if ".sh wifi" in line]
    assert tries == ["wifi u-u early", "wifi u-u late", "wifi u-u late", "wifi u-u early"], "one that says nothing is made again"
    assert sum("reboot" in line for line in log) == 4 and log[-1].endswith(" undo")
    kept = [json.loads(line) for line in Path(folder, "logins/wifi-on.jsonl").read_text().splitlines()]
    assert [r["ok"] for r in kept] == [True, False, False, True]
    status, out, log = mac_run("wifi", "2", answers=[yes])
    assert status and "FAILED: no answer to wifi" in out and log[-1].endswith(" undo"), out
    status, out, log = mac_run("wifi", ready='{"error": "the battery is at 9 %"}')
    assert status == "the battery is at 9 %" and not any("reboot" in line for line in log), "nothing starts"
    status, out, log = mac_run("pad", "1", "--to", "AA:BB:CC:DD:EE:FF", answers=[yes])
    assert status == 0 and any(line.endswith("pad AA:BB:CC:DD:EE:FF") for line in log) and "pairing mode" not in out, (status, out, log)
    assert "pairing mode" in mac_run("pad", "1", answers=[yes])[1]
    older = dict(wrong, build="a")
    Path(folder, "logins/wifi-on.jsonl").write_text("".join(json.dumps(r) + "\n" for r in [older, yes]))
    assert "on_demand on: 1 of 1 worked" in mac_run("report")[1], "another build's answers don't count"

judge = tool["judge"]
on, off = [yes] * 20, [dict(yes, way="off")] * 20
says = lambda rows: judge(rows)[-1]
assert "passes here" in says(on + off) and "passes here" in says(on + off + [lost] * 3)
assert "takes 20" in says(on + off[1:]) and "takes 20" in says(on[1:] + [lost] + off)
assert "does NOT pass" in says(on[1:] + [wrong] + off)
assert "without on_demand too" in says(on + off[1:] + [dict(wrong, way="off")])
assert "does NOT pass" in says(on[1:] + [dict(yes, ipv6=0)] + off) and "passes here" in says(on[1:] + [dict(yes, ipv6=0)] + off[1:] + [dict(yes, way="off", ipv6=0)])
assert "does NOT pass" in says(on[1:] + [dict(yes, refused=["crypto-x"])] + off)
# What Linux asks for in vain with either kernel isn't on_demand's fault.
assert "passes here" in says([dict(r, refused=["crypto-x"]) for r in on + off])
print("ok - first logins: saved networks and pairings stay, no password shows, a cut off run is undone, 20 good ones each way decide")
