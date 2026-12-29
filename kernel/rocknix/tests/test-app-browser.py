#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The browser app without its engine: the jail with a probe in the browser's place, and page.js, which
finds what the pad can press, in a Chromium of 480 x 320 CSS pixels as on the handheld."""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
from host_wait import process_read, process_wait
import sys
import tempfile
import unittest

from host_words import run_words

HERE = Path(__file__).resolve().parents[3]/"apps/browser"
PROBE = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/syscall.h>
#include <unistd.h>
static void put(const char *name, int value) { printf("%s=%d\n", name, value); fflush(stdout); }
int main(int argc, char **argv) {
    char line[100];
    put("user", (int)getuid());
    put("root", setuid(0) == 0);
    put("mount", mount("x", "/tmp", "tmpfs", 0, 0) == 0);
    put("trace", syscall(SYS_ptrace, 0, 0, 0, 0) == 0);
    put("secret", access(argc > 1 ? "/tmp/secret" : SECRET, F_OK) == 0);
    put("kill", kill(PARENT, 0) == 0);
    FILE *f = fopen("/downloads/new", "w"); put("download", f && fputs("x", f) >= 0 && !fclose(f));
    f = fopen("/home/mine", "w"); put("home", f && !fclose(f));
    put("system", access("/usr", W_OK) == 0 || access("/app", W_OK) == 0);
    put("escape", access("/downloads/../" "MEDIA", F_OK) == 0);
    printf("address=%s\n", argc > 1 ? argv[1] : "");
    struct pollfd net = { atoi(getenv("BROWSER_NET")), POLLIN, 0 };
    for (int i = 0; i < (argc > 1 ? 1 : 2) && poll(&net, 1, 3000) > 0; i++) {
        ssize_t n = read(net.fd, line, sizeof line - 1);
        line[n > 0 ? n : 0] = 0;
        printf("net=%s", line);
    }
    fflush(stdout);
    if (argc > 1) { fork(); pause(); }
    if (write(atoi(getenv("BROWSER_NEXT")), "https://example.org/", 20) != 20) return 1;
    _exit(10);
}
"""


@unittest.skipUnless(sys.platform == "linux" and os.geteuid() == 0 and shutil.which("cc"), "needs Linux, root and cc")
class Starter(unittest.TestCase):
    def test_jail(self):
        with tempfile.TemporaryDirectory(prefix="bird-browser-") as tmp:
            t = Path(tmp)
            for d in ("app/bin", "home", "data/MEDIA", "run", "bin"):
                (t/d).mkdir(parents=True)
            (t/"data/save").write_text("a save")
            (t/"probe.c").write_text(PROBE)
            subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-o", t/"starter", HERE/"starter.c"], check=True)
            subprocess.run(["cc", "-w", "-include", "signal.h", f'-DSECRET="{t}/data/save"', f"-DPARENT={os.getpid()}",
                            "-o", t/"app/bin/bird-browse", t/"probe.c"], check=True)
            phone = t/"bin/bird-phone"
            phone.write_text("#!/bin/sh\necho 'ready 10.0.0.2 locked'\nsleep .5\nexit 75\n")
            phone.chmod(0o755)
            os.mkfifo(t/"pad")
            pad = os.open(t/"pad", os.O_RDWR)
            screen = socket.socket(socket.AF_UNIX)
            screen.bind(str(t/"run/wayland-1"))
            screen.listen(4)
            env = dict(os.environ, XDG_RUNTIME_DIR=str(t/"run"), BIRD_BROWSER_PAD=str(t/"pad"), BIRD_HOME=str(t/"home"),
                       BIRD_APP=str(t/"app"), BIRD_MEDIA=str(t/"data/MEDIA"), PATH=f"{t}/bin:{os.environ['PATH']}")
            env.pop("WAYLAND_DISPLAY", None)
            run = self.enterContext(subprocess.Popen([t/"starter"], env=env, stdout=subprocess.PIPE, text=True))
            lines = []

            def browser_ready():
                for line in run.stdout:
                    lines.append(line.rstrip("\n"))
                    if line.startswith("net=") and "address=https://example.org/" in lines:
                        break

            process_read(run, browser_ready, "browser restart and network notification", 60)
            run.terminate()     # the exit chord
            self.assertEqual(process_wait(run, "browser exit chord", 4), 0)
            os.close(pad)
            screen.close()
            again = lines.index("address=") + 3
            first = dict(l.split("=", 1) for l in lines[:again - 2])
            self.assertEqual(first, {"user": "990", "root": "0", "mount": "0", "trace": "0", "secret": "0", "kill": "0",
                                     "download": "1", "home": "1", "system": "0", "escape": "0", "address": ""})
            self.assertEqual(lines[again - 2:again], ["net=ready 10.0.0.2 locked", "net=failed 75"])
            # Started again with its page, and told the last word about Wi-Fi.
            self.assertEqual(lines[-2:], ["address=https://example.org/", "net=failed 75"])
            self.assertEqual((t/"data/Downloads/new").stat().st_uid, os.stat(t/"data").st_uid)
            self.assertNotIn(str(t), subprocess.run(["ps", "ax"], capture_output=True, text=True).stdout)

    def test_block_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, HERE/"block.py", f"{tmp}/list"], check=True)
            rules = json.loads(Path(tmp, "list").read_text())
        self.assertGreater(len(rules), 100)
        blocked = lambda address: any(re.search(r["trigger"]["url-filter"], address) for r in rules)
        self.assertTrue(blocked("https://www.google-analytics.com/a.js"))
        self.assertFalse(blocked("https://example.org/?from=google-analytics.com/"))
        self.assertFalse(blocked("https://notcriteo.com/"))


