#!/usr/bin/env python3
"""The real scripts (bird-network.sh, bird-link.sh) in the orders that `model.blood` found, with services and a
radio that only pretend. One line for each rule: is it in the code?

    replay.py [--tree CHECKOUT]"""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

TOOLS = {
    # $H names what is made to wait at the start of NetworkManager, until the file goes.
    "systemctl": r'''
word=$1; shift
case "$word" in
is-active) for u; do [ -e "$S/${u%.service}" ] && echo active || echo inactive; done; [ -e "$S/NetworkManager" ] || exit 3 ;;
start) for u; do case "$u" in -*) ;; *)
    if [ "$u" = NetworkManager.service ] && [ -n "${H:-}" ]; then : >"$H.here"; while [ -e "$H" ]; do sleep .02; done; fi
    : >"$S/${u%.service}" ;; esac; done ;;
stop) for u; do case "$u" in -*|dbus*) ;; *) [ "$u" != NetworkManager.service ] || echo >>"$S/nm-stops"; rm -f "$S/${u%.service}" ;; esac; done ;;
esac''',
    "rfkill": r'''
case "$1" in
unblock) : >"$S/radio" ;;
block) rm -f "$S/radio" ;;
list) echo "0: phy0: Wireless LAN"; [ -e "$S/radio" ] && echo "	Soft blocked: no" || echo "	Soft blocked: yes" ;;
esac''',
    "nmcli": r'''
[ -e "$S/NetworkManager" ] && [ -e "$S/radio" ] || exit 1
case "$*" in *GENERAL.STATE*) [ -e "$S/unjoined" ] && echo "30 (disconnected)" || echo "100 (connected)" ;; *UUID,TYPE*) echo "u:802-11-wireless:yes" ;; esac''',
    # Out of range: the wait for a network ends without one.
    "nm-online": r'''
[ ! -e "$S/far" ] || { : >"$S/waits"; while [ -e "$S/far" ]; do sleep .02; done; exit 1; }
[ -e "$S/NetworkManager" ]''',
    "iwctl": 'case "$*" in *list*) echo "  wlan0  station" ;; esac',
    "usleep": '[ "$1" -ge 500000 ] && sleep .2 || sleep .01', "ip": "", "sync": "", "journalctl": "", "udhcpd": "", "linkd": "", "bluetooth": "",
}


