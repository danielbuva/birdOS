#!/bin/sh
# The Peacock theme: both programs build, in both variants, the real menu runs
# a tour on a computer, and every picture it comes to rest on is the same, pixel
# for pixel, as when nothing moves at all (apps/peacock/README.md).
set -eu
export BIRD_HOME_STYLE=everything # the tour walks the nine roots; the look itself opens on games
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-peacock.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/peacock/build.sh" "$TMP/theme"
grep -q peacock "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" peacock "$TMP/held" -DLOOK_ANIMATE_AFTER_APPS
python3 -c 'import PIL' 2>/dev/null || { echo "skip - no PIL, the tour did not run"; exit 0; }
# The frames themselves, not a film of them: a film's compression would hide or
# invent differences.
python3 -B - "$ROOT" "$TMP" <<'PY'
import pathlib, runpy, subprocess, sys
root, tmp = map(pathlib.Path, sys.argv[1:])
make_card = runpy.run_path(str(root / "tools/look/demo.py"))["make_card"]


def stills(name, *flags):
    at = tmp / name
    make_card(at / "storage")
    subprocess.run([sys.executable, "-B", root / "tools/peacock/card.py", at / "storage"], check=True)
    battery = at / "sys/class/power_supply/battery"
    battery.mkdir(parents=True)
    (battery / "capacity").write_text("64\n")
    (battery / "status").write_text("Discharging\n")
    (at / "run/bird").mkdir(parents=True)
    (at / "run/bird/application-contract-ready").touch()
    subprocess.run(["clang", "-std=gnu11", "-O0", "-w", '-DBIRD_LOOK="peacock/look.h"', *flags, "-o",
                    at / "film", root / "tools/look/film.c"], check=True)
    film = subprocess.Popen([at / "film", at, root / "tools/peacock/tour.txt"], stdout=subprocess.PIPE,
                            stderr=(at / "said").open("w"))
    frames = []
    while True:
        frame = film.stdout.read(720 * 480 * 4)
        if len(frame) < 720 * 480 * 4:
            break
        frames.append(hash(frame))
    film.wait()
    marks = [line.split() for line in (at / "said").read_text().splitlines() if line.startswith("frame ")]
    return {words[2]: frames[int(words[1])] for words in marks}


moving, cut = stills("moving"), stills("cut", "-DPK_SLIDE_MS=0U")
assert "19-z" in moving, "the tour did not reach its end"
wrong = [name for name in moving if moving[name] != cut.get(name)]
assert not wrong, f"peacock: a movement leaves something behind: {wrong}"
print(f"peacock: {len(moving)} stills the same with and without movement")
PY
echo "peacock: ok"
