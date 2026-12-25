#!/usr/bin/env python3
"""What installed apps do after a game, on an emulated ARM64 machine.

usage: check-after-game-guest.py IMAGE ROOT [--times N]

The real bird-init, supervisor.sh and bird-scope start, run and end games and
three real packages with an `on after-game` line: `sync` is set up, `idle` is
not, `broken` is set up and its package damaged. Games, their saves, the menu
and the apps' work are stand-ins (game-switch-guest.c, below). For Power the
menu does what bird-standby does: `bird-scope hook stop after-game`, then the
power target. IMAGE and ROOT are those of check-apps-guest.py, which lends its
machine. About two minutes, and one more for each of --times.

Times are an emulator's. They compare one switch-off with another and say
nothing about a handheld.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("guest", ROOT/"tools/cloud/check-apps-guest.py")
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)
ONE, TWO = "/storage/roms/GB/One.gb", "/storage/roms/SNES/Two.sfc"

SETUP = r"""#!/bin/sh
[ -d /storage/roms ] || cp -r /first/storage/. /storage/
mkdir -p /run/bird/log
for name in profile-contract-ready:bird-profiles-v1 application-contract-ready:bird-application-v1; do
    printf 'contract_revision=%s\npublished_uptime=1.00\n' ${name#*:} >/run/bird/${name%:*}
done
for a in $(cat /proc/cmdline); do case $a in
    apps=none) echo 'bird-apps 1
end	0' >/storage/bird-data/Bird/apps/installed.tsv ;;
    work=*) echo ${a#*=} >/run/work ;;
    mark=no) rm -f /storage/.config/bird-apps/sync/auto ;;
esac; done
"""

# One word of plan= for each start of the menu: S seconds in the menu, then
#   game1:S game2:S   that game for three seconds
#   power:S           Power is held      quit:S  Quit > Power off
#   late:S            Power, S seconds after an app's work began
MENU = r"""#!/bin/bash
read -r line </proc/cmdline
plan=${line##*plan=} plan=${plan%% *} n=0
[ ! -r /run/menus ] || read -r n </run/menus
echo $((n + 1)) >/run/menus
IFS=, read -ra steps <<<"$plan"
step=${steps[n]:-quit:0}
exec 2>/dev/console
say() { local up; read -r up _ </proc/uptime; echo "GUEST $up $*" >/dev/console; }
play() {
    printf '1\n%s\n%s\n%s\n' "$1" "$2" "$3" >/run/bird/bird-launch-request
    ( until grep -q state=active /run/bird/content-session.pid 2>/dev/null; do sleep 0.1; done
      sleep 3; say "exit $2 mounts=$(grep -c /run/bird/apps /proc/mounts) work=$(pidof after | wc -w)"
      exec bird-scope exit ) </dev/null >/dev/null &
    exit 10
}
say "menu $step"
: >/run/bird/bird-first-frame-ready
sleep 0.3
case $step in late:*) until [ -e /run/began ]; do sleep 0.1; done ;; esac
sleep ${step#*:}
case $step in
game1:*) play gambatte ONE /storage/roms/GB/One.gb ;;
game2:*) play snes9x TWO /storage/roms/SNES/Two.sfc ;;
power:*|late:*)
    say "power"
    [ ! -e /sys/fs/cgroup/system.slice/bird-hook-after-game.scope ] || bird-scope hook stop after-game
    systemctl --no-block start poweroff.target
    sleep 100 ;;
