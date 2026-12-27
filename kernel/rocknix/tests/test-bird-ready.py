#!/usr/bin/env python3
"""bird-ready against the scripts it stands in for: same card, same result.

The scripts run on an empty made-up card, with every absolute path moved into
it. bird-ready must then find nothing to do, write the same values to the same
controls and publish the same contracts. Any single difference must hand over."""
import ctypes
import hashlib
import itertools
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCRIPTS = REPO/"kernel/rocknix/stock-root"
CC = os.environ.get("CC") or shutil.which("clang") or shutil.which("cc")
FIRST = ("bird-storage-policy.sh", "bird-fixed-platform.sh", "090-ui_service", "bird-fixed-gpu-overclock.sh", "bird-fixed-controller.sh",
         "bird-fixed-setup.sh", "bird-fixed-logging.sh")
SECOND = (("bird-fixed-performance.sh", "prepare"), ("bird-restore-suspend-policy.sh",), ("bird-fixed-pico8.sh",),
          ("bird-fixed-rumble.sh",), ("bird-fixed-turbo.sh",), ("bird-fixed-sway.sh",), ("999-export",),
          ("bird-fixed-performance.sh", "governor"))
SETTINGS = "\n".join(("audio.volume=30", "clouddrive.mounted=0", "enable.turbo-mode=1", "rumble.enabled=0",
                      "system.gpuperf=performance", "system.hostname=H700", "system.suspend.enable=1",
                      "system.suspend.enable_timed_shutdown=1", "system.suspend.park_cores=0", "system.suspendmode=off")) + "\n"
CPU = "sys/devices/system/cpu/"
GPU = "sys/devices/platform/soc/1800000.gpu/"
CONTROLS = {CPU+"cpufreq/policy0/scaling_governor": "x", CPU+"cpufreq/boost": "x",
            CPU+"cpu1/online": "1", CPU+"cpu2/online": "1", CPU+"cpu3/online": "1",
            GPU+"power/control": "auto", GPU+"devfreq/1800000.gpu/max_freq": "x",
            GPU+"devfreq/1800000.gpu/governor": "x",
            "sys/devices/platform/rocknix-singleadc-joypad/rumble_enable": "x"}
CONFIG = "storage/.config/"
SYSTEM_CFG = CONFIG+"system/configs/system.cfg"


if sys.platform != "linux":
    print("SKIP: the readiness program needs Linux kernel headers")
    sys.exit(77)


