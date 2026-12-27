#!/bin/sh
# Drop what no program on this device reads (README, "Image size").
# Usage: prune.sh READELF, in the root of the SYSTEM staging tree.
# Every name must exist, so an upstream rename needs a new decision.
set -eu
readelf=$1
systemd=usr/lib/systemd

# bird-init is PID 1. Of systemd's programs only udev, its database compiler,
# the sysctl step of its rule for new network interfaces and the three
# on-demand network daemons still run. Everything else linked to
# systemd's private library is a client or helper of a manager that is gone.
keep=" usr/bin/udevadm usr/bin/systemd-hwdb $systemd/systemd-resolved $systemd/systemd-timesyncd $systemd/systemd-rfkill $systemd/systemd-sysctl "
for file in $keep; do test -x "$file"; done
test ! -L usr/bin/udevadm
private=$(find "$systemd" -maxdepth 1 -name 'libsystemd-shared-*.so')
test -f "$private"
dropped=0
for file in usr/bin/* usr/sbin/* "$systemd"/*; do
    if [ ! -f "$file" ] || [ -L "$file" ] || [ "$file" = "$private" ]; then continue; fi
    case $keep in *" $file "*) continue ;; esac
    "$readelf" -d "$file" 2>/dev/null | grep -qF "Shared library: [${private##*/}]" || continue
    rm "$file"
    dropped=$((dropped + 1))
done
# journald, logind, tmpfiles and the client tools are always there.
[ "$dropped" -ge 10 ] || { echo "prune: found only $dropped systemd programs" >&2; exit 1; }
for file in systemd-journald systemd-logind; do test ! -e "$systemd/$file"; done
test -x "$systemd/systemd" && test -x "$systemd/systemd-udevd"
# Names that pointed at a dropped program.
find usr/bin usr/sbin "$systemd" -maxdepth 1 -type l | while IFS= read -r link; do
    case $(readlink "$link") in
        systemd-*|../lib/systemd/systemd-*|/usr/lib/systemd/systemd-*) [ -e "$link" ] || rm "$link" ;;
    esac
done

# nss_systemd looks up users of the manager's dynamic services over its
# socket. Every account here is in /etc/passwd.
rm usr/lib/libnss_systemd.so.2
sed -E -i.old '/^(passwd|group|shadow|gshadow):/s/( \[SUCCESS=merge\])? systemd$//' etc/nsswitch.conf
rm etc/nsswitch.conf.old
if grep -q systemd etc/nsswitch.conf; then exit 1; fi
grep -Eq '^passwd:[[:space:]]+files$' etc/nsswitch.conf
grep -Eq '^group:[[:space:]]+files$' etc/nsswitch.conf

# udev rules for optical drives, tapes, raw flash, cameras, security keys,
# servers and a systemd console unit, with the helpers only they call. No
# program here reads their links or properties. Each udevd start parses them.
for rule in 60-cdrom_id 60-dmi-id 60-fido-id 60-infiniband 60-persistent-storage-mtd \
    60-persistent-storage-tape 60-persistent-v4l 64-btrfs 70-camera 70-memory 75-probe_mtd \
    90-iocost 90-vconsole; do
    rm "usr/lib/udev/rules.d/$rule.rules"
done
for helper in cdrom_id dmi_memory_id fido_id iocost mtd_probe v4l_id; do
    rm "usr/lib/udev/$helper"
    if grep -rn "$helper" usr/lib/udev/rules.d; then exit 1; fi
done

# A rule may name a systemd program by path.
grep -rhoE '/usr/lib/systemd/systemd-[a-z-]+' usr/lib/udev/rules.d | sort -u | while IFS= read -r file; do
    test -x ".$file" || { echo "prune: a udev rule runs $file" >&2; exit 1; }
done

