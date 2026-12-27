#!/usr/bin/env python3
"""The terminal app with a real shell. Needs the two pinned sources, from the network once."""
import os
import pathlib
import shutil
import signal
import subprocess
from host_wait import process_wait
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "apps/kit"), str(ROOT / "tools/apps")]
import app as birdapp  # noqa: E402
from try_app import App  # noqa: E402

CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC or not shutil.which("perl") or not shutil.which("bash"):
    print("SKIP: the terminal needs Linux, a compiler, perl and bash")
    sys.exit(77)
WORK = pathlib.Path(tempfile.mkdtemp(prefix="bird-terminal-"))
try:
    for source in birdapp.upstream("terminal"):
        birdapp.fetch(source, WORK / source["name"])
except (OSError, subprocess.CalledProcessError):
    shutil.rmtree(WORK)
    print("SKIP: could not fetch the terminal's sources")
    sys.exit(77)
W = 720
FONT = {}                       # 24 rows of a letter, to read them back from the picture


def setUpModule():
    subprocess.run(["bash", str(ROOT / "apps/terminal/build.sh"), str(WORK / "out")], cwd=WORK, check=True,
                   env={**os.environ, "CC": CC, "FLAGS": "-g -O1 -fsanitize=address,undefined"})
    code = None
    for line in (WORK / "spleen/spleen-12x24.bdf").read_text().splitlines():
        if line.startswith("ENCODING"):
            code = int(line.split()[1])
        elif line == "BITMAP":
            rows = []
        elif line == "ENDCHAR":
            if 32 <= code < 127:
                FONT[tuple(rows)] = chr(code)
            code = None
        elif code is not None and len(line) == 4 and line.strip("0123456789ABCDEFabcdef") == "":
            rows.append(int(line, 16))


def tearDownModule():
    shutil.rmtree(WORK)


