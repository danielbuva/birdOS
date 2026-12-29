#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Builds looks as WebAssembly: the real menu, playable in a page (README.md).
usage: build.py OUT [LOOK...]     without names, every look of site/catalog.json that is not "off".
Writes OUT/LOOK.wasm, OUT/licenses/LOOK/, look.mjs and looks.json. No source file is changed: a copy is.
Needs clang and wasm-ld (tried with LLVM 18), and Pillow for the made-up box art of some looks."""
import concurrent.futures
import gzip
import json
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools/look"))
import demo  # noqa: E402  the demo card
import library  # noqa: E402  its covers

# wasm32 has a 32-bit long and the launcher counts on 64, so every long becomes
# a long long, and 1UL a 1ULL. Not in strings, characters and comments.
TOKEN = re.compile(r"""("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])+'|/\*.*?\*/|//[^\n]*)|\blong\s+long\b|\blong\b|\b(0[xX][0-9a-fA-F]+|\d+)([uU]?)[lL]\b""", re.S)


def wide(text):
    def one(m):
        if m[1]:
            return m[1]
        return f"{m[2]}{m[3]}LL" if m[2] else "long long"
    return TOKEN.sub(one, text)


# A page can't sleep inside a call. Where the menu's loop waits, application()
# returns instead, and the next call goes on from there. The loop starts afresh
# after each wait, so only these few values have to live on.
LOOP = [
    ("    u64 poll_retry_ms = POLL_RETRY_INITIAL_MS;\n", "    static u64 poll_retry_ms = POLL_RETRY_INITIAL_MS;\n"),
    ("    u32 poll_error_count = 0;\n    int exit_action = ACTION_NONE;\n",
     "    static u32 poll_error_count = 0;\n    static int exit_action = ACTION_NONE;\n"
     "    static struct { struct pollfd polls[4]; u64 count; int ready, power, storage, catalog, waits; } web;\n"),
    ("    struct startup_work_state startup_work;\n    BIRD_PROFILE_APPLICATION_ENTRY(profile_started_ns);\n",
     "    static struct startup_work_state startup_work;\n    if (web.waits) goto service_events;\n"),
    ("        int startup_ready = !startup_work_pending(&startup_work);\n",
     "        int startup_ready = !startup_work_pending(&startup_work);\n        if (web.waits) goto web_waited;\n"),
    ("        poll_result = sys_ppoll(polls, poll_count, timeout);\n        if (classify_poll_result(",
     """        if (web_must_wait(polls, (u32)poll_count, timeout)) {
            for (u32 i = 0; i < 4U; i++) web.polls[i] = polls[i];
            web.count = poll_count, web.ready = startup_ready, web.waits = 1;
            web.power = power_index, web.storage = storage_index, web.catalog = catalog_index;
            return -1;
web_waited:
            for (u32 i = 0; i < 4U; i++) polls[i] = web.polls[i];
            poll_count = web.count, startup_ready = web.ready, web.waits = 0, timeout = 0;
            power_index = web.power, storage_index = web.storage, catalog_index = web.catalog;
            reset_navigation_batch(&navigation_batch);
        }
        poll_result = sys_ppoll(polls, poll_count, timeout);
        if (classify_poll_result("""),
]


def patched(text):
    start = text.index("static int application(void) {")
    head, tail = text[:start], text[start:]
    for old, new in LOOP:
        if tail.count(old) != 1:
            raise SystemExit(f"look-web: the menu's loop changed, update LOOP in {__file__}: {old.strip()!r}")
        tail = tail.replace(old, new)
    return head + tail


# Not offered to pick: a page runs them to show what a person is making (site/create.html).
EDITORS = ("plumage",)


def make_card(at, look=None):
    """Every file the look can see, as tools/look/demo.py has them."""
    demo.make_card(at / "storage")
    extra = ROOT / "tools" / (look or "") / "card.py"
    if look and extra.exists():
        subprocess.run([sys.executable, "-B", extra, at / "storage"], check=True, capture_output=True,
                       env={**os.environ, "BIRD_LOOK_HEADER": str(at.parent / "look-art.h")})
    battery = at / "sys/class/power_supply/battery"
    battery.mkdir(parents=True)
    (battery / "capacity").write_text("64\n")
    (battery / "status").write_text("Discharging\n")
    (at / "run/bird").mkdir(parents=True)
    (at / "run/bird/application-contract-ready").touch()


def package_files(look, at, tmp, licenses):
    """What the look's package has beside its programs: files for the start (art) and the card, licenses."""
    script = ROOT / "apps" / look / "build.sh"
    if not script.exists():
        return
    fake = tmp / "cc"  # the handheld's programs are not wanted here
    fake.write_text('#!/bin/sh\nwhile [ $# -gt 1 ]; do [ "$1" = -o ] && : >"$2"; shift; done\n')
    fake.chmod(0o755)
    out = tmp / "package"
    subprocess.run(["sh", script, out], check=True, capture_output=True, env={**os.environ, "CC": str(fake)}, timeout=300)
    theme = at / "opt/bird/theme"
    for file in (out / "early").iterdir():
        if file.name != "menu":
            theme.mkdir(parents=True, exist_ok=True)
            shutil.copy(file, theme / file.name)
    shutil.copytree(out / "LICENSES", licenses, dirs_exist_ok=True)
    if (out / "card").is_dir():
        shutil.copytree(out / "card", at / "storage/bird-data", dirs_exist_ok=True)


