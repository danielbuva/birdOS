#!/usr/bin/env python3
"""A port chosen in the menu goes through bird-run: the card's list says "ports"
and the table "Ports", and the first port after a start waits for
prepare-ports.sh (tools/system/bird-port-ready.h)."""
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
run = (ROOT / "tools/system/bird-run.h").read_text()


def function(name):
    return re.search(rf"^static [^\n]*\b{name}\([^;\n]*\)\n{{.*?^}}\n", run, re.M | re.S)[0]


# Prepared beside the display and the sound, waited for before the port starts.
order = [run.index(x) for x in ("if (!kiosk_start(g))\n            return 1;\n    } else {", "ports_prepare() : 0",
                                "audio_ready(s, g->signals))\n        return 1;\n    if (!ports_prepared(ports))",
                                'stage("provider-start")')]
assert order == sorted(order)
assert "return filled(g->path) && load(PORT_PROVIDER, text, sizeof(text)) > 0;" in function("provider")

HOST = r'''
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#define PORTS_READY "ports-ready"
#define PORT_PROVIDER "provider"
#define PORT_CACHE "cache"
#define PORT_PREPARE "./prepare"
struct tuple { const char *folder, *platform, *core, *program, *saves, *states; };
static const struct tuple tuples[] = {
#include "content-tuples.h"
};
''' + "".join(function(x) for x in ("load", "folder_tuple", "spawn")) + r'''
#include "bird-port-ready.h"
int main(int argc, char **argv)
{
    if (argc == 2) {
        const struct tuple *t = folder_tuple(argv[1]);
        puts(t ? t->platform : "-");
        return 0;
    }
    pid_t pid = ports_prepare();
    printf("%s ", pid ? "prepares" : "nothing");
    puts(ports_prepared(pid) ? "ready" : "refused");
    return 0;
}
'''

with tempfile.TemporaryDirectory() as name:
    tmp = Path(name)
    table = subprocess.run(["bash", ROOT / "tools/system/content-tuples.sh", ROOT / "kernel/rocknix/stock-root/run-content.sh"],
                           check=True, capture_output=True, text=True).stdout
    (tmp / "content-tuples.h").write_text(table)
    (tmp / "port.c").write_text(HOST)
    subprocess.run([os.environ.get("CC", "cc"), "-D_GNU_SOURCE", "-O1", "-Wall", "-Wextra", "-Werror", f"-I{tmp}", f"-I{ROOT / 'tools/system'}",
                    "-o", tmp / "port", tmp / "port.c"], check=True)

    def ask(*words):
        return subprocess.run([tmp / "port", *words], cwd=tmp, check=True, capture_output=True, text=True).stdout.strip()

    # The spelling of the card's list comes from its own generator.
    assert 'destination = "ports" if directory == "Ports" else directory' in (ROOT / "bird-library-index.py").read_text()
    for title, platform in (("ports/A.sh", "ports"), ("Ports/A.sh", "ports"), ("GB/a.gb", "gb"), ("PORTS/A.sh", "-"),
                            ("gb/a.gb", "-"), ("portsx/A.sh", "-"), ("ports", "-"), ("port/A.sh", "-")):
        assert ask(title) == platform, title

    mark = "bird-portmaster-v3:test\n"
    prepare, ready = tmp / "prepare", tmp / "ports-ready"
    (tmp / "provider").write_text(mark)
    prepare.write_text("#!/bin/sh\necho x >>ran\nsleep .2\ncat provider >ports-ready\n")
    prepare.chmod(0o755)
    begin = time.monotonic()
    assert ask() == "prepares ready" and time.monotonic() - begin > .2 and (tmp / "cache").is_dir()
    assert (tmp / "cache").stat().st_mode & 0o777 == 0o700
    # The second port has nothing to wait for. Another PortMaster is prepared again.
    assert ask() == "nothing ready" and (tmp / "ran").read_text() == "x\n"
    (tmp / "provider").write_text("bird-portmaster-v3:newer\n")
    assert ask() == "prepares ready" and (tmp / "ran").read_text() == "x\nx\n"
    # What fails, ends without the mark or isn't there starts no port.
    ready.unlink()
    for text in ("#!/bin/sh\ncat provider >ports-ready\nexit 1\n", "#!/bin/sh\nexit 0\n", "#!/bin/sh\nkill -9 $$\n"):
        prepare.write_text(text)
        assert ask() == "prepares refused", text
        ready.unlink(missing_ok=True)
    prepare.unlink()
    assert ask() == "prepares refused"
print("port start tests: PASS")
