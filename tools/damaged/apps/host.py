# SPDX-License-Identifier: GPL-2.0-or-later
"""Builds and runs the damaged-file harnesses of the C apps (card.h).

  python3 -B tools/damaged/apps/host.py NAME [COUNT [SEED [CASE]]]

runs one by hand for as many cases as you like. The host tests run a few of each."""
import functools
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CALLS = """open openat read pread write pwrite dprintf ftruncate close fsync fdatasync syncfs rename renameat
syscall unlink unlinkat mkdir mkdirat fcntl stat lstat access opendir readdir closedir statvfs link mmap fopen fdopen fileno mkstemp realpath
fork execl execlp execv execvp execve fexecve posix_spawn posix_spawnp socket getaddrinfo""".split()
FINGERS = "kit_open kit_open_on kit_close kit_post kit_now kit_watch usleep nanosleep sleep".split()
# What a function never wrote holds a pattern without a zero, so that reading it is seen.
UNWRITTEN = "-ftrivial-auto-var-init=pattern"
KIT = ["apps/kit/bird-kit.c", "apps/kit/qrcodegen.c"]
# Harness: what else is compiled in, include folders and options.
PROGRAMS = {
    "playtime": ([], ["apps/playtime"], []),
    "playscreens": (KIT, ["apps/kit", "apps/playtime"], []),
    "files": ([], [], []),
    "dos": (["tools/damaged/apps/dos-game.cpp"], ["tools/system"], ["-lstdc++", "-lpthread"]),
    "drastic": ([], [], ["-lz", "-ldl"]),
    "battery": (KIT, ["apps/kit"], []),
    "browser": ([], [], ["pkg-config:glib-2.0", "-Wl,--wrap=g_file_get_contents"]),
    "cartridges": ([], [], ["-O0"]),
    "clock": ([], [], []),
    "carry": ([], ["tools/system", "apps/player", "tools/phone", "launcher", "apps/kit"], ["-lz"]),
    "choices": (KIT, ["apps/kit"], []),
    "readers": ([], ["tools/system", "launcher"], ["-lz", "-lpthread"]),
    "scope": ([], ["tools/system"], ["pkg-config:libsystemd"]),
    "screen": (KIT, ["apps/kit"], []),
    "sleeping": ([], ["tools/system", "launcher"], []),
    "shortcuts": (KIT, ["apps/kit"], []),
    "scraper": (KIT, ["apps/kit", "tools/phone"], ["-lcurl", "-lpng", "-ljpeg", "-lz", "-lpthread"]),
    "achievements": ([], ["apps/achievements"], ["-lpthread"]),
    "copying": (KIT, ["apps/kit", "tools/phone"], []),
    "deck": (KIT, ["apps/kit", "apps/warbler-deck"], []),
    "discs": ([], ["apps/achievements"], ["-lz"]),
    "gamemenu": (KIT + ["apps/notes/notes.c", "apps/patches/patches.c"], ["apps/kit", "tools/phone", "tools/system"], []),
    "guide": (KIT, ["apps/kit"], []),
    "menu": ([], [], ["-O0"]),    # as large as this one is, that is the quickest
    "menu-early": ([], [], ["-O0"]),
    "moonlight": (KIT, ["apps/kit", "apps/moonlight"], []),
    "naming": ([], [], []),
    "notes": (KIT, ["apps/kit", "tools/phone"], []),
    "photos": (KIT, ["apps/kit", "apps/photos"], ["-ljpeg", "-lpng", "-lwebp"]),
    "people": (KIT, ["apps/kit", "launcher"], ["-DKIT_PAGE"]),
    "picture": (KIT, ["apps/kit"], []),
    "patches": (KIT, ["apps/kit", "apps/patches"], ["-lz"]),
    "player": ([], [], ["-DPLAY_TEST", "-DPLAY_GUEST", "-lz"]),
    "psp": (["tools/damaged/apps/psp-saves.cpp"], ["tools/system"], ["-lstdc++"]),
    "radio": (KIT + ["apps/radio/radio-data.c", "apps/radio/radio-player.c"], ["apps/kit", "apps/radio"], []),
    "tv": (KIT + ["apps/tv/list.c", "apps/tv/guide.c", "apps/radio/radio-data.c", "apps/radio/radio-player.c"],
           ["apps/kit", "apps/radio", "tools/phone"], []),
}


STAND_INS = {
    "achievements": {**dict.fromkeys(("curl/curl.h", "rc_api_info.h", "rc_api_runtime.h", "rc_api_user.h", "rc_error.h",
                                      "rc_util.h", "rc_consoles.h", "rc_hash.h"), "site.h"),
                     "bird-cheevos-store.h": "../../../apps/achievements/store.h"},
    "discs": dict.fromkeys(("libchdr/chd.h", "miniz.h", "rc_consoles.h", "rc_hash.h"), "disc-parts.h"),
    "photos": {"stb_image.h": "photo-parts.h"},
    "patches": {"libchdr/chd.h": "disc-parts.h"},
    "sleeping": {"pulse/pulseaudio.h": "pulse.h"},
    "psp": {"Common/Crypto/sha256.h": "psp.h"},
}


@functools.lru_cache
def compiler():
    """One with the sanitizers' runtime, or None."""
    for name in (os.environ.get("CC"), "clang", "gcc"):
        if name and shutil.which(name) and not subprocess.run(
                [name, "-fsanitize=address,undefined", UNWRITTEN, "-x", "c", "-", "-o", os.devnull],
                input=b"int main(void){return 0;}", capture_output=True).returncode:
            return name
    return None


