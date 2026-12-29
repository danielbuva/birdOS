#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Mark a temporary copy of bird-kit.c for measuring an app on a development unit."""
from pathlib import Path
import sys

# Only timestamps before the ready point. Opening a pipe, waking the reader or
# writing diagnostic text earlier would change the very interval we measure.
PROBE = r'''
static struct {
    long long start, open, opened, first, shown, ready, button, response;
    int pid, code;
} trial;

static long long trial_time(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (long long)t.tv_sec * 1000000000 + t.tv_nsec;
}

__attribute__((constructor)) static void trial_start(void)
{
    trial.start = trial_time();
}

static void trial_report(void)
{
    trial.pid = getpid();
    int fd = open("/run/bird-lab/app-time", O_WRONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (fd >= 0) {
        ssize_t n = write(fd, &trial, sizeof(trial));
        (void)n;
        close(fd);
    }
}

static void trial_shown(void)
{
    if (!trial.ready) {
        trial.shown = trial_time();
        if (!trial.first)
            trial.first = trial.shown;
    } else if (trial.button && !trial.response) {
        trial.response = trial_time();
        trial_report();
    }
}
'''


def marked(source):
    """Refuse a moved or ambiguous insertion point, including a second pass."""
    edits = [
        ("void kit_show(void)\n{", PROBE, ""),
        ("    if (on_show)\n        on_show();", "", "\n    trial_shown();"),
        ("bool kit_open(int flags)\n{", "", "\n    trial.open = trial_time();"),
        ("    bool ok = kit_open_on(fd, flags);\n    close(fd);", "", "\n    trial.opened = trial_time();"),
        ("        int ready = poll(files, (nfds_t)n, wait);",
         """        if (!trial.ready && trial.first && wait && !asleep) {
            trial.ready = trial_time();
            trial_report();
        }
""", ""),
        ("            struct kit_event event = pending[0];", "", """
            if (trial.ready && event.type == KIT_PRESS && !trial.button) {
                trial.button = trial_time();
                trial.code = event.code;
            }"""),
    ]
    if "trial_report(" in source:
        raise ValueError("this kit is already marked")
    for anchor, before, after in edits:
        if source.count(anchor) != 1:
            raise ValueError(f"expected one occurrence of {anchor!r}")
        source = source.replace(anchor, before + anchor + after)
    return source


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("mark.py path/to/temporary/apps/kit/bird-kit.c")
    file = Path(sys.argv[1]).resolve()
    if file.samefile(Path(__file__).resolve().parents[3] / "apps/kit/bird-kit.c"):
        sys.exit("use a temporary copy of the app sources")
    file.write_text(marked(file.read_text()))