# Tools nothing here calls, and no port in PortMaster's library (docs/COMPONENTS.md,
# "First cuts"). A set that matches nothing was renamed or is already gone.
drop() {
    set_name=$1
    shift
    found=0
    for file; do
        if [ -e "$file" ] || [ -L "$file" ]; then
            rm -r "$file"
            found=$((found + 1))
        fi
    done
    [ "$found" -gt 0 ] || { echo "prune: nothing left of $set_name" >&2; exit 1; }
    echo "prune: $set_name, $found files"
}
drop 'keymap tools' usr/bin/chvt usr/bin/deallocvt usr/bin/dumpkeys usr/bin/fgconsole \
    usr/bin/getkeycodes usr/bin/kbd* usr/bin/loadkeys usr/bin/loadunimap usr/bin/mapscrn \
    usr/bin/openvt usr/bin/psf* usr/bin/setkeycodes usr/bin/setleds usr/bin/setmetamode \
    usr/bin/setvtrgb usr/bin/showconsolefont usr/bin/showkey usr/bin/unicode_*
drop 'Bluetooth test tools' usr/bin/bluemoon usr/bin/btattach usr/bin/btmon usr/bin/hex2hcd usr/bin/isotest \
    usr/bin/l2ping usr/bin/l2test usr/bin/mpris-proxy usr/bin/rctest
drop 'PipeWire test tools' usr/bin/spa-* usr/bin/pw-cat usr/bin/pw-play usr/bin/pw-record \
    usr/bin/pw-midi* usr/bin/pw-dsdplay usr/bin/pw-encplay usr/bin/pw-reserve usr/bin/pw-dot \
    usr/bin/pw-profiler usr/bin/pw-loopback
drop 'traffic tools' usr/sbin/arpd usr/sbin/bridge usr/sbin/ctstat usr/sbin/dcb usr/sbin/devlink \
    usr/sbin/genl usr/sbin/lnstat usr/sbin/nstat usr/sbin/rdma usr/sbin/routel usr/sbin/rtacct \
    usr/sbin/rtmon usr/sbin/rtstat usr/sbin/tc usr/sbin/tipc usr/sbin/vdpa
drop bsdtar usr/bin/bsdtar usr/bin/bsdcat usr/bin/bsdcpio usr/bin/bsdunzip
drop iw usr/sbin/iw
drop socat usr/bin/socat* usr/bin/filan usr/bin/procan
drop 'netlink library' usr/lib/libnl-*.so* usr/lib/libnl.so*
find usr/bin usr/sbin usr/lib usr/libexec -type f \( -perm -100 -o -name '*.so*' \) \
    -exec "$readelf" -d {} + 2>/dev/null | grep -F 'Shared library: [libnl' >&2 &&
    { echo "prune: a program still links to the netlink library" >&2; exit 1; }

# Nothing calls these, and no start script of PortMaster's 1,553 ports does
# (checked 2026-12-23). No program opens the PCI and USB name lists: udev's
# database is already compiled. Ports that want DejaVu bring their own copy,
# and a request for a serif gets the sans face.
drop 'pip installer and turtle' usr/lib/python3.12/ensurepip usr/lib/python3.12/turtledemo \
    usr/lib/python3.12/turtle.pyc
drop 'hardware name lists' usr/share/hwdata/pci.ids usr/share/hwdata/usb.ids
drop 'serif and thin fonts' usr/share/fonts/dejavu/DejaVuSerif* \
    usr/share/fonts/dejavu/DejaVuSans-ExtraLight.ttf

# Only bird-kiosk uses libinput, for keyboards and plain mice, and libinput parses every
# file of exceptions for mice, touchpads and laptops when it opens its first device.
test -f usr/share/libinput/10-generic-keyboard.quirks
find usr/share/libinput -type f ! -name 10-generic-keyboard.quirks -delete

# There is no console login, so nothing loads a keymap or a console font.
# Keep setfont's default for a diagnostic tty.
rm -r usr/share/keymaps usr/share/consoletrans usr/share/unimaps
find usr/share/consolefonts -type f ! -name 'default8x16.psfu*' -delete
find usr/share/consolefonts -depth -mindepth 1 -type d -empty -delete
