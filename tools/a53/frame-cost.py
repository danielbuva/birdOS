#!/usr/bin/env python3
"""What RetroArch costs per frame: instructions, bytes and system calls, by task.

Offline lab only. Runs an AArch64 RetroArch and core under qemu-aarch64 with the
frame-cost.c plugin. Mesa's real panfrost driver runs against its own no-op GPU, so
texture uploads and command building are counted and nothing is drawn.

    frame-cost.py --work DIR --retroarch BIN --core CORE.so --rom ROM [key=value ...]

Builds and flags are in tools/a53/README.md. key=value replaces a frontend setting.
"""
import argparse
import collections
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys

# The task a function starts. What it calls belongs to it, until another one starts.
STARTS = {
    "runloop_iterate": "loop",
    "retro_run": "core",
    "retro_serialize": "state", "retro_unserialize": "state",
    "retro_serialize_size": "state",
    "video_driver_frame": "video", "video_thread_loop": "video",
    "video_driver_cached_frame": "video",
    "gfx_ctx_drm_swap_buffers": "flip",
    "audio_driver_sample": "sound", "audio_driver_sample_batch": "sound",
    "input_driver_poll": "input", "input_driver_state_wrapper": "input",
    "runloop_environment_cb": "environment",
}
UPLOADS = re.compile(r"gl(Tex(Sub)?Image|BufferData|BufferSubData|MapBuffer|UnmapBuffer|CompressedTex)")
COPIES = re.compile(r"mem(cpy|move)")
ORDER = ["core", "environment", "state", "video", "upload", "draw", "flip", "sound", "input", "loop", "other"]


def elf_symbols(path):
    """{address: (size, name)} of every function, and the loaded segments."""
    data = path.read_bytes()
    if data[:5] != b"\x7fELF\x02":
        return {}, []
    phoff, shoff = struct.unpack_from("<QQ", data, 32)
    phsize, phnum, shsize, shnum = struct.unpack_from("<4H", data, 54)
    loads = [struct.unpack_from("<IIQQQQQQ", data, phoff + i * phsize) for i in range(phnum)]
    loads = [(p[3], p[2], p[6]) for p in loads if p[0] == 1]
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shsize) for i in range(shnum)]
    tables = [s for s in sections if s[1] == 2] or [s for s in sections if s[1] == 11]
    found = {}
    for s in tables:
        strings = sections[s[6]][4]
        for at in range(s[4], s[4] + s[5], 24):
            name, info, _, index, value, size = struct.unpack_from("<IBBHQQ", data, at)
            if info & 15 not in (2, 10) or not index or not value:
                continue
            text = data[strings + name:data.index(b"\0", strings + name)].decode()
            # A global name is worth more than a local alias of the same place.
            if value not in found or info >> 4:
                found[value] = (size, text)
    return found, loads


def symbols(path, uses):
    found, loads = elf_symbols(path)
    debug = build_id(path)
    if debug and debug.exists():
        more, _ = elf_symbols(debug)
        found = {**more, **found}
    rows = []
    places = sorted(found)
    for i, value in enumerate(places):
        size, name = found[value]
        base = next((l for l in loads if l[0] <= value < l[0] + l[2]), None)
        if not base:
            continue
        if not size and i + 1 < len(places):
            size = min(places[i + 1] - value, 65536)
        rows.append((value - base[0] + base[1], size, uses(name), name))
    return sorted(rows)


def build_id(path):
    out = subprocess.run(["readelf", "-n", path], capture_output=True, text=True).stdout
    match = re.search(r"Build ID: ([0-9a-f]+)", out)
    return match and Path(f"/usr/lib/debug/.build-id/{match[1][:2]}/{match[1][2:]}.debug")


def group(path, core):
    if path == core:
        return lambda name: STARTS.get(name, "-") if name.startswith("retro_") else "-"
    if path.name.startswith(("frame-unit", "libpanfrost_noop")):
        return lambda name: "lab"
    if path.name.startswith("libGLESv2"):
        return lambda name: "upload" if UPLOADS.match(name) else "draw" if name.startswith("gl") else "-"
    if path.name.startswith("retroarch"):
        return lambda name: "-" if name.startswith("retro_") else STARTS.get(name, "-")
    return lambda name: "-"