PAGE = """<!doctype html><style>body{margin:0;font:16px sans-serif}a,button,input{position:absolute;height:20px}</style>
<a href=#1 id=one style="left:10px;top:10px;width:80px">one</a><a href=#2 id=two style="left:200px;top:10px;width:80px">two</a>
<button id=three style="left:10px;top:60px;width:80px">three</button><button disabled style="left:10px;top:90px;width:80px">no</button>
<a href=#4 id=hidden style="left:10px;top:120px;width:80px">under</a>
<div style="position:absolute;left:0;top:115px;width:120px;height:30px;background:#fff"></div>
<form><input id=four name=q placeholder="Search games" maxlength=40 value=old style="left:10px;top:160px;width:200px"></form>
<section tabindex=0 style="position:absolute;left:0;top:185px;width:460px;height:200px">A part to scroll</section>
<a href=#5 id=far style="left:10px;top:700px;width:80px">far</a><div style="height:2000px"></div>"""
DRIVE = """
const {chromium} = require('playwright'), fs = require('fs');
(async () => {
    const [page, script] = process.argv.slice(1), browser = await chromium.launch();
    const view = await browser.newPage({viewport: {width: 480, height: 320}, deviceScaleFactor: 1.5});
    await view.setContent(page);
    await view.evaluate(fs.readFileSync(script, 'utf8'));
    console.log(JSON.stringify(await view.evaluate(() => {
        const at = {x: 0, y: 0, b: [0, 0, 0, 0]}, seen = [];
        for (const way of ['down', 'right', 'left', 'down', 'down', 'down']) {
            const said = bird.next(way, at.x, at.y, ...at.b).split(' ').map(Number);
            if (said.length < 6) { seen.push(''); continue; }
            [at.x, at.y] = said; at.b = said.slice(2);
            seen.push(document.elementFromPoint(at.x / 1.5, at.y / 1.5).id);
        }
        const near = (x, y) => { const p = bird.near(x, y, 40).split(' ').map(Number);
            return p.length < 6 ? '' : document.elementFromPoint(p[0] / 1.5, p[1] / 1.5).id; };
        const result = {seen, near: [near(300, 50), near(500, 300)]};
        four.focus();
        return {...result, field: bird.field(), again: [bird.editing(60, 250), bird.editing(60, 100)], all: getSelection() + ''};
    })));
    await browser.close();
})();
"""


