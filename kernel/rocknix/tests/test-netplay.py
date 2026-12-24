#!/usr/bin/env python3
"""Play > Together (docs/NETPLAY.md): the link script, what the runner adds to
a linked game, and the screen, driven with the pad against a stand-in helper."""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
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


def link_script(at):
    calls, run = at/"calls", at/"run"
    stub = 'echo "${0##*/} $*" >>"%s"\n' % calls
    for name in ("systemctl", "rfkill", "ip", "iw", "udhcpd", "network"):
        program(at/name, stub)
    program(at/"iwctl", stub + 'case "$*" in\n"device list") echo "  wlan0  station" ;;\n'
            '*connect*) [ -e "%s" ] ;;\nesac\n' % (at/"there"))
    (at/"net/wlan0").mkdir(parents=True)
    env = {**os.environ, "BIRD_NETPLAY_DIR": str(run), "BIRD_NETWORK_FLAG": str(at/"flag"),
           "BIRD_NETWORK_PROGRAM": str(at/"network"), "BIRD_SYSTEMCTL_PROGRAM": str(at/"systemctl"),
           "BIRD_IWCTL_PROGRAM": str(at/"iwctl"), "BIRD_IP_PROGRAM": str(at/"ip"),
           "BIRD_IW_PROGRAM": str(at/"iw"), "BIRD_RFKILL_PROGRAM": str(at/"rfkill"),
           "BIRD_UDHCPD_PROGRAM": str(at/"udhcpd"), "BIRD_SYS_CLASS_NET": str(at/"net"),
           "BIRD_LINK_LOG": str(at/"log"), "BIRD_LINK_TRIES": "3",
           "BIRD_GAMBATTE_OPTIONS": str(at/"Gambatte.opt")}

    def link(*words):
        calls.write_text("")
        result = subprocess.run(["bash", LINK, *words], env=env)
        return result.returncode, calls.read_text()

    code, did = link("host", "4821")
    check(code == 0, f"host failed: {(at/'log').read_text()}")
    for line in ("systemctl start dbus.service iwd.service", "iwctl device wlan0 set-property Mode ap",
                 "iwctl ap wlan0 start birdOS-link birdlink-4821", "ip addr add 10.42.42.1/24 dev wlan0",
                 "iw dev wlan0 set power_save off"):
        check(line in did, f"host did not run: {line}\n{did}")
    check("NetworkManager" not in did, "the link started NetworkManager")
    check((at/"flag").exists(), "iwd needs the network request flag")

    check(link("join", "4821")[0] == 1, "joined a network that is not there")
    (at/"there").write_text("")
    code, did = link("join", "4821")
    check(code == 0 and "ip addr add 10.42.42.2/24 dev wlan0" in did, f"join: {did}")
    check(link("join", "48; rm")[0] == 2, "a code that is not four digits got through")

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

    code, did = link("stop")
    check(code == 0 and not run.exists() and "network stop" in did and
          "iwctl known-networks birdOS-link forget" in did, f"stop: {did}")


