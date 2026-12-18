#!/usr/bin/busybox sh
# First program of the isolated trial. Stands in for initramfs /init after the release is verified.
B=/usr/bin/busybox; export PATH=/usr/bin:/usr/sbin
exec </dev/null >/trial/out/pre.log 2>&1
set -ex
$B mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs -o mode=0755 devtmpfs /dev
mount -t tmpfs -o mode=755 tmpfs /run
mkdir -p /run/bird /run/systemd/system /mask
# Private nodes over anything that can reach the card, a reset or the console.
for d in mmcblk0 mmcblk0p1 mmcblk0p2 watchdog watchdog0 mem port console; do
    $B mknod -m 600 /mask/$d c 1 3; mount --bind /mask/$d /dev/$d; done
for f in /sys/power/state /sys/power/mem_sleep /proc/sysrq-trigger; do : >/mask/w; mount --bind /mask/w $f; done
# CPU mask stays fixed. Scripts see and write ordinary files.
for c in 1 2 3; do cat /sys/devices/system/cpu/cpu$c/online >/mask/cpu$c; mount --bind /mask/cpu$c /sys/devices/system/cpu/cpu$c/online; done
# Read-only views of the charger and battery. No gadget configuration.
for s in /sys/class/power_supply/*; do s=$(cd $s && pwd -P); mount --bind $s $s; mount -o remount,bind,ro $s; done
mount -t tmpfs tmpfs /sys/kernel/config
for u in sys-kernel-config.mount powerstate.service bird-usb-link.service; do ln -s /dev/null /run/systemd/system/$u; done
mount --bind /trial/unified /sys/fs/cgroup
mkdir -p /run/systemd/system.conf.d; printf '[Manager]\nDefaultCPUAccounting=yes\n' >/run/systemd/system.conf.d/trial.conf
error() { echo "mount-storage error $*"; return 1; }
mount_part() { mount -t "$4" -o "$3" "$1" "$2"; }
BIRD_RELEASE=$(cat /trial/release); export BIRD_RELEASE
set +e
( : ) ; . /flash/mount-storage.sh; r=$?
set -e
[ "$r" = 0 ]
if [ -d /sysroot/usr/lib/kernel-overlays/base/lib/modules/7.0.11 ]; then
    mount --bind /trial/modules /sysroot/usr/lib/kernel-overlays/base/lib/modules/7.0.11; fi
mount --move /flash /sysroot/flash
mount --move /storage /sysroot/storage
[ ! -x /trial/extra.sh ] || . /trial/extra.sh
for d in dev sys proc run; do $B mount --move /$d /sysroot/$d; done
$B chroot /sysroot /usr/bin/busybox sh /usr/sbin/kernel-overlays-setup
$B cut -d' ' -f1 /sysroot/proc/uptime >/trial/out/exec.uptime
echo entering
cd /sysroot
$B mount --move . /
exec $B chroot . /usr/lib/systemd/systemd
