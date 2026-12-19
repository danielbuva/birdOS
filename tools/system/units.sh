#!/bin/sh
# Drop startup work that has no consumer on this device.
# Usage: units.sh UNITS, a complete systemd unit directory.
set -eu
units=$1

# Initramfs supplies the mounts. The card has no GPT auto-discovery, TPM,
# console login, generic update target or kernel-command-line jobs. Only
# bird-usb-link starts developer SSH. Require review of new generators.
drop_generators() {
    for name in debug fstab getty gpt-auto run ssh system-update tpm2; do
        rm "$1/systemd-$name-generator" || return 1
    done
    rmdir "$1"
}
drop_generators "$units/../system-generators"

# Leave the unit files in place and stop pulling them in at boot:
# credentials, password prompts and varlink sockets serve servers and
# containers. There is no /usr version marker, root fstab entry, huge page or
# message queue user. FUSE does not need its control filesystem. The full
# device-node pass covers what the early one creates.
for unit in systemd-udev-load-credentials.service systemd-update-done.service \
    systemd-ask-password-console.path systemd-ask-password-wall.path \
    systemd-creds.socket systemd-hostnamed.socket systemd-remount-fs.service \
    systemd-tmpfiles-setup-dev-early.service sys-fs-fuse-connections.mount \
    dev-hugepages.mount dev-mqueue.mount; do
    test -f "$units/$unit"
    rm -f "$units"/*.wants/"$unit"
done
sed -i '/^Wants=systemd-udev-load-credentials.service$/d' "$units/systemd-udevd.service"

# Keep the immutable root protected even from an explicit dependency.
rm "$units/systemd-remount-fs.service"
ln -s /dev/null "$units/systemd-remount-fs.service"

# PID 1 overlays the uninitialized file with /run/machine-id on first
# boot. The stock commit checks the read-only /etc and the symlink there.
# Expose the backing directory without its submount inside this service
# only. Never copy a shared seed ID or replace an existing installation ID.
commit=systemd-machine-id-commit.service
test -L "$units/sysinit.target.wants/$commit"
grep -qx 'Type=oneshot' "$units/$commit"
mkdir -p "$units/$commit.d"
cat >"$units/$commit.d/bird.conf" <<'EOF'
[Unit]
ConditionPathIsReadWrite=
ConditionPathIsReadWrite=/storage/.cache
ConditionPathIsMountPoint=/storage/.cache/systemd-machine-id
ConditionPathExists=/run/machine-id

[Service]
BindPaths=/storage/.cache:/storage/.cache:norbind
ExecStart=
ExecStart=/usr/bin/grep -qx uninitialized /storage/.cache/systemd-machine-id
ExecStart=/usr/bin/dd if=/run/machine-id of=/storage/.cache/systemd-machine-id conv=notrunc,nocreat,fsync status=none
EOF

# First use only. The second boot does not need a process to find that out.
for pair in machine-id:/storage/.cache/systemd-machine-id userconfig:/storage/.configured; do
    unit=${pair%%:*} done=${pair#*:} test=ConditionPathExists
    [ "$unit" = userconfig ] || test=ConditionFileNotEmpty
    mkdir -p "$units/$unit.service.d"
    printf '[Unit]\n%s=!%s\n' "$test" "$done" >"$units/$unit.service.d/once.conf"
done

# seatd only serves root processes, so its sandbox separates nothing, and
# building it costs ten times what the daemon does. Keep the sandboxes of
# services that parse untrusted data.
sed -i -E '/^(SystemCall|MemoryDeny|Restrict(Namespaces|Realtime|SUIDSGID|Address)|LockPers|NoNewPriv|IPAddress|DevicePolicy|DeviceAllow|Protect|Private|ProcSubset|CapabilityBounding)/d' "$units/seatd.service"
grep -q '^ExecStart=' "$units/seatd.service"

# The supervisor needs its storage, not the sound server and the bus. A game
# chosen before this point starts services itself.
sed -i 's/^After=rocknix-automount.service graphical.target$/After=rocknix-automount.service sysinit.target/' "$units/essway.service"
grep -qx 'After=rocknix-automount.service sysinit.target' "$units/essway.service"

# A game's scope lives outside the supervisor's unit. Stop it with the menu,
# including after a crash that left nobody else to do so.
sed -i '/^ExecStart=/a ExecStopPost=-/usr/bin/bird-scope recover' "$units/essway.service"
grep -qx 'ExecStopPost=-/usr/bin/bird-scope recover' "$units/essway.service"

# One process mounts RetroArch's six writable views instead of six.
table=$units/bird-mounts.fstab
: >"$table"
for name in joypads overlays cores assets database shaders; do
    unit=$units/tmp-$name.mount
    grep -qx "Where=/tmp/$name" "$unit"
    grep -qx 'Type=overlay' "$unit"
    printf 'none /tmp/%s overlay X-mount.mkdir,%s 0 0\n' "$name" "$(sed -n 's/^Options=//p' "$unit")" >>"$table"
    rm "$unit" "$units/rocknix.target.wants/tmp-$name.mount"
done
cat >"$units/bird-mounts.service" <<'EOF'
[Unit]
Description=Writable views of the RetroArch data
DefaultDependencies=no
After=systemd-tmpfiles-setup.service tmp.mount
Conflicts=shutdown.target
Before=shutdown.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/mount -a -T /usr/lib/systemd/system/bird-mounts.fstab
EOF
ln -sfn ../bird-mounts.service "$units/rocknix.target.wants/bird-mounts.service"