class Page(unittest.TestCase):
    def test_targets(self):
        if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
            self.skipTest("needs node with Playwright")
        done = subprocess.run(["node", "-e", DRIVE, PAGE, HERE/"page.js"], capture_output=True, text=True, timeout=60)
        # The Node package can be present without the Chromium binary.
        # Only Playwright's explicit missing-executable launch failure is
        # a missing facility; other launch and page behavior errors fail.
        if done.returncode and "browserType.launch: Executable doesn't exist at " in done.stderr:
            self.skipTest("Chromium is not installed")
        self.assertEqual(done.returncode, 0, done.stderr)
        said = json.loads(done.stdout)
        # Sideways and back, over the disabled button, the covered link and the section; the far one asks for a scroll.
        self.assertEqual(said["seen"], ["one", "two", "one", "three", "four", ""])
        self.assertEqual(said["near"], ["two", ""])
        self.assertEqual(said["field"].split("\n"), ["go", "40", "Search games", "old"])
        self.assertEqual(said["again"], ["y", ""])


class Settings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("cc") or not shutil.which("pkg-config"):
            raise unittest.SkipTest("needs cc and pkg-config")
        flags = subprocess.run(["pkg-config", "--cflags", "--libs", "glib-2.0 >= 2.68"],
                               text=True, capture_output=True)
        if flags.returncode:
            raise unittest.SkipTest("needs GLib headers")
        program = tempfile.TemporaryDirectory()
        cls.addClassCleanup(program.cleanup)
        cls.app = Path(program.name) / "settings-check"
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", HERE,
                        Path(__file__).with_name("check-browser-settings.c"), "-o", cls.app,
                        *shlex.split(flags.stdout)], check=True)

    def test_only_a_clear_choice_can_remove_kept_data(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            for line, choice in ((b"keep 0\n", b"off"), (b"keep 1\n", b"on"),
                                 (b"keep 0", b""), (b"keep 0\0", b""), (b"keep 0x\n", b""),
                                 (b"keep\x20\n0\n", b""), (b"keep 2\n", b""), (b"keep -0\n", b""),
                                 (b"keep 1\nkeep 0\n", b""), (b"keep 0\nkeep 1\n", b""),
                                 (b"otherkeep 0\n", b""), (b"", b"")):
                with self.subTest(line=line):
                    note = home / "settings"
                    note.write_bytes(b"size 125\nblock 1\n" + line + b"scripts 1\n")
                    result = subprocess.check_output([self.app, home])
                    self.assertEqual(result.strip(), choice)
                    saved = note.read_bytes()
                    self.assertTrue(saved.startswith(b"size 150\n"))
                    self.assertEqual([row for row in saved.splitlines() if row.startswith(b"keep ")],
                                     line.splitlines() if choice else [])

    def test_keep_damaged_bookmarks_before_replacing_them(self):
        old = b"https://one.example/\tOne\ncut\0off\nhttps://two.example/\tTwo\n"
        for kind in ("folder", "link", "empty", "missing", "previous"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as folder:
                pages = Path(folder) / "pages"
                copy = Path(folder) / "pages.damaged"
                pages.write_bytes(old)
                if kind == "folder":
                    copy.mkdir()
                if kind == "link":
                    copy.symlink_to("missing")
                if kind == "empty":
                    copy.touch()
                if kind == "previous":
                    copy.write_bytes(b"first")
                subprocess.check_output([self.app, folder])
                if kind in ("folder", "link", "empty"):
                    self.assertEqual(pages.read_bytes(), old)
                    if kind == "empty":
                        self.assertEqual(copy.read_bytes(), b"")
                    else:
                        self.assertTrue(copy.is_dir() if kind == "folder" else copy.is_symlink())
                else:
                    self.assertEqual(copy.read_bytes(), b"first" if kind == "previous" else old)
                    self.assertEqual(pages.read_bytes(), old.replace(b"cut\0off\n", b""))


class NetworkWords(unittest.TestCase):
    def test_network_words(self):
        status = run_words("apps/browser/network-test.py")
        if status == 77:
            self.skipTest("native foreground message requires Linux and a C compiler")
        self.assertEqual(status, 0)


if __name__ == "__main__":
    unittest.main()