# What bird-session.h writes over the seed for a core with the short queue, then what
# keeps the lab run apart from the user's folders.
SETTINGS = dict(
    menu_driver="rgui", fps_show="false", cheevos_enable="false", ai_service_enable="false",
    aspect_ratio_index="22", video_smooth="false", video_scale_integer="false",
    video_shader_enable="false", video_threaded="false", video_max_swapchain_images="2",
    video_filter="", input_overlay_enable="false", input_overlay="", rewind_enable="false",
    run_ahead_enabled="false", run_ahead_frames="0", audio_driver="pipewire", audio_device="",
    audio_out_rate="48000", audio_latency="64", savestate_auto_save="false",
    savestate_auto_load="false",
    config_save_on_exit="false", history_list_enable="false", core_info_cache_enable="false",
    network_cmd_enable="true", network_cmd_port="55355", savefiles_in_content_dir="false",
    savestates_in_content_dir="false", rgui_show_start_screen="false", video_context_driver="kms",
    auto_overrides_enable="false", auto_remaps_enable="false",
    video_fullscreen_x="0", video_fullscreen_y="0",     # storage_seed.py
)


def measure(a, extra):
    work = a.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    seed = re.findall(r'^(\w+) *= *"(.*)"$', a.seed.read_text(), re.M)
    settings = {**dict(seed), **SETTINGS}
    for name in ("savefile", "savestate", "system", "screenshot", "core_assets", "playlist"):
        settings[f"{name}_directory"] = work
    pad = work / "pad"
    if not pad.exists():
        os.mkfifo(pad)
    settings["joypad_autoconfig_dir"] = a.pad_profile.resolve().parent
    settings["libretro_info_path"] = a.core.resolve().parent
    settings.update(x.split("=", 1) for x in extra)
    (work / "frame.cfg").write_text("".join(f'{k} = "{v}"\n' for k, v in settings.items()))
    libraries = [Path(p) for p in a.library_path.split(":")]
    binary, core = a.retroarch.resolve(), a.core.resolve()
    files = {binary, core, *(p.resolve() for p in a.preload)}
    for folder in libraries:
        files |= {p.resolve() for p in folder.glob("*.so*")
                  if p.is_file() and re.match(r"lib(c|m|z|drm|gbm|EGL|GLESv2|glapi|udev|pipewire|stdc\+\+)[-.]", p.name)}
        files |= {p.resolve() for p in (folder / "dri").glob("panfrost_dri.so")}
        files |= {p.resolve() for p in folder.glob("ld-linux*")}
    with (work / "symbols").open("w") as f:
        for path in sorted(files):
            rows = symbols(path, group(path, core))
            if not rows:
                continue
            print("file", path, file=f)
            for at, size, use, name in rows:
                print(f"{at:x} {size:x} {use} {name}", file=f)
    out = work / "counts"
    out.unlink(missing_ok=True)
    plugin = f"{a.plugin.resolve()},symbols={work}/symbols,mark=runloop_iterate,out={out},skip={a.skip},frames={a.frames}"
    command = [a.qemu, "-cpu", "cortex-a53", "-plugin", plugin]
    for k, v in dict(LD_LIBRARY_PATH=a.library_path, LD_PRELOAD=":".join(str(p.resolve()) for p in a.preload),
                     LIBGL_DRIVERS_PATH=str(next((f / "dri" for f in libraries if (f / "dri").is_dir()), "")),
                     PIPEWIRE_REMOTE=os.environ.get("PIPEWIRE_REMOTE", "pipewire-0"),
                     XDG_RUNTIME_DIR=os.environ.get("XDG_RUNTIME_DIR", ""), PAN_GPU_ID="7093", BIRD_LAB_PAD=pad, HOME=work, XDG_CONFIG_HOME=work, LANG="C").items():
        command += ["-E", f"{k}={v}"]
    command += [binary, "-c", work / "frame.cfg", "-v", f"--max-frames={a.skip + a.frames + 8}", "-L", core, a.rom.resolve()]
    done = subprocess.run([str(x) for x in command], cwd=work, capture_output=True, timeout=a.timeout)
    (work / "log").write_bytes(done.stdout + done.stderr)
    if not out.exists():
        sys.exit(f"no counts, see {work}/log: " + (done.stdout + done.stderr).decode(errors="replace")[-600:])
    return out