# Tables that the build makes from the starter: harness, {header: the script's words}.
TABLES = dict.fromkeys(("carry", "scope"), {"content-tuples.h": (), "content-others.h": ("others",)})


def options_of(name):
    """What the compiler needs for a harness, or None: a library is not here."""
    options = []
    for option in PROGRAMS[name][2]:
        if option.startswith("pkg-config:"):
            tool = shutil.which("pkg-config")
            found = tool and subprocess.run([tool, "--cflags", "--libs", option[11:]], capture_output=True, text=True)
            if not found or found.returncode:
                return None
            options += found.stdout.split()
        else:
            options.append(option)
    return options


def build(name, folder, *options):
    """Compiles harness NAME into a folder."""
    sources, includes, _ = PROGRAMS[name]
    more = options_of(name)
    wraps = "-Wl," + ",".join("--wrap=" + call for call in CALLS + (FINGERS if KIT[0] in sources else []))
    program = Path(folder, name)
    if name == "cartridges":    # a menu of made-up games
        subprocess.run([sys.executable, "-B", ROOT / "kernel/rocknix/tests/made-up-library.py", Path(folder, "cartridge-games.h")],
                       check=True)
        includes = [Path(folder), *includes]
    # The headers of others are one of ours that stands in for them.
    for header in STAND_INS.get(name, ()):
        path = Path(folder, name + "-headers", header)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'#include "{HERE / STAND_INS[name][header]}"\n')
        includes = [Path(folder, name + "-headers"), *includes]
    for header, words in TABLES.get(name, {}).items():
        path = Path(folder, name + "-headers", header)
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(subprocess.run(["bash", ROOT / "tools/system/content-tuples.sh",
                                         ROOT / "kernel/rocknix/stock-root/run-content.sh", *words], check=True, capture_output=True).stdout)
        includes = [path.parent, *includes]
    own = HERE / f"{name}.c"
    command, output = [compiler()], ["-o", program, own]
    if name == "player":
        # Its build cuts pieces out of our patches first, then calls a compiler: this one.
        wrapper = Path(folder, "compiler")
        wrapper.write_text(f"""#!/bin/sh
for word; do
	shift
	case $word in
	*/bird-play.c) set -- "$@" "{own}" ;;
	-W[ae]*) ;;
	*) set -- "$@" "$word" ;;
	esac
done
exec {compiler()} "$@"
""")
        wrapper.chmod(0o755)
        command, output = [ROOT / "apps/player/build.sh", program, wrapper], []
    common = ["-O1", "-g", "-w", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", UNWRITTEN,
              "-fno-omit-frame-pointer", "-D_GNU_SOURCE", *options,
              "-I", HERE, *(part for path in includes for part in ("-I", ROOT / path))]
    files = []
    for path in sources:
        files.append(ROOT / path)
        if path.endswith(".cpp"):
            files[-1] = Path(folder, Path(path).stem + ".o")
            subprocess.run([compiler(), "-std=gnu++17", *common, "-c", ROOT / path, "-o", files[-1]],
                           check=True, cwd=folder)
    subprocess.run([*command, "-std=gnu11", *common, wraps, *output, *files, *more, "-lm"], check=True, cwd=folder)
    return program


def run(program, count, seed=1, *case, kind=None):
    """Its last line. Stops the test when a case went wrong."""
    env = dict(os.environ, TZ="UTC", **({} if kind is None else {"DAMAGED_KIND": str(kind)}))
    result = subprocess.run([program, str(count), str(seed), *map(str, case)], capture_output=True, text=True,
                            errors="replace", timeout=600, env=env)
    if result.returncode:
        sys.exit(f"{program.name}{'' if kind is None else f', kind {kind}'}: {result.stdout[-4000:]}{result.stderr[-3000:]}")
    return result.stdout.splitlines()[-1]


def check(name, kinds):
    """A host test: some cases of each kind, {what: (kind, count)}."""
    ready()
    needed = options_of(name)
    if needed is None or subprocess.run(
            [compiler(), "-x", "c", "-", *(part for part in needed if part.startswith("-l")), "-o", os.devnull],
            input=b"int main(void){return 0;}", capture_output=True).returncode:
        print("SKIP: needs the development files for " + " ".join(part for part in PROGRAMS[name][2] if "-W" not in part))
        sys.exit(77)
    if any(path.endswith(".cpp") for path in PROGRAMS[name][0]) and subprocess.run(
            [compiler(), "-x", "c++", "-", "-lstdc++", "-o", os.devnull], input=b"#include <string>\nint main() { return 0; }",
            capture_output=True).returncode:
        print("SKIP: needs a C++ compiler")
        sys.exit(77)
    with tempfile.TemporaryDirectory() as work:
        program = build(name, work)
        for what, (kind, count) in kinds.items():
            print(f"{what}: {run(program, count, kind=kind)}")


def ready():
    if not sys.platform.startswith("linux"):
        print("SKIP: needs Linux's file calls and linker")
        sys.exit(77)
    if not compiler():
        print("SKIP: no compiler with the address sanitizer's runtime")
        sys.exit(77)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in PROGRAMS:
        sys.exit(f"usage: host.py {'|'.join(PROGRAMS)} [COUNT [SEED [CASE]]]")
    ready()
    with tempfile.TemporaryDirectory() as work:
        print(run(build(sys.argv[1], work), *(sys.argv[2:] or ["1000"])))
