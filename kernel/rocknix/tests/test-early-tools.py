#!/usr/bin/env python3
"""The early archive's smaller BusyBox lacks nothing that a script run from that archive calls."""
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]
STOCK = ROOT / "kernel/rocknix/stock-root"
recipe = (ROOT / "tools/system/early.sh").read_text()
listed = re.sub(r"#.*", "", (ROOT / "tools/system/early-tools-off.txt").read_text()).split()
assert len(listed) == len(set(listed))
assert recipe.count(" /recipe/early-tools-off.txt)") == 1
assert 'grep -qx "CONFIG_$option=y" src/.config' in recipe
assert 'ln -s busybox usr/bin/bc' not in recipe
assert 'echo "$applets  ../applets" | sha256sum -c -' in recipe

NAMES = {"FLASH_ERASEALL": "flash_eraseall", "NBDCLIENT": "nbd-client", "ETHER_WAKE": "ether-wake"}
gone = {NAMES.get(option, option.lower()) for option in listed
        if not option.startswith("FEATURE_") and option not in ("SHOW_USAGE", "UNICODE_SUPPORT")}
# Other names of the programs that go.
gone |= {"dc", "vim", "more"}

SCRIPTS = [STOCK / name for name in (
    "bird-early.sh", "bird-card-mode.sh", "bird-card-update.sh", "bird-card-apply.sh", "bird-release-loader.sh",
    "mount-storage.sh", "post-flash.sh")] + [ROOT / "tools/system/early-fsck.sh"]


def called(text):
    """Every word where a command can stand, also behind busybox and in a trap or an eval."""
    text = "\n".join(re.sub(r"(^|\s)#.*", "", line) for line in text.replace("\\\n", " ").splitlines())
    return set(re.findall(r"(?<![\w./$-])([a-z][\w-]*)(?![\w/.=-])", text))


for script in SCRIPTS:
    text = script.read_text()
    words = called(text)
    assert {"mount", "sync", "rm", "exec"} & words, script
    allowed = set()
    assert not (words & gone) - allowed, (script.name, sorted(words & gone))

# The kinds of file system the start mounts keep their names.
for kind in ("FAT", "EXFAT", "EXT", "SQUASHFS"):
    assert "FEATURE_VOLUMEID_" + kind not in listed, kind
# What /init, the card mode and a rescue need by name stays.
for kept in ("ASH", "MOUNT", "UMOUNT", "SWITCH_ROOT", "LOSETUP", "INSMOD", "STAT", "SHA256SUM", "MD5SUM", "TAR", "GUNZIP", "SETSID",
             "CTTYHACK", "REBOOT", "POWEROFF", "DD", "AWK", "SED", "GREP", "MOUNTPOINT", "MKNOD", "CHROOT", "BLOCKDEV", "DMESG"):
    assert kept not in listed, kept
print(f"ok - {len(gone)} programs go, and none of {len(SCRIPTS)} early scripts calls one")

# The overlay checks the binary itself. Exercise its shell case against
# the reproducible 55-applet build and a digest that differs by one bit.
overlay = (ROOT / "kernel/rocknix/build-stock-root-early-initramfs.sh").read_text()
start = overlay.index('case "$busybox_sha" in')
gate = overlay[start:overlay.index("esac", start) + 4]
digest = "8678efdc8d6f8390da6d207182562013ba28bc8dad2263e1ebc504bafa50a2b6"
for value, status in ((digest, 0), (f"{int(digest, 16) ^ 1:064x}", 1)):
    result = subprocess.run(["sh", "-c", 'fail() { exit 1; }\nbusybox_sha=$1\n' + gate, "gate", value])
    assert result.returncode == status
