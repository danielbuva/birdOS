#!/bin/sh
# bird-hand-rest.sh STATUS: what /init's script does when bird-hand-over answers 1 or 2. The same lines, for
# early-onward.c, which has no shell (test-early-onward.py compares the two).
BIRD_HAND_OVER=$1
if [ "$BIRD_HAND_OVER" -gt 1 ]; then
/bird-early.sh handoff
printf "bird-handoff mark=before-moves\n" >/dev/kmsg || :
/usr/bin/busybox mount --move /dev /sysroot/dev
/usr/bin/busybox mount --move /proc /sysroot/proc
/usr/bin/busybox mount --move /sys /sysroot/sys
/usr/bin/busybox mount --move /run /sysroot/run
/usr/bin/busybox rm -fr /tmp
fi
if [ "$BIRD_HAND_OVER" -ne 0 ]; then
[ ! -c /sysroot/dev/kmsg ] || printf "bird-handoff mark=overlays-enter\n" >/sysroot/dev/kmsg || :
/usr/bin/busybox chroot /sysroot /usr/bin/busybox sh /usr/sbin/kernel-overlays-setup
[ ! -c /sysroot/dev/kmsg ] || printf "bird-handoff mark=overlays-exit\n" >/sysroot/dev/kmsg || :
fi