def leb(n):
    out = bytearray()
    while True:
        out.append(n & 127 | (128 if n > 127 else 0))
        n >>= 7
        if not n:
            return bytes(out)


def covers(out):
    """OUT/covers.bin: the sample library's pictures and details, one file for all looks (tools/look/library.py)."""
    with tempfile.TemporaryDirectory() as tmp:
        if library.wanted():  # fails without Pillow or a network: the site must not go out with no covers
            library.dress(pathlib.Path(tmp) / "storage")
        (out / "covers.bin").write_bytes(pack(pathlib.Path(tmp)))


def pack(at):
    """The files, one after another: u32 path length, u32 size, path, bytes."""
    out = bytearray()
    for file in sorted(p for p in at.rglob("*") if p.is_file()):
        path, data = ("/" + str(file.relative_to(at))).encode(), file.read_bytes()
        out += struct.pack("<II", len(path), len(data)) + path + data
    return bytes(out)


def copy_sources(work):
    """launcher/ and the headers it takes from apps/, with 64-bit longs and the demo card's list of games."""
    for folder in ("launcher", "apps"):
        for file in (ROOT / folder).rglob("*.[ch]"):
            if folder == "apps" and file.suffix == ".c" or file.name == "catalog.generated.h":
                continue
            to = work / file.relative_to(ROOT)
            to.parent.mkdir(parents=True, exist_ok=True)
            text = wide(file.read_text(errors="surrogateescape"))
            to.write_text(patched(text) if file.name == "bird-launcher.c" and folder == "launcher" else text, errors="surrogateescape")
    (work / "shim.c").write_text(wide((HERE / "shim.c").read_text()))
    card = work / "card"
    make_card(card)
    subprocess.run([sys.executable, "-B", ROOT / "bird-library-index.py", "--no-normalize", "--force", "--header-output",
                    work / "catalog.h", card / "storage/bird-data"], check=True, stdout=subprocess.DEVNULL)
    (work / "launcher/catalog.generated.h").write_text(wide((work / "catalog.h").read_text()))


def build(look, work, out):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        make_card(tmp / "card", look)
        package_files(look, tmp / "card", tmp, out / "licenses" / look)
        wasm = tmp / "look.wasm"
        flags = ["-DROM_ROOT=\"/storage/roms\"", "-DLIVE_STORAGE_ROOT=\"/storage\"", f"-DBIRD_LOOK=\"{look}/look.h\"", "-DPL_PROGRAMS=1"]
        header = tmp / "look-art.h"
        if header.is_file():
            flags.extend(["-include", str(header)])
        done = subprocess.run(
            [os.environ.get("CC", "clang"), "--target=wasm32", "-O2", "-mbulk-memory", "-ffreestanding", "-fno-builtin",
             "-fvisibility=hidden", "-nostdlib", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
             "-Wno-int-to-void-pointer-cast", "-Wno-void-pointer-to-int-cast", "-Wno-int-to-pointer-cast",
             "-Wno-pointer-to-int-cast", *flags, f"-I{work}/launcher", "-Wl,--no-entry", "-Wl,--strip-all",
             "-Wl,--stack-first", "-Wl,-z,stack-size=1048576", "-Wl,--gc-sections",
             "-o", wasm, work / "shim.c"], capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(done.stderr)
        card = b"\x04card" + pack(tmp / "card")
        data = wasm.read_bytes() + b"\0" + leb(len(card)) + card
    (out / f"{look}.wasm").write_bytes(data)
    return {"bytes": len(data), "gzip": len(gzip.compress(data, 9, mtime=0))}


def main():
    out = pathlib.Path(sys.argv[1]).resolve()
    offered = json.loads((ROOT / "site/catalog.json").read_text())["offer"]["looks"]
    looks = sys.argv[2:] or sorted(look for look, about in offered.items() if not about.get("off")) + list(EDITORS)
    out.mkdir(parents=True, exist_ok=True)
    covers(out)
    done, failed = {}, {}
    with tempfile.TemporaryDirectory() as work, concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        work = pathlib.Path(work)
        copy_sources(work)
        jobs = {look: pool.submit(build, look, work, out) for look in looks}
        for look, job in jobs.items():
            try:
                done[look] = job.result()
                print(f"{look}: {done[look]['bytes']} bytes, {done[look]['gzip']} gzip")
            except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                said = getattr(error, "stderr", None) or str(error)
                failed[look] = said.decode() if isinstance(said, bytes) else said
                print(f"{look}: FAILED\n{failed[look][:3000]}")
    (out / "looks.json").write_text(json.dumps(done, indent=1) + "\n")
    shutil.copy(HERE / "look.mjs", out / "look.mjs")
    print(f"{len(done)} of {len(looks)} built")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
