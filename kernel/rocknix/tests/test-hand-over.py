#!/usr/bin/env python3
"""bird-hand-over.c with real system calls on scratch folders: when it links the
modules itself, whose menu it accepts, what it deletes and what it moves.
switch_root itself runs in tools/cloud/check-two-lines.py."""
import os
from pathlib import Path
import shutil
import subprocess
from host_wait import process_wait
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT/"kernel/rocknix/stock-root/bird-hand-over.c"
BASE = "/usr/lib/kernel-overlays/base/lib"
DRIVER = r'''
#define BIRD_HOST
#include "%s"
#include <string.h>
int main(int argc, char **argv)
{
    (void)argc;
    if (!strcmp(argv[1], "link")) return !link_modules(argv[2]);
    if (!strcmp(argv[1], "menu")) return !menu_alive();
    if (!strcmp(argv[1], "done")) return !menu_done();
    if (!strcmp(argv[1], "over")) return hand_over(argv[2]);
    if (!strcmp(argv[1], "delete")) { delete_all(folder(HERE, argv[2], 0, 0)); return 0; }
    if (!strcmp(argv[1], "device")) return !(device(argv[2], FOLDER) && !device(argv[2], FILE));
    (void)switch_root;
    return 9;
}
'''


def tree(root):
    for name in ("run", "storage"):
        (root/name).mkdir(parents=True)
    return root/"storage/.cache/kernel-overlays", root/"storage/.config/firmware", root/"run/kernel-overlays"


def full(*folders):
    for f in folders:
        f.mkdir(parents=True)


# Name: what is on the card, and whether the program may make the link.
def case_absent(root, conf, firmware, link): return True
def case_empty(root, conf, firmware, link): full(conf, firmware); return True
def case_other(root, conf, firmware, link): full(conf); (conf/"README").touch(); (conf/"conf").touch(); return True
def case_hidden(root, conf, firmware, link): full(conf, firmware); (firmware/".x").touch(); (conf/".x.conf").touch(); return True
def case_module(root, conf, firmware, link): full(conf); (conf/"a.conf").touch()
def case_firmware(root, conf, firmware, link): full(firmware); (firmware/"a.bin").touch()
def case_firmware_folder(root, conf, firmware, link): full(firmware/"rtl")
def case_module_link(root, conf, firmware, link): full(conf); (conf/"a.conf").symlink_to("missing")
def case_firmware_link(root, conf, firmware, link): full(firmware); (firmware/"a").symlink_to("missing")
def case_config_link(root, conf, firmware, link): (root/"storage/.config").symlink_to("/not-present")
def case_folder_link(root, conf, firmware, link): full(conf.parent); conf.symlink_to(root/"run")
def case_not_folder(root, conf, firmware, link): full(firmware.parent); firmware.touch()
def case_storage_link(root, conf, firmware, link): (root/"storage").rmdir(); (root/"storage").symlink_to("run")
def case_no_storage(root, conf, firmware, link): (root/"storage").rmdir()
def case_run_link(root, conf, firmware, link): (root/"run").rmdir(); (root/"run").symlink_to("storage")
def case_there(root, conf, firmware, link): full(link); (link/"old").write_text("preserve")
def case_there_link(root, conf, firmware, link): link.symlink_to("/not-present")
def case_many(root, conf, firmware, link):
    full(conf)
    for n in range(300):
        (conf/f"file-{n:04d}-with-a-long-name-so-that-several-reads-are-needed").touch()
    (conf/"last.conf").touch()


