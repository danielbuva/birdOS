#!/usr/bin/env python3
"""Press Menu and X in the SP app kit, including a grabbed nested keyboard."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]


def source():
    browser = (ROOT / "apps/browser/browse.c").read_text()
    start = browser.index("static bool dpad_shortcut(")
    return r"""
#include "bird-kit.c"
#include <assert.h>
""" + browser[start:browser.index("\n}", start) + 2] + r"""

static int calls;
static void change(void)
{
    calls++;
    assert(pad_choose(pad_choice() != PAD_STICK, NULL));
}

static void button(int code, int value)
{
    queue[queued++] = (struct input_event){.type = EV_KEY, .code = code, .value = value};
}

static void chord(int expect)
{
    queued = queue_at = 0;
    button(BTN_MODE, 1);
    button(BTN_WEST, 1);
    button(BTN_WEST, 2);
    button(BTN_WEST, 0);
    button(BTN_MODE, 0);
    assert(kit_wait(0).type == expect);
    assert(kit_wait(0).type == KIT_TIME);
    assert(!pendings && !repeat_code && !held[KIT_X] && !held[KIT_MENU]);
}

int main(void)
{
    volume = -1;
    assert(pad_choice() == PAD_PER_GAME);
    chord(KIT_TIME);
    assert(pad_choice() == PAD_STICK);
    int fd = open(BIRD_DPAD_OSD, O_CREAT | O_EXCL | O_WRONLY, 0600);
    assert(fd >= 0 && !close(fd));
    chord(KIT_TIME);  /* Under the kiosk only fixed controls change the choice. */
    assert(pad_choice() == PAD_STICK);
    assert(!unlink(BIRD_DPAD_OSD));
    kit_on_dpad(change);
    grab_wanted = true;
    chord(KIT_TIME);  /* The grab has yet to succeed. */
    assert(!calls && pad_choice() == PAD_STICK);
    grabbed = true;
    chord(KIT_POSTED); /* All five events in one read. No further input. */
    assert(calls == 1 && pad_choice() == PAD_BUTTONS);
    queued = queue_at = 0;
    button(BTN_WEST, 1);
    button(BTN_WEST, 0);
    struct kit_event key = kit_wait(0);
    assert(key.type == KIT_PRESS && key.code == KIT_X);
    assert(kit_wait(0).type == KIT_RELEASE);
    assert(kit_wait(0).type == KIT_TIME);
    assert(!unlink(BIRD_DPAD_MODE));

    /* The optional browser has its own raw input loop. */
    queued = queue_at = 0;
    button(BTN_MODE, 1);
    button(BTN_WEST, 1);
    button(BTN_MODE, 0);
    button(BTN_WEST, 0);
    button(BTN_WEST, 1);
    button(BTN_WEST, 0);
    button(BTN_MODE, 1);
    queue[queued++] = (struct input_event){.type = EV_SYN, .code = SYN_DROPPED};
    button(BTN_WEST, 1);
    for (int i = 0; i < queued; i++)
        assert(dpad_shortcut(queue + i) == (i == 1 || i == 3));
    puts("PASS SP app, kiosk, grabbed keyboard, ordinary X and browser");
    return 0;
}
"""


if __name__ == "__main__":
    cc = os.environ.get("CC") or shutil.which("cc")
    if sys.platform != "linux" or not cc:
        print("SKIP: Linux and a C compiler required")
        sys.exit(77)
    with tempfile.TemporaryDirectory(prefix="bird-kit-dpad-") as directory:
        top = Path(directory)
        (top / "test.c").write_text(source())
        kit = ROOT / "apps/kit"
        subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
                        f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"',
                        f'-DBIRD_DPAD_DIR="{top}"', f'-DBIRD_DPAD_OSD="{top}/osd-target"',
                        f"-I{kit}", top / "test.c", kit / "qrcodegen.c", "-lm", "-o", top / "test"],
                       check=True)
        subprocess.run([top / "test"], timeout=5, check=True)
