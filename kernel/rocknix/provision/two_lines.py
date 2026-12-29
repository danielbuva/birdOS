#!/usr/bin/env python3
"""Open the data partition beside the whole release check, not only its mount.

usage: two_lines.py POST_FLASH MOUNT_STORAGE

Off until TWO_LINES in payload.py is 1. Today post-flash.sh mounts
the data partition beside the release check, and then waits with the rest:
SYSTEM, /storage and the folders joined by mount-storage.sh. Here that rest
follows its mount at once, in the same worker, and the two lines meet where
they always did, before anything of the release is used.

The worker runs only text that is part of post-flash.sh, which the release
loader has checked before sourcing it. So mount-storage.sh's own text is
copied into it, for one source of the steps. Nothing from the card
is run before the release has passed, and a failed check takes all mounts
back. A step that fails is taken back too and done again the old way, one
after another, which waits, retries and names the error as before.
"""
from pathlib import Path
import sys

FUNCTIONS = r"""
# Two lines (two_lines.py): the rest of the data partition's work, in the same
# worker. Status 4 is a step after the mount that failed.
bird_data_line() {
	mount_data_images || return
	# One try. The old way below has the retries and the messages.
	mount_part() { mount -t "$4" -o "$3" "$1" "$2" 2>/dev/null; }
	error() { :; }
	mount --bind "$SYSTEM_SOURCE" "$BIRD_FLASH_ROOT/SYSTEM" &&
		mount_part "$BIRD_FLASH_ROOT/SYSTEM" /sysroot ro,loop squashfs &&
		bird_open_storage || return 4
}

# Last mounted, first gone. Only what is there, whatever a worker reached.
bird_line_undo() {
	local TARGET STATUS=0
	for TARGET in /storage/media /storage/roms /storage/bird-data /storage /sysroot \
			"$BIRD_FLASH_ROOT/SYSTEM" /run/bird-data "$BIRD_DATA_MOUNT"; do
		grep -q " $TARGET " /proc/mounts || continue
		# bird-tables may still be reading on the data partition, for some hundredths of a second.
		umount "$TARGET" 2>/dev/null || { usleep 200000 2>/dev/null && umount "$TARGET"; } || STATUS=1
	done
	return $STATUS
}

bird_open_storage() {
"""

JOIN = r"""if [ "$BIRD_MOUNT_STATUS" = 0 ]; then
	BIRD_LINE_OPEN=1
elif [ "$BIRD_MOUNT_STATUS" = 4 ] && bird_line_undo; then
	printf 'bird-init data_line=again\n' >/dev/kmsg || :
	BIRD_MOUNT_STATUS=0
	mount_data_images || BIRD_MOUNT_STATUS=$?
fi
"""

# mount-storage.sh asks for bird-ready's files early. In the worker that would hold
# /storage open while a failed check takes the mounts back, so it waits for the verdict.
WARM = """# Ask for bird-ready's small files and the menu's shell beside the rest. A hint: nothing
# waits for it, it changes nothing, and a start without it is only slower (early-warm.c).
[ ! -x /usr/sbin/bird-warm ] || /usr/sbin/bird-warm /storage /birddata /sysroot /flash/bird &
"""

# /init's own steps for what is open already.
FINISH = r"""if [ "$BIRD_LINE_OPEN" = 1 ]; then
@WARM@@CLICK@	mount_sysroot() { :; }
	mount_storage() { :; }
	export BIRD_DATA_MOUNT BIRD_STORAGE_REL BIRD_RELEASE
	return 0
fi

"""


def clicks(hook):
    """post-flash.sh's lines for menu clicks, for a partition that has moved already."""
    start = "[ ! -f \"$BIRD_DATA_MOUNT/Bird/state/click-level\" ] || (\n"
    if hook.count(start) != 1:
        raise ValueError("post-flash.sh starts the menu clicks in another way")
    lines = (start + hook.split(start)[1].split("\n)\n")[0] + "\n)\n").replace("$BIRD_DATA_MOUNT", "/run/bird-data")
    return "\t# Menu clicks, as below.\n" + "".join("\t" + line for line in lines.splitlines(True))


def change(text, old, new, name="post-flash.sh"):
    if text.count(old) != 1:
        raise ValueError(f"{name} changed, expected once: {old!r}")
    return text.replace(old, new)


def rewrite(hook, mount):
    """The text of post-flash.sh with both lines."""
    head, body = mount.split("\n", 1)
    if head != "#!/bin/sh" or "mount_part \"$STORAGE_IMAGE\" /storage \"loop,rw,noatime\" ext4 || {" not in body:
        raise ValueError("mount-storage.sh changed")
    body = change(body, WARM, "", "mount-storage.sh")
    if "SYSTEM_SOURCE=$BIRD_DATA_MOUNT/$BIRD_SYSTEM_REL\n" not in hook:
        raise ValueError("two lines need SYSTEM as a file on the data partition")
    end = "\t[ -f \"$STORAGE_SOURCE\" ] || return 3\n}\n"
    hook = change(hook, end, end + FUNCTIONS + body.rstrip("\n") + "\n}\n")
    hook = change(hook, "mount_data_images &\n", "BIRD_LINE=1\nbird_data_line &\n")
    joined = "wait \"$BIRD_MOUNT_PID\" || BIRD_MOUNT_STATUS=$?\n"
    hook = change(hook, joined, joined + JOIN)
    hook = change(hook, "BIRD_DATA_MOUNTED=0\nBIRD_RUNTIME", "BIRD_LINE=0\nBIRD_LINE_OPEN=0\nBIRD_DATA_MOUNTED=0\nBIRD_RUNTIME")
    unwind = "\tsync || BIRD_FAILURE_CLEAN=0\n\tif [ \"$BIRD_SYSTEM_BIND"
    hook = change(hook, unwind, "\tsync || BIRD_FAILURE_CLEAN=0\n"
                  "\tif [ \"$BIRD_LINE\" = 1 ]; then\n\t\tbird_line_undo || BIRD_FAILURE_CLEAN=0\n"
                  "\t\tBIRD_DATA_MOUNTED=0\n\tfi\n\tif [ \"$BIRD_SYSTEM_BIND")
    return change(hook, "# /flash/SYSTEM is an empty mount target", FINISH.replace("@CLICK@", clicks(hook)).replace("@WARM@", "\t" + WARM.splitlines(True)[-1].replace(
        "/birddata", "/run/bird-data")) + "# /flash/SYSTEM is an empty mount target")


def apply(hook, mount):
    Path(hook).write_text(rewrite(Path(hook).read_text(), Path(mount).read_text()))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    apply(*sys.argv[1:])