class Ready(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = Path(tempfile.mkdtemp()).resolve()
        cls.tool = cls.top/"bird-ready"
        flags = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
        subprocess.run([CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-g", *flags,
                        "-DBIRD_READY_TEST", "-o", cls.tool, REPO/"tools/system/bird-ready.c"], check=True)
        cls.two = cls.top/"bird-ready-two"      # two processes at the lists
        subprocess.run([CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-g", *flags, "-DBIRD_READERS=2",
                        "-DBIRD_READY_TEST", "-o", cls.two, REPO/"tools/system/bird-ready.c"], check=True)
        # Probe an independent clean binary, never the tested startup helper.
        # Keep ASan/UBSan and every assertion even when leak checks cannot run.
        control = cls.top/"sanitizer-control"
        subprocess.run([CC, *flags, "-x", "c", "-", "-o", control],
                       input="int main(void) { return 0; }\n", text=True, check=True)
        cls.sanitizer_env = dict(os.environ)
        cls.leak_unavailable = False
        probe = subprocess.run([control], env=cls.sanitizer_env, capture_output=True, text=True)
        if probe.returncode:
            if (probe.returncode == 1
                    and "LeakSanitizer has encountered a fatal error" in probe.stderr
                    and "LeakSanitizer does not work under ptrace" in probe.stderr
                    and "ERROR: AddressSanitizer" not in probe.stderr
                    and "runtime error:" not in probe.stderr):
                cls.leak_unavailable = True
                cls.sanitizer_env["ASAN_OPTIONS"] = (
                    cls.sanitizer_env.get("ASAN_OPTIONS", "") + ":detect_leaks=0").lstrip(":")
            else:
                sys.stderr.write(probe.stderr)
                probe.check_returncode()
        cls.made = cls.top/"made"
        cls.make(cls.made)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.top)

    @classmethod
    def make(cls, root):
        """A card as the scripts leave it on its first start."""
        def put(name, text, mode=0o644):
            path = root/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            path.chmod(mode)
        def moved(text):
            return re.sub(r"(?<![\w./}])/(storage|run|sys|flash|etc|var|tmp|proc|usr/bin/busybox)(?=[/\s\"'};)]|$)",
                          lambda m: f"{root}/{m[1]}", text)
        for name, value in CONTROLS.items():
            put(name, value+"\n")
        put("proc/uptime", "1.50 2.00\n")
        put("etc/profile.d/999-export", "export X\n")
        put("etc/profile.d/001-functions", f"J_CONF={root}/{SYSTEM_CFG}\nget_setting() {{ sed -n \"s/^$1=//p\" "
            "\"$J_CONF\"; }\n")
        put("usr/bin/busybox", '#!/bin/sh\nexec "$@"\n', 0o755)
        put("chksysconfig", "#!/bin/sh\nexit 0\n", 0o755)
        put(SYSTEM_CFG, SETTINGS)
        put(CONFIG+"retroarch/retroarch.cfg", "a\n")
        put(CONFIG+"retroarch/retroarch-core-options.cfg", "a\n")
        for folder in ("run/bird", "var/log", "var/run", "tmp", "storage/bird-data/Bird/log", CONFIG+"sleep.conf.d"):
            (root/folder).mkdir(parents=True, exist_ok=True)
        for source in SCRIPTS.iterdir():
            if source.name.startswith(("bird-fixed-", "bird-restore", "bird-controller-profile")) or \
                    source.name in ("090-ui_service", "999-export", "bird-storage-policy.sh"):
                # The constants name real device paths and must stay as they are.
                text = source.read_text()
                kept = re.split(r"('[^'\n]*(?:/sys/|/dev/)[^'\n]*')", text)
                put("flash/bird/"+source.name, "".join(p if i % 2 else moved(p) for i, p in enumerate(kept)), 0o755)
        put("flash/bird/bird-controller-profile", 'DEVICE_BTN_SOUTH="0"\n')
        put("flash/bird/bird-sleep.conf", "[Sleep]\nAllowSuspend=no\n")
        put("flash/bird/bird-suspend-policy.generated.sh", (SCRIPTS/"bird-suspend-policy.generated.sh").read_text())
        put("suspendmode", "#!/bin/sh\nexit 1\n", 0o755)
        env = {**os.environ, "BIRD_CHKSYSCONFIG": str(root/"chksysconfig"),
               "BIRD_SUSPENDMODE_PROGRAM": str(root/"suspendmode")}
        for name, *args in [(n,) for n in FIRST] + list(SECOND):
            done = subprocess.run(["bash", root/"flash/bird"/name, *args], env=env, capture_output=True, text=True)
            if done.returncode:
                raise AssertionError(f"{name}: {done.stdout}{done.stderr}")
        put("run/bird/profiles-prepared", "bird-fixed-autostart-v2\n")

    def setUp(self):
        self.root = self.top/"card"
        shutil.copytree(self.made, self.root, symlinks=True)
        # Links the scripts made point into the made-up card. On a unit they are the plain names.
        for name in (CONFIG+"profile.d/999-export", CONFIG+"retroarch/logs", "storage/cache/.cores"):
            link = self.root/name
            target = "/"+str(Path(os.readlink(link)).relative_to(self.made))
            link.unlink()
            link.symlink_to(target)

    def tearDown(self):
        shutil.rmtree(self.root)

    def run_tool(self, *how):
        return subprocess.run([self.tool, *how], env={**self.sanitizer_env, "BIRD_ROOT": str(self.root)},
                              capture_output=True, text=True, timeout=20)

    def controls(self, root):
        return {name: (root/name).read_text() for name in CONTROLS}

    def test_same_result_as_the_scripts(self):
        self.same_result("prepare", "finish")

    def test_both_halves_in_one_go(self):
        self.same_result("start")
        # The apps' contract comes last, after everything a game reads or holds.
        steps = re.findall(r"^bird-ready (\w+) ", (self.root/"var/log/boot.log").read_text(), re.M)
        self.assertEqual(steps, ["files", "gpu", "prepare", "speed", "controls", "volume", "finish"])

    def same_result(self, *halves):
        want = self.controls(self.made)
        for name, value in CONTROLS.items():
            (self.root/name).write_text(value+"\n")
        before = {p.relative_to(self.root): p.read_bytes() for p in (self.root/"storage").rglob("*") if p.is_file()}
        (self.root/"run/bird/application-contract-ready").unlink()
        words = self.root/"sys/devices/platform/soc/7000000.rtc/nvmem0/nvmem"    # the loader's count
        words.parent.mkdir(parents=True, exist_ok=True)
        words.write_bytes(b"-" * 24 + b"\1FSBkeep")
        for half in halves:
            done = self.run_tool(half)
            self.assertEqual(done.returncode, 0, done.stderr + (self.root/"var/log/boot.log").read_text())
        self.assertEqual(self.controls(self.root), want)
        self.assertEqual((self.root/"run/bird/application-contract-ready").read_text(),
                         (self.made/"run/bird/application-contract-ready").read_text())
        self.assertEqual((self.root/"run/bird/profile-contract-ready").read_text(),
                         "contract_revision=bird-profiles-v1\npublished_uptime=1.50\n")
        self.assertFalse((self.root/"run/bird/profiles-prepared").exists())
        self.assertEqual(words.read_bytes(), b"-" * 24 + b"\0\0\0\0keep")
        self.assertEqual(before, {p.relative_to(self.root): p.read_bytes()
                                  for p in (self.root/"storage").rglob("*") if p.is_file()})
        for _ in range(100):
            if not (self.root/"run/bird/boot-volume-pending").exists():
                break
            time.sleep(.02)
        else:
            self.fail("the volume worker kept its lock file")

    def handed_over(self, half):
        for name in ("profile-contract-ready", "application-contract-ready"):
            (self.root/"run/bird"/name).unlink(missing_ok=True)
        done = self.run_tool(half)
        self.assertEqual(done.returncode, 42, done.stderr)
        # Nothing published, and the scripts start from the beginning.
        self.assertFalse((self.root/"run/bird/profiles-prepared").exists())
        self.assertFalse((self.root/"run/bird/profile-contract-ready").exists())
        self.assertFalse((self.root/"run/bird/application-contract-ready").exists())

    def test_any_changed_file_goes_to_the_scripts(self):
        files = sorted(p for p in (self.root/CONFIG/"profile.d").iterdir() if not p.is_symlink())
        files += [self.root/CONFIG/"sway/config", self.root/CONFIG/"sleep.conf.d/sleep.conf"]
        self.assertEqual(len(files), 13)
        for path in files:
            text = path.read_text()
            for bad in (text+"\n", text[:-1], text.replace("e", "f", 1) + "x", None):
                with self.subTest(path=path.name, bad=bad):
                    path.unlink() if bad is None else path.write_text(bad)
                    for half in ("prepare", "finish", "start"):
                        (self.root/"run/bird/profiles-prepared").write_text("bird-fixed-autostart-v2\n")
                        self.handed_over(half)
                    path.write_text(text)

    def test_scripts_between_the_halves(self):
        """In one go, a difference runs the scripts' first half and then goes on here."""
        shutil.copytree(self.root/CONFIG, self.top/"good", symlinks=True)
        self.addCleanup(shutil.rmtree, self.top/"good")
        config = self.root/CONFIG
        stub = self.root/"flash/bird/bird-autostart"
        repair = f'rm -rf "{config}" && cp -a "{self.top}/good" "{config}"\n'
        done = f'echo bird-fixed-autostart-v2 >"{self.root}/run/bird/profiles-prepared"\n'
        for body, code in ((repair + done, 0), (done, 42), (repair, 42), ("exit 1\n", 42)):
            with self.subTest(body=body):
                (config/"profile.d/020-fan_control").write_text("an older build's\n")
                (self.root/"run/bird/application-contract-ready").unlink(missing_ok=True)
                stub.write_text('#!/bin/sh\n[ "$*" = --prepare ] || exit 9\n' + body)
                stub.chmod(0o755)
                result = self.run_tool("start")
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual((self.root/"run/bird/application-contract-ready").exists(), code == 0)
        stub.unlink()

    def test_settings_the_scripts_would_change_go_to_them(self):
        cases = (SETTINGS.replace("suspendmode=off", "suspendmode=mem"), SETTINGS + "system.suspendmode=off\n",
                 *(SETTINGS.replace(line+"\n", new) for line in SETTINGS.splitlines() if ".suspend." in line
                   for new in ("", line[:-1]+"2\n", line+"\n"+line+"\n")),
                 SETTINGS.replace("audio.volume=30\n", ""), SETTINGS.replace("=30", "="), SETTINGS.replace("=30", "=3x"),
                 "a=1\n"+SETTINGS+"system.audio.volume=5\n", "z=1\n"+SETTINGS, "\n"+SETTINGS, "# x\n"+SETTINGS,
                 SETTINGS[:-1], "", SETTINGS.replace("mounted=0", "mounted=1"), SETTINGS.replace("hostname", "hostnam"),
                 SETTINGS.replace("H700", "H\0"), SETTINGS.replace("H700", "Hé"))
        for text in cases:
            with self.subTest(text=text):
                (self.root/SYSTEM_CFG).write_text(text)
                self.handed_over("prepare")
                self.handed_over("start")

    def test_warm_only_reads(self):
        """Nothing changes and nothing is judged, also on a card that needs a repair."""
        def state():
            return {p.relative_to(self.root): os.readlink(p) if p.is_symlink() else p.read_bytes() if p.is_file() else None
                    for p in self.root.rglob("*")}
        for damage in (None, "retroarch/retroarch.cfg", "profile.d/090-ui_service", "system/configs/system.cfg"):
            with self.subTest(missing=damage):
                if damage:
                    (self.root/CONFIG/damage).unlink(missing_ok=True)
                before = state()
                self.assertEqual(self.run_tool("warm").returncode, 0)
                self.assertEqual(state(), before)

    def opens(self, way):
        """The files it opens or tries to, in this order."""
        trace = self.root/"trace"
        subprocess.run(["strace", "-f", "-o", trace, "-e", "trace=openat", self.tool, way],
                       env={**self.sanitizer_env, "BIRD_ROOT": str(self.root), "ASAN_OPTIONS": "detect_leaks=0"}, check=True, timeout=60)
        return re.findall(r'openat\(AT_FDCWD, "([^"]+)"', trace.read_text())

    def opened(self, way):
        """Those that are there, each once."""
        return list(dict.fromkeys(x for x in self.opens(way) if Path(x).exists()))

    @unittest.skipUnless(sys.platform == "linux", "Linux page cache")
    def test_two_readers(self):
        self.tool = self.two
        self.test_first_and_last_game_in_memory()

    def test_two_readers_share(self):
        """Each block is read once, by whichever process is free, and each process keeps the list's order. Without a
        second one nothing is left out."""
        if not shutil.which("strace"):
            self.skipTest("needs strace")
        names = []
        for n in range(6):
            file = self.root/f"usr/lib/file{n}"
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b"x"*((n + 3 << 17) - 5))
            names.append(file)
        (self.root/"usr/lib/bird").mkdir()
        (self.root/"usr/lib/bird/first-game").write_text("".join(f"/usr/lib/{f.name}{' 0-1 3-9' if f.name == 'file4' else ''}\n" for f in names))
        wanted = [(str(f), k << 17) for n, f in enumerate(names) for k in range(n + 3) if n != 4 or k != 2]

        def reads(*more):
            traces = Path(tempfile.mkdtemp(dir=self.root))      # a file for each process, or their lines are cut in two
            subprocess.run(["strace", "-ff", "-y", "-o", traces/"trace", "-e", "trace=pread64,clone,clone3,fork,vfork", *more, self.two, "unpack"],
                           env={"BIRD_ROOT": str(self.root), "ASAN_OPTIONS": "detect_leaks=0"}, check=True, timeout=60)
            return [(trace.name, name, int(at)) for trace in traces.iterdir() for name, at in
                    re.findall(r'^pread64\(\d+<([^>]*/usr/lib/file\d)>.*?, 1, (\d+)', trace.read_text(), re.M)]

        both = reads("-e", "inject=pread64:delay_enter=10000")     # as slow as a card, or one is done before the other begins
        self.assertEqual(sorted((name, at) for _, name, at in both), sorted(wanted))
        self.assertEqual(len({who for who, _, _ in both}), 2)
        for one in {who for who, _, _ in both}:
            order = [wanted.index((name, at)) for who, name, at in both if who == one]
            self.assertEqual(order, sorted(order))
        # A chosen game's own files come first, shared in the same way.
        own = [self.root/f"usr/lib/file{n}" for n in (7, 8)]
        for file in own:
            file.write_bytes(b"x"*(5 << 17))
        with (self.root/"usr/lib/bird/first-game").open("a") as f:
            f.write("PSP /usr/lib/file7\nPSP /usr/lib/file8\n")
        request = self.root/"run/bird/bird-launch-request"
        request.parent.mkdir(parents=True, exist_ok=True)
        request.write_text("1\nppsspp\nA game\n/storage/roms/PSP/A game.iso\n")
        shared, wanted = wanted, [(str(f), k << 17) for f in own for k in range(5)] + wanted
        both = reads("-e", "inject=pread64:delay_enter=10000")
        self.assertEqual(sorted((name, at) for _, name, at in both), sorted(wanted))
        for one in {who for who, _, _ in both}:
            order = [wanted.index((name, at)) for who, name, at in both if who == one]
            self.assertEqual(order, sorted(order))
            self.assertLess(order[0], 10)
        request.unlink()
        wanted = shared
        # No second process: the first one does all of it.
        for call in ("clone", "clone3"):
            alone = reads("-e", f"inject={call}:error=EAGAIN")
            self.assertEqual(sorted((name, at) for _, name, at in alone), sorted(wanted))

    def test_first_and_last_game_in_memory(self):
        """Every 128 KiB of the listed files, then the last game and its core. A bad list does no harm."""
        libc = ctypes.CDLL(None, use_errno=True)
        libc.mmap.restype = ctypes.c_void_p
        libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, *[ctypes.c_int]*3, ctypes.c_long]
        libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p]
        page = os.sysconf("SC_PAGESIZE")

        def blocks(file):
            size = file.stat().st_size
            seen = ctypes.create_string_buffer(size // page + 1)
            with file.open("rb") as f:
                at = libc.mmap(None, size, 1, 1, f.fileno(), 0)
                self.assertEqual(libc.mincore(at, size, seen), 0)
                libc.munmap(ctypes.c_void_p(at), ctypes.c_size_t(size))
            return [seen.raw[k // page] & 1 for k in range(0, size, 128 << 10)]

        def cool(file):
            with file.open("rb") as f:
                os.fsync(f.fileno())
                os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)

        # This assertion needs a real cold-to-warm page-cache transition.
        # Probe it independently of bird-ready, not by observing its result.
        cache_control = self.root/"cache-control"
        cache_control.write_bytes(os.urandom(256 << 10))
        cool(cache_control)
        if any(blocks(cache_control)):
            self.skipTest("host cannot evict independent page-cache control")
        with cache_control.open("rb") as f:
            self.assertEqual(len(os.pread(f.fileno(), 1, 0)), 1)
        if not blocks(cache_control)[0]:
            self.skipTest("host cannot observe independent page-cache read")

        def made(name, size):
            file = self.root/name
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("wb") as f:
                # Materialize the sampled tail of the small test file:
                # reading a hole need not add an actual page to the cache.
                f.write(os.urandom(min(size, (1 << 20) + 5)))
                f.truncate(size)
            cool(file)
            return file

        one, two = made("usr/lib/one", (1 << 20) + 5), made("usr/lib/two", 3 << 17)
        core, other = made("usr/lib/libretro/a_libretro.so", 1 << 20), made("usr/lib/libretro/b_libretro.so", 1 << 20)
        game = made("storage/roms/GB/Sub (E)/A game.gb", 1 << 20)
        kiosk, psp = made("usr/bin/bird-kiosk", 3 << 17), made("usr/bin/ppsspp", 1 << 20)
        color, disc = made("storage/roms/GBC/A game.gbc", 1 << 20), made("storage/roms/GB/Disc.gb", (32 << 20) + 1)
        whole = made("storage/roms/N64/Big.z64", (32 << 20) + 1)    # a core reads all of it at once
        files = [one, two, core, other, game, color, disc, kiosk, psp, whole]
        cold = not any(any(blocks(file)) for file in files)
        order, recent = self.root/"usr/lib/bird/first-game", self.root/"storage/bird-data/Bird/state/recent.txt"

        def check(way, *loaded):
            for file in files:
                cool(file)
            self.assertEqual(self.run_tool(way).returncode, 0)
            for file in files:
                if file in loaded:
                    self.assertTrue(all(blocks(file)), (way, file))
                elif cold:
                    self.assertFalse(any(blocks(file)), (way, file))

        check("unpack")     # no list
        order.parent.mkdir()
        order.write_text("# /usr/lib/libretro/b_libretro.so\n\n/usr/lib/missing\nusr/lib/libretro/b_libretro.so\n/usr/lib\n"
                         "/usr/lib/one\n/usr/lib/two\n"
                         "GBC /usr/lib/libretro/b_libretro.so\nGB /usr/lib/libretro/a_libretro.so")
        check("unpack", one, two)
        for parts, wanted in (("0", {0}), ("0-2 5 7-8", {0, 1, 2, 5, 7, 8}), ("8", {8}), ("3-99", set(range(3, 9))),
                              ("9 1", {1}), ("", {0}), ("x 1", {0}), ("2-1 4", {4})):
            with self.subTest(parts):
                cool(one)
                order.write_text(f"/usr/lib/one {parts}\n")
                self.assertEqual(self.run_tool("unpack").returncode, 0)
                self.assertEqual({k for k, there in enumerate(blocks(one)) if there}, wanted)
        order.write_text("/usr/lib/one\n/usr/lib/two\nGBC /usr/lib/libretro/b_libretro.so\nGB /usr/lib/libretro/a_libretro.so")
        # Our own player's files too, once it is on (apps/player).
        with order.open("a") as f:
            f.write("\nsmall /usr/bin/bird-kiosk\n")
        check("unpack", one, two)
        # A file on the card, like the person's DraStic, is read in full: one byte of
        # each 128 KiB would leave most of its pages out (read-ahead off here).
        card = made("storage/bird-data/DraStic/drastic", 3 << 17)
        cool(card)
        kept = order.read_text()
        order.write_text("kiosk /storage/bird-data/DraStic/drastic\n")
        recent.parent.mkdir(parents=True, exist_ok=True)
        recent.unlink(missing_ok=True)
        self.assertEqual(self.run_tool("last").returncode, 0)
        with card.open("rb") as f:
            size = card.stat().st_size
            seen = ctypes.create_string_buffer(size // page + 1)
            at = libc.mmap(None, size, 1, 1, f.fileno(), 0)
            libc.mincore(at, size, seen)
            libc.munmap(ctypes.c_void_p(at), ctypes.c_size_t(size))
        self.assertTrue(all(byte & 1 for byte in seen.raw[:size // page]))
        order.write_text(kept)
        small = self.root/"storage/bird-data/Bird/dev/small-player"
        small.parent.mkdir(parents=True, exist_ok=True)
        small.write_text("")
        check("unpack", one, two, kiosk)
        small.unlink()
        recent.unlink(missing_ok=True)
        check("last")       # nothing played yet
        with order.open("a") as f:
            f.write("\nkiosk /usr/bin/bird-kiosk\nPSP /usr/bin/ppsspp 0-3 4-7\nkiosk\nkiosk \nkiosks /usr/lib/one\n"
                    "GB " + "/x"*300 + "\nGB /usr/lib/missing 1\nPSP /usr/bin/ppsspp 7")
        check("last", kiosk)
        recent.parent.mkdir(parents=True, exist_ok=True)
        for text, loaded in (
                ("", []), ("\n\napp:clock\n", []), ("/storage/roms/", []), ("/storage/roms//x\n", []),
                ("/storage/roms/GBC/A game.gbc\n\n/storage/roms/GB/Sub (E)/A game.gb\n\napp:clock\n", [core, game]),
                ("/storage/roms/GB/Sub (E)/A game.gb\n\n/storage/roms/GBC/A game.gbc", [other, color]),
                ("/storage/roms/GB/Gone.gb\n", [core]), ("/storage/roms/GB/Disc.gb\n", [core]),
                ("/storage/roms/N64/Big.z64\n", []),
                ("/storage/roms/PSP/Gone.iso\n", [psp]),
                ("/storage/roms/G/x\n", []), ("/storage/roms/GB\n", [core]),
                ("/storage/roms/GBC/A game.gbc\n\n" + "/storage/roms/GB/Sub (E)/A game.gb\n\n"*4000, [core, game]),
                ("/storage/roms/GB/Sub (E)/A game.gb\n\n" + "app:clock\n\n"*4000, [])):
            with self.subTest(text):
                recent.write_text(text)
                check("last", kiosk, *loaded)
        # What a program needs later comes after all that its start needs, the kiosk among it.
        film = made("usr/lib/film", 3 << 17)
        files.append(film)
        kept = order.read_text()
        order.write_text(kept + "\nPSP+ /usr/lib/film\n")
        iso = made("storage/roms/PSP/A game.iso", 1 << 20)
        for played, wanted in (("PSP/A game.iso", [psp, kiosk, iso, film]), ("GB/Sub (E)/A game.gb", [core, game, kiosk])):
            recent.write_text(f"/storage/roms/{played}\n")
            check("last", *wanted)
            if shutil.which("strace"):
                self.assertEqual([x for x in self.opened("last") if Path(x) in wanted], [str(x) for x in wanted])
        order.write_text(kept)
        files.remove(film)
        # A game that starts needs the card for itself, unless it is this one. What every game shares goes on.
        lease = self.root/"run/bird/content-runner-1-2.state"
        lease.parent.mkdir(parents=True, exist_ok=True)
        ours, film = "/storage/roms/GB/Sub (E)/A game.gb\n", "/storage/media/WATCH/A film.mkv\n"
        for name, text, loaded in (("content-runner-1-2.state", ours, [core, game]),
                                   ("content-runner-1-2.state", ours + "\n" + film, []),
                                   ("content-runner.state", ours + "\n" + film, [core, game, kiosk]),
                                   ("content-runner-1-2.tmp", ours, [core, game, kiosk])):
            with self.subTest(name=name, text=text):
                recent.write_text(text)
                lease = lease.with_name(name)
                lease.write_text("")
                check("last", *loaded)
                lease.unlink()
        # One that is chosen already has its own files read too: RetroArch's games after what they
        # share, the others before it. The menu's request says which, and is gone once the game runs.
        request = self.root/"run/bird/bird-launch-request"
        lease = lease.with_name("content-runner-1-2.state")
        recent.write_text(film)
        for text, loaded in (
                ("2\nmgba\nA game\n" + ours, [one, two, core, game]), ("1\nppsspp\nA game\n/storage/roms/PSP/A game.iso\n", [psp, kiosk, iso, one, two]),
                ("1\nppsspp\nA game\n/storage/roms/PSP/A game.iso", [one, two]), ("2\nmgba\n", [one, two]), ("", [one, two]),
                ("6\nmpv\nA film\n" + film, [one, two]), ("app:clock\n", [one, two]), ("2\nx\nx\n/storage/roms/\n", [one, two]),
                ("2\nx\nx\n/storage/roms/GB/Disc.gb\n", [one, two, core])):
            for way in ("request", "running"):
                if way == "running" and not text.endswith("\n"):
                    continue
                with self.subTest(way=way, text=text):
                    if way == "request":
                        request.write_text(text)
                    else:    # the shell took the request, and the game's line stands last in the list
                        request.unlink()
                        lease.write_text("")
                        recent.write_text("/storage/roms/GBC/A game.gbc\n\n" + (text.split("\n", 3)[-1] or text))
                    check("unpack", *loaded)
                    if shutil.which("strace"):
                        opened = self.opened("unpack")
                        self.assertEqual([x for x in opened if Path(x) in loaded], [str(x) for x in loaded])
            lease.unlink(missing_ok=True)
        # Its program lies in a part of the build that is attached meanwhile: looked for between the shared files.
        if shutil.which("strace"):
            away = psp.with_suffix(".away")
            psp.rename(away)
            request.write_text("1\nppsspp\nA game\n/storage/roms/PSP/A game.iso\n")
            tried = [x for x, _ in itertools.groupby(Path(x) for x in self.opens("unpack") if Path(x) in (psp, one, two, iso))]
            if self.tool != self.two:    # there two walks lie in each other
                self.assertEqual(tried, [psp, iso, one, psp, two, psp, iso])
            away.rename(psp)
            tried = [Path(x) for x in self.opens("unpack") if Path(x) in (psp, one, two, iso)]
            self.assertEqual(sorted(tried), sorted([psp, psp, iso, one, two]*(2 if self.tool == self.two else 1)))    # its two lines of the list, and nothing twice
            request.unlink()
        # Without the game running, the list alone says nothing.
        recent.write_text(ours)
        check("unpack", one, two)

        # The switch of the next part is looked at once, here.
        switch, mark = self.root/"storage/bird-data/Bird/state/read-ahead", self.root/"run/bird/ahead-on"
        self.assertFalse(mark.exists())
        switch.parent.mkdir(parents=True, exist_ok=True)
        switch.write_text("off")
        self.assertEqual(self.run_tool("last").returncode, 0)
        self.assertFalse(mark.exists())
        switch.write_text("on")
        self.assertEqual(self.run_tool("unpack").returncode, 0)
        self.assertFalse(mark.exists())
        self.assertEqual(self.run_tool("last").returncode, 0)
        self.assertTrue(mark.exists())
        # Then an N64 game or an arcade set played last is read whole, though it is large.
        recent.write_text("/storage/roms/N64/Big.z64\n")
        check("last", kiosk, whole)
        lease.write_text("")    # and not beside that game, which reads it itself
        check("last", kiosk)
        lease.unlink()
        # A console somebody rests on: its lines, the kiosk's unless it is a core, and what all
        # games share, as long as the menu's wish lies there and no game starts, and only into
        # free memory.
        wish = self.root/"run/bird/ahead"
        def ahead(*names, loaded=()):
            for file in files:
                cool(file)
            self.assertEqual(self.run_tool("ahead", *names).returncode, 0)
            for file in files:
                self.assertEqual(all(blocks(file)), file in loaded, (names, file))
        ahead("GB")
        wish.write_text("/storage/roms/GB/x.gb")
        ahead("GB", loaded=[core, one, two])
        ahead("PSP", loaded=[psp, kiosk, one, two])
        ahead("G", loaded=[kiosk, one, two])
        ahead("GB", "/usr/lib/libretro/b_libretro.so", loaded=[other, one, two])
        ahead("GB", "/usr/lib/libretro/gone_libretro.so", loaded=[one, two])
        lease = lease.with_name("content-runner-1-2.state")
        lease.write_text("")
        ahead("GB")
        lease.unlink()
        # The game somebody rests on comes last, unless it is as big as a disc.
        small, disc = made("storage/roms/GB/small.gb", 300 << 10), made("storage/roms/GB/disc.chd", 33 << 20)
        files.extend([small, disc])
        ahead("GB", "-", "/storage/roms/GB/small.gb", loaded=[core, one, two, small])
        ahead("GB", "-", "/storage/roms/GB/disc.chd", loaded=[core, one, two])
        ahead("N64", "-", "/storage/roms/N64/Big.z64", loaded=[kiosk, one, two, whole])
        del files[-2:]
        full = self.top/"bird-ready-full"    # a machine that never has that much free
        subprocess.run([CC, "-std=gnu11", "-DBIRD_READY_TEST", "-DKEEP_FREE=(~0ull)", "-o", full,
                        REPO/"tools/system/bird-ready.c"], check=True)
        cool(core)
        subprocess.run([full, "ahead", "GB"], env={"BIRD_ROOT": str(self.root)}, check=True, timeout=20)
        self.assertFalse(any(blocks(core)))
        # The wish goes, or another comes (TERM), while it reads: it ends at the next block. The
        # signal was held back by bird-scope.
        big = made("usr/lib/big", 33 << 20)
        order.write_text("\n".join(["GB /usr/lib/big"]*40) + "\n")
        for ends in (wish.unlink, None):
            wish.write_text("x")
            cool(big)
            hold = lambda: signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM])
            reader = subprocess.Popen([self.tool, "ahead", "GB"], env={**self.sanitizer_env, "BIRD_ROOT": str(self.root)},
                                      preexec_fn=hold)
            time.sleep(.02)
            ends() if ends else reader.terminate()
            self.assertEqual(reader.wait(5), 0 if ends else -signal.SIGTERM)

    def test_background_is_checked_after_the_start(self):
        folder = self.root/"flash/bird-releases/v1"
        folder.mkdir(parents=True)
        (self.root/"proc").mkdir(exist_ok=True)
        (self.root/"proc/cmdline").write_text("quiet bird_release=v1 rw\n")
        image = self.root/"flash/bird/launcher-base.xrgb"
        image.write_bytes(os.urandom(852848))
        log = self.root/"var/log/boot.log"
        row = "file\tbird/launcher-base.xrgb\t644\t852848\t" + hashlib.sha256(image.read_bytes()).hexdigest()
        (folder/"deploy-manifest.tsv").write_text(f"schema\tx\n{row}\nfile\tbird/z\t644\t1\t{'0'*64}\n")
        # Not confirmed is not used, whatever the reason.
        def hidden(why):
            self.assertEqual(self.run_tool("picture").returncode, 1)
            self.assertTrue(log.read_text().endswith(f"bird-ready picture: {why}, not used\n"), log.read_text())
        for path, why in ((self.root/"proc/cmdline", "no release named"), (folder/"deploy-manifest.tsv", "not in the manifest"),
                          (image, "not readable")):
            path.rename(self.root/"away")
            hidden(why)
            path.mkdir()    # opens, and every read fails
            hidden(why)
            path.rmdir()
            (self.root/"away").rename(path)
        done = self.run_tool("picture").returncode
        if done and log.read_text().endswith("not readable, not used\n"):
            self.skipTest("no SHA-256 from this kernel")
        self.assertEqual(done, 0)
        with image.open("r+b") as f:
            f.seek(400000)
            f.write(b"damage")
        hidden("damaged")

    def test_storage(self):
        """Accepted as it is, or left to the script. The bind mounts are stand-in links here."""
        data = self.root/"storage/bird-data"
        for name, target in (("roms", "ROMS"), ("media", "MEDIA")):
            (data/target).mkdir()
            shutil.rmtree(self.root/"storage"/name, ignore_errors=True)
            (self.root/"storage"/name).symlink_to(data/target)
        before = sorted(p for p in self.root.rglob("*"))
        self.assertEqual(self.run_tool("storage").returncode, 0)
        self.assertEqual(set(self.root.rglob("*")) - set(before), {self.root/"var/log/boot.log"} - set(before))
        self.assertNotIn("script", (self.root/"var/log/boot.log").read_text())
        for name in ("storage/roms", "storage/media", "storage/bird-data/ROMS", "storage/bird-data/MEDIA",
                     "storage/bird-data/Bird/log", "run/bird"):
            with self.subTest(missing=name):
                path = self.root/name
                path.rename(self.root/"away")
                self.assertEqual(self.run_tool("storage").returncode, 42)
                if name in ("storage/roms", "storage/media"):
                    path.mkdir()    # there, and not the same folder
                    self.assertEqual(self.run_tool("storage").returncode, 42)
                    path.rmdir()
                (self.root/"away").rename(path)
        self.assertEqual(self.run_tool("storage").returncode, 0)

    @unittest.skipUnless(sys.platform == "linux" and os.geteuid() == 0, "needs mounts")
    def test_storage_view_flags(self):
        """Real bind mounts, each view with its own state."""
        script = '''set -e
        mount --make-rprivate /
        cd "$1/storage"
        mkdir -p roms media bird-data/ROMS bird-data/MEDIA
        mount --bind bird-data/ROMS roms
        mount --bind bird-data/MEDIA media
        try() { r=0; "$2" storage || r=$?; [ $r = "$1" ] || { echo "$3: $r"; exit 1; }; }
        try 0 "$2" plain
        for flag in ro noexec; do
            mount -o remount,bind,$flag roms
            try 42 "$2" $flag
            mount -o remount,bind,rw,exec roms
            try 0 "$2" back
        done
        mount -t tmpfs none roms
        try 42 "$2" stacked
        '''
        done = subprocess.run(["unshare", "-m", "sh", "-c", script, "sh", self.root, self.tool],
                              env={**self.sanitizer_env, "BIRD_ROOT": str(self.root)}, capture_output=True, text=True)
        if "unshare" in done.stderr or "make-rprivate" in done.stderr:
            self.skipTest("no mounts here: " + done.stderr)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_rare_cases_go_to_the_scripts(self):
        def made(name, text="x"):
            path = self.root/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            return path
        for name in ("storage/bird-data/Bird/dev/prewarm-retroarch", "storage/roms/pico-8/a",
                     "storage/bird-data/Bird/dev/trace-autostart", CONFIG+"autostart/hook", CONFIG+"profile.d/zz"):
            with self.subTest(name=name):
                (self.root/"run/bird/profiles-prepared").write_text("bird-fixed-autostart-v2\n")
                path = made(name)
                self.handed_over("finish")
                path.unlink()
                if "pico-8" in name:
                    path.parent.rmdir()
        for name in list(CONTROLS)[:1] + [GPU+"devfreq/1800000.gpu/max_freq"]:
            with self.subTest(missing=name):
                (self.root/name).unlink()
                self.handed_over("prepare" if "max_freq" in name else "finish")
        self.handed_over("finish")  # the first half never ran

    def boost(self, stored, listed, wanted="1", refuses=False):
        """One start: the stored answer before, Linux's list, the setting. Returns
        the exit code, what boost holds and the stored answer after. A folder
        refuses the write; the emulator showed the real refusal."""
        boost, steps = self.root/CPU/"cpufreq/boost", self.root/CPU/"cpufreq/policy0/scaling_boost_frequencies"
        unit = self.root/"storage/bird-data/Bird/state/unit.txt"
        shutil.rmtree(boost) if boost.is_dir() else boost.unlink()
        boost.mkdir() if refuses else boost.write_text("0\n")
        for path, text in ((unit, stored), (steps, listed)):
            path.parent.mkdir(exist_ok=True)
            path.unlink(missing_ok=True)
            if text is not None:
                path.write_text(text)
        (self.root/SYSTEM_CFG).write_text(SETTINGS.replace("turbo-mode=1", "turbo-mode="+wanted))
        (self.root/"run/bird/application-contract-ready").unlink(missing_ok=True)
        self.assertEqual(self.run_tool("prepare").returncode, 0)
        code = self.run_tool("finish").returncode
        self.assertEqual((self.root/"run/bird/application-contract-ready").exists(), code == 0)
        return code, None if refuses else boost.read_text(), unit.read_text() if unit.exists() else None

    def test_the_boost_step_is_asked_once(self):
        yes, no = "bird-unit 1\nboost yes\n", "bird-unit 1\nboost no\n"
        has, none = "1512000 \n", "\n"
        # First start of a new card, or of an updated one: both kinds, both settings.
        self.assertEqual(self.boost(None, has), (0, "1\n", yes))
        self.assertEqual(self.boost(None, has, "0"), (0, "0\n", yes))
        self.assertEqual(self.boost(None, none, refuses=True), (0, None, no))
        self.assertEqual(self.boost(None, none, "0", refuses=True), (0, None, no))
        # Later starts use the answer and never look at the list.
        self.assertEqual(self.boost(yes, None), (0, "1\n", yes))
        self.assertEqual(self.boost(yes, None, "0"), (0, "0\n", yes))
        self.assertEqual(self.boost(no, None, refuses=True), (0, None, no))
        # The card moved: refused once, then the new answer holds. The other way
        # round the step stays off, and 1416 MHz is right on every chip.
        self.assertEqual(self.boost(yes, none, refuses=True), (0, None, no))
        self.assertEqual(self.boost(no, has), (0, "0\n", no))
        # Damaged answers count as none. A list that can't be read stores nothing.
        for bad in ("", yes[:-1], yes+"x", "boost no\n"):
            self.assertEqual(self.boost(bad, none, refuses=True), (0, None, no))
        self.assertEqual(self.boost(None, None, "0"), (0, "0\n", None))
        # A chip that has the step and still refuses is a fault.
        for stored, listed in ((None, has), (yes, has), (yes, None), (None, "")):
            self.assertEqual(self.boost(stored, listed, refuses=True), (42, None, stored))

    def test_larger_pieces_of_memory(self):
        """Only with the switch, only once games may start, and never a reason to hand over."""
        pieces = self.root/"sys/kernel/mm/transparent_hugepage/hugepages-64kB/enabled"
        pieces.parent.mkdir(parents=True, exist_ok=True)
        pieces.write_text("never")
        self.assertEqual(self.run_tool("start").returncode, 0)
        self.assertEqual(pieces.read_text(), "never")
        large = self.top/"bird-ready-large"
        if not large.exists():
            subprocess.run([CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-g", "-DBIRD_READY_TEST",
                            "-DBIRD_LARGE_PIECES", "-o", large, REPO/"tools/system/bird-ready.c"], check=True)
        plain, type(self).tool = self.tool, large
        try:
            self.assertEqual(self.run_tool("prepare").returncode, 0)
            self.assertEqual(pieces.read_text(), "never")
            self.assertEqual(self.run_tool("finish").returncode, 0)
            self.assertEqual(pieces.read_text(), "always")
            pieces.unlink()
            pieces.parent.rmdir()
            self.assertEqual(self.run_tool("start").returncode, 0)
            self.assertIn("small pieces", (self.root/"var/log/boot.log").read_text())
        finally:
            type(self).tool = plain
        self.assertIn("\nlarge_pieces=0\n", (REPO/"tools/system/console.sh").read_text())
        self.assertIn("\nreaders=1\n", (REPO/"tools/system/console.sh").read_text())

    def test_a_running_game_keeps_full_speed(self):
        (self.root/"run/bird/content-runner-1.state").write_text("x")
        self.assertEqual([self.run_tool(h).returncode for h in ("prepare", "finish")], [0, 0])
        self.assertEqual((self.root/CPU/"cpufreq/policy0/scaling_governor").read_text(), "performance\n")

    def test_core_and_gpu_choices(self):
        for text, code in (("system.threads=4", 0), ("system.threads=all", 0), ("system.threads=2", 42)):
            with self.subTest(text=text):
                (self.root/SYSTEM_CFG).write_text(SETTINGS+text+"\n")
                (self.root/"run/bird/profiles-prepared").write_text("bird-fixed-autostart-v2\n")
                self.assertEqual(self.run_tool("finish").returncode, code)
        (self.root/GPU/"power/control").write_text("on\n")
        (self.root/SYSTEM_CFG).write_text(SETTINGS)
        self.assertEqual(self.run_tool("prepare").returncode, 0)
        self.assertEqual((self.root/GPU/"power/control").read_text(), "on\n")


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.wasSuccessful():
        sys.exit(1)
    if Ready.leak_unavailable:
        print("SKIP: LeakSanitizer control cannot inspect processes on this host")
        sys.exit(77)