def main():
    if sys.platform != "linux":
        print("SKIP: needs Linux system calls")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-hand-over-") as t:
        tmp = Path(t).resolve()
        (tmp/"driver.c").write_text(DRIVER % SOURCE)
        pid_file, action = tmp/"pid", tmp/"action"

        def build(name, kernel):
            subprocess.run(["clang", "-Wall", "-Wextra", "-Werror", "-O1", "-fsanitize=address,undefined",
                            f'-DPID_FILE="{pid_file}"', f'-DACTION_FILE="{action}"', f'-DKERNEL="{kernel}"', "-o", tmp/name, tmp/"driver.c"], check=True)
            return lambda *a, **k: subprocess.run([tmp/name, *map(str, a)], **k).returncode
        ours, other = build("with-ours", os.uname().release), build("with-other", os.uname().release[:-1])
        cases = {n[5:]: f for n, f in globals().items() if n.startswith("case_")}
        for name, change in cases.items():
            root = tmp/name
            conf, firmware, link = tree(root)
            expected = change(root, conf, firmware, link)
            for run, linked in ((other, False), (ours, expected)):
                assert run("link", root) == (0 if linked else 1), name
                if linked:
                    assert os.readlink(link) == BASE
                elif name == "there":
                    assert (link/"old").read_text() == "preserve"
                elif name == "there_link":
                    assert os.readlink(link) == "/not-present"
                else:
                    assert not os.path.lexists(link), name
        print(f"ok   {len(cases)} cards: the link, or everything left to the script")

        me = os.getpid()
        gone = subprocess.Popen(["true"])
        process_wait(gone, "already-ended fixture exit")
        for text, alive in ((f"{me}\n", True), (f"{me}", False), (f"{me}\n1\n", False), (f"0{me}\n", False), ("0\n", False),
                            ("", False), ("\n", False), (f"-{me}\n", False), (f"{me} \n", False), ("9"*30 + "\n", False),
                            (f"{gone.pid}\n", False)):
            pid_file.write_text(text)
            assert ours("menu") == (0 if alive else 1), text
        pid_file.unlink()
        assert ours("menu") == 1
        assert ours("over", tmp/"empty") == 2
        assert ours("done") == 1
        action.mkdir()
        assert ours("done") == 1
        action.rmdir()
        action.write_text("10\n")
        assert ours("done") == 0
        action.unlink()
        print("ok   a menu that is alive or left its action, and every other record left to bird-early.sh")

        old = tmp/"old"
        for n in range(400):
            full(old/f"a{n % 7}/b/c{n}")
            (old/f"a{n % 7}/b/c{n}/f").write_text("x")
            (old/f"applet-{n}").symlink_to("/usr/bin/busybox")
        (tmp/"outside").mkdir()
        (tmp/"outside/kept").touch()
        (old/"link").symlink_to(tmp/"outside")
        assert ours("delete", old) == 0 and not list(old.iterdir()) and (tmp/"outside/kept").exists()
        assert ours("device", old) == 0 and ours("device", tmp/"missing") == 1
        print("ok   the early files go, nothing behind a link does")

        # In a mount namespace of its own: another mount is not entered, and the four moves.
        pid_file.write_text(f"{me}\n")
        script = '''set -e
mount --make-rprivate /
mkdir -p "$T/m/deep/on" "$T/m/x"; mount -t tmpfs t "$T/m/deep/on"; : >"$T/m/deep/on/kept"
"$T/with-ours" delete "$T/m"; [ -e "$T/m/deep/on/kept" ]; [ ! -e "$T/m/x" ]
R=$T/newroot; mkdir -p "$R"; mount -t tmpfs t "$R"; mkdir "$R/dev" "$R/proc" "$R/sys" "$R/run" "$R/storage"
mount -t tmpfs t /run
for f in dev proc sys run; do mountpoint -q /$f || mount -t tmpfs t /$f; done
s=0; "$T/with-ours" over "$R" || s=$?
echo "status $s"
[ "$(readlink "$R/run/kernel-overlays")" = %s ] && [ -e "$R/proc/self/mountinfo" ] && [ -c "$R/dev/null" ] && echo moved
''' % BASE
        for menu in ("runs", "has asked for a game and ended", "ended without a word"):
            if menu != "runs":
                pid_file.write_text(f"{gone.pid}\n")
                action.write_text("10\n") if "game" in menu else action.unlink()
            answer = subprocess.run(["unshare", "-m", "sh", "-c", script], env=dict(os.environ, T=str(tmp), ASAN_OPTIONS="detect_leaks=0"), text=True, capture_output=True) \
                if shutil.which("unshare") and not os.geteuid() else None
            if answer is None or "unshare failed" in answer.stderr:
                print("skip - no mount namespace here for the moves")
                break
            assert ("status 2" if "word" in menu else "status 0\nmoved") in answer.stdout, (menu, answer.stdout, answer.stderr)
            print(f"ok   the menu {menu}: " + ("/init does it" if "word" in menu else "/dev, /proc, /sys and /run move, another mount stays whole"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
