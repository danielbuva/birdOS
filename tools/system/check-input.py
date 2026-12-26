#!/usr/bin/env python3
"""Do two RetroArch builds read pads, keyboards, mice and hotkeys alike?

Lab only. Each seed is one run of random presses, with pads, a keyboard and a mouse
that come and go, against one of the button layouts below. check-input.c is the pretend
hardware and the game. Both builds must write down the same for every frame.

With --commands each build is asked something over its command port during the same presses, and the
second must answer in the frame after the question, also while the hotkey button is held.

With --order set presses are played instead: each hotkey's button held before the modifier must do nothing in
the second build, and after it what it is for.

    check-input.py --work DIR --check check-input.so --core input-core.so --before RETROARCH --after RETROARCH \\
        --seed-config retroarch.cfg --pad-profile 'H700 Gamepad.cfg' [--commands | --order] [--run 'qemu-aarch64 -E ...']
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

LAYOUTS = {
    "as shipped": {},
    "hotkeys bound by hand": dict(input_enable_hotkey_btn="8", input_menu_toggle_btn="3", input_save_state_btn="5"),
    "menu button without the modifier": dict(input_enable_hotkey_btn="12", input_menu_toggle_btn="12"),
    "hotkeys on a keyboard": dict(input_enable_hotkey="rshift", input_save_state="m", input_load_state="l"),
    "no modifier": dict(input_autodetect_enable="false", input_save_state_btn="11", input_player1_a_btn="1",
                        input_player1_b_btn="0", input_player1_up_btn="13", input_player2_a_btn="1"),
    "game focus on a button": dict(input_game_focus_toggle_btn="12", input_player1_a="x", input_player1_b="l"),
    "pads that type": dict(auto_remaps_enable="true"),
    "buttons moved": dict(auto_remaps_enable="true"),
    "turbo and hold": dict(input_turbo_enable="true", input_player1_turbo_btn="6", input_player2_turbo_btn="6",
                           input_player1_hold_btn="7", input_player2_hold_btn="7"),
    "sticks as buttons": dict(input_player1_analog_dpad_mode="1", input_player2_analog_dpad_mode="2"),
    "players swapped": dict(input_player1_joypad_index="1", input_player2_joypad_index="0"),
    "pads to one player": dict(input_player2_joypad_index="2", input_player3_joypad_index="1"),
    "keys for player two": dict(input_player2_a="x", input_player2_b="z", input_player2_up="up"),
    "two players at most": dict(input_max_users="2"),
    "one player": dict(input_max_users="1"),
    "devices merged": dict(input_hotkey_device_merge="true", input_enable_hotkey="rshift"),
    "polled early": dict(input_poll_type_behavior="0"),
}
REMAPS = {
    "pads that type": {"input_libretro_device_p1": 1, "input_libretro_device_p2": 3, "input_player2_key_a": 120,
                       "input_player2_key_b": 108, "input_player2_key_up": 273, "input_player2_key_l": 32},
    "buttons moved": {"input_player1_btn_a": 0, "input_player1_btn_b": 8, "input_player2_btn_a": 9, "input_player2_btn_l": 16,
                      "input_remap_port_p1": 0, "input_remap_port_p2": 0, "input_remap_port_p3": 1},
}
FIXED = dict(
    video_driver="null", audio_driver="null", input_driver="udev", input_joypad_driver="udev", menu_driver="rgui",
    threaded_data_runloop_enable="false", config_save_on_exit="false", history_list_enable="false", video_vsync="false",
    audio_sync="false", audio_enable="false", savestate_auto_save="false", savestate_auto_load="false", savestate_thumbnail_enable="false",
    network_cmd_enable="false", core_info_cache_enable="false", auto_remaps_enable="false", auto_overrides_enable="false",
    pause_nonactive="false", rewind_enable="false", rgui_show_start_screen="false", confirm_quit="true", input_overlay_enable="false",
)


def play(a, build, binary, layout, seed, script=None):
    work = a.work.resolve() / f"{build}-{seed}"
    work.mkdir(parents=True, exist_ok=True)
    settings = dict(re.findall(r'^(\w+) *= *"(.*)"$', a.seed_config.read_text(), re.M))
    settings.update(FIXED, joypad_autoconfig_dir=work / "pads", **LAYOUTS[layout])
    port = 56000 + 2 * seed + (build == "after")
    if a.commands:
        settings.update(network_cmd_enable="true", network_cmd_port=port)
    (work / "pads").mkdir(exist_ok=True)
    profile = a.pad_profile.read_text()
    for name, product in {"H700 Gamepad": 0x14df, "Second pad": 0x2002, "Third pad": 0x2003, "Fourth pad": 0x2004}.items():
        (work / "pads" / f"{name}.cfg").write_text(profile.replace("H700 Gamepad", name).replace('"5343"', f'"{product}"'))
    for name in ("savefile", "savestate", "system", "screenshot", "core_assets", "playlist", "libretro_info"):
        settings[name + ("_path" if name == "libretro_info" else "_directory")] = work
    (work / "remaps/Input check").mkdir(parents=True, exist_ok=True)
    (work / "remaps/Input check/Input check.rmp").write_text("".join(f'{k} = "{v}"\n' for k, v in REMAPS.get(layout, {}).items()))
    settings["input_remapping_directory"] = work / "remaps"
    (work / "input.cfg").write_text("".join(f'{k} = "{v}"\n' for k, v in settings.items()))
    log = work / "seen"
    values = dict(LD_PRELOAD=a.check.resolve(), BIRD_INPUT_DIR=work, BIRD_INPUT_LOG=log, BIRD_INPUT_SEED=seed,
                  BIRD_INPUT_TICKS=a.frames, BIRD_INPUT_MODIFIER=LAYOUTS[layout].get("input_enable_hotkey_btn", "10"), HOME=work, XDG_CONFIG_HOME=work, LANG="C", **({"BIRD_INPUT_PORT": port} if a.commands else {}),
                  **({"BIRD_INPUT_SCRIPT": script} if script else {}))
    run = shlex.split(a.run)
    command = [*run, *(x for k, v in values.items() for x in ("-E", f"{k}={v}"))] if run else ["env", *(f"{k}={v}" for k, v in values.items())]
    command += [binary.resolve(), "-c", work / "input.cfg", "-L", a.core.resolve(), "-v"]
    with (work / "log").open("wb") as text:
        try:
            done = subprocess.run([str(x) for x in command], cwd=work, stdout=text, stderr=text, timeout=a.wait, env={**os.environ}).returncode
        except subprocess.TimeoutExpired:
            done = "nothing, it hangs"
    seen = log.read_text().splitlines() if log.exists() else []
    return seen + [f"RetroArch ended with {done}"]


def compare(a, seed):
    layout = list(LAYOUTS)[seed % len(LAYOUTS)]
    before, after = (play(a, n, b, layout, seed) for n, b in (("before", a.before), ("after", a.after)))
    same = before == after and len(before) > 40 and before[-1].endswith(" 0")
    first = next((i for i, (x, y) in enumerate(zip(before, after)) if x != y), min(len(before), len(after)))
    note = "" if same else f"\n  before: {before[first] if first < len(before) else 'nothing'}\n  after:  {after[first] if first < len(after) else 'nothing'}"
    kinds = {k: sum(k in x for x in before) for k in (" run ", " add ", " saved", " loaded", " run 1")}
    held = sum(bool(re.search(r"\|(?!0 0 )", x)) for x in before)
    others = sum(bool(re.search(r"\|.*\|(?!0 0 0 0 0 0)", x)) for x in before)
    return same, f"seed {seed}, {layout}: {'same' if same else 'DIFFERENT'}, {len(before)} lines, game frames {kinds[' run ']}, " \
        f"with a button {held}, with a second player {others}, units added {kinds[' add ']}, states saved {kinds[' saved']}, " \
        f"loaded {kinds[' loaded']}, fast-forward {kinds[' run 1']}{note}"


def answers(a, seed):
    layout = list(LAYOUTS)[seed % len(LAYOUTS)]
    text, good = [], False
    for name, build in (("before", a.before), ("after", a.after)):
        found = [re.search(r"answer after (\d+)(, modifier)?", x) for x in play(a, name, build, layout, seed)]
        waits = [(int(m[1]), bool(m[2])) for m in found if m]
        held = [n for n, h in waits if h]
        good = bool(waits) and max(n for n, _ in waits) <= 1
        text.append(f"{name} {len(waits)} answers, {len(held)} with the hotkey button held, longest {max((n for n, _ in waits), default=0)} frames")
    return good, f"seed {seed}, {layout}: {'; '.join(text)}{'' if good else ' FAIL'}"


# Which layout, what else is plugged in, the unit with the hotkeys, its modifier, and buttons with what each is for.
ALL = {4: "loaded", 5: "saved", 7: "fast", 1: "stopped", 3: "stopped", 9: "left"}
ORDERS = [
    ("as shipped", None, 0, 10, ALL),
    ("as shipped", 6, 0, 10, ALL),    # with a mouse RetroArch asks for everything in every frame
    ("hotkeys bound by hand", None, 0, 8, {4: "loaded", 5: "saved", 7: "fast"}),
    ("players swapped", 2, 2, 10, {4: "loaded", 5: "saved"}),
    ("hotkeys on a keyboard", 5, 5, 8, {4: "loaded", 9: "saved"}),     # the keys L and M after the right Shift key
]


def happened(lines, start, end):
    """What a build did between two frames, besides running the game."""
    ended = any(x.startswith("end after") for x in lines)     # by the script, not by a hotkey
    here = [x.split() for x in lines if x[:1].isdigit() and start <= int(x.split()[0]) < end]
    frames = sum(x[1] == "run" for x in here)
    seen = {x[1] for x in here} & {"loaded", "saved"} | ({"fast"} if any(x[1:3] == ["run", "1"] for x in here) else set())
    return seen | (set() if frames > (end - start) * 3 // 4 else {"stopped"} if ended else {"left"})


def order(a, number):
    """The presses: save a state, then the button held before the modifier, together with it, and after it."""
    at, button, wanted = number
    layout, extra, unit, modifier, _ = ORDERS[at]
    save = 9 if unit == 5 else 5
    script = f"20 {extra} -1 1;" if extra else ""
    script += f"60 {unit} {modifier} 1;70 {unit} {save} 1;75 {unit} {save} 0;80 {unit} {modifier} 0;"
    script += f"100 {unit} {button} 1;120 {unit} {modifier} 1;130 {unit} {modifier} 0;150 {unit} {button} 0;"
    # Let go and pressed again while the modifier is down, it counts. So does a press in the same frame.
    again = script + f"200 {unit} {button} 1;220 {unit} {modifier} 1;230 {unit} {button} 0;240 {unit} {button} 1;250 {unit} {button} 0;255 {unit} {modifier} 0;"
    both = f"200 {unit} {modifier} 1;200 {unit} {button} 1;215 {unit} {button} 0;220 {unit} {modifier} 0;"
    text, good = [], True
    for name, build in (("before", a.before), ("after", a.after)):
        seed = 1000 + 100 * at + 2 * button
        first, second = play(a, name, build, layout, seed, again), play(a, name, build, layout, seed + 1, script + both)
        got = [happened(first, 100, 190), happened(first, 236, 290), happened(second, 196, 260)]
        good = name == "before" or (not got[0] and wanted in got[1] and wanted in got[2])
        text.append(f"{name}: held first {' '.join(sorted(got[0])) or 'nothing'}, pressed again {' '.join(sorted(got[1])) or 'nothing'}, "
                    f"together {' '.join(sorted(got[2])) or 'nothing'}")
    return good, f"{layout}{', a unit more' if extra else ''}, button {button} ({wanted}): {'; '.join(text)}{'' if good else ' FAIL'}"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("work", "check", "core", "before", "after", "seed-config", "pad-profile"):
        p.add_argument(f"--{name}", type=Path, required=True)
    p.add_argument("--run", default="", help="emulator and its arguments, if the builds need one")
    p.add_argument("--seeds", type=int, default=2 * len(LAYOUTS))
    p.add_argument("--commands", action="store_true", help="how long the command port waits, instead of what is read")
    p.add_argument("--order", action="store_true", help="a hotkey's button held before the modifier, instead of random presses")
    p.add_argument("--only", default="", help="layouts whose name has this")
    p.add_argument("--frames", type=int, default=3000)
    p.add_argument("--wait", type=int, default=300, help="seconds for one run")
    p.add_argument("--jobs", type=int, default=os.cpu_count())
    a = p.parse_args()
    if a.order:
        a.frames = 300
        FIXED["confirm_quit"] = "false"
        with ThreadPoolExecutor(a.jobs) as pool:
            results = list(pool.map(lambda n: order(a, n), [(i, b, w) for i, o in enumerate(ORDERS) for b, w in o[4].items()]))
        print("\n".join(text for _, text in results))
        sys.exit(not all(ok for ok, _ in results))
    with ThreadPoolExecutor(a.jobs) as pool:
        results = list(pool.map(lambda s: (answers if a.commands else compare)(a, s), [s for s in range(a.seeds) if a.only in list(LAYOUTS)[s % len(LAYOUTS)]]))
    for _, text in results:
        print(text)
    sys.exit(not all(ok for ok, _ in results))


if __name__ == "__main__":
    main()