def load(path):
    names, frames, costs, calls = {}, [], [], collections.Counter()
    for line in path.read_text().splitlines():
        kind, *rest = line.split(" ")
        if kind == "group":
            names[int(rest[0])] = rest[1]
        elif kind == "frame":
            frames.append([int(x) for x in rest])
        elif kind == "cost":
            costs.append((names[int(rest[0])], *map(int, rest[1:5]), rest[5], " ".join(rest[6:])))
        elif kind == "syscall":
            calls[names[int(rest[0])], int(rest[1])] += int(rest[2])
    return names, frames, costs, calls


def table(path, top):
    names, frames, costs, calls = load(path)
    n = len(frames)
    assert n, "no whole frame was counted"
    used = [g for g in ORDER if any(c[0] == g for c in costs)]
    rows = {g: dict(instructions=0, loaded=0, stored=0, copied=0, calls=0) for g in used}
    for g, instructions, loaded, stored, entries, file, name in costs:
        row = rows.get(g, {})
        if name == "ioctl" and file.startswith("frame-unit") and row:
            row["calls"] += entries     # the lab's ioctl stands for the caller's system call
        if not row:
            continue                    # "lab": the shims' own work
        row["instructions"] += instructions
        row["loaded"] += loaded
        row["stored"] += stored
        if COPIES.search(name):
            row["copied"] += stored
    for (g, _), k in calls.items():
        if g in rows:
            rows[g]["calls"] += k
    for g, row in rows.items():
        index = next(i for i, x in names.items() if x == g)
        each = sorted(f[index] for f in frames)
        row.update({k: v / n for k, v in row.items()}, least=each[0], most=each[-1])
    print(f"{'per frame':12}{'instructions':>13}{'least':>10}{'most':>10}{'KB read':>9}{'KB written':>11}{'by memcpy':>10}{'syscalls':>9}")
    for g, r in rows.items():
        print(f"{g:12}{r['instructions']:13,.0f}{r['least']:10,}{r['most']:10,}{r['loaded'] / 1e3:9.1f}"
              f"{r['stored'] / 1e3:11.1f}{r['copied'] / 1e3:10.1f}{r['calls']:9.1f}")
    front = sum(r["instructions"] for g, r in rows.items() if g not in ("core", "state"))
    print(f"{'frontend':12}{front:13,.0f}   everything but the core and its states, over {n} frames")
    if top:
        costs.sort(key=lambda c: -c[1])
        print("\nfunctions outside the core: instructions, bytes written and calls per frame")
        shown = 0
        for g, instructions, loaded, stored, entries, file, name in costs:
            if g in ("core", "state", "lab"):
                continue
            print(f"{instructions / n:11,.0f}  {g:8}{stored / n / 1e3:8.1f} KB{entries / n:8.1f}x  {file}  {name}")
            shown += 1
            if shown == top:
                break
        for (g, number), k in calls.most_common(12):
            print(f"syscall {number:4} {g:8}{k / n:6.2f}")
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--work", type=Path, required=True, help="scratch folder for this run")
    p.add_argument("--retroarch", type=Path, required=True)
    p.add_argument("--core", type=Path, required=True)
    p.add_argument("--rom", type=Path, required=True)
    p.add_argument("--qemu", default="qemu-aarch64")
    p.add_argument("--plugin", type=Path, required=True, help="frame-cost.c, built for this host")
    p.add_argument("--preload", type=Path, action="append", default=[])
    p.add_argument("--library-path", required=True)
    p.add_argument("--pad-profile", type=Path, required=True, help="ROCKNIX's H700 Gamepad.cfg")
    p.add_argument("--seed", type=Path, required=True, help="ROCKNIX's H700 retroarch.cfg")
    p.add_argument("--skip", type=int, default=120)
    p.add_argument("--frames", type=int, default=120)
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--top", type=int, default=0, help="also list this many functions")
    p.add_argument("--json", action="store_true")
    a, extra = p.parse_known_args()
    if any("=" not in x or x.startswith("-") for x in extra):
        p.error("settings are key=value")
    rows = table(measure(a, extra), a.top)
    if a.json:
        print(json.dumps(rows))


if __name__ == "__main__":
    main()
