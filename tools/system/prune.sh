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

# There is no console login, so nothing loads a keymap or a console font.
# Keep setfont's default for a diagnostic tty.
rm -r usr/share/keymaps usr/share/consoletrans usr/share/unimaps
find usr/share/consolefonts -type f ! -name 'default8x16.psfu*' -delete
find usr/share/consolefonts -depth -mindepth 1 -type d -empty -delete
