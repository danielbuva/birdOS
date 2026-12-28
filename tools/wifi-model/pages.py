#!/usr/bin/env python3
"""The real programs behind the menu's Wi-Fi and Multiplayer pages, one page left and the other opened at once, over
the real bird-network.sh and bird-link.sh. Services and a radio only pretend. Needs clang, lld and qemu-user-static.

    pages.py [--tree CHECKOUT] [--times N]"""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time

HERE = Path(__file__).resolve()
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE.parents[2]/"kernel/rocknix/tests"), str(HERE.parent)]
import menu_page  # noqa: E402
import replay  # noqa: E402

BUILT = Path("/tmp/bird-pages")
DEVICE = ("--target=aarch64-linux-gnu -mcpu=cortex-a53 -Os -ffreestanding -fno-builtin -fno-stack-protector -nostdlib "
          "-fno-unwind-tables -fno-asynchronous-unwind-tables -static -fuse-ld=lld -Wl,-e,_start").split()


def build(tree):
    shutil.rmtree(BUILT, ignore_errors=True)
    BUILT.mkdir()
    kit, launcher = tree/"apps/kit", tree/"launcher"
    subprocess.run(["clang", *DEVICE, f"-I{launcher}", launcher/"bird-input-tester.c", "-o", BUILT/"tester"], check=True)
    subprocess.run(["cc", "-O1", "-std=gnu11", "-DKIT_PAGE", f"-I{kit}", f"-I{launcher}", f"-I{tree/'tools/system'}",
                    tree/"tools/system/bird-together.c", kit/"bird-kit.c", kit/"qrcodegen.c", "-o", BUILT/"together"],
                   check=True)


def handheld(tree, top):
    h = replay.Handheld(tree, top)
    for path, script in ((Path("/flash/bird/bird-network.sh"), h.network), (top/"link", h.link)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'#!/bin/bash\nexec bash "{script}" "$@"\n')
        path.chmod(0o755)
    # NetworkManager is started without waiting and takes a moment, and so does each step of a link's stop.
    systemctl, iwctl = top/"bin/systemctl", top/"bin/iwctl"
    text = systemctl.read_text()
    text = text.replace('    : >"$S/${u%.service}" ;;', '''    if [ "$u" = NetworkManager.service ]; then
        : >"$S/starting"; (sleep 1.5; [ ! -e "$S/starting" ] || : >"$S/NetworkManager") >/dev/null 2>&1 3>&- &
    else : >"$S/${u%.service}"; fi ;;''')
    text = text.replace('rm -f "$S/${u%.service}"',
                        'rm -f "$S/${u%.service}"; [ "$u" != NetworkManager.service ] || rm -f "$S/starting"')
    assert text.count("starting") == 3, "replay.py's systemctl reads differently"
    systemctl.write_text(text)
    iwctl.write_text(iwctl.read_text().replace(
        "#!/bin/bash\n", '#!/bin/bash\n[[ "$*" == *known* || "$*" == *forget* || "$*" == *set-property* ]] && sleep .4\n', 1))
    h.env["BIRD_LINK"] = str(top/"link")
    return h


def say(page, text):
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
        for _ in range(200):
            try:
                s.sendto(text.encode(), "\0bird-page-" + page)
                return
            except OSError:
                time.sleep(.02)


def start(h, page):
    menu_page.PAGE.unlink(missing_ok=True)
    command = ["qemu-aarch64-static", BUILT/"tester", "--wifi-page"] if page == "wifi" else [BUILT/"together", "page"]
    return subprocess.Popen(command, env=h.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def rows():
    try:
        return {row["label"]: row["id"] for row in menu_page.Page.read(None)["rows"]}
    except (OSError, StopIteration, IndexError):
        return {}


def until(wanted, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not wanted():
        time.sleep(.05)
    return wanted()


def host(h):
    page = start(h, "together")
    assert until(lambda: "HOST" in rows()), rows()
    say("together", "A" + rows()["HOST"])
    return page


def wifi_then_link(h):
    """The Wi-Fi page is left while the radio comes up, and two handhelds are to be linked."""
    first = start(h, "wifi")
    until(h.flag.exists)
    time.sleep(.3)
    say("wifi", "Q")
    second = host(h)
    until(lambda: "START THE GAME" in rows())
    first.wait(40)
    time.sleep(6)
    kept = h.up("radio") and h.up("iwd") and not h.up()
    say("together", "Q")
    second.wait(40)
    return kept


def link_then_wifi(h):
    """The other way round, from a host that waits for the other handheld."""
    first = host(h)
    until(lambda: "START THE GAME" in rows())
    say("together", "Q")
    second = start(h, "wifi")
    first.wait(40)
    time.sleep(9)
    kept = h.up("radio") and h.up()
    say("wifi", "Q")
    second.wait(40)
    return kept


if __name__ == "__main__":
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--tree", type=Path, default=HERE.parents[2])
    ask.add_argument("--times", type=int, default=3)
    options = ask.parse_args()
    tree = options.tree.resolve()
    if not os.environ.get("BIRD_PAGE_ROOT"):
        build(tree)
    menu_page.own_root()
    menu = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    menu.bind(menu_page.MENU)
    menu.setblocking(False)
    game = Path("/storage/roms/SNES/Birds.sfc")
    game.parent.mkdir(parents=True)
    game.write_text("x")
    Path("/run/bird/together-game").write_text(str(game))
    lost = 0
    for joined in (False, True):
        for order in (wifi_then_link, link_then_wifi):
            for turn in range(options.times):
                h = handheld(tree, Path(f"/run/{order.__name__}-{joined}-{turn}"))
                if not joined:
                    (h.state/"unjoined").touch()
                kept = order(h)
                lost += not kept
                print("holds " if kept else "FAULT ", order.__name__, "joined" if joined else "not joined", flush=True)
    print(f"{lost} of {4 * options.times} lost the radio")
    sys.exit(bool(lost))
