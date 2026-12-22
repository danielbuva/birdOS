#!/usr/bin/env python3
"""HDMI: the TV mode in the selector and bird-hdmi's sound routing rule.

See docs/HDMI.md. The selector names one CEA mode for the HDMI connector so
the fbdev page stays one 720x480 page whether or not a TV is attached. The
panel tree has no HDMI connector, so the argument has no consumer there.
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SELECTOR = ROOT / "kernel/rocknix/stock-root/extlinux.conf"
HEADER = ROOT / "tools/system/bird-hdmi.h"

args, = (line.split()[1:] for line in SELECTOR.read_text().splitlines()
         if line.strip().startswith("APPEND "))
video = [arg for arg in args if arg.startswith("video=")]
assert video == ["video=HDMI-A-1:720x480@60"], video
print("ok - selector pins HDMI-A-1 to 720x480 at 60 Hz and leaves the panel alone")

console = (ROOT / "tools/system/console.sh").read_text()
assert "hdmi_sense" not in console and "hdmi_sense" not in (ROOT / "tools/system/image.sh").read_text()
assert console.count("-o usr/bin/bird-hdmi /recipe/bird-hdmi.c -lpulse") == 1
assert '"/usr/bin/bird-hdmi || exit 1"' in (ROOT / "tools/system/card.py").read_text()
print("ok - SYSTEM builds bird-hdmi in place of ROCKNIX's hdmi_sense")

TEST = r"""
#include <assert.h>
#include <stdio.h>
#include "bird-hdmi.h"
#define N(a) (sizeof(a) / sizeof((a)[0]))
#define S(t) bird_hdmi_state(t, sizeof(t) - 1)
int main(void)
{
    const char *const both[] = { "auto_null", "alsa_output.platform-codec.stereo",
                                 "alsa_output.platform-soc_hdmi_sound.stereo" };
    const char *const codec[] = { "alsa_output.platform-codec.stereo" };
    const char *const hdmi[] = { "alsa_output.platform-soc_hdmi_sound.stereo" };
    assert(S("connected\n") == BIRD_HDMI_CONNECTED);
    assert(S("connected") == BIRD_HDMI_CONNECTED);
    assert(S("disconnected\n") == BIRD_HDMI_DISCONNECTED);
    assert(S("unknown\n") == BIRD_HDMI_UNKNOWN);
    assert(S("connectedx\n") == BIRD_HDMI_UNKNOWN);
    assert(S("\n") == BIRD_HDMI_UNKNOWN);
    assert(bird_hdmi_state("", 0) == BIRD_HDMI_UNKNOWN);
    /* A TV takes the HDMI sink once, and nothing changes after that. */
    assert(bird_hdmi_pick(BIRD_HDMI_CONNECTED, both, N(both), both[1]) == 2);
    assert(bird_hdmi_pick(BIRD_HDMI_CONNECTED, both, N(both), NULL) == 2);
    assert(bird_hdmi_pick(BIRD_HDMI_CONNECTED, both, N(both), both[2]) == -1);
    /* The HDMI card has not appeared yet: leave the codec. */
    assert(bird_hdmi_pick(BIRD_HDMI_CONNECTED, codec, N(codec), codec[0]) == -1);
    /* No TV: an ordinary default is never touched. */
    assert(bird_hdmi_pick(BIRD_HDMI_DISCONNECTED, both, N(both), both[1]) == -1);
    assert(bird_hdmi_pick(BIRD_HDMI_DISCONNECTED, both, N(both), NULL) == -1);
    /* No TV, but the server remembered HDMI: back to the first real sink. */
    assert(bird_hdmi_pick(BIRD_HDMI_DISCONNECTED, both, N(both), both[2]) == 1);
    assert(bird_hdmi_pick(BIRD_HDMI_DISCONNECTED, hdmi, N(hdmi), hdmi[0]) == -1);
    /* An unreadable connector decides nothing. */
    assert(bird_hdmi_pick(BIRD_HDMI_UNKNOWN, both, N(both), both[1]) == -1);
    assert(bird_hdmi_pick(BIRD_HDMI_UNKNOWN, both, N(both), both[2]) == -1);
    puts("ok - bird-hdmi routing rule");
    return 0;
}
"""

cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
if not cc:
    print("skip - no C compiler for the routing rule")
    raise SystemExit(0)
with tempfile.TemporaryDirectory() as tmp:
    source, binary = Path(tmp) / "t.c", Path(tmp) / "t"
    source.write_text(TEST)
    subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", str(HEADER.parent),
                    "-o", str(binary), str(source)], check=True)
    subprocess.run([str(binary)], check=True)
