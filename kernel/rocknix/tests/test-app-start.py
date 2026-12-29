#!/usr/bin/env python3
"""Starting an app and its hooks (bird-app-run.h in bird-scope), for real.

The real client, real packages mounted from squashfs, real cgroups and signals,
in a private mount namespace on this computer. Stand-ins: the kiosk, the
message screen, bird-phone and bird-init's socket."""
import fcntl
import importlib.util
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
from host_wait import process_wait
import sys
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[3]


def skip(why):
    print("SKIP:", why)
    sys.exit(77)


if sys.platform != "linux" or os.geteuid() or not all(map(shutil.which, ("mksquashfs", "openssl", "unshare"))):
    skip("needs root on Linux, mksquashfs and openssl")
if not Path("/usr/include/systemd/sd-bus.h").exists():
    skip("needs libsystemd-dev")
if "BIRD_TEST_ROOT" not in os.environ:
    # The system's fixed paths, without touching this computer's.
    with tempfile.TemporaryDirectory() as temp:
        script = '''set -e
mount -t tmpfs none "$1"; cd "$1"
for d in usr etc dev proc; do mkdir $d; mount --rbind /$d $d; done
for d in bin sbin lib lib64; do [ ! -e /$d ] || { mkdir $d; mount --rbind /$d $d; }; done
mkdir -p src tmp sys/fs/cgroup run/bird var/log var/run/0-runtime-dir flash/bird storage/.config storage/bird-data/Bird/log storage/bird-data/MEDIA
ln -s bird-data/MEDIA storage/media
mount --rbind "$2" src
mkdir cg; mount -t cgroup2 none cg; mkdir cg/bird-test-$$; mount --bind cg/bird-test-$$ sys/fs/cgroup
[ -e sys/fs/cgroup/cgroup.kill ]; trap 'find cg/bird-test-$$ -depth -type d -exec rmdir {} +' EXIT
'''
        if subprocess.run(["unshare", "-m", "sh", "-c", script, "sh", temp, ROOT], stderr=subprocess.DEVNULL).returncode:
            skip("needs mounts and cgroup2")
        sys.exit(subprocess.run(["unshare", "-mp", "--fork", "--kill-child", "sh", "-c", script + '''
umount -l proc; mount -t proc none proc
mkdir old; pivot_root . old; cd /   # a real root, as setns() goes to that one
TMPDIR=/tmp BIRD_TEST_ROOT=1 "$3" -B /src/kernel/rocknix/tests/test-app-start.py''',
                                 "sh", temp, ROOT, sys.executable]).returncode)