class Terminal(unittest.TestCase):
    def setUp(self):
        self.home = pathlib.Path(tempfile.mkdtemp(prefix="bird-terminal-home-"))
        (self.home / "seen").touch()
        (self.home / "s").mkdir()
        # The host's own bashrc has no say here.
        (self.home / "s/.bash_profile").write_text("PS1='$ '\n")
        self.app = None

    def tearDown(self):
        if self.app and self.app.process.poll() is None:
            self.app.process.kill()
            process_wait(self.app.process, "killed terminal fixture exit")
        shutil.rmtree(self.home)

    def open(self, *history):
        (self.home / "s/.bash_history").write_text("".join(h + "\n" for h in history))
        self.app = App([str(WORK / "out/bin/terminal")],
                       env={"HOME": str(self.home), "TERMINAL_HOME": str(self.home / "s")})
        self.until("$")

    def rows(self, count=11):
        """The big letters on the screen. Any colour but the background is ink."""
        pixels = self.app.pixels()
        lines = []
        for row in range(count):
            line = ""
            for column in range(60):
                bits = []
                paper = None
                for y in range(24):
                    at = ((row * 24 + y) * W + column * 12) * 4
                    cell = [pixels[at + i * 4:at + i * 4 + 3] for i in range(12)]
                    paper = paper or cell[0]
                    bits.append(sum(0x8000 >> i for i in range(12) if cell[i] != paper))
                line += FONT.get(tuple(bits), "?")
            lines.append(line.rstrip())
        return lines

    def wait_for(self, true, why):
        """A busy computer may take its time; a quiet one loses none."""
        end = time.monotonic() + 20
        while not true():
            if time.monotonic() > end:
                self.fail(f"{why()}: {self.rows(19)}")
            time.sleep(0.03)

    def until(self, text, count=11):
        self.wait_for(lambda: any(text in line for line in self.rows(count)), lambda: f"{text!r} is not there")

    def until_gone(self, text, count=11):
        self.wait_for(lambda: not any(text in line for line in self.rows(count)), lambda: f"{text!r} is still there")

    def run_newest(self):
        """X, one down: the newest command, then ENTER."""
        self.app.press("x", settle=0.1)
        self.app.press("down")
        self.app.press("a", settle=0.1)
        self.app.press("start")

    def leave(self):
        self.app.press("menu", settle=0.1)
        self.assertEqual(self.app.end(20), 0)

    def test_types_with_buttons(self):
        self.open()
        self.app.press("right")
        self.app.press("right")
        self.app.press("a")                     # e
        for name in ("down", "down", "left", "left", "left", "a"):  # over the edge of the row: |
            self.app.press(name)
        self.wait_for(lambda: any(line.startswith("$ e") and len(line) == 4 for line in self.rows()),
                      lambda: "not e and one more")
        self.app.press("b")
        self.app.press("b")
        self.until_gone("$ e")
        self.leave()

    def test_first_time_then_prompt(self):
        (self.home / "seen").unlink()
        self.app = App([str(WORK / "out/bin/terminal")],
                       env={"HOME": str(self.home), "TERMINAL_HOME": str(self.home / "s")})
        self.wait_for(lambda: any(self.app.pixels()), lambda: "the first message is missing")
        self.app.press("a")
        self.until("$")
        self.assertTrue((self.home / "seen").exists())
        self.leave()

    def test_shell_that_stops_before_a_prompt(self):
        (self.home / "s/.bash_profile").write_text("exec >/dev/null 2>&1\nexit 127\n")
        self.app = App([str(WORK / "out/bin/terminal")],
                       env={"HOME": str(self.home), "TERMINAL_HOME": str(self.home / "s")})
        self.assertEqual(self.app.end(), 1)  # the supervisor shows the app error

    def test_a_command_from_the_list(self):
        self.open("echo one$((40+2))")
        self.run_newest()
        self.until("one42")
        self.leave()

    def test_looks_back(self):
        self.open("seq 100 900")
        self.run_newest()
        self.until("900")
        self.app.press("l2", settle=0.1)
        self.until_gone("900")
        self.until("885")
        self.app.press("b", settle=0.1)
        self.until("900")
        self.leave()

    def test_the_keyboard_goes_and_nothing_is_lost(self):
        self.open("seq 100 130")
        self.run_newest()
        self.until("130")
        self.app.press("select", settle=0.2)
        self.until("115", 19)
        self.until("130", 19)
        self.app.press("select", settle=0.2)
        self.until("130")
        self.leave()

    def test_a_flood_can_be_stopped(self):
        # Also when whoever started the terminal ignores CTRL+C, as a script's background job does.
        before = signal.signal(signal.SIGINT, signal.SIG_IGN)
        self.addCleanup(signal.signal, signal.SIGINT, before)
        self.open("yes")
        self.run_newest()
        time.sleep(0.5)
        self.app.press("select", settle=0.2)
        self.app.press("y", settle=0.5)         # CTRL+C
        self.until("^C", 19)
        self.leave()

    def test_asks_before_ending_a_program(self):
        # A length of its own: another run on this computer has its own sleep.
        command = f"sleep 77.{os.getpid()}"
        running = lambda: subprocess.run(["pgrep", "-fx", command.replace(".", "[.]")],
                                         capture_output=True, text=True).stdout
        self.open(command)
        self.run_newest()
        self.wait_for(running, lambda: "it did not start")
        self.app.press("menu", settle=0.2)
        self.assertIsNone(self.app.process.poll())
        self.app.press("b", settle=0.1)         # stay
        self.app.press("menu", settle=0.2)
        self.app.press("a")
        self.assertEqual(self.app.end(20), 0)
        end = time.monotonic() + 10
        while running() and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual(running(), "", "what it started is gone too")

    def test_colours_full_screen_and_rubbish(self):
        self.open("printf '\\033[?1049h\\033[41mRED\\033[0m\\033[5;5Hmid'; sleep 0.6; printf '\\033[?1049lback'")
        self.run_newest()
        self.until("mid")
        self.app.press("l2", settle=0.1)        # no past in a full-screen program
        self.until("mid")
        self.until("back")
        self.leave()
        self.open("head -c 300000 /dev/urandom; printf '\\033c'; echo still here")
        self.run_newest()
        self.until("still here")
        self.leave()

    def test_exit_leaves(self):
        self.open("exit")
        self.run_newest()
        self.assertEqual(self.app.end(20), 0)

    def test_letters_change_size(self):
        self.open("stty size")
        self.app.press("x", settle=0.1)
        self.app.press("a", settle=0.2)
        self.wait_for((self.home / "small").exists, lambda: "the letters are not small")
        self.app.press("x", settle=0.1)
        self.app.press("a", settle=0.2)
        self.wait_for(lambda: not (self.home / "small").exists(), lambda: "the letters are still small")
        self.run_newest()
        self.until("11 60")
        self.leave()


if __name__ == "__main__":
    unittest.main()
