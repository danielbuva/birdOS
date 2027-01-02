#!/usr/bin/env python3
"""BB2 ordinary press/visible-state conformance, with a detached synthetic host."""
from pathlib import Path
import json
import os
import shutil
import socket
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
FAMILY = Path(__file__).with_name("conformance") / "in-game-menu"
sys.path.insert(0, str(FAMILY))
from adapter import Menu, build  # noqa: E402


def main():
    compiler = shutil.which("clang") or shutil.which("gcc")
    if not compiler or sys.platform != "linux" or not hasattr(os, "memfd_create"):
        print("SKIP: Linux synthetic panel and C compiler required")
        return 77
    # A device is never part of this test. In particular, do not launch
    # against an actual installation carrying user state or its services.
    if any(Path(p).exists() for p in ("/storage", "/run/bird", "/dev/fb0")):
        print("SKIP: detached cloud environment required")
        return 77
    try:
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        a.close()
        b.close()
    except OSError:
        print("SKIP: synthetic local host socket unavailable")
        return 77
    spec = json.loads((FAMILY / "cases.json").read_text(encoding="utf-8"))
    assert spec["schema"] == 1
    game = spec["fictional_game"]
    with tempfile.TemporaryDirectory(prefix="bird-conformance-game-menu-") as tmp:
        work = Path(tmp)
        exe = build(ROOT, work, compiler)
        for case in spec["cases"]:
            case_id = case["id"]
            recents = spec["fictional_recents"] if case_id in ("switcher-cancel", "switcher-current") else ()
            selected = "settings" if case_id == "all-settings-return" else None
            with Menu(exe, work / case_id, game, recents=recents, selected=selected) as menu:
                initial_box = menu.picture_is_ready()
                if case_id == "continue-menu":
                    time.sleep(.5)  # outside the documented double-tap window
                if case_id == "all-settings":
                    initial = menu.picture()
                    menu.press(case["presses"][0])
                    assert menu.settled_picture() != initial, "navigation did not affect the visible picture"
                    menu.press(case["presses"][1])
                elif case_id in ("switcher-cancel", "switcher-current"):
                    # The first tap is the opening handshake, so the Menu
                    # event now is the quick second tap.
                    menu.press(case["presses"][0])
                    switcher_box = menu.picture_is_ready()
                    assert switcher_box[2] * switcher_box[3] > initial_box[2] * initial_box[3]
                    previous = menu.settled_picture()
                    menu.press(case["presses"][1])
                    assert menu.settled_picture() != previous, "card selection did not alter picture"
                    menu.press(case["presses"][2])
                else:
                    for press in case["presses"]:
                        menu.press(press)
                menu.finish(expected="settings" if case_id in ("all-settings", "all-settings-return") else None)
            print(f"PASS {case_id}: {case['expected']}")
    print(f"{len(spec['cases'])} outside menu cases; {len(spec['integration_held'])} integrated behaviors held (cases.json)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
