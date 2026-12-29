#!/usr/bin/env python3
"""A new card's first starts on an emulated ARM64 machine, when the welcome's quail flies in
as the first picture (apps/welcome/README.md): the welcome, then the card's theme with
nothing of ours in between, and the theme written into the start afterwards.

usage: check-welcome-guest.py IMAGE ROOT PYTHON_ROOT [--only WORD] [--keep DIR]

IMAGE, ROOT and PYTHON_ROOT, the card and the stand-ins are check-themes-guest.py's: the
supervisor, bird-scope and themes.py are the ones shipped. Also stood in here: the program
the card starts with, which does in /run/bird and on the card what
launcher/bird-welcome-first.h does (test-welcome-start.py runs that one), and the welcome.
"""
import argparse
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("guest", ROOT/"tools/cloud/check-themes-guest.py")
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)
t, u = G.t, G.u

FIRST = r"""
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#define STATE "/sysroot/storage/bird-data/Bird/state/"
static void put(const char *name, const char *text)
{
    char path[80];
    snprintf(path, sizeof(path), "/run/bird/%s", name);
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    write(fd, text, strlen(text));
    close(fd);
}
int main(void)
{
    char look[40] = "", marker[48];
    put("bird-first-frame-ready", "");
    while (access("/run/bird/application-contract-ready", F_OK))
        usleep(20000);
    int fd = open(STATE "start-look", O_RDONLY), n = read(fd, look, sizeof(look) - 1);
    look[n < 0 ? 0 : n] = 0;
    look[strcspn(look, " \n")] = 0;
    int mark = !unlink(STATE "welcome");
    put("welcome-start", "");
    printf("GUEST early welcome mark %d look %s\n", mark, look);
    fflush(stdout);
    snprintf(marker, sizeof(marker), "%s\n", look);
    put("bird-first-frame-ready", *look ? marker : "");
    if (mark) {
        put("welcome-landed", "");
        put("bird-launch-request", "welcome\n");
    }
    put("bird-launch-action", mark ? "23\n" : "13\n");
    return mark ? 23 : 13;
}
"""

# The welcome: says how it was asked. with welcome=hang it stays up, to be cut.
WELCOME = r"""#!/bin/bash
echo "GUEST welcome $*" >/dev/console
read -r line </proc/cmdline
case $line in *" welcome=hang"*) sleep 3; echo "GUEST press -" >/dev/console; exec sleep 60 ;; esac
"""

# A menu's step that makes the card a new one and takes the power away.
NEW = r"""new:*)
	state=/storage/bird-data/Bird/state
	echo 1 >$state/welcome; echo en >$state/language; look=${step#*:}; [ $look = - ] && look=; printf '%s\n' "$look" >$state/start-look; echo 0 >$state/home-retry
	sync; busybox poweroff -f ;;
stay) sleep 30; exit 11 ;;
crash)"""


def make(work, image, system, python):
    G.MENU = G.MENU.replace("\ncrash)", "\n" + NEW, 1)
    made = G.make(work, image, system, python)
    root = work/"root"
    (root/"usr/bin/bird-welcome").write_text(WELCOME)
    (root/"usr/bin/bird-welcome").chmod(0o755)
    (made/"system").unlink()
    subprocess.run(["mksquashfs", root, made/"system", "-comp", "lz4", "-all-root", "-no-progress", "-quiet"],
                   check=True, stdout=subprocess.DEVNULL)
    return made


def new_card(card, work, look):
    """What the page writes: the state of a new card, and the first program in its start."""
    card.boot(f"new:{look},off", "early=13")
    path, archive = card.archive()
    G.cc(work/"first", work/"first.c", "-static")
    signed, late = u.apart((card.tree/"bird-releases/v1"/t.ARCHIVE).read_bytes())
    first = u.together(t.with_theme(signed, {"menu": (work/"first").read_bytes()}), late)
    (card.folder/"first.cpio.gz").write_bytes(first)
    name = f"/{u.THEMES}/v1/{t.WELCOME_START}-1.cpio.gz"
    selector = (card.tree/u.SELECTOR).read_text().replace(f"/bird-releases/v1/{t.ARCHIVE}", name)
    (card.folder/"selector").write_text(selector)
    for folder in (u.THEMES, f"{u.THEMES}/v1"):
        subprocess.run(["mmd", "-D", "s", "-i", card.folder/"bird", f"::{folder}"], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for file, target in (("first.cpio.gz", name), ("selector", f"/{u.SELECTOR}")):
        subprocess.run(["mcopy", "-o", "-i", card.folder/"bird", card.folder/file, "::"+target], check=True)


def first_start(card, plan, more=""):
    """The first start of a new card: the welcome, then the theme, and never our menu."""
    card.boot(plan, "early=13 " + more)
    card.says("GUEST early welcome mark 1 look plain", "GUEST welcome", "GUEST later plain-1")
    card.need(any("GUEST welcome" in x and "--landed" in x for x in card.said), "not told that he landed")
    card.need(not any("GUEST later ours" in x or "GUEST early ours" in x for x in card.said), "our menu came")
    return card


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("image", "root", "python"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--only", default="")
    parser.add_argument("--keep", type=Path)
    args = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix="bird-welcome-"))
    failed = 0

    def case(name, act, look="plain"):
        nonlocal failed
        if args.only not in name:
            return
        card = G.Card(made, work/name.replace(" ", "-"))
        try:
            (work/"first.c").write_text(FIRST)
            new_card(card, work, look)
            act(card)
            print("ok  ", name, flush=True)
        except (AssertionError, subprocess.CalledProcessError, ValueError) as error:
            failed += 1
            print("FAIL", name, error, flush=True)

    def written_at_power_off(card):
        first_start(card, "off")
        card.starts("plain-1")
        card.boot("off", "early=13").says("GUEST early plain number 1", "GUEST later plain-1 off")

    def written_behind_the_menu(card):
        first_start(card, "stay").starts("plain-1")
        card.boot("off", "early=13").says("GUEST early plain number 1", "GUEST later plain-1 off")

    def power_lost_in_the_welcome(card):
        card.boot("off", "early=13 welcome=hang", cut=0.1).says("GUEST early welcome mark 1", "GUEST welcome")
        path, _ = card.archive()
        card.need("welcome-1" in path, "the start changed before the welcome was over")
        card.boot("off", "early=13").says("GUEST early welcome mark 0 look plain", "GUEST later plain-1 off")
        card.need(not any("GUEST welcome" in x or "GUEST later ours" in x for x in card.said), "it greeted again")
        card.starts("plain-1")

    def no_theme_chosen(card):
        card.boot("off", "early=13").says("GUEST early welcome mark 1", "GUEST welcome", "GUEST later ours off")
        card.starts(None)
        card.boot("off", "early=13").says("GUEST early ours", "GUEST later ours off")
        card.need(not any("GUEST welcome" in x for x in card.said), "it greeted again")

    try:
        made = make(work, args.image, args.root, args.python)
        case("theme written at power off", written_at_power_off)
        case("written behind the first menu", written_behind_the_menu)
        case("power lost in the welcome", power_lost_in_the_welcome)
        case("no theme chosen", no_theme_chosen, "-")
        print("FAILED" if failed else "ok")
        return failed
    finally:
        if args.keep:
            args.keep.mkdir(parents=True, exist_ok=True)
            for log in work.glob("*/log"):
                shutil.copy(log, args.keep/f"{log.parent.name}.txt")
        shutil.rmtree(work)


if __name__ == "__main__":
    sys.exit(main())
