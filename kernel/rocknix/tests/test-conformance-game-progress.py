#!/usr/bin/env python3
"""BA2: ordinary external frontend progress on an original generated cartridge.

Default invocation skips when no reviewed source-built frontend/provider is
available. Never manufacture a provider save or a state to make this pass.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SPEC = Path(__file__).with_name("conformance") / "game-progress" / "cases.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def approved(path, sha, name):
    path = path.resolve()
    if not path.is_file() or not re.fullmatch("[0-9a-f]{64}", sha) or digest(path) != sha:
        raise SystemExit(f"unmatched reviewed {name} artifact")
    return path


def generate(spec, work):
    folder = work / "original"
    generator = ROOT / spec["generator"]
    subprocess.run([sys.executable, "-B", generator, *spec["generator_command"], folder],
                   check=True, timeout=60)
    path = folder / spec["generated_name"]
    assert path.stat().st_size == spec["size"]
    assert digest(path) == spec["sha256"]
    return generator, path


def count(generator, battery):
    # Use the cartridge's own public diagnostic reader, never a frontend
    # state-layout assertion or internal function.
    result = subprocess.run([sys.executable, "-B", generator, "read", battery],
                            check=True, capture_output=True, text=True, timeout=15)
    tail = result.stdout.splitlines()[-1]
    found = re.search(r": (\d+) pictures, (\d+) power-ons, whole$", tail)
    assert found, tail
    return tuple(map(int, found.groups()))


def play_case(work, case, spec, generator, source, retroarch, core, info, args):
    """Adapter for the current program, deliberately outside its implementation."""
    card = work / case["id"]
    rom = card / "ROMS" / case["title"]
    battery = card / case["battery"]
    auto = card / case["auto_state"]
    for folder in (rom.parent, battery.parent, auto.parent):
        folder.mkdir(parents=True)
    assert not battery.exists() and not auto.exists()
    shutil.copyfile(source, rom)
    home = card / "home"
    bios = card / "empty-system"
    for folder in (home, bios, home / ".config", home / ".cache", home / ".local/share"):
        folder.mkdir(parents=True)
    config = card / "retroarch.cfg"
    values = {
        "video_driver": "null", "audio_driver": "null", "input_driver": "null",
        "input_joypad_driver": "null", "video_threaded": False, "video_vsync": False,
        "config_save_on_exit": False, "menu_driver": "rgui", "history_list_enable": False,
        "content_runtime_log": False, "content_runtime_log_aggregate": False,
        "sort_savefiles_enable": False, "sort_savestates_enable": False,
        "savefiles_in_content_dir": False, "savestates_in_content_dir": False,
        "savestate_thumbnail_enable": False, "savestate_auto_index": False,
        "savestate_auto_save": True, "savestate_auto_load": True,
        "savestate_file_compression": True, "save_file_compression": False,
        "autosave_interval": 10, "auto_overrides_enable": False,
        "auto_remaps_enable": False, "vrr_runloop_enable": False,
        "stdin_cmd_enable": False, "network_cmd_enable": False,
        "savefile_directory": battery.parent, "savestate_directory": auto.parent,
        "system_directory": bios, "libretro_info_path": info.parent,
        "rgui_config_directory": home / ".config",
    }
    config.write_text("".join(f'{k} = "{str(v).lower() if isinstance(v, bool) else v}"\n'
                              for k, v in values.items()), encoding="utf-8")
    env = {
        "PATH": os.environ["PATH"], "HOME": str(home), "LANG": "C.UTF-8",
        "XDG_CONFIG_HOME": str(home / ".config"), "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_DATA_HOME": str(home / ".local/share"),
        "BIRD_PROVIDER_DIR": str(core.parent), "BIRD_PROVIDER_CORE": spec["core"],
        "BIRD_PROVIDER_ID": f"{args.core_sha256}_{args.info_sha256}",
        "BIRD_PROVIDER_SAVES": str(battery.parent), "BIRD_PROVIDER_STATES": str(auto.parent),
    }
    previous = 0
    for frames in case["runs_frames"]:
        subprocess.run([retroarch, f"--max-frames={frames}", "--config", config,
                        "-L", core, rom], cwd=card, env=env,
                       stdin=subprocess.DEVNULL, check=True, timeout=180)
        assert battery.is_file() and battery.stat().st_size > 0
        assert auto.is_file() and auto.stat().st_size > 0
        pictures, boots = count(generator, battery)
        assert boots == 1 and pictures > previous, (case["id"], previous, pictures, boots)
        assert digest(rom) == spec["sha256"]
        previous = pictures
    print(f"PASS {case['id']}: {previous} pictures, one power-on after normal reopen")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generate-only", action="store_true")
    for name in ("retroarch", "core", "info"):
        parser.add_argument(f"--{name}", type=Path)
        parser.add_argument(f"--{name}-sha256")
    args = parser.parse_args()
    supplied = [getattr(args, k) for k in ("retroarch", "retroarch_sha256",
                "core", "core_sha256", "info", "info_sha256")]
    if any(supplied) and not all(supplied):
        parser.error("all reviewed artifact paths and digests are required")
    data = json.loads(SPEC.read_text(encoding="utf-8"))
    spec = data["source"]
    with tempfile.TemporaryDirectory(prefix="bird-conformance-game-progress-") as tmp:
        work = Path(tmp)
        generator, source = generate(spec, work)
        print("original cartridge generation: exact size and SHA-256")
        if args.generate_only:
            print("generation only; no provider execution or save-file assertion")
            return 0
        if not all(supplied):
            print("SKIP: no reviewed source-built RetroArch/core/info supplied")
            return 77
        retroarch = approved(args.retroarch, args.retroarch_sha256, "frontend")
        core = approved(args.core, args.core_sha256, "core")
        info = approved(args.info, args.info_sha256, "core metadata")
        if core.name != "gambatte_libretro.so" or info.name != "gambatte_libretro.info":
            parser.error("this fixture is scoped to the reviewed Gambatte provider")
        for case in data["cases"]:
            play_case(work, case, spec, generator, source, retroarch, core, info, args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