class Handheld:
    def __init__(self, tree, top):
        self.top, self.state = top, top/"state"
        for folder in ("bin", "state", "net/wlan0", "card", "run"):
            (top/folder).mkdir(parents=True)
        for name, text in TOOLS.items():
            (top/"bin"/name).write_text("#!/bin/bash\n" + text + "\nexit $?\n")
            (top/"bin"/name).chmod(0o755)
        (top/"uptime").write_text("1.00 0.00\n")
        self.network = tree/"kernel/rocknix/stock-root/bird-network.sh"
        self.link = tree/"tools/system/bird-link.sh"
        run = top/"network"
        run.write_text(f'#!/bin/bash\nexec bash "{self.network}" "$@"\n')
        run.chmod(0o755)
        self.on, self.off, self.flag = top/"card/wifi-on", top/"card/wifi-off", top/"run/network-request"
        self.env = dict(os.environ, S=str(self.state), BIRD_NETWORK_FLAG=str(self.flag),
                        BIRD_WIFI_WANTED=str(self.on), BIRD_NETWORK_PROGRAM=str(run), BIRD_NETPLAY_DIR=str(top/"run/netplay"),
                        BIRD_SAVES_RUN=str(top/"run"), BIRD_LINK_CARD=str(top/"card"), BIRD_PLAYER_NOW=str(top/"no-player"),
                        BIRD_LINK_BT_MARK=str(top/"card/bt"), BIRD_PSP_CONFIG=str(top/"no-psp"), BIRD_LINK_TRIES="5",
                        BIRD_NETWORK_LOG=str(top/"network.log"), BIRD_LINK_LOG=str(top/"link.log"),
                        BIRD_SYS_CLASS_NET=str(top/"net"), BIRD_UPTIME_PATH=str(top/"uptime"), BIRD_NM_POLICY_DIR=str(top/"nm"),
                        BIRD_NM_CONNECTIONS_DIR=str(top/"conn"), BIRD_IWD_STATE_DIR=str(top/"iwd"),
                        BIRD_IWD_ASIDE_DIR=str(top/"aside"), BIRD_NM_TIMESTAMPS=str(top/"timestamps"),
                        BIRD_SDIO_BUS=str(top/"sdio"), BIRD_MMC_DRIVER=str(top/"mmc"),
                        **{f"BIRD_{k}_PROGRAM": str(top/"bin"/v) for k, v in {
                            "SYSTEMCTL": "systemctl", "RFKILL": "rfkill", "NMCLI": "nmcli", "NM_ONLINE": "nm-online",
                            "IWCTL": "iwctl", "USLEEP": "usleep", "IP": "ip", "SYNC": "sync", "JOURNALCTL": "journalctl",
                            "UDHCPD": "udhcpd", "LINKD": "linkd", "BLUETOOTH": "bluetooth"}.items()})
        # What bird-phone really says to the script.
        said = (tree/"tools/phone/bird-phone.c").read_text()
        self.job_words = ("BIRD_NETWORK_FOR" in said, '"job"' in said)

    def begin(self, script, *words, hold=None, **env):
        env = dict(self.env, **env)
        if hold:
            hold.write_text("")
            env["H"] = str(hold)
        process = subprocess.Popen(["bash", script, *words], env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if hold:
            until = time.monotonic() + 20
            while not Path(str(hold) + ".here").exists():
                assert process.poll() is None and time.monotonic() < until, (words, (self.top/"network.log").read_text()[-900:])
                time.sleep(.02)
        return process

    def net(self, *words, **env):
        return self.begin(self.network, *words, **env).wait(60)

    def job(self, word, **more):
        env = {"BIRD_NETWORK_FOR": "keeper"} if self.job_words[0] else {}
        words = ("stop", "job") if word == "stop" and self.job_words[1] else (word,)
        return self.begin(self.network, *words, **env, **more)

    def up(self, name="NetworkManager"):
        return (self.state/name).exists()


def looks_again(h):
    hold = h.top/"hold"
    job = h.job("start", hold=hold)
    h.net("off")
    hold.unlink()
    job.wait(60)
    return not h.up() and not h.up("radio")


def looks_later(h):
    (h.state/"far").touch()
    job = h.job("start")
    while not (h.state/"waits").exists():
        time.sleep(.02)
    h.net("off")
    (h.state/"far").unlink()
    job.wait(60)
    return not h.up() and not h.up("radio")


def both_files(h):
    h.on.touch()
    h.off.touch()
    h.net("wifi-start", "kept")
    return not h.up()


def job_says(h):
    h.job("start").wait(60)
    h.net("wifi-start")
    h.job("stop").wait(60)
    return h.up() and h.up("radio")


def job_kept(h):
    h.job("start").wait(60)
    (h.top/"run/wifi-jobs").mkdir(exist_ok=True)
    (h.top/"run/wifi-jobs/state").write_text("ready 192.168.0.2 locked\n")
    with open(h.top/"run/wifi-jobs/watch", "w") as watch, open(h.top/"run/wifi-jobs/users", "w") as users:
        fcntl.flock(watch, fcntl.LOCK_EX)
        fcntl.flock(users, fcntl.LOCK_SH)
        h.net("start")
        h.net("stop")
        together = h.up() and h.up("radio")
        # Both end at once, the download first: nobody is left, so it goes.
        h.net("start")
        h.job("stop").wait(60)
        h.net("stop")
        return together and not h.up()


def link_looks(h):
    h.on.touch()
    with open(h.top/"run/network.lock", "w") as turn:       # somebody's turn, such as a radio being repaired
        fcntl.flock(turn, fcntl.LOCK_EX)
        kept = h.begin(h.network, "wifi-start", "kept")
        time.sleep(.5)
        link = h.begin(h.link, "host", "1234")
        time.sleep(.5)
    kept.wait(60)
    link.wait(60)
    return not h.up()


def link_over_job(h):
    h.job("start").wait(60)
    h.begin(h.link, "host", "1234").wait(60)
    return not h.up()


def link_alone(h):
    h.on.touch()
    h.begin(h.link, "host", "1234").wait(60)
    h.net("wifi-start", "kept")
    first = not h.up()
    h.job("start").wait(60)
    return first and not h.up()


def link_later(h):
    """Wi-Fi that came back found no network, and would start NetworkManager over when its wait ends."""
    h.on.touch()
    (h.top/"conn").mkdir()
    (h.top/"conn/bird-wifi-1.nmconnection").touch()
    (h.state/"unjoined").touch()
    kept = h.begin(h.network, "wifi-start", "kept")
    until = time.monotonic() + 20
    while not h.up() and time.monotonic() < until:
        time.sleep(.02)
    h.begin(h.link, "host", "1234").wait(60)
    kept.wait(60)
    return not h.up()


def rests(h):
    hold = h.top/"hold"
    h.on.touch()
    # Held at NetworkManager, the last service, but the radio was unblocked before: block it as sleep does.
    kept = h.begin(h.network, "wifi-start", "kept", hold=hold)
    (h.top/"run/wifi-resting").touch()
    (h.state/"radio").unlink(missing_ok=True)
    hold.unlink()
    kept.wait(60)
    before = not h.up("radio")
    h.net("stop", "force")
    h.net("wifi-start", "kept")         # begun while it sleeps
    return before and not h.up("radio")


def goes_down(h):
    until = time.monotonic() + 20
    while (h.up() or h.up("radio")) and time.monotonic() < until:
        time.sleep(.05)
    return not h.up() and not h.up("radio")


def orphan_start(h):
    """Nobody holds "watch": the keeper is dead, and its start is still at work."""
    hold = h.top/"hold"
    job = h.job("start", hold=hold)
    time.sleep(5)       # longer than "stop" waits for its turn
    hold.unlink()
    job.wait(60)
    return goes_down(h)


def new_keeper(h):
    h.job("start").wait(60)
    with open(h.top/"run/network.lock", "w") as turn, open(h.top/"run/wifi-jobs/watch", "w") as watch:
        fcntl.flock(turn, fcntl.LOCK_EX)
        time.sleep(1)   # the watcher is up, and the turn isn't its
        fcntl.flock(watch, fcntl.LOCK_EX)
        fcntl.flock(turn, fcntl.LOCK_UN)
        time.sleep(3)
        return h.up() and h.up("radio")


def left_unjoined(h):
    """A saved network that would not join, and the Wi-Fi page is left."""
    (h.top/"conn").mkdir(exist_ok=True)
    (h.top/"conn/bird-wifi-1.nmconnection").write_text("")
    h.on.touch()
    (h.state/"unjoined").touch()
    h.net("wifi-start")
    h.net("stop", "page")


def stops(h):
    mark = h.state/"nm-stops"
    return len(mark.read_text().splitlines()) if mark.exists() else 0


def one_more_try(h):
    left_unjoined(h)
    until = time.monotonic() + 40
    while not (stops(h) and h.up()) and time.monotonic() < until:
        time.sleep(.05)
    once = stops(h) == 1 and h.up() and h.up("radio")
    h.net("wifi-start")
    h.net("stop", "page")   # the same password again: no second try
    time.sleep(20)
    return once and stops(h) == 1


def off_before_try(h):
    left_unjoined(h)
    time.sleep(2)
    h.net("off")
    time.sleep(20)
    return stops(h) == 1 and not h.up() and not h.up("radio")   # the one stop is off's own


def game_before_try(h):
    left_unjoined(h)
    (h.top/"run/content-runner-1.state").write_text("")
    time.sleep(20)
    return stops(h) == 0 and h.up()


CASES = [
    (looks_again, "turned off while a download's start is at work: it stays off"),
    (looks_later, "turned off while a download waits for the network: it stays off"),
    (both_files, "the power went while Wi-Fi was turned off: it stays off"),
    (job_says, "a download ends while the Wi-Fi page is open: the page keeps the radio"),
    (job_kept, "PortMaster ends while a download runs: the download keeps the radio"),
    (link_looks, "Play together while Wi-Fi is coming back: the link is alone"),
    (link_over_job, "Play together while a download runs: the link is alone"),
    (link_alone, "Wi-Fi comes back or a download starts during a link: it waits"),
    (link_later, "Play together while Wi-Fi that came back still looks for its network: the link is alone"),
    (rests, "Wi-Fi comes back while the handheld sleeps: the radio stays blocked"),
    (orphan_start, "a download's keeper is killed while its start is at work: the radio goes off"),
    (new_keeper, "a new download begins as the killed keeper is seen to: it keeps the radio"),
    (one_more_try, "a network would not join and the page is left: NetworkManager starts over once"),
    (off_before_try, "turned off before that: it stays off"),
    (game_before_try, "a game runs by then: the radio is left alone"),
]


def run(tree, case):
    folder = tempfile.mkdtemp()
    try:
        return case(Handheld(tree, Path(folder)))
    finally:
        # The watcher of a killed keeper may still write here for a moment.
        for _ in range(50):
            shutil.rmtree(folder, ignore_errors=True)
            if not os.path.exists(folder):
                break
            time.sleep(.1)


if __name__ == "__main__":
    ask = argparse.ArgumentParser(description=__doc__)
    ask.add_argument("--tree", type=Path, default=Path(__file__).resolve().parents[2])
    tree, bad = ask.parse_args().tree.resolve(), 0
    with ThreadPoolExecutor(3) as pool:
        for good, (_, text) in zip(pool.map(lambda case: run(tree, case[0]), CASES), CASES):
            bad += not good
            print("holds " if good else "FAULT ", text, flush=True)
    print(f"{bad} of {len(CASES)} faults")
    sys.exit(bool(bad))
