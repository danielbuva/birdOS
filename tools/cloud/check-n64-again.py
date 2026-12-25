#!/usr/bin/env python3
"""Is every picture shown when it is due, and each one drawn only once?

A cartridge moves a corner of its picture with every task, and starts one at every, every second,
third or sixth refresh. The core must show the same pictures in the same order as at every
refresh, each for as many refreshes as it stands, and draw little more than there are pictures:
every fourth refresh without a new one may be drawn again.

  check-n64-again.py CORE HOST TREE [RENDERER ...]

CORE: an x86 build of the core. HOST: tools/lrhost_gl of the core's own tree (TREE), built with
LRHOST_GL. RENDERER: gliden64 (default), gln64, glide64."""
import inspect, os, subprocess, sys, tempfile

core, host, tree = sys.argv[1:4]
sys.path.insert(0, tree + "/tools/ci")
import gliden64_hle_dl as at  # noqa: E402

RUNS = 60
WAIT = ["    prog += [lw(t1, 0, t2), ori(t3, 0, 0x200), %s(t1, t3, -3), 0]\n" % op for op in ("bne", "beq")]
source = inspect.getsource(at.cartridge)
assert source.count(WAIT[0]) == source.count(WAIT[1]) == 1
source = source.replace("def cartridge(path,", "def slow_cartridge(every, path,")
source = source.replace(WAIT[1], WAIT[1] + "    for _ in range(every - 1):\n" + "".join("    " + line for line in WAIT))
exec(source, at.__dict__)


def shown(work, every, renderer, options):
    """The picture on the screen after each run of the core, and how many were handed over."""
    rom, log = work + "/s.z64", work + "/log"
    at.slow_cartridge(every, rom, False, "BIRD AGAIN", step=(at.VTX, 0x00010000))
    if os.path.exists(log):
        os.unlink(log)
    run = subprocess.run([host, core, rom, str(RUNS)] + at.OPTIONS + [
        "parallel-n64-gliden64-API=opengl", "parallel-n64-glide64-API=opengl",
        "parallel-n64-gliden64-EnableFBEmulation=True", "parallel-n64-gfxplugin=" + renderer, *options],
        env=dict(os.environ, EGL_PLATFORM="surfaceless", LRHOST_SYSTEM_DIR=work, LRHOST_HASHLOG=log),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    assert run.returncode == 0, run.stdout.decode(errors="replace")[-1500:]
    new = {int(line.split()[1]): line.split()[3] for line in open(log)}
    screen, last = [], None
    for i in range(RUNS):
        last = new.get(i, last)
        screen.append(last)
    return screen, len(new)


failed = 0
for renderer in sys.argv[4:] or ["gliden64"]:
    for name, options in (("no copy", ["parallel-n64-gliden64-EnableCopyColorToRDRAM=Off"]),
                          ("copy", ["parallel-n64-gliden64-EnableCopyColorToRDRAM=Async"])):
        with tempfile.TemporaryDirectory() as work:
            each, _ = shown(work, 1, renderer, options)
            for every in (2, 3, 6):
                screen, drawn = shown(work, every, renderer, options)
                order = [p for i, p in enumerate(screen) if not i or p != screen[i - 1]]
                due = len(order)
                wrong = []
                if None in screen:
                    wrong.append("nothing on the screen in runs %s" % [i for i, p in enumerate(screen) if p is None])
                # (at every refresh the first picture is over before the first run)
                if order[1:] != each[:due - 1]:
                    wrong.append("other pictures, or in another order")
                held = [sum(1 for q in screen if q == p) for p in order[1:-1]]
                if any(h != every for h in held):
                    wrong.append("a picture stood for %s refreshes" % sorted(set(held)))
                if drawn > due + RUNS / 4 or every < 5 and drawn > due + 1:
                    wrong.append("drawn too often")
                failed += bool(wrong)
                print(f"{'FAIL' if wrong else 'ok  '} {renderer}, {name}, a picture every {every} refreshes: "
                      f"{due} pictures, drawn {drawn} times" + "".join("; " + w for w in wrong))
sys.exit(1 if failed else 0)