quit:*) say "power"; exit 11 ;;
esac
"""

AFTER = r"""#!/bin/bash
say() { local up; read -r up _ </proc/uptime; echo "GUEST $up $*" >/dev/console; }
read -r work </run/work || work=0
say "ID begins ${1##*/}"
: >/run/began
[ "$work" != deaf ] || { trap '' TERM; work=20; }
for ((i = 0; i < work * 10; i++)); do sleep 0.1; done
say "ID did ${1##*/}"
"""


def package(work, name):
    folder = Path(tempfile.mkdtemp(dir=work))
    for part in ("bin", "LICENSES"):
        (folder/part).mkdir()
    (folder/"LICENSES/x").write_text("GPL\n")
    for program, text in (("run", "#!/bin/sh\n"), ("after", AFTER.replace("ID", name))):
        (folder/"bin"/program).write_text(text)
        (folder/"bin"/program).chmod(0o755)
    (folder/"app.tsv").write_text(
        f"birdapp\t1\nid\t{name}\nnumber\t1\nversion\t1.0\nname\t{name.title()}\nabout\tTest\nlicense\tGPL-2.0-or-later\n"
        f"source\thttps://example.org/\nstart\tscreen\tbin/run\nrow\ttools\t{name.upper()}\non\tafter-game\tauto\tbin/after\n")
    out = work/f"{name}-1.birdapp"
    G.A.pack(folder, work/"key", out)
    shutil.rmtree(folder)
    return out


def build(work, system):
    G.MENU = MENU
    G.INIT = G.INIT.replace("sync\ntruncate", "sh /setup\nsync\ntruncate")
    G.build(work, system, 1)
    root = work/"root"
    cc = ["aarch64-linux-gnu-gcc", "-std=gnu11", "-Os", "-mcpu=cortex-a53"]
    (work/"content-tuples.h").write_bytes(subprocess.run(
        ["bash", ROOT/"tools/system/content-tuples.sh", ROOT/"kernel/rocknix/stock-root/run-content.sh"],
        check=True, stdout=subprocess.PIPE).stdout)
    subprocess.run([*cc, *(f"-I{ROOT/d}" for d in ("tools/system", "launcher", "apps/kit")), f"-I{work}",
                    "-Wl,--allow-shlib-undefined", "-o", root/"usr/bin/bird-scope", ROOT/"tools/system/bird-scope.c",
                    (system/"usr/lib/aarch64-linux-gnu/libsystemd.so.0").resolve()], check=True)
    subprocess.run([*cc, "-static", "-Wno-format-truncation", "-o", root/"usr/bin/retroarch",
                    ROOT/"tools/cloud/game-switch-guest.c"], check=True)

    def put(path, text, mode=0o644):
        (root/path).parent.mkdir(parents=True, exist_ok=True)
        (root/path).write_text(text)
        (root/path).chmod(mode)
    put("setup", SETUP, 0o755)
    for path in ("flash/bird/bird-volume.sh", "flash/bird/bird-fixed-controls", "usr/bin/bird-ready"):
        put(path, "#!/bin/sh\nexit 0\n", 0o755)
    put("flash/bird/bird-fixed-control-exit.sh",
        (ROOT/"kernel/rocknix/stock-root/bird-fixed-control-exit.sh").read_text(), 0o755)
    put("usr/bin/pipewire", "#!/bin/sh\nmkdir -p /var/run/0-runtime-dir/pulse\n: >/var/run/0-runtime-dir/pulse/native\n"
        "exec sleep 10000\n", 0o755)
    (root/"var/run").symlink_to("../run")
    (root/"var/log").mkdir()
    for core in ("gambatte", "snes9x"):
        put(f"usr/lib/libretro/{core}_libretro.so", "core\n")
        put(f"usr/lib/libretro/{core}_libretro.info", "core\n")
        put(f"usr/lib/bird/core-id/{core}", f"{1:064d}_{2:064d}\n")
    disk = "first/storage/"
    for game in (ONE, TWO):
        put("first"+game, "game\n")
    put(disk+".config/retroarch/retroarch.cfg", 'video_fullscreen_x = "0"\nvideo_fullscreen_y = "0"\n'
        'network_cmd_enable = "true"\nnetwork_cmd_port = "55355"\nconfig_save_on_exit = "false"\n')
    put(disk+".config/retroarch/config/Gambatte/Gambatte.opt", "game\n")
    (root/disk/".config/profile.d").mkdir()
    put(disk+".config/system/configs/system.cfg", "")
    put(disk+"bird-data/Bird/state/save-profile", "bird-saves-v1\n")
    lines = []
    for name in ("broken", "idle", "sync"):
        made = package(work, name)
        size = made.stat().st_size
        lines += [f"app\t{name}\t1\t1.0\t{size}\t{name.upper()}", f"on\t{name}\tafter-game\tauto\tbin/after"]
        put(disk+f"bird-data/Bird/apps/{name}-1.birdapp", "")
        (root/disk/f"bird-data/Bird/apps/{name}-1.birdapp").write_bytes(b"x"*size if name == "broken" else made.read_bytes())
        if name != "idle":
            put(disk+f".config/bird-apps/{name}/auto", "")
    put(disk+"bird-data/Bird/apps/installed.tsv", "\n".join(["bird-apps 1", *lines, f"end\t{len(lines)}", ""]))
    initrd = work/"initrd"
    subprocess.run("find . -print0 | cpio -0 -o -H newc --quiet --owner=0:0 >" + str(initrd), shell=True, cwd=root, check=True)
    return initrd


def events(said):
    return [(float(m[1]), m[2]) for m in (re.match(r"GUEST +([\d.]+) (.*)", line) for line in said) if m]


def apps(said):
    return [what for _, what in events(said) if re.match("(sync|idle|broken) ", what)]


def session(m):
    """Game, exit, two seconds, the second game, exit, and a rest in the menu. Then Power while an app works."""
    said = m.boot("game1:0,game2:2,game1:9,quit:12", "work=1")
    got = events(said)
    names = [what for _, what in got if not re.match("game |end |saved ", what)]
    m.need([re.sub("^exit.*", "exit", n) for n in names] ==
           ["menu game1:0", "exit", "menu game2:2", "exit", "menu game1:9", "sync begins One.gb", "sync did One.gb",
            "sync begins Two.sfc", "sync did Two.sfc", "exit", "menu quit:12", "sync begins One.gb", "sync did One.gb", "power"], names)
    at = {what: when for when, what in got}
    m.need(at["sync begins One.gb"] - at["menu quit:12"] >= 5 and
           [w for w, what in got if what == "sync begins Two.sfc"][0] - at["menu game1:9"] >= 6, "too soon")
    m.need(all("mounts=0 work=0" in n for n in names if n.startswith("exit")), "something is left")
    m.need(not re.search("FAIL", "\n".join(said)), "a stand-in complains")
    saves = [what for _, what in got if what.startswith("saved")]
    m.need(saves == ["saved One 1", "saved Two 1", "saved One 2"], saves)
    # Power in the first five seconds, and Power during the work.
    m.boot("game1:0,power:1", "work=1")
    m.need(apps(m.said) == [], "it did not wait")
    m.boot("power:9", "work=1")
    m.need(apps(m.said) == ["sync begins One.gb", "sync did One.gb"], "not made up for")
    m.boot("game2:0,late:1", "work=20")
    m.need(apps(m.said) == ["sync begins Two.sfc"], "not ended")
    m.boot("quit:9", "work=1")
    m.need(apps(m.said) == ["sync begins Two.sfc", "sync did Two.sfc"], "not made up for")
    m.boot("game1:0,quit:1", "work=1")
    m.boot("quit:9", "work=1")
    m.need(apps(m.said) == ["sync begins One.gb", "sync did One.gb"], "not made up for after Quit")
    m.boot("quit:9", "work=1")
    m.need(apps(m.said) == [], "done twice")
    # Taken back: nothing is kept for it.
    m.boot("game1:0,power:1", "mark=no")
    m.boot("power:9", "work=1")
    m.need(apps(m.said) == [], "ran without its mark")


OFF = {"no app": ("game1:0,power:8", "apps=none"), "not set up": ("game1:0,power:8", "mark=no"),
       "done": ("game1:0,power:8", "work=0"), "before its turn": ("game1:0,power:2", "work=0"),
       "during its work": ("game1:0,late:1", "work=20"), "during and deaf to TERM": ("game1:0,late:1", "work=deaf")}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("image", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("--times", type=int, default=0, help="also time this many switch-offs of each kind")
    parser.add_argument("--keep", type=Path)
    options = parser.parse_args()
    temp = None if options.keep else tempfile.TemporaryDirectory()
    work = (options.keep or Path(temp.name)).resolve()
    work.mkdir(exist_ok=True)
    initrd, image = build(work, options.root.resolve()), options.image.resolve()
    machine = G.Machine(work, "session", image, initrd)
    machine.limit = 120
    try:
        session(machine)
    except AssertionError as error:
        print("FAIL", error)
        return 1
    print("ok session", flush=True)

    def off(job):
        name, n = job
        m = G.Machine(work, f"off-{name.replace(' ', '-')}-{n}", image, initrd)
        m.boot(*OFF[name])
        pressed = [t for t, line in m.at if re.match(r"GUEST [\d.]+ power$", line)][0]
        return name, [t for t, line in m.at if "Power down" in line][0] - pressed
    took = {}
    with ThreadPoolExecutor(2) as pool:
        for name, seconds in pool.map(off, [(name, n) for n in range(options.times) for name in OFF]):
            took.setdefault(name, []).append(seconds)
    for name, values in took.items():
        print(f"Power to off, {name}: median {statistics.median(values):.2f} s, {min(values):.2f} to {max(values):.2f}, n={len(values)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