def runner(at):
    """netplay_for, retroarch_netplay and its end, as run-content.sh holds them."""
    text = RUNNER.read_text()
    functions = "".join(re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", text, re.M | re.S).group()
                        for name in ("netplay_for", "retroarch_netplay", "retroarch_netplay_end"))
    run, data = at/"run2", at/"data"
    save = data/"Saves/nestopia_p2/FC/A.nes"
    save.mkdir(parents=True)
    (save/"A.srm").write_text("mine")

    state = data/"States/nestopia/FC/A.nes"
    state.mkdir(parents=True)

    def apply(role, kind, args, rom="/storage/roms/FC/A.nes", asked=None, save_dir=save, played=""):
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
retroarch_netplay_end || exit 8
printf '%s\\n' "$RAD_APPEND" "${{RAD_NET[*]:-}}" "$BIRD_PROVIDER_SAVES" "$BIRD_PROVIDER_STATES"
'''
        result = subprocess.run(["bash", "-u", "-c", script], stdout=subprocess.PIPE, text=True)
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
    check(apply("host", "cable", "", played=f'echo traded >"{save}/A.srm"')[0] == 0 and not auto.exists(),
          "a resume point would undo the trade")
    check((data/"Bird/link-backup/nestopia/FC/A.nes.resume/A.state.auto").read_text() == "old",
          "the resume point was not kept")


def screen(at):
    sys.path.insert(0, str(ROOT/"apps/kit"))
    from try_app import App
    binary = at/"together"
    subprocess.run([os.environ.get("CC", "clang"), "-O1", "-g", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    f"-I{ROOT/'apps/kit'}", f"-I{ROOT/'launcher'}", "-o", binary, ROOT/"tools/system/bird-together.c",
                    ROOT/"apps/kit/bird-kit.c", ROOT/"apps/kit/qrcodegen.c"], check=True)
    roms = at/"roms"
    for name in ("FC/Old.nes", "GB/Cable Game.gb", "PS/No.chd"):
        (roms/name).parent.mkdir(parents=True, exist_ok=True)
        (roms/name).write_text("x")
    recent = at/"recent.txt"
    recent.write_text("".join(f"\n{roms}/{name}\n" for name in
                              ("GB/Cable Game.gb", "FC/Old.nes", "PS/No.chd", "GB/Gone.gb")) + "app:x\n")
    calls = at/"screen-calls"
    helper = program(at/"helper", 'echo "$*" >>"%s"\n' % calls)

    def drive(*presses, games=recent):
        calls.write_text("")
        request = at/"request"
        request.unlink(missing_ok=True)
        app = App([str(binary)], env={"BIRD_ROMS": f"{roms}/", "BIRD_RECENT": str(games),
                                     "BIRD_LINK": str(helper), "BIRD_REQUEST": str(request)})
        time.sleep(0.4)
        for press in presses:
            app.press(press, settle=0.35)
        shots = os.environ.get("NETPLAY_SHOTS")
        if shots:
            app.shot(f"{shots}/{'-'.join(presses) or 'list'}.png")
        status = app.end(3)
        return status, calls.read_text().splitlines(), request.read_text() if request.exists() else None

    # Newest first: the NES game. A, Host, then A on the code screen.
    status, did, request = drive("a", "a", "a")
    check(status == 23, f"host did not start the game: {status}")
    check(re.fullmatch(r"host \d{4}", did[0]) and did[1] == f"session host netplay {roms}/FC/Old.nes", did)
    check(request == f"1\nnestopia\nOld\n{roms}/FC/Old.nes\n", repr(request))

    # Join the link cable game, code 9100: waits for no server.
    status, did, request = drive("down", "a", "down", "a", "down", "right", "up", "a")
    check(status == 23, f"join did not start the game: {status}")
    check(did == ["join 9100", f"session join cable {roms}/GB/Cable Game.gb"], did)
    check(request.startswith("1\ngambatte\nCable Game\n"), repr(request))

    # Join a two-player game: the guest waits for the host's game.
    status, did, _ = drive("a", "down", "a", "a")
    check(status == 23 and did == ["join 0000", "wait", f"session join netplay {roms}/FC/Old.nes"], did)

    # Back out of the code screen: nothing starts and the link is closed.
    status, did, request = drive("a", "a", "b", "b")
    check(status == 0 and request is None and did[-1] == "stop", (status, did))

    (at/"empty").write_text("")
    status, did, _ = drive("a", "b", games=at/"empty")
    check(status == 0 and not did, "an empty list did something")


def main():
    with tempfile.TemporaryDirectory(prefix="bird-netplay-") as temp:
        at = pathlib.Path(temp)
        link_script(at)
        print("ok - the link: radio and iwd only, four-digit code, session files, all off again")
        runner(at)
        print("ok - a linked game: guest saves in RAM, a copy of every real save, other games untouched")
        if sys.platform != "linux" or not shutil.which(os.environ.get("CC", "clang")):
            print("skip - the screen needs Linux and clang")
            return
        screen(at)
        print("ok - host, join and back out from the screen")


if __name__ == "__main__":
    main()
