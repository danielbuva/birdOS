#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""When a power off gives up on the card: card_stuck() in bird-init.c on a clock and counters of our own."""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[3] / "tools/system/bird-init.c").read_text()
FAKE = r"""
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define MS 1000000LL
#define ARRAY(a) (sizeof(a) / sizeof *(a))
#define CARD_STUCK_MS 30000
#define CARD_IDLE_MS 60000
#define CARDS "mmcblk0", "mmcblk1"
static const bool pid1 = false;
static const char *stat_file, *second_file;
static long long clock_ns = 1000 * MS;
static long long now(void) { return clock_ns; }
static const char *path(const char *p) { return strstr(p, "mmcblk0") ? stat_file : second_file; }
#define say(...) ((void)0)
static void write_file(const char *f, const char *v) { (void)f; (void)v; }
"""
# Each line on stdin: seconds, requests finished per second, requests waiting, "away" when the first card is being
# put away, "second" when the second one is.
# The second one has the counters of the other file: it finishes nothing.
MAIN = r"""
int main(int argc, char **argv)
{
    int seconds, waiting, at = 0;
    unsigned long long rate, done = 100;
    char word[16];
    (void)argc;
    stat_file = argv[1];
    second_file = argv[2];
    card_asked = card_started = now();
    while (scanf("%d %llu %d %15s", &seconds, &rate, &waiting, word) == 4) {
        if (!strcmp(word, "away") || !strcmp(word, "second"))
            card_away = now();
        int which = !strcmp(word, "second");
        while (seconds--) {
            const char *why = card_stuck(which);
            if (why)
                return printf("%d %s\n", at, why) < 0;
            clock_ns += 1000 * MS;
            at++;
            done += rate;
            FILE *f = fopen(stat_file, "w");
            fprintf(f, "%llu 0 0 0 7 0 0 0 %d 0 0 0 0 0 0 0 0\n", done, waiting);
            fclose(f);
        }
    }
    puts("waits");
}
"""

cc = shutil.which("cc") or shutil.which("clang")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)
clocks = "".join(re.findall(r"^static long long card_\w+;.*\n", SOURCE, re.M))
function = re.search(r"^static const char \*card_stuck\(int which\)\n.*?^}\n", SOURCE, re.M | re.S)[0]
finish = re.search(r"^static bool wait_for_card\(.*?\)\n.*?^}\n", SOURCE, re.M | re.S)[0]
assert finish.index("card_away = now();") < finish.index("fork()"), "the quiet clock starts with the work"
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / "stuck"
    (Path(tmp) / "stuck.c").write_text(FAKE + clocks + function + MAIN)
    subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-o", binary, Path(tmp) / "stuck.c"], check=True)

    def power_off(*steps, second="0"):
        """The second in which it gives up, or None."""
        (Path(tmp) / "stat").write_text("100 0 0 0 7 0 0 0 0 0 0\n")
        (Path(tmp) / "second").write_text(f"9 0 0 0 7 0 0 0 {second} 0 0\n")
        out = subprocess.run([binary, Path(tmp) / "stat", Path(tmp) / "second"], input="\n".join(steps),
                             capture_output=True, text=True, check=True).stdout
        return None if out == "waits\n" else (int(out.split()[0]), "wait" if "requests wait" in out else "quiet")

    def near(found, second, why):
        assert found and abs(found[0] - second) <= 2 and found[1] == why, (found, second, why)

    near(power_off("100 0 1 services"), 30, "wait")
    assert power_off("300 1 1 services", "300 1 1 away") is None, "a slow card finishes some"
    # Services that ask nothing of the card, and then the saves: a new request is not an old one.
    assert power_off("45 0 0 services", "20 0 1 away", "60 1 1 -") is None, "a request that has only begun to wait"
    near(power_off("45 0 0 services", "100 0 1 away"), 75, "wait")
    # A service that holds on to its limit of 60 s must not cost the time to write the saves.
    assert power_off("75 0 0 services", "50 0 0 away") is None, "the quiet before it was put away counts"
    near(power_off("75 0 0 services", "100 0 0 away"), 135, "quiet")
    near(power_off("10 5 1 services", "20 5 1 away", "100 0 1 -"), 60, "wait")
    # Only the second card is stuck: the first one has all its time, and the second is given up on at once.
    assert power_off("75 0 0 services", "50 1 1 away", second="1") is None, "the second card's request ends the wait"
    near(power_off("40 1 1 away", "10 0 0 second", second="1"), 40, "wait")
    # The time the first one takes is not the second one's quiet.
    assert power_off("90 5 1 away", "50 0 0 second") is None, "the quiet before the second was put away counts"
print("ok - when a power off gives up on the card")