spec = importlib.util.spec_from_file_location("app", ROOT/"tools/apps/app.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)
RUN, SCOPE, REQUEST = Path("/run/bird"), "/tmp/bird-scope", Path("/run/bird/bird-launch-request")
APPS, HOMES = Path("/storage/bird-data/Bird/apps"), Path("/storage/.config/bird-apps")
SLICE, SAID, OUT = Path("/sys/fs/cgroup/system.slice"), Path("/tmp/said"), Path("/tmp/out")
PROGRAM = '''#!/bin/bash
echo "log line from $0"
case "$1" in /*) echo "$1" >/tmp/out; exit ;; esac
case "${1:-none}" in
env) { pwd; echo "$@"; env; } >/tmp/out ;;
fail) exit 3 ;;
segv) kill -SEGV $$ ;;
leave) (trap '' HUP; sleep 100) & echo $! >/tmp/out ;;
change) : >"$BIRD_CHANGED" ;;
stay) trap 'echo term >>/tmp/out; exit 0' TERM; echo up >/tmp/out; while :; do sleep 0.02; done ;;
deaf) trap '' TERM; echo up >/tmp/out; while :; do sleep 0.02; done ;;
*) echo "plain" >/tmp/out ;;
esac
'''
HOOK = '''#!/bin/bash
echo "${0##*/} $*" >>/tmp/hooks
'''
WAIT = '''#!/bin/bash
echo "waiting $HOME" >>/tmp/hooks
exec sleep 1000
'''


# "online" says ready and holds until its input closes, as bird-phone does.
PHONE = """#!/bin/sh
echo "phone $*" >>/tmp/hooks
rm -f /run/bird/network-request
[ "$1" = online ] || exit 0
[ ! -e /tmp/no-network ] || exit 75
[ ! -e /tmp/slow-network ] || sleep 30
echo "$BIRD_PHONE_CGROUP" >/tmp/keeper
echo "ready 10.0.0.2 open"
exec cat >/dev/null
"""
# The update's download: its argument says how it behaves.
UPDATE = """import os, sys, time
with open("/tmp/hooks", "a") as f:
    f.write("fetch " + sys.argv[2] + "\\n")
print("progress 1 4", flush=True)
while os.path.exists("/tmp/slow"):
    time.sleep(0.02)
if sys.argv[2] == "silent":
    time.sleep(30)
print("progress 4 4", flush=True)
sys.exit({"later": 75, "broken": 1, "notnow": 65}.get(sys.argv[2], 0))
"""
JOBS = Path("/storage/.config/bird-jobs")


def until(check, seconds=5):
    end = time.monotonic() + seconds
    while not check():
        if time.monotonic() > end:
            return False
        time.sleep(0.005)
    return True


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


class Start(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["openssl", "genrsa", "-out", "/tmp/key", "2048"], check=True, stderr=subprocess.DEVNULL)
        Path("/tmp/content-tuples.h").write_text('{ "x", "x", "x", "retroarch", "x", "x" },\n'
                                                   '{ "Ports", "ports", "portmaster", "bash", "Ports", "Ports" },\n')
        subprocess.run([os.environ.get("CC", "clang"), "-O1", "-g", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-ftrivial-auto-var-init=pattern",      # no buffer is empty by luck
                        "-I/tmp",
                        f"-I{ROOT}/tools/system", '-DJOBS_BATTERY="/tmp/battery"', "-DJOBS_STALL=3",
                        '-DPART_SCREEN="/tmp/screen"', '-DAPP_PHONE="/tmp/phone"', '-DSAVE_VOLUMES="/tmp"',
                        "-DBIRD_NO_SYSTEMD", "-o", SCOPE, f"{ROOT}/tools/system/bird-scope.c"], check=True)
        script(Path("/tmp/screen"), '#!/bin/sh\nprintf "%s|" "$@" >>/tmp/said\n')
        script(Path("/tmp/phone"), PHONE)
        Path("/tmp/battery").mkdir(exist_ok=True)
        script(Path("/tmp/release/update/handheld.py"), UPDATE)
        script(Path("/flash/bird/bird-kiosk"), '#!/bin/bash\necho "$BIRD_KIOSK_LISTEN" >/tmp/kiosk\n'
               '[ -e /tmp/no-kiosk ] && exit 1\n: >/run/bird/kr; mv /run/bird/kr /run/bird/kiosk-ready\n'
               'exec sleep 1000\n')
        script(Path("/flash/bird/bird-volume.sh"), "#!/bin/sh\n")
        cls.init = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        cls.init.bind("/run/bird/init.sock")

        def answer():
            while True:
                text, sender = cls.init.recvfrom(200)
                cls.init.sendto(b"running", sender)
        threading.Thread(target=answer, daemon=True).start()
        cls.lines = {}
        APPS.mkdir(parents=True)
        rows = "".join(f"row\ttools\t{w.upper()}\t{w}\n" for w in ("env", "fail", "segv", "leave", "change", "stay", "deaf"))
        cls.package("clock", rows + "row\ttools\tCLOCK\nfolder\tCREATE/Clock\non\twaiting\talarm\tbin/wait\n"
                    "on\tstart\tarm\tbin/hook\non\tonline\tsync\tbin/hook\non\twifi\ttunnel\tbin/wait\n")
        cls.package("movie", "row\twatch\tMOVIE\nrow\twatch\tENV\tenv\nneeds\tsound\nfolder\tWATCH/Movie\nopens\tWATCH/Movie\n", "window")
        cls.package("log", "row\ttools\tLOG\non\tafter-game\tauto\tbin/slow\n"
                    "on\tafter-game\tnest\tbin/nest\n")
        cls.package("model", "row\ttools\tMODEL\nget\tsize\tSmall\ta.bin\t3\t" + "0"*64 + "\thttps://example.org/a\n"
                    "get\tsize\tBig\tb.bin\t5\t" + "0"*64 + "\thttps://example.org/b\n")
        cls.package("vulkan", "row\ttools\tVULKAN\nuse\tvulkan\n")
        cls.package("worker", "row\ttools\tWORKER\nrow\ttools\tAGAIN\tstay\non\tjob\t-\tbin/job\n")
        cls.package("part", "row\ttools\tPART\nneeds\tpart\tdoes-not-exist\n")

    @classmethod
    def package(cls, name, more, kind="screen"):
        folder = Path("/tmp/src-" + name)
        (folder/"LICENSES").mkdir(parents=True)
        (folder/"LICENSES/x").write_text("GPL\n")
        script(folder/"bin/run", PROGRAM)
        script(folder/"bin/hook", HOOK)
        script(folder/"bin/wait", WAIT)
        script(folder/"bin/job", '#!/bin/bash\necho "job $1 $HOME" >>/tmp/hooks\necho "progress 1 2"\n'
               'while [ -e /tmp/slow ]; do sleep 0.02; done\nexit 0\n')
        script(folder/"bin/nest", f"#!/bin/bash\nexec {SCOPE} hook waiting clock\n")
        script(folder/"bin/slow", "#!/bin/bash\ntrap '' TERM\necho \"slow $*\" >>/tmp/hooks\nwhile [ -e /tmp/slow ]; do sleep 0.02; done\n")
        if "use\tvulkan" in more:
            (folder/"lib").mkdir()
            for library in A.VULKAN:
                (folder/"lib"/library).touch()
        (folder/"app.tsv").write_text(
            f"birdapp\t1\nid\t{name}\nnumber\t1\nversion\t1.0\nname\t{name.title()}\nabout\tTest\n"
            f"license\tGPL-2.0-or-later\nsource\thttps://example.org/\nstart\t{kind}\tbin/run\n{more}")
        out = APPS/f"{name}-1.birdapp"
        A.pack(folder, "/tmp/key", out)
        cls.lines[name] = [f"app\t{name}\t1\t1.0\t{out.stat().st_size}\t{name.upper()}"] + [
            f"{key}\t{name}\t{rest}" for key, rest in (line.split("\t", 1) for line in more.splitlines())
            if key in ("on", "opens", "use")]
        shutil.rmtree(folder)

    def setUp(self):
        for path in (SAID, OUT, Path("/tmp/hooks"), Path("/tmp/no-kiosk"), Path("/tmp/slow"), RUN/"library-changed",
                     Path("/tmp/kiosk")):
            path.unlink(missing_ok=True)
        shutil.rmtree(HOMES, ignore_errors=True)
        shutil.rmtree("/storage/bird-data/Bird/app-files", ignore_errors=True)
        shutil.rmtree(JOBS, ignore_errors=True)
        for name in ("no-network", "slow-network", "keeper", "battery/capacity", "battery/status", "battery/uevent"):
            Path("/tmp", name).unlink(missing_ok=True)
        Path("/tmp/battery/uevent").touch()
        (RUN/"jobs").unlink(missing_ok=True)
        (RUN/"menu-notice").unlink(missing_ok=True)
        (RUN/"application-contract-ready").write_text(
            "contract_revision=bird-application-v1\npublished_uptime=1.0\n")
        lines = [line for app in self.lines.values() for line in app]
        (APPS/"installed.tsv").write_text("\n".join(["bird-apps 1", *lines, f"end\t{len(lines)}", ""]))

    def tearDown(self):
        """Every path back to the menu leaves nothing running and nothing held."""
        for name in ("start", "online", "after-game"):
            subprocess.run([SCOPE, "hook", "stop", name], check=True)
        for group in SLICE.glob("bird-hook-w*"):
            (group/"cgroup.kill").write_text("1")
            until(lambda: "populated 0" in (group/"cgroup.events").read_text())
            group.rmdir()
        # What syncs the card behind the menu outlives the app by a second.
        for group in SLICE.glob("bird-save.scope"):
            (group/"cgroup.kill").write_text("1")
            until(lambda: "populated 0" in (group/"cgroup.events").read_text())
            group.rmdir()
        self.assertEqual([p.name for p in SLICE.glob("*.scope")], [])
        self.assertEqual([p.name for p in RUN.iterdir() if p.name.startswith("content-runner-") or p.name in
                          ("app-open", "osd-target", "content-session.pid", "kiosk-ready", "standby.scope")], [])

    def start(self, address):
        REQUEST.write_text(address + "\n")
        return subprocess.Popen([SCOPE, "app", REQUEST], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)

    def run_app(self, address, expect=0, said=None):
        p = self.start(address)
        error = p.communicate(timeout=20)[1]
        self.assertEqual(p.returncode, expect, error)
        self.assertNotIn("Sanitizer", error)
        self.assertFalse(REQUEST.exists())
        text = SAID.read_text() if SAID.exists() else ""
        self.assertIn(said, text) if said else self.assertEqual(text, "")

    def test_runs(self):
        self.run_app("clock/env")
        text = OUT.read_text().splitlines()
        self.assertEqual(text[:2], ["/run/bird/apps/clock-1", "env"])
        env = dict(line.split("=", 1) for line in text[2:] if "=" in line)
        self.assertEqual((env["HOME"], env["BIRD_APP"], env["BIRD_FILES"], env["BIRD_ROMS"]),
                         (str(HOMES/"clock"), "/run/bird/apps/clock-1", "/storage/bird-data/Bird/app-files/clock",
                          "/storage/bird-data/ROMS"))
        self.assertTrue(env["PATH"].startswith("/run/bird/apps/clock-1/bin:"))
        self.assertNotIn("WAYLAND_DISPLAY", env)
        self.assertNotIn("LD_LIBRARY_PATH", env)
        # The pad by printed letters: A is the right button (b1), X the top one (b3).
        self.assertIn(",a:b1,b:b0,x:b3,y:b2,", env["SDL_GAMECONTROLLERCONFIG"])
        self.assertEqual((HOMES/"clock").stat().st_mode & 0o777, 0o700)
        self.assertTrue(Path("/storage/bird-data/MEDIA/CREATE/Clock").is_dir())
        self.assertIn("log line from", Path("/storage/bird-data/Bird/log/app-clock.log").read_text())
        self.assertFalse(Path("/tmp/kiosk").exists())
        self.run_app("clock")
        self.assertEqual(OUT.read_text(), "plain\n")
        self.assertEqual(Path("/proc/mounts").read_text().count("/run/bird/apps/clock-1 "), 1)

    def test_window(self):
        self.run_app("movie/env")
        self.assertIn("WAYLAND_DISPLAY=wayland-1\n", OUT.read_text())
        self.assertTrue(Path("/tmp/kiosk").exists())
        Path("/tmp/no-kiosk").touch()
        self.run_app("movie", 1, "MOVIE STOPPED")

    def test_opens(self):
        """A file in the app's folder starts the app, any other the usual player."""
        def play(path):
            REQUEST.write_text(f"6\n\nTitle\n{path}\n")
            return subprocess.run([SCOPE, "run", REQUEST], stdout=subprocess.DEVNULL, timeout=20).returncode
        self.assertEqual(play("/storage/media/WATCH/Movie/A b...m3u"), 0)
        self.assertEqual(OUT.read_text(), "/storage/media/WATCH/Movie/A b...m3u\n")
        self.assertFalse(REQUEST.exists())
        OUT.unlink()
        for path in ("WATCH/Movies/x.mkv", "WATCH/Movie/../x.mkv", "WATCH/x.mkv"):
            self.assertEqual(play("/storage/media/" + path), 75)
            self.assertFalse(OUT.exists())
        REQUEST.unlink()

    def port(self, folder="ports"):
        """What a port sees in its environment."""
        ports, storage = Path("/storage/roms/ports"), Path("/storage/.config")
        for made in (ports/"PortMaster", storage/"profile.d", storage/"system/configs"):
            made.mkdir(parents=True, exist_ok=True)
        (storage/"system/configs/system.cfg").touch()
        for mark in (ports/"PortMaster/.bird-release-complete", RUN/"ports-ready"):
            mark.write_text("one\n")
        script(Path("/storage/roms/ports/Test.sh"), "#!/bin/bash\nenv >/tmp/out\n")
        REQUEST.write_text(f"3\n\nTest\n/storage/roms/{folder}/Test.sh\n")
        p = subprocess.run([SCOPE, "run", REQUEST], capture_output=True, text=True, timeout=20)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return dict(line.split("=", 1) for line in OUT.read_text().splitlines() if "=" in line)

    def test_vulkan(self):
        """Ports find the Vulkan add-on, and nothing changes without it."""
        with_it = self.port()
        home = HOMES/"vulkan"
        added = {"LD_LIBRARY_PATH": "/run/bird/apps/vulkan-1/lib", "PANVK_CACHE_DIR": f"{home}/shaders",
                 "VK_DRIVER_FILES": "/run/bird/apps/vulkan-1/lib/driver.json"}
        self.assertEqual({k: with_it.get(k) for k in added}, added)
        self.assertTrue(home.is_dir())
        # The menu, Recent, favorites and the game switch hand over this request. The
        # card's list writes ports, birdOS's own table Ports.
        self.assertEqual({k: self.port("Ports").get(k) for k in added}, added)
        # What run-content.sh asks for a port that is left to it (Stardew Valley's old
        # script). test-stock-root-content-scope.sh checks that it hands this on.
        told = lambda: subprocess.run([SCOPE, "port-libraries"], capture_output=True, text=True, check=True).stdout
        self.assertEqual(dict(line.split("=", 1) for line in told().splitlines()), added)
        ours = [line for line in (APPS/"installed.tsv").read_text().splitlines() if "vulkan" not in line]
        (APPS/"installed.tsv").write_text("\n".join([*ours[:-1], f"end\t{len(ours) - 2}", ""]))
        without = self.port()
        self.assertEqual({k: v for k, v in with_it.items() if k not in added and k != "INVOCATION_ID"},
                         {k: v for k, v in without.items() if k != "INVOCATION_ID"})
        self.assertFalse(added.keys() & without.keys())
        self.assertEqual(told(), "")

    def test_vulkan_of_another_app(self):
        listed = (APPS/"installed.tsv").read_text()
        (APPS/"installed.tsv").write_text(listed.replace("use\tvulkan\tvulkan", "use\tclock\tvulkan"))
        self.assertNotIn("LD_LIBRARY_PATH", self.port())

    def test_vulkan_damaged(self):
        subprocess.run(["umount", "/run/bird/apps/vulkan-1"], stderr=subprocess.DEVNULL)
        package = APPS/"vulkan-1.birdapp"
        whole = package.read_bytes()
        try:
            package.write_bytes(whole[:-5])
            self.assertNotIn("LD_LIBRARY_PATH", self.port())
        finally:
            package.write_bytes(whole)

    def test_crash(self):
        self.run_app("clock/fail", 3, "CLOCK STOPPED")
        SAID.unlink()
        self.run_app("clock/segv", 139, "CLOCK STOPPED")

    def test_cannot_start(self):
        self.run_app("clock/other", 1, "CLOCK ISN'T ON THIS CARD")
        self.run_app("radio", 1, "RADIO ISN'T ON THIS CARD")
        self.run_app("part", 1, "PART NEEDS AN ADD-ON")
        self.run_app("model", 1, "MODEL IS NOT COMPLETE")
        files = Path("/storage/bird-data/Bird/app-files/model")
        files.mkdir(parents=True)
        (files/"b.bin").write_text("12")
        self.run_app("model", 1, "MODEL IS NOT COMPLETE")
        (files/"b.bin").write_text("12345")
        SAID.unlink()
        self.run_app("model")
        for bad in ("../x", "clock/../x", "Clock", "", "x" * 60):
            self.run_app(bad, 2)
        package = APPS/"log-1.birdapp"
        whole = package.read_bytes()
        try:
            package.write_bytes(whole[:-5])
            self.run_app("log", 1, "LOG IS DAMAGED")
        finally:
            package.write_bytes(whole)

    def test_leaves_nothing(self):
        """What it put in the background ends with it, as does Wi-Fi."""
        (RUN/"network-request").touch()
        p = self.start("clock/leave")
        self.assertEqual(p.communicate(timeout=3)[1], "")
        self.assertEqual(p.returncode, 0)
        self.assertFalse(Path(f"/proc/{OUT.read_text().strip()}").exists())
        self.assertTrue(until(lambda: "phone off" in Path("/tmp/hooks").read_text()))

    def test_ended(self):
        for word, status in (("stay", 143), ("deaf", 143)):
            with self.subTest(word):
                OUT.unlink(missing_ok=True)
                p = self.start("clock/" + word)
                self.assertTrue(until(lambda: OUT.exists() and OUT.read_text()))
                p.terminate()
                p.communicate(timeout=20)
                self.assertEqual(p.returncode, status)
                self.assertFalse(SAID.exists())

    def test_owner_killed(self):
        p = self.start("clock/stay")
        self.assertTrue(until(lambda: OUT.exists() and OUT.read_text()))
        p.kill()
        process_wait(p, "killed app fixture exit")
        subprocess.run([SCOPE, "recover"], check=True, stdout=subprocess.DEVNULL)

    def test_changed(self):
        self.run_app("clock/change")
        self.assertTrue((RUN/"library-changed").exists())
        self.run_app("clock")
        self.assertFalse((RUN/"library-changed").exists())

    def hooks(self):
        return Path("/tmp/hooks").read_text() if Path("/tmp/hooks").exists() else ""

    def hook(self, *args, expect=0):
        self.assertEqual(subprocess.run([SCOPE, "hook", *args], timeout=20).returncode, expect)

    def test_a_hook_without_a_flag_needs_no_file(self):
        saved = (APPS/"installed.tsv").read_text()
        text = saved.splitlines()
        more = [f"on\tclock\t{event}\t-\tbin/hook" for event in ("ask", "fetch", "after-game")]
        (APPS/"installed.tsv").write_text("\n".join([*text[:-1], *more, f"end\t{len(text) + 1}"]) + "\n")
        try:
            self.hook("ask")
            self.assertEqual(self.hooks(), "hook \n")
            # A new connection runs what fetches, beside the online programs.
            self.hook("online")
            self.assertEqual(self.hooks(), "hook \nhook \n")
            # No other event may do without its file, even if the list says so.
            self.hook("after-game", "x")
            self.assertEqual(self.hooks(), "hook \nhook \n")
        finally:
            (APPS/"installed.tsv").write_text(saved)

    def test_flagged_hooks(self):
        self.hook("start")
        self.hook("online")
        self.assertEqual(self.hooks(), "")
        (HOMES/"clock").mkdir(parents=True)
        (HOMES/"clock/arm").touch()
        self.hook("start")
        self.assertEqual(self.hooks(), "hook \n")
        (HOMES/"clock/sync").touch()
        self.hook("online")
        self.assertEqual(self.hooks(), "hook \nhook \n")
        self.hook("nonsense", expect=2)
        (APPS/"installed.tsv").unlink()
        self.hook("start")
        self.assertEqual(self.hooks(), "hook \nhook \n")

    def mounts(self):
        return {line.split()[4] for line in Path("/proc/self/mountinfo").read_text().splitlines()}

    def mark(self, app, flag):
        (HOMES/app).mkdir(parents=True, exist_ok=True)
        (HOMES/app/flag).touch()

    def test_after_game_not_set_up(self):
        """Without its mark an app's package is not even read, broken or not."""
        subprocess.run(["umount", "/run/bird/apps/log-1"], stderr=subprocess.DEVNULL)
        before = self.mounts()
        package = APPS/"log-1.birdapp"
        old = time.time() - 9 * 86400
        os.utime(package, (old, old))
        read = package.stat().st_atime_ns
        self.hook("after-game", "x")
        self.assertEqual((self.hooks(), self.mounts(), package.stat().st_atime_ns), ("", before, read))
        self.assertFalse((HOMES/"log").exists())
        # A line from before flags, one that lost its program, and one whose package is gone.
        text = (APPS/"installed.tsv").read_text()
        lines = [line for line in text.splitlines()[1:-1] if "after-game" not in line]
        lines += ["on\tlog\tafter-game\tbin/slow", "on\tgone\tafter-game\tauto\tbin/slow",
                  "on\tlog\tafter-game\tauto\t../slow"]
        (APPS/"installed.tsv").write_text("\n".join(["bird-apps 1", *lines, f"end\t{len(lines)}", ""]))
        self.mark("log", "auto")
        self.mark("log", "bin")
        self.mark("gone", "auto")
        self.hook("after-game", "x")
        self.assertEqual((self.hooks(), self.mounts()), ("", before))
        (APPS/"installed.tsv").write_text(text)
        whole = package.read_bytes()
        package.write_bytes(b"x" * len(whole))
        self.hook("after-game", "x")
        self.assertEqual((self.hooks(), self.mounts()), ("", before))
        package.write_bytes(whole)
        self.hook("after-game", "x")
        self.assertEqual((self.hooks(), self.mounts()), ("slow x\n", before))

    def test_after_game_starts_what_stays(self):
        """What such a program starts for later is not in its mounts."""
        self.mark("log", "nest")
        self.mark("clock", "alarm")
        self.hook("after-game", "x")
        self.assertTrue(until(self.waiting))
        self.assertTrue(until(lambda: "waiting" in self.hooks()))
        self.assertIn("/run/bird/apps/clock-1", self.mounts())

    def test_after_game(self):
        self.mark("log", "auto")
        before = self.mounts()
        self.hook("after-game", "gb/Some Game.gb")
        self.assertEqual(self.hooks(), "slow gb/Some Game.gb\n")
        self.assertEqual(self.mounts(), before)
        Path("/tmp/slow").touch()
        p = subprocess.Popen([SCOPE, "hook", "after-game", "x"])
        self.assertTrue(until(lambda: "slow x" in self.hooks()))
        began = time.monotonic()
        self.hook("stop", "after-game")
        self.assertLess(time.monotonic() - began, 1.6)
        self.assertEqual(p.wait(5), 75)     # so its game gets another turn
        self.assertEqual(list(SLICE.glob("bird-hook-*")), [])
        self.assertEqual(self.mounts(), before)
        self.assertNotIn("bin/slow", subprocess.run(["ps", "ax"], capture_output=True, text=True).stdout)

    def test_wifi(self):
        """Lives as long as the connection, whatever is opened meanwhile."""
        self.hook("wifi")
        self.assertFalse(self.waiting("wifi"))
        (HOMES/"clock").mkdir(parents=True)
        (HOMES/"clock/tunnel").touch()
        self.hook("wifi")
        self.assertTrue(until(lambda: "waiting" in self.hooks()))
        self.hook("wifi")
        self.run_app("clock")
        self.assertTrue(self.waiting("wifi"))
        self.assertEqual(self.hooks().count("waiting"), 1)
        self.hook("stop", "wifi")
        self.assertEqual(list(SLICE.glob("bird-hook-*")), [])
        self.hook("wifi")
        self.assertTrue(until(lambda: self.waiting("wifi")))
        self.hook("stop", "app-clock")
        self.assertEqual(list(SLICE.glob("bird-hook-*")), [])

    def waiting(self, event="waiting"):
        path = SLICE/f"bird-hook-{event}-clock.scope/cgroup.events"
        return path.exists() and "populated 1" in path.read_text()

    def test_waiting(self):
        (HOMES/"clock").mkdir(parents=True)
        self.hook("waiting")
        self.assertFalse(self.waiting())
        (HOMES/"clock/alarm").touch()
        self.hook("start")
        self.assertTrue(until(lambda: "waiting" in self.hooks()))
        self.assertTrue(self.waiting())
        self.hook("waiting")  # never two
        # The app takes over, and standby gives it back while it is frozen.
        p = self.start("clock/stay")
        self.assertTrue(until(OUT.exists))
        self.assertFalse(self.waiting())
        subprocess.run([SCOPE, "pause"], check=True)
        self.assertTrue(until(self.waiting))
        self.assertTrue(until(lambda: self.hooks().count("waiting") == 2))  # It is there before it has said so.
        subprocess.run([SCOPE, "resume"], check=True)
        self.assertFalse(self.waiting())
        # Another game leaves it alone.
        p.terminate()
        p.communicate(timeout=20)
        self.assertTrue(until(self.waiting))
        self.assertTrue(until(lambda: self.hooks().count("waiting") == 3))
        self.run_app("log")
        self.assertTrue(self.waiting())
        self.assertEqual(self.hooks().count("waiting"), 3)
        (HOMES/"clock/alarm").unlink()
        self.run_app("clock")
        self.assertFalse(self.waiting())

    # ---- background jobs (bird-jobs.h) ----

    def job(self, name, arg):
        JOBS.mkdir(parents=True, exist_ok=True)
        (JOBS/name).write_text(arg + "\n")

    def jobs(self, delay=0):
        return subprocess.Popen([SCOPE, "jobs", "run", "/tmp/release", str(delay)])

    def done(self, runner):
        self.assertEqual(runner.wait(timeout=20), 0)
        self.assertEqual(list(SLICE.glob("bird-hook-jobs.scope")), [])
        self.assertTrue(self.free())

    def free(self):
        """Nothing holds the screen's lock."""
        path = RUN/"stay-awake-jobs"
        if not path.exists():
            return True
        with open(path) as f:
            try:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return False
        return True

    def says(self):
        return [line.split("\t") for line in (RUN/"jobs").read_text().splitlines()]

    def heard(self):
        return Path("/tmp/hooks").read_text() if Path("/tmp/hooks").exists() else ""

    def test_job_done(self):
        self.job("update", "v2")
        self.done(self.jobs())
        self.assertFalse((JOBS/"update").exists())
        self.assertEqual(self.says(), [["update", "ready", "100"]])
        self.assertIn("phone online\nfetch v2\n", self.heard())
        self.assertEqual(Path("/tmp/keeper").read_text().strip(), "/sys/fs/cgroup/system.slice/bird-wifi.scope")
        self.assertEqual(Path("/tmp/battery/uevent").read_text(), "change")
        self.assertEqual((RUN/"menu-notice").read_text(), "notice 3000 download-finished\n")

    def test_the_menu_hears_of_a_job_at_once(self):
        """Before the runner's wait: the row is there as soon as the menu is."""
        self.job("update", "v2")
        runner = self.jobs(delay=2)
        self.assertTrue(until(lambda: (RUN/"jobs").exists(), 1.5))
        self.assertEqual(self.says(), [["update", "queued", "0"]])
        self.done(runner)

    def test_no_jobs(self):
        self.done(self.jobs())
        JOBS.mkdir(parents=True)
        (JOBS/"update.tmp.12").write_text("x\n")
        (JOBS/"store").write_text("x\n")
        self.done(self.jobs())
        self.assertEqual(self.heard(), "")

    def test_one_bad_job_does_not_hold_the_rest(self):
        for arg, state in (("broken", "queued"), ("later", "waiting")):
            with self.subTest(arg):
                Path("/tmp/hooks").unlink(missing_ok=True)
                self.job("update", arg)
                self.job("app-worker", "x")
                self.done(self.jobs())
                self.assertEqual(self.heard().count("fetch"), 1)
                self.assertIn("job x /storage/.config/bird-apps/worker", self.heard())
                self.assertIn(["update", state], [line[:2] for line in self.says()])
                self.assertFalse((JOBS/"app-worker").exists())

    def test_no_notice_without_a_download(self):
        for arg in ("later", "broken", "notnow"):
            self.job("update", arg)
            self.done(self.jobs())
        self.assertFalse((RUN/"menu-notice").exists())

    def test_three_failures_then_no_more(self):
        self.job("update", "broken")
        for count in (1, 2, 3):
            self.done(self.jobs())
            self.assertEqual((JOBS/"update").read_text(), f"broken\n{count} 0 0\n")
        self.assertEqual(self.says()[0][1], "failed")
        Path("/tmp/hooks").unlink()
        self.done(self.jobs())
        self.assertEqual(self.heard(), "")  # not even Wi-Fi

    def test_no_network(self):
        self.job("update", "v2")
        Path("/tmp/no-network").touch()
        self.done(self.jobs())
        self.assertEqual(self.says(), [["update", "waiting", "0"]])
        self.assertNotIn("fetch", self.heard())

    def test_an_update_to_finish_first_is_no_failed_try(self):
        self.job("update", "notnow")
        self.done(self.jobs())
        self.assertEqual((JOBS/"update").read_text(), "notnow\n0 0 0\n")
        self.assertEqual(self.says()[0][1], "waiting")
        Path("/tmp/hooks").unlink()
        (RUN/"update-waits").touch()  # As the job leaves it: nothing until Updates was opened.
        self.addCleanup((RUN/"update-waits").unlink, missing_ok=True)
        self.done(self.jobs())
        self.assertEqual(self.heard(), "")  # not even Wi-Fi

    def test_silent_job_is_ended(self):
        self.job("update", "silent")
        self.done(self.jobs())
        self.assertEqual(self.says()[0][1], "waiting")
        self.assertIn("silent\n0 0 0\n", (JOBS/"update").read_text())  # it had moved

    def test_low_battery(self):
        self.job("update", "v2")
        Path("/tmp/battery/capacity").write_text("14\n")
        Path("/tmp/battery/status").write_text("Discharging\n")
        self.done(self.jobs())
        self.assertEqual(self.says()[0][1], "battery")
        self.assertEqual(self.heard(), "")
        Path("/tmp/battery/status").write_text("Charging\n")
        self.done(self.jobs())
        self.assertFalse((JOBS/"update").exists())

    def test_killed_at_every_step(self):
        """What a game start does: one write, at any moment. Nothing stays held,
        nothing is counted against the job, and the next run finishes it."""
        def waits():
            return self.free() is False
        for step, ready in (("delay", lambda: list(SLICE.glob("bird-hook-jobs.scope"))),
                            ("connecting", lambda: "phone online" in self.heard()),
                            ("running", lambda: "fetch" in self.heard() and waits())):
            with self.subTest(step):
                Path("/tmp/hooks").unlink(missing_ok=True)
                Path("/tmp/slow").touch()
                if step == "connecting":
                    Path("/tmp/slow-network").touch()
                self.job("update", "v2")
                may = RUN/"jobs-may"  # As the supervisor's jobs_stop: the file, then the group.
                self.addCleanup(may.unlink, missing_ok=True)
                may.write_text("1\n")
                runner = self.jobs(30 if step == "delay" else 0)
                self.assertTrue(until(ready))
                may.write_text("")
                group = SLICE/"bird-hook-jobs.scope"
                try:
                    (group/"cgroup.kill").write_text("1")
                except OSError:
                    pass  # It saw the empty file first and is gone. The supervisor doesn't mind either.
                self.done(runner)
                self.assertRegex((JOBS/"update").read_text(), r"^v2\n(0 0 0\n)?$")
                self.assertEqual([p.name for p in JOBS.iterdir()], ["update"])
                Path("/tmp/slow").unlink()
                Path("/tmp/slow-network").unlink(missing_ok=True)
                may.write_text("1\n")
                self.done(self.jobs())
                self.assertFalse((JOBS/"update").exists())

    def test_a_game_right_behind_the_menu(self):
        """The supervisor's jobs_stop (first the file, then the group) at any
        moment of a runner that is only just starting: no job goes on."""
        may = RUN/"jobs-may"
        self.addCleanup(may.unlink, missing_ok=True)
        for step in range(40):
            self.job("update", "v2")
            may.write_text("1\n")
            runner = self.jobs(1)
            time.sleep(step/4000)
            may.write_text("")
            try:
                (SLICE/"bird-hook-jobs.scope/cgroup.kill").write_text("1")
            except OSError:
                pass
            self.assertEqual(runner.wait(timeout=20), 0)
            self.assertNotIn("fetch", self.heard())
            self.assertTrue((JOBS/"update").exists())
        may.write_text("1\n")
        self.done(self.jobs())
        self.assertFalse((JOBS/"update").exists())

    def test_a_page_of_the_menu_has_it_rest(self):
        """The Wi-Fi and Multiplayer pages: "rest" as they open, "again" as they are left."""
        may, rest = RUN/"jobs-may", RUN/"jobs-rest"
        for path in (may, rest):
            self.addCleanup(path.unlink, missing_ok=True)
        ask = lambda what: subprocess.run([SCOPE, "jobs", what], timeout=30).returncode
        menu = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.addCleanup(menu.close)
        menu.bind("\0bird-menu-level")
        # Nothing to rest, and nothing to go on with.
        self.assertEqual((ask("rest"), ask("again"), may.exists(), rest.exists()), (0, 0, False, False))
        Path("/tmp/slow").touch()
        self.job("update", "v2")
        may.write_text("/tmp/release\n")
        runner = self.jobs()
        self.assertTrue(until(lambda: "fetch" in self.heard()))
        self.assertEqual((ask("rest"), may.read_text(), rest.read_text()), (0, "", "/tmp/release\n"))
        self.done(runner)
        self.assertTrue((JOBS/"update").exists())
        Path("/tmp/slow").unlink()
        self.assertEqual((ask("again"), may.read_text(), rest.exists()), (0, "/tmp/release\n", False))
        self.assertFalse((JOBS/"update").exists())
        # The supervisor's jobs_stop before a game empties both: nothing goes on.
        self.job("update", "v2")
        may.write_text("/tmp/release\n")
        self.assertEqual(ask("rest"), 0)
        rest.write_text("")
        self.assertEqual((ask("again"), may.read_text(), (JOBS/"update").exists()), (0, "", True))
        # Its jobs_stop came between the two files of "rest", and the release is still there.
        # The menu has gone by then, so nothing goes on either.
        menu.close()
        may.write_text("")
        rest.write_text("/tmp/release\n")
        self.assertEqual((ask("again"), may.read_text(), (JOBS/"update").exists()), (0, "", True))
        # A game that came in between keeps it from going on by a second page.
        may.write_text("")
        rest.write_text("/tmp/release\n")
        self.job("update", "v2")
        self.assertEqual((ask("rest"), ask("again"), may.read_text(), (JOBS/"update").exists()), (0, 0, "", True))

    def test_second_runner_leaves_the_first(self):
        Path("/tmp/slow").touch()
        self.job("update", "v2")
        first = self.jobs()
        self.assertTrue(until(lambda: "fetch" in self.heard()))
        self.assertEqual(self.jobs().wait(timeout=10), 0)
        self.job("app-worker", "later")  # found when the first one is through
        Path("/tmp/slow").unlink()
        self.done(first)
        self.assertEqual(list(JOBS.iterdir()), [])

    def test_cancel(self):
        Path("/tmp/slow").touch()
        self.job("update", "broken")
        runner = self.jobs()
        self.assertTrue(until(lambda: "fetch" in self.heard()))
        (JOBS/"update").unlink()
        Path("/tmp/slow").unlink()
        self.done(runner)
        self.assertEqual(list(JOBS.iterdir()), [])
        self.assertEqual(self.says(), [])

    def test_opening_the_app_stops_its_job(self):
        Path("/tmp/slow").touch()
        self.job("app-worker", "x")
        runner = self.jobs()
        self.assertTrue(until(lambda: "job x" in self.heard()))
        self.run_app("worker")
        self.done(runner)
        self.assertTrue((JOBS/"app-worker").exists())


if __name__ == "__main__":
    unittest.main()
