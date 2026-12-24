#!/usr/bin/env python3
"""Boot the private read-only root with disposable storage. No card passthrough."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import runpy
import select
import socket
import subprocess
import tempfile
import time

REPO = Path(__file__).resolve().parents[2]
cpio = runpy.run_path(str(REPO / "kernel/rocknix/trim/test-lean-initramfs.py"))
record = cpio["record"]
STOCK = REPO / "kernel/rocknix/stock-root"

INIT = br"""#!/bin/sh
set -ex
/usr/bin/busybox mount -t devtmpfs devtmpfs /dev
/usr/bin/busybox mount -t sysfs sysfs /sys
/usr/bin/busybox mount -t proc proc /proc
/usr/bin/busybox mount -t tmpfs tmpfs /run
/usr/bin/busybox mount -t squashfs -o loop,ro /SYSTEM /sysroot
if [ -f /STORAGE.gz ]; then
    /usr/bin/busybox gunzip -c /STORAGE.gz >/run/STORAGE
    /usr/bin/busybox mount -t ext4 -o loop,rw /run/STORAGE /sysroot/storage
else
    /usr/bin/busybox mount -t tmpfs tmpfs /sysroot/storage
fi
/usr/bin/busybox mount -t tmpfs tmpfs /sysroot/flash
/usr/bin/busybox mkdir -p /run/bird /run/systemd/system/rocknix.target.wants /sysroot/storage/.cache
/usr/bin/busybox cp -a /bird /sysroot/flash/
cd /sysroot/storage
if [ -e /fresh ]; then
    test -f .cache/systemd-machine-id && test ! -s .cache/systemd-machine-id || exit 1
    test -L .config/profile.d/999-export
    test -s .config/profile.d/095-sway
    test -s .config/profile.d/080-dual_screen_mode
    : >/run/bird/check-fresh
fi
/usr/bin/busybox mkdir -p bird-data/ROMS bird-data/MEDIA bird-data/Bird/log roms media .config/system.d
/usr/bin/busybox mount --bind bird-data/ROMS roms
/usr/bin/busybox mount --bind bird-data/MEDIA media
if [ -f /sysroot/flash/bird/route.sh ]; then
    # Populate the writable upper layer before systemd mounts the overlay.
    /usr/bin/busybox mkdir -p cores
    if [ -e /overrides ]; then
        echo 'savestate = "false"' >cores/gambatte_libretro.info
    else
        echo retained >cores/gambatte_libretro.so
    fi
fi
if [ -e /overrides ]; then
    /usr/bin/busybox mkdir -p .config/hwdb.d .config/firmware .config/retroarch
    echo fixture >.config/firmware/test.bin
    echo 'birdos:fixture' >.config/hwdb.d/90-test.hwdb
    echo ' BIRD_TEST=present' >>.config/hwdb.d/90-test.hwdb
    echo '# keep' >.config/retroarch/retroarch.cfg
    echo '# retained' >.config/system.d/fixture.conf
    echo 00112233445546778899aabbccddeeff >/run/bird/check-existing-id
    /usr/bin/busybox cp /run/bird/check-existing-id .cache/systemd-machine-id
fi
cd /
# Same pre-systemd hardware masks as mount-storage.sh.
for unit in hdmi-hotplug.path video.service sixaxis@.service systemd-rfkill.socket; do
    /usr/bin/busybox mount --bind /dev/null "/sysroot/usr/lib/systemd/system/$unit"
done
# Disable only hardware owners in this VM. Keep the boot's real storage
# and application contract services. bird-init (PID 1) runs the check as
# one extra table row in a copy bound over the image's.
/usr/bin/busybox mkdir -p /run/bird/mask
for unit in essway input powerstate rocknix-report-stats; do : >/run/bird/mask/$unit; done
/usr/bin/busybox cp /bird/check /run/bird/check
/usr/bin/busybox mount --bind /bird-init /sysroot/usr/lib/systemd/systemd
for dir in dev sys proc run; do /usr/bin/busybox mount --move /$dir /sysroot/$dir; done
/usr/bin/busybox chroot /sysroot /usr/bin/busybox sh /usr/sbin/kernel-overlays-setup
exec /usr/bin/busybox switch_root /sysroot /usr/lib/systemd/systemd
"""
SETTINGS = br"""set -eu
cfg=/storage/.config/system/configs/system.cfg
base=/storage/.config/retroarch
opt=$base/config/Gambatte/Gambatte.opt
mkdir -p "$base/config/Gambatte" /storage/roms/savestates
echo 'gambatte_custom = "keep"' >"$opt"
echo 'gambatte_gbc_color_correction = "enabled"' >>"$opt"
echo 'input_enable_hotkey_btn = "12"' >>"/tmp/joypads/H700 Gamepad.cfg"
echo 'touch /tmp/invalid-controller-command' >>"/tmp/joypads/H700 Gamepad.cfg"
echo 'input_save_state_btn = "19"' >>"$base/retroarch.cfg"
echo 'video_shader_user_setting = "keep"' >>"$base/retroarch.cfg"
echo 'netplay_user_setting = "keep"' >>"$base/retroarch.cfg"
echo 'video_smooth = "old"' >>"$base/retroarch.cfg"
# A directory occupying the former program path must be immaterial.
mkdir /tmp/.retroarch.cfg.sed
generate() {
    /usr/bin/setsettings.sh gb /storage/roms/GB/Lab.gb gambatte --controllers= --autosave= --snapshot=
    grep -qx 'gambatte_custom = "keep"' "$opt"
    grep -qx 'gambatte_gbc_color_correction = "enabled"' "$opt"
    grep -qx 'bird_auto_hotkeys = "true"' /tmp/.retroarch.cfg
    ! grep -q '^input_.*_btn = ' /tmp/.retroarch.cfg || exit 1
    grep -qx 'input_save_state_btn = "19"' "$base/retroarch.cfg"
    grep -qx 'video_shader_user_setting = "keep"' "$base/retroarch.cfg"
    grep -qx 'netplay_user_setting = "keep"' "$base/retroarch.cfg"
    grep -qx 'video_shader_dir = "/tmp/shaders"' "$base/retroarch.cfg"
    if grep -q '^video_smooth =' "$base/retroarch.cfg"; then exit 1; fi
    test ! -e /tmp/invalid-controller-command
    test "$(grep -c '^video_ctx_scaling =' /tmp/.retroarch.cfg)" = 1
}
generate
test "$(wc -l <"$opt")" = 2
cp /tmp/.retroarch.cfg /tmp/generated
generate
cmp /tmp/generated /tmp/.retroarch.cfg
mkdir -p /storage/.config/profile.d
echo 'get_setting() { case "$1" in system.autohotkeys) echo 1 ;; smooth) echo custom ;; esac; }' >/storage/.config/profile.d/lab
generate
grep -qx 'video_smooth = "custom"' /tmp/.retroarch.cfg
rm /storage/.config/profile.d/lab
echo 'gb.renderer.colorization=SGB' >>"$cfg"
echo 'gb.integerscale=1' >>"$cfg"
echo 'gb.smooth=true' >>"$cfg"
generate
grep -qx 'gambatte_gb_colorization = "SGB"' "$opt"
grep -qx 'video_scale_integer = "0"' /tmp/.retroarch.cfg
grep -qx 'video_smooth = "true"' /tmp/.retroarch.cfg
# Compare the indexed and per-title readers with the generator's argv[0].
# Retain the legacy bare value on disk across a sequence of sessions.
echo netplay.mode=client >>"$cfg"
echo global.netplay.mode=spectator >>"$cfg"
session() {
    BIRD_NETPLAY_MODE="$1" bash -c '
        . /etc/profile.d/001-functions
        test "$(get_setting netplay.mode gb Lab.gb)" = "$1"
    ' /usr/bin/setsettings.sh "$2"
}
session host host
session "" spectator
echo 'gb["Lab.gb"].renderer.colorization=GBC' >>"$cfg"
session host host
session "" spectator
echo 'gb["Lab.gb"].netplay.mode=client' >>"$cfg"
session host client
generate
test "$(wc -l <"$opt")" = 3
grep -qx 'gambatte_gb_colorization = "GBC"' "$opt"
(
    . /etc/profile.d/001-functions
    # Exercise the same publisher over the mounted STORAGE filesystem.
    # With --fresh --packs this is ext4; the ordinary guest uses tmpfs.
    mount_type=$(awk '$2=="/storage" {print $3}' /proc/mounts)
    echo "settings publication filesystem: $mount_type"
    retained_cfg=$(sha256sum "$cfg")
    test_dir=$(mktemp -d "${cfg%/*}/.bird-settings-test.XXXXXX")
    J_CONF=$test_dir/system.cfg
    echo 'netplayXmode=retain' >"$J_CONF"
    echo 'netplay.mode=host' >>"$J_CONF"
    before=$(stat -c%i "$J_CONF")
    del_setting absent
    test "$(stat -c%i "$J_CONF")" = "$before"
    trap 'rm -rf -- "$test_dir"; touch /tmp/caller-trap' EXIT
    del_setting netplay.mode
    grep -qx 'netplayXmode=retain' "$J_CONF"
    test "$(wc -l <"$J_CONF")" = 1
    set_setting gb.shader 'My & filter' &
    pid1=$!
    set_setting audio.volume 30 &
    pid2=$!
    wait "$pid1"
    wait "$pid2"
    grep -Fxq 'gb.shader=My & filter' "$J_CONF"
    grep -Fxq 'audio.volume=30' "$J_CONF"
    cp "$J_CONF" /tmp/before-write
    # Interrupt immediately before publication. Keep the live file and
    # leave the next writer free to acquire the lock.
    mv() { kill -TERM "$BASHPID"; return 1; }
    if set_setting audio.volume 9; then exit 1; fi
    unset -f mv
    cmp /tmp/before-write "$J_CONF"
    test -z "$(find "$test_dir" -maxdepth 1 -name '.bird-settings.*')"
    set_setting audio.volume 12
    test "$(grep -c '^audio.volume=' "$J_CONF")" = 1
    grep -Fxq 'audio.volume=12' "$J_CONF"
    test "$(sha256sum "$cfg")" = "$retained_cfg"
)
test -e /tmp/caller-trap
# Exercise the fallback path which used to bypass the save policy.
# Keep real configuration and logging, capture the final frontend argv.
cat >/tmp/frontend <<'END'
#!/bin/bash
printf '%s\n' "$@" >/tmp/argv
printf '%s\n' "${LIBRETRO_DIRECTORY:-}" "${BIRD_PROVIDER_STATES:-}" "${BIRD_PROVIDER_SAVES:-}" >/tmp/locations
END
chmod +x /tmp/frontend
mount --bind /tmp/frontend /usr/bin/retroarch
data=/storage/bird-data
marker=$data/Bird/state/save-profile
mkdir -p /storage/roms/GB "$data/Bird/state"
launch() {
    /usr/bin/runemu.sh "$rom" "-P$1" --core=gambatte --emulator=retroarch --controllers=""
}
rom='/storage/roms/GB/A & B.gb'
touch "$rom" "${rom%.*}.txt"
echo 'gb.shaderset=My filters/Paper.slangp' >>"$cfg"
echo bird-saves-v1 >"$marker"
if [ -n "${CHECK_PROVIDER:-}" ]; then
    (
        export BIRD_PROVIDER_DIR=$CHECK_PROVIDER BIRD_PROVIDER_ID=$CHECK_PAIR BIRD_PROVIDER_CORE=gambatte
        launch gb
        grep -Fxq "$CHECK_PROVIDER/gambatte_libretro.so" /tmp/argv
        printf '%s\n' "$CHECK_PROVIDER" "$data/States/gambatte_p2_s1/GB/A & B.gb" \
            "$data/Saves/gambatte_p2/GB/A & B.gb" | cmp - /tmp/locations
    )
fi
launch gb
grep -Fxq -- '--set-shader=/tmp/shaders/My filters/Paper.slangp' /tmp/argv
test "$(tail -1 /tmp/argv)" = "$rom"
test "$(cat /storage/.config/sdl2text/game_guide.path)" = "${rom%.*}.txt"
grep -Fxq "savefile_directory = \"$data/Saves/GB/A & B.gb\"" /tmp/.retroarch.cfg
grep -Fxq "savestate_directory = \"$data/States/gambatte/GB/A & B.gb\"" /tmp/.retroarch.cfg
rm /tmp/argv
echo future >"$marker"
if launch gb; then exit 1; fi
test ! -e /tmp/argv
rm "$marker"
rom=/storage/roms/GB/Sentinel.gb
touch "$rom"
echo retain >"$rom.nvmem1"
launch atomiswave
test "$(tail -1 /tmp/argv)" = "$rom"
grep -qx retain "$rom.nvmem1"
test ! -e /storage/.config/sdl2text/game_guide.path
if grep -q '/bird-data/Saves/' /tmp/.retroarch.cfg; then exit 1; fi
# The network option belongs to this invocation alone. Exercise the real
# generator on a generic core with a capturing frontend and no network.
echo 'gb.netplay=1' >>"$cfg"
echo 'global.netplay.host=127.0.0.1' >>"$cfg"
rom='/storage/roms/GB/Lab --host.gb'
touch "$rom"
before=$(sha256sum "$cfg")
netplay() {
    /usr/bin/runemu.sh "$rom" -Pgb --core=snes9x --emulator=retroarch --controllers="" "$@"
    test "$before" = "$(sha256sum "$cfg")"
}
netplay --host
grep -Fxq -- '--host' /tmp/argv
netplay --connect 127.0.0.1
grep -Fxq -- '--connect=127.0.0.1' /tmp/argv
netplay
if grep -Eq '^--(connect|host)' /tmp/argv; then exit 1; fi
umount /usr/bin/retroarch
echo 'PASS hotkeys, settings, overrides and preservation'
"""

# What bird-init starts on request. The guest has -nic none. Substitute the USB
# hardware, keep the actual link, DHCP, keys, service scopes, addressing, SSH
# and SFTP.
SERVICES = r"""# The USB link: systemd-run makes transient services (bird-init.c).
/flash/bird/bird-usb-link.sh start
test ! -e /run/bird/usb
test -d /storage/.cache/iwd
grep -qx EnableNetworkConfiguration=false /etc/iwd/main.conf
modprobe veth
ip link add gadget type veth peer name mac
ip addr add 10.55.0.2/30 dev mac
ip link set mac up
mkdir -p /tmp/config/usb_gadget /tmp/udc /storage/bird-data/Bird/dev
touch /tmp/udc/fixture
ssh-keygen -t ed25519 -N '' -q -f /tmp/owner
cp /tmp/owner.pub /storage/bird-data/Bird/dev/authorized_keys
BIRD_USB_CONFIGFS=/tmp/config BIRD_USB_UDC_ROOT=/tmp/udc /flash/bird/bird-usb-link.sh up
grep -qx 500 /tmp/config/usb_gadget/birdlink/configs/c.1/MaxPower
systemctl is-active bird-usb-dhcp bird-usb-sshd
{ printf '10.55.0.1 '; cat /storage/.cache/bird-usb/ssh_host_ed25519_key.pub; } >/tmp/known
opts=(-o BindAddress=10.55.0.2 -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=yes
      -o UserKnownHostsFile=/tmp/known -i /tmp/owner)
for ((i=0;i<50;i++)); do test ! -s /run/bird/usb/sshd.pid || break; sleep .05; done
test "$(ssh -n "${opts[@]}" root@10.55.0.1 'id -u')" = 0
sftp -b - "${opts[@]}" root@10.55.0.1 <<<'get /etc/os-release /tmp/received'
cmp /etc/os-release /tmp/received
# sshd restarts on failure, as its systemd-run properties ask.
old=$(cat /run/bird/usb/sshd.pid)
kill -9 "$old"
for ((i=0;i<60;i++)); do test "$(cat /run/bird/usb/sshd.pid 2>/dev/null)" = "$old" || break; sleep .1; done
test "$(ssh -n "${opts[@]}" root@10.55.0.1 'id -u')" = 0

# A scope is a cgroup at systemd's path that the caller moves into.
test "$(systemd-run --quiet --scope --collect --unit=check-scope -- cat /proc/self/cgroup)" = 0::/system.slice/check-scope.scope

# The network stack on request. No Wi-Fi adapter: degraded readiness.
modprobe cfg80211
test -s /usr/lib/firmware/regulatory.db.p7s
rc=0
/flash/bird/bird-network.sh start-interactive || rc=$?
test "$rc" = 1
grep -q 'request readiness=degraded' /storage/bird-data/Bird/log/network-latest.log
# In this emulated guest iwd sometimes waits in the kernel for a crypto
# algorithm (crypto_larval_wait) for up to the kernel's 60 s limit.
for ((i=0;i<700;i++)); do systemctl -q is-active NetworkManager && break; sleep .1; done
p=$(head -1 /sys/fs/cgroup/bird/iwd/cgroup.procs)
echo "network up after $i tenths; iwd waits in $(cat /proc/$p/wchan)"
for unit in dbus NetworkManager iwd systemd-resolved systemd-timesyncd; do systemctl is-active "$unit"; done
# Names are looked up and never announced (console.sh).
grep -qx LLMNR=resolve /usr/lib/systemd/resolved.conf.d/00-bird.conf
grep -qx MulticastDNS=resolve /usr/lib/systemd/resolved.conf.d/00-bird.conf
timeout 3 iwctl device list
nmcli -t -f DEVICE,STATE device | grep -qx 'gadget:unmanaged'
mkdir -p /tmp/sdio/{drivers/rtw88_8821cs,devices/mmc2:0001:1}
echo sdio:c07v024CdC821 >/tmp/sdio/devices/mmc2:0001:1/modalias
BIRD_SDIO_BUS=/tmp/sdio /flash/bird/bird-network.sh stop
test ! -e /run/bird/network-request
for ((i=0;i<60;i++)); do systemctl -q is-active NetworkManager || break; sleep .1; done
for unit in NetworkManager iwd systemd-resolved systemd-timesyncd; do
    if systemctl -q is-active "$unit"; then exit 1; fi
done
if dmesg | grep -E 'failed to load regulatory.db|regulatory.db is malformed'; then exit 1; fi
# USB outlives the network stack.
systemctl is-active bird-usb-dhcp
test "$(ssh -n "${opts[@]}" root@10.55.0.1 'id -u')" = 0
systemctl stop bird-usb-sshd bird-usb-dhcp
for unit in bird-usb-sshd bird-usb-dhcp; do
    if systemctl -q is-active "$unit"; then exit 1; fi
done

# Bluetooth: the software stack answers without an adapter.
modprobe bluetooth
bird-bluetooth on
bird-bluetooth list
systemctl start wireplumber-bluetooth
systemctl is-active bluetooth wireplumber-bluetooth pipewire
pid=$(cat /sys/fs/cgroup/bird/bluetooth/cgroup.procs)
test /proc/"$pid"/root/var/lib/bluetooth -ef /storage/.cache/bluetooth
grep -q /var/lib/bluetooth /proc/"$pid"/mountinfo
bird-bluetooth off
for unit in bluetooth wireplumber-bluetooth; do
    for ((i=0;i<50;i++)); do systemctl -q is-active "$unit" || break; sleep .1; done
    if systemctl -q is-active "$unit"; then exit 1; fi
done
test -z "$(systemctl list-units --failed)"
"""
CHECK = r"""#!/bin/bash
# Keep the output in a RAM file, marked the way
# run_guest() looks for it. A failure restarts, which run_guest() reports.
exec > >(while IFS= read -r line; do printf 'MESSAGE=%s\n' "$line"; done >/run/check.log) 2>&1
PS4='+ $SECONDS s, line $LINENO: '
trap 'echo "CHECK FAILED with status $? at $SECONDS s, line $LINENO: $BASH_COMMAND"; sleep 1; /usr/bin/busybox reboot -f' EXIT
set -ex
cat /var/log/boot.log || :
if [ -f /run/bird/boot-watchdog-disarmed ]; then
    test -f /var/log/boot.log
    if grep -q 'Bird autostart step failed:' /var/log/boot.log; then exit 1; fi
    grep -qx 'system.suspendmode=off' /storage/.config/system/configs/system.cfg
    cmp /flash/bird/bird-sleep.conf /storage/.config/sleep.conf.d/sleep.conf
    test -x /usr/bin/suspendmode
fi
# bird-init is PID 1 (docs/SUPERVISOR.md): the bus starts only on request.
test "$(cat /proc/1/comm)" = systemd  # the bound path; the code is bird-init
systemctl list-units --failed
test -z "$(systemctl list-units --failed)"
for unit in seatd pipewire rocknix-autostart rocknix-automount; do
    systemctl is-active "$unit"
done
if systemctl -q is-active dbus; then exit 1; fi
test -z "$(find /storage/.config/system.d -type l -print -quit)"
for name in joypads overlays cores assets database shaders; do mountpoint -q "/tmp/$name"; done
# Nodes whose drivers load on first use still come from one tmpfiles pass.
for node in fuse net/tun uinput; do test -c "/dev/$node"; done
# A normal read can return the transient mount even when the backing
# file still says uninitialized. A non-recursive bind exposes the latter.
mkdir /run/check-id
mount --bind /storage/.cache /run/check-id
test "$(wc -c </run/check-id/systemd-machine-id)" = 33
grep -Eq '^[0-9a-f]{32}$' /run/check-id/systemd-machine-id
cmp /run/check-id/systemd-machine-id /etc/machine-id
if test -f /run/bird/check-fresh; then
    grep -q 'machine-id committed' /run/bird/log/init
    test ! -e /run/systemd/first-boot
    test ! -e /run/machine-id
    cfg=/storage/.config/retroarch
    grep -qx 'video_fullscreen_x = "0"' "$cfg/retroarch.cfg"
    grep -qx 'video_fullscreen_y = "0"' "$cfg/retroarch.cfg"
    grep -qx 'network_cmd_enable = "true"' "$cfg/retroarch.cfg"
    grep -qx 'gambatte_gbc_color_correction = "disabled"' "$cfg/config/Gambatte/Gambatte.opt"
fi
if test -f /run/bird/check-existing-id; then
    cmp /run/bird/check-existing-id /run/check-id/systemd-machine-id
    if grep -q 'machine-id committed' /run/bird/log/init; then exit 1; fi
fi
umount /run/check-id
rmdir /run/check-id
test -S /run/seatd.sock
test -S /run/pipewire/pipewire-0
test -S /run/0-runtime-dir/pulse/native
python3 -B - <<'PYTHON'
import ctypes
import libmount
assert libmount.Context and libmount.__file__.endswith("/libmount/__init__.pyc")
for codec in ("sbc", "aac", "ldac", "aptx"):
    plugin = ctypes.CDLL("/usr/lib/spa-0.2/bluez5/libspa-codec-bluez5-" + codec + ".so")
    assert plugin.spa_handle_factory_enum
PYTHON
test -e /storage/.configured
test -s /storage/.config/retroarch/retroarch.cfg
test -f /run/bird/application-contract-ready
if test -e /storage/.config/firmware/test.bin; then
    test "$(cat /storage/.bird-storage)" = bird-storage-v1
    test "$(cat /storage/.cache/shadow)" = 'root:*:1:0:99999:7:::'
    test ! -L /run/kernel-overlays
    test "$(cat /usr/lib/firmware/test.bin)" = fixture
    test -s /run/hwdb.bin
    systemd-hwdb query birdos:fixture | grep -qx BIRD_TEST=present
    grep -qx '# keep' /storage/.config/retroarch/retroarch.cfg
    grep -qx '# retained' /storage/.config/system.d/fixture.conf
else
    test -L /run/kernel-overlays
    test ! -e /run/hwdb.bin
fi
test -s /usr/lib/modules/$(uname -r)/modules.dep.bin
test -f /usr/lib/firmware/rtw88/rtw8821c_fw.bin
test -s /usr/lib/udev/hwdb.bin
for mount in assets cores joypads database overlays shaders; do mountpoint "/tmp/$mount"; done
if [ -e /flash/bird/route.sh ]; then
    . /flash/bird/route.sh
    retained=gambatte_libretro.so
    if [ -f /storage/cores/gambatte_libretro.info ]; then retained=gambatte_libretro.info; fi
    cmp "/storage/cores/$retained" "/tmp/cores/$retained"
    before=$(sha256sum "/storage/cores/$retained")
    test ! -e /usr/bin/mpv
    test ! -d /run/bird/packs
    runtime=/storage/bird-data/Bird/runtime/v6.23-source
    mkdir -p "$runtime/packs"
    SESSION_MODE=content KIND=1 BIRD_EMULATOR=retroarch BIRD_CORE=gambatte
    CONTENT=/storage/roms/GB/test.gb
    if bird_prepare_provider; then exit 1; fi
    echo corrupt >"$runtime/packs/core-gambatte.birdpack"
    if bird_prepare_provider; then exit 1; fi
    test ! -d /run/bird/packs
    if [ -f /flash/bird/check-pack.tsv ]; then
        rm "$runtime/packs/core-gambatte.birdpack"
        python3 -I -B /flash/bird/check-pack.py /usr/bin/bird-scope --packs
        cp /flash/bird/mpv.birdpack "$runtime/packs/"
    else
        cp /flash/bird/*.birdpack "$runtime/packs/"
    fi
    bird_prepare_provider
    bird_prepare_provider
    test ! "/tmp/cores/$retained" -ef "$BIRD_PROVIDER_DIR/$retained"
    CHECK_PROVIDER=$BIRD_PROVIDER_DIR CHECK_PAIR=$BIRD_PROVIDER_ID
    test "$BIRD_PROVIDER_DIR/gambatte_libretro.so" -ef /usr/lib/libretro/gambatte_libretro.so
    test "$BIRD_PROVIDER_DIR/gambatte_libretro.info" -ef /usr/lib/libretro/gambatte_libretro.info
    (
        . /flash/bird/check-profile
        RAD_DATA=/run/bird/fixture
        mkdir -p "$RAD_DATA/Bird/state"
        echo bird-saves-v1 >"$RAD_DATA/Bird/state/save-profile"
        RAD_ROM=/storage/roms/GB/Save.gb RAD_CORE=gambatte
        retroarch_save_profile paths
        TMPDIR=/run/bird python3 -I -B /flash/bird/check-pair.py
    )
    test "$(sha256sum "/storage/cores/$retained")" = "$before"
    cmp "/storage/cores/$retained" "/tmp/cores/$retained"
    test ! -e /usr/bin/mpv
    KIND=6 CONTENT=/storage/media/WATCH/test.mp4
    if bird_prepare_provider; then exit 1; fi
    test ! -e /usr/bin/mpv
    CONTENT=/storage/media/LISTEN/test.mp3
    bird_prepare_provider
    test -z "${BIRD_PROVIDER_DIR:-}${BIRD_PROVIDER_ID:-}"
    test "$(grep -c ' /run/bird/packs/' /proc/mounts)" = 2
    if [ ! -e /storage/.config/firmware/test.bin ]; then
        echo 'N: Name="H700 Gamepad"' >/tmp/inputs
        echo 'P: Phys=rocknix-singleadc-joypad/input0' >>/tmp/inputs
        echo 'H: Handlers=js0 event4' >>/tmp/inputs
        mount --bind /tmp/inputs /proc/bus/input/devices
        CHECK_PROVIDER=$CHECK_PROVIDER CHECK_PAIR=$CHECK_PAIR bash /flash/bird/check-settings
        umount /proc/bus/input/devices
    fi
fi
test -s /tmp/cores/gambatte_libretro.so
test -s '/tmp/joypads/H700 Gamepad.cfg'
test "$(find /tmp/joypads -name '*.cfg' | wc -l)" -eq 517
test -d /tmp/overlays/borders
test -d /tmp/assets/ozone
for unit in sshd NetworkManager iwd systemd-logind; do
    if systemctl -q is-active "$unit"; then exit 1; fi
done
test -x /usr/lib/openssh/sftp-server
test ! -s /etc/fstab
test ! -e /usr/lib/systemd/system-generators
test ! -e /run/ssh-unix-local/socket
test ! -e /run/systemd/generator/sshd-unix-local.socket
# Only the verified handoff has the release's own service scripts.
if [ -f /run/bird/boot-watchdog-disarmed ]; then
test ! -e /flash/bird/runemu-profile.sh
SERVICES
fi
export HOME=/storage XDG_RUNTIME_DIR=/var/run/0-runtime-dir
pactl info
LD_BIND_NOW=1 /usr/bin/retroarch --version
test -x /usr/bin/bird-scope
test -x /usr/bin/bird-gain
test -x /usr/bin/bird-store
test -x /usr/bin/bird-clip
test -x /usr/bin/bird-clip-save
test -x /usr/bin/bird-game-menu
test -x /usr/bin/bird-standby
test -x /usr/bin/bird-crashlog
test -x /usr/bin/bird-dim
test -x /usr/bin/bird-ready
test -x /usr/bin/bird-phone
if [ -e /flash/bird/check-saves.py ]; then
    TMPDIR=/run/bird python3 -I -B /flash/bird/check-saves.py
    TMPDIR=/run/bird python3 -I -B /flash/bird/check-saves.py --buttons
    TMPDIR=/run/bird python3 -I -B /flash/bird/check-mpv.py
    TMPDIR=/run/bird python3 -I -B /flash/bird/check-standby.py \
        /usr/bin/bird-standby /flash/bird/bird-suspend.sh
fi
if [ -e /flash/bird/check-run.py ]; then
    TMPDIR=/run/bird python3 -I -B /flash/bird/check-scope.py \
        /usr/bin/bird-scope /flash/bird/bird-fixed-control-exit.sh
    python3 -I -B /flash/bird/check-run.py \
        /usr/bin/bird-scope /flash/bird/bird-fixed-control-exit.sh
    if [ -S /run/bird/init.sock ]; then
        python3 -I -B /flash/bird/check-behind-menu.py \
            /usr/bin/bird-scope /flash/bird/bird-fixed-control-exit.sh
    fi
fi
if [ -x /flash/bird/check-compose64 ]; then
    /flash/bird/check-compose64
    /flash/bird/check-compose32
fi
if [ -e /flash/bird/multilib ]; then
    for plugin in /usr/lib32/{dri/panfrost_dri,alsa-lib/libasound_module_pcm_pipewire,pipewire-0.3/libpipewire-module-protocol-native,spa-0.2/support/libspa-support}.so; do
        /usr/lib32/ld-linux-armhf.so.3 --list "$plugin" >/dev/null
    done
    /usr/lib/ld-linux-aarch64.so.1 --list /tmp/cores/pcsx_rearmed_libretro.so >/dev/null
    LD_BIND_NOW=1 /usr/bin/box86 -v
    test "$(BOX86_NOBANNER=1 BOX86_LOG=0 /usr/bin/box86 /usr/bin/bash-x86 --noprofile --norc -c 'echo $((21+21))')" = 42
fi
test ! -e /usr/bin/retroarch32
LD_BIND_NOW=1 /usr/bin/mpv --version
mpv --no-config --vo=null --ao=null --msg-level=all=warn --script=/flash/bird/probe.lua \
    /flash/bird/test.y4m >/tmp/mpv.log 2>&1 || { cat /tmp/mpv.log; exit 1; }
cat /tmp/mpv.log
! grep -E 'Could not load|Lua error|Failed to open' /tmp/mpv.log || exit 1
test -e /tmp/mpv-ready
# Exercise the target wlroots teardown with assertions enabled. Xwayland
# may stay lazy, so check the compositor itself even on native clients.
mkdir -m700 /tmp/kiosk
XDG_RUNTIME_DIR=/tmp/kiosk WLR_BACKENDS=headless WLR_HEADLESS_OUTPUTS=1 WLR_RENDERER=pixman \
    BIRD_KIOSK_TEST_OUTPUT=HEADLESS-1 BIRD_KIOSK_TEST_READY=/tmp/kiosk/ready bird-kiosk &
server=$!
set +x
for ((i=0;i<100;i++)); do test ! -e /tmp/kiosk/ready || break; sleep .05; done
set -x
test -s /tmp/kiosk/ready
test -S /tmp/kiosk/wayland-1
# The guest has no panel framebuffer. Require a real fullscreen Wayland
# surface at the compositor's output size with no geometry argument.
rm /tmp/mpv-ready
XDG_RUNTIME_DIR=/tmp/kiosk WAYLAND_DISPLAY=wayland-1 \
    mpv --no-config --fullscreen --vo=wlshm --ao=null --msg-level=all=warn \
    --script=/flash/bird/probe.lua /flash/bird/test.y4m >/tmp/mpv.log 2>&1 || { cat /tmp/mpv.log; exit 1; }
cat /tmp/mpv.log
cat /tmp/mpv-ready
grep -qx '1280x720' /tmp/mpv-ready
if [ -f /flash/bird/check-gamepad-wait.py ]; then
    XDG_RUNTIME_DIR=/tmp/kiosk WAYLAND_DISPLAY=wayland-1 \
        python3 -I -B /flash/bird/check-gamepad-wait.py
fi
kill -TERM "$server"
wait "$server"
test ! -e /tmp/kiosk/ready
test ! -S /tmp/kiosk/wayland-1
# An owner can listen first. Its client then starts before the compositor.
cat >/tmp/kiosk/listen.py <<'LISTEN'
import os, socket, subprocess
path = "/tmp/kiosk/wayland-1"
s = socket.socket(socket.AF_UNIX)
s.bind(path)
s.listen()
os.set_inheritable(s.fileno(), True)
early = subprocess.Popen(["mpv", "--no-config", "--fullscreen", "--vo=wlshm", "--ao=null",
                          "--script=/flash/bird/probe.lua", "/flash/bird/test.y4m"],
                         env=os.environ | {"WAYLAND_DISPLAY": "wayland-1"})
try:
    early.wait(1)
    raise SystemExit("the client did not wait")
except subprocess.TimeoutExpired:
    pass
kiosk = subprocess.Popen(["bird-kiosk"], pass_fds=[s.fileno()],
                         env=os.environ | {"BIRD_KIOSK_LISTEN": str(s.fileno())})
s.close()
assert early.wait(20) == 0
kiosk.terminate()
assert kiosk.wait(5) == 0
os.unlink(path)
LISTEN
rm /tmp/mpv-ready
XDG_RUNTIME_DIR=/tmp/kiosk WLR_BACKENDS=headless WLR_HEADLESS_OUTPUTS=1 WLR_RENDERER=pixman \
    BIRD_KIOSK_TEST_OUTPUT=HEADLESS-1 BIRD_KIOSK_TEST_READY=/tmp/kiosk/ready \
    python3 -I -B /tmp/kiosk/listen.py
grep -qx '1280x720' /tmp/mpv-ready
test ! -e /storage/.config/PortMaster/release
if [ -e /flash/bird/providers ]; then
    for file in /usr/bin/{ppsspp,OpenBOR,oga_controls,gptokeyb,control-gen,list-guid} /usr/lib/inputfilter.so; do
        /usr/lib/ld-linux-aarch64.so.1 --list "$file" >/dev/null
    done
    if [ -e /flash/bird/native ]; then
        for path in /usr/bin/{box64,bash-x64,start_drastic.sh,start_portmaster.sh} \
            /usr/lib/{compat,libdrastouch.so} /usr/config/{drastic,PortMaster,box64.box64rc} \
            /usr/share/box64 /etc/{box64.box64rc,binfmt.d/box64.conf}; do
            test ! -e "$path" && test ! -L "$path" || exit 1
        done
    else
        for file in /usr/bin/box64 /usr/config/drastic/drastic; do
            /usr/lib/ld-linux-aarch64.so.1 --list "$file" >/dev/null
        done
        test "$(BOX64_NOBANNER=1 BOX64_LOG=0 /usr/bin/box64 /usr/bin/bash-x64 --noprofile --norc -c 'echo $((21+21))')" = 42
        # Exercise each legacy path from a clean child. An earlier decoder
        # must not conceal unresolved symbols in a later encoder.
        LD_LIBRARY_PATH=/usr/lib/compat python3 -B - <<'PORT_LIBS'
import ctypes, glob, os
paths = sorted(glob.glob('/usr/lib/compat/*.so.*'))
assert len(paths) == 59
for path in paths:
    pid = os.fork()
    if not pid:
        ctypes.CDLL(path, mode=os.RTLD_NOW | os.RTLD_LOCAL)
        os._exit(0)
    assert os.waitpid(pid, 0)[1] == 0, path
PORT_LIBS
        # What ports expect in any system: OpenAL with sound, SDL2_gfx, zip.
        python3 -B -c 'import ctypes
for name in ("libopenal.so.1", "libSDL2_gfx-1.0.so.0"):
    ctypes.CDLL(name, mode=2)'
        (cd /tmp && echo port >zipped.txt && zip -q port.zip zipped.txt && unzip -p port.zip | grep -qx port)
    fi
    # The fresh seed omits PPSSPP until first use. The unconfigured guest
    # imports defaults during its existing rsync. Test both lifecycles.
    if [ ! -d /storage/.config/ppsspp ]; then
        cp -rf /usr/share/ppsspp-defaults /storage/.config/ppsspp
    fi
    # PPSSPP reads its assets from SYSTEM, so an update replaces both.
    test ! -e /storage/.config/ppsspp/assets
    lang=/usr/config/ppsspp/assets/lang
    test -s "$lang/en_US.ini"
    # Each startup gets an empty translation repository. A failed load
    # inside a running process would preserve its previous translation.
    probe=/flash/bird/check-ppsspp
    "$probe" en_US en_US Settings
    "$probe" birdOS_missing "" Settings
    if [ -s "$lang/de_DE.ini" ]; then
        "$probe" de_DE de_DE Einstellungen
    else
        "$probe" de_DE "" Settings
    fi
    if [ -s "$lang/es_ES.ini" ]; then "$probe" es_ES es_ES Ajustes; fi
    if [ -s "$lang/az_AZ.ini" ]; then
        "$probe" az_AZ az_AZ Quruluşlar
    else
        "$probe" az_AZ "" Settings
    fi
    ini=/storage/.config/ppsspp/PSP/SYSTEM/ppsspp.ini
    echo '# retained' >>"$ini"
    /usr/bin/userconfig-setup
    grep -qx '# retained' "$ini"
    echo hello >/tmp/book.txt
    env -C /usr/lib/koreader KO_HOME=/storage/.config/koreader KO_MULTIUSER=1 \
        BIRD_READER_INPUT=1 BIRD_READER_PIXELS=/tmp/page.raw \
        ./luajit /flash/bird/check-reader.lua /tmp/book.txt
    echo '394bb24cae063e6bdc7f66fb62f97b9ad548021935a0aee50742afe4cfba790f  /tmp/page.raw' | sha256sum -c -
    mkdir -p /storage/roms/Ports
    test -e /storage/roms/ports || ln -s Ports /storage/roms/ports
    cd /roms/ports
    test /system -ef /storage/.config/system
    grep -qx 'OS_NAME="ROCKNIX"' /etc/os-release
fi
if [ -e /flash/bird/providers ] && [ ! -e /flash/bird/native ]; then
    test ! -e /usr/config/PortMaster/release/PortMaster.zip
    template=/usr/config/PortMaster/release/PortMaster
    ! cmp -s "$template/control.txt" /usr/config/PortMaster/control.txt || exit 1
    mount -t tmpfs -o size=160m tmpfs /storage/roms/Ports
    cd /roms/ports
    export PYTHONPYCACHEPREFIX=/run/bird/portmaster-pycache
    mkdir -p "$PYTHONPYCACHEPREFIX"
    /flash/bird/prepare-ports.sh
    cmp /run/bird/ports-ready PortMaster/.bird-release-complete
    test -x PortMaster/gptokeyb
    /flash/bird/prepare-ports.sh | grep -F 'cached ready'
    cd PortMaster
    # The network wait loads by itself from outside PortMaster's files.
    echo 7 >/tmp/network-result
    BIRD_NETWORK_RESULT=/tmp/network-result PYTHONPATH=/usr/lib/bird-portmaster python3 -B -c \
        'import socket, sitecustomize; assert socket.getaddrinfo is sitecustomize._getaddrinfo'
    PYSDL2_DLL_PATH=/usr/lib PYTHONPATH=pylibs:exlibs python3 -B -c \
        'import ctypes, sqlite3, ssl, requests, png, sdl2.ext, sdl2.sdlimage, sdl2.sdlmixer, sdl2.sdlttf, harbourmaster
from harbourmaster.config import HM_DEFAULT_PORTS_DIR
assert HM_DEFAULT_PORTS_DIR.samefile("/storage/roms/ports")
# The last step of PortMaster updating itself puts our control.txt back.
from harbourmaster.platform import PlatformROCKNIX
from pathlib import Path
from types import SimpleNamespace
platform = PlatformROCKNIX.__new__(PlatformROCKNIX)
platform.hm = SimpleNamespace(tools_dir=Path("/roms/ports"))
platform.portmaster_install([])'
    cmp control.txt /usr/config/PortMaster/control.txt
fi
echo BIRD-SYSTEM-PASS
exec /usr/bin/busybox poweroff -f
""".replace("SERVICES\n", SERVICES).encode()


# Keep the same boot inputs through both mount hooks. Only the exFAT
# partition is replaced with tmpfs. Its images are the actual build.
PREPARE = br"""
error() { echo "guest error $*" >&2; exit 1; }
mount() {
    case "$*" in
        '-t exfat '*' /dev/mmcblk0p6 /birddata')
            "$B" mount -t tmpfs -o size=768m tmpfs /birddata || return 1
            "$B" mkdir -p /birddata/Bird/runtime/source-test /birddata/MUOS/runtime \
                /birddata/Bird/log /birddata/ROMS /birddata/MEDIA || return 1
            "$B" cp /SYSTEM /birddata/Bird/runtime/source-test/ROCKNIX-SYSTEM || return 1
            "$B" gunzip -c /STORAGE.gz >/birddata/MUOS/runtime/ROCKNIX-STORAGE || return 1
            printf 'revision\tbird-canonical-namespace-v1\nstate\tcommitted\n' >/birddata/Bird/namespace-v1.tsv ;;
        *) "$B" mount "$@" ;;
    esac
}
"""
ENTER = br"""
mount_sysroot
mount_storage
if [ -f /media-check/route.sh ]; then
    "$B" mkdir -p /storage/cores
    echo 'savestate = "false"' >/storage/cores/gambatte_libretro.info
fi
test -s /storage/.config/sleep.conf.d/sleep.conf
"$B" mkdir -p /storage/.config/hwdb.d /storage/.config/firmware /storage/.config/system.d
echo fixture >/storage/.config/firmware/test.bin
echo 'birdos:fixture' >/storage/.config/hwdb.d/90-test.hwdb
echo ' BIRD_TEST=present' >>/storage/.config/hwdb.d/90-test.hwdb
echo '# keep' >/storage/.config/retroarch/retroarch.cfg
echo '# retained' >/storage/.config/system.d/fixture.conf
# A previous transient boot left this systemd marker underneath its bind.
echo uninitialized >/storage/.cache/systemd-machine-id
/bird-early.sh root-ready || error storage-anchor
prepare_sysroot
echo storage-anchor-ready >/run/bird/boot-watchdog-disarmed
# One volume script for both display trees (docs/HDMI.md).
! "$B" grep -q -i hdmi_sense /sysroot/flash/bird/bird-volume.sh
for script in bird-fixed-gpu-overclock bird-fixed-performance bird-fixed-rumble bird-fixed-turbo bird-volume; do
    "$B" mount --bind /noop "/sysroot/flash/bird/$script.sh"
done
"$B" mkdir -p /run/bird/mask
for unit in essway input powerstate rocknix-report-stats; do : >/run/bird/mask/$unit; done
"$B" cp /check /run/bird/check
"$B" cp /media-check/* /run/bird/
"$B" mount --bind /bird-init-check /sysroot/usr/lib/systemd/systemd
SHIPPED_HANDOVER
"""
# Files the test puts on the card. Without them it is the usual card, whose
# kernel overlays /init links itself (bird-hand-over.c).
OWN_FILES = (b"echo fixture >/storage/.config/firmware/test.bin\n",
             b"echo 'birdos:fixture' >/storage/.config/hwdb.d/90-test.hwdb\n",
             b"echo ' BIRD_TEST=present' >>/storage/.config/hwdb.d/90-test.hwdb\n")


def shipped_handover(oracle, overlay):
    """The last part of the packaged /init: moves, kernel overlays, switch_root."""
    init = oracle["extract"](overlay, "init")
    if init.startswith(b"\x7fELF"):
        init = oracle["extract"](overlay, "bird-init-shell")
    _, tail = init.split(b"\nBOOT_STEP=final\n")
    tail, _ = tail.split(b'\nerror "switch_root"')
    if tail.count(b"switch_root /sysroot /usr/lib/systemd/systemd") != 1 or b"\n/opt/bird/bird-hand-over /sysroot\n" not in tail:
        raise ValueError("unexpected end of /init")
    return tail

# bird-init as the real PID 1 (docs/SUPERVISOR.md), bound over systemd and its
# two clients in this guest only. The masks stand in for the same hardware
# the systemd handoff masks.
BIRD_INIT_ENTER = br"""
for target in /usr/lib/systemd/systemd /usr/bin/systemctl /usr/bin/systemd-run; do
    "$B" mount --bind /bird-init "/sysroot$target"
done
"$B" mkdir -p /run/bird/mask
for unit in essway input powerstate; do : >/run/bird/mask/$unit; done
"$B" cp /bird-dev /check-bird /run/bird/
"""
CHECK_BIRD = r"""#!/bin/bash
exec > >(while IFS= read -r line; do printf 'MESSAGE=%s\n' "$line"; done >/run/check.log) 2>&1
PS4='+ $SECONDS s, line $LINENO: '
trap 'echo "CHECK FAILED with status $? at $SECONDS s, line $LINENO: $BASH_COMMAND"; set +x; tail -n 8 /run/bird/log/*; sleep 1; /usr/bin/busybox reboot -f' EXIT
set -ex
test -S /run/bird/init.sock
test "$(cat /proc/1/comm)" = systemd  # the bound path; the code is bird-init
mountpoint -q /dev/pts
mountpoint -q /dev/shm
test /dev/stdout -ef /proc/self/fd/1
ip -o addr show dev lo | grep -q 'inet 127.0.0.1/8'
cat /var/log/boot.log || :
if grep -q 'Bird autostart step failed:' /var/log/boot.log; then exit 1; fi
for unit in bird-mounts bird-dev bird-dev-watch pipewire seatd \
            rocknix-automount rocknix-autostart; do
    systemctl is-active "$unit"
done
# The bus and the network stack start only on request.
for unit in dbus bluetooth iwd NetworkManager systemd-resolved; do
    if systemctl -q is-active "$unit"; then exit 1; fi
done
test -S /run/seatd.sock
test -S /run/pipewire/pipewire-0
# Its clients use XDG_RUNTIME_DIR; systemd's socket unit added /run/pulse/native.
test -S /run/0-runtime-dir/pulse/native
# One audio process (docs/AUDIO_SESSION.md): the session and the Pulse
# server are modules of the daemon, and no session manager runs at boot.
pw=$(head -n 1 /sys/fs/cgroup/bird/pipewire/cgroup.procs)
grep -q libpipewire-module-bird-audio.so /proc/"$pw"/maps
grep -q libpipewire-module-protocol-pulse.so /proc/"$pw"/maps
if grep -qx -e wireplumber -e pipewire-pulse /proc/[0-9]*/comm; then exit 1; fi
test -e /storage/.configured
test -f /run/bird/application-contract-ready
for mount in assets cores joypads database overlays shaders; do mountpoint "/tmp/$mount"; done
test -s /tmp/cores/gambatte_libretro.so

SERVICES
cat /run/bird/log/init
echo 'PASS bird-init handoff'
trap - EXIT
systemctl poweroff
sleep 30
""".replace("SERVICES\n", SERVICES)


# The ordinary FAT checks have finished. Reuse their loop number for the
# complete private image. Linux parses its MBR and mounts both filesystems.
# All writes land on the guest copy, including fsck and the ext4 profile.
SPARE = br"""
error() { echo "guest error $*" >&2; exit 1; }
"$B" losetup -d /dev/loop1
"$B" dd if=/dev/zero of=/card.img bs=512 count=1 seek=LAST_SECTOR conv=notrunc
"$B" losetup -P /dev/loop1 /card.img
"$B" rm /dev/mmcblk0p1
for i in 1 2; do
    test -b /dev/loop1p$i
    "$B" ln -s /dev/loop1p$i /dev/mmcblk0p$i
done
/usr/sbin/fsck.vfat -p -a /dev/mmcblk0p1
"""
MOUNTED = br"""
"$B" grep -q ' /flash vfat ro,' /proc/mounts
"$B" grep -q ' /birddata exfat rw,' /proc/mounts
[ "$("$B" cat /birddata/Bird/layout)" = bird-layout-v1-A ]
[ "$("$B" cat /birddata/Bird/state/save-profile)" = bird-saves-v1 ]
[ ! -d /birddata/Bird/dev ]
"""


def append_spare(archive, image, used):
    """Stream the populated sectors into one cpio member. Leave the empty tail sparse."""
    if image.is_symlink() or not image.is_file():
        raise ValueError("expected a regular lab image")
    length = image.stat().st_size
    if length % 512 or used % 512 or not 0 < used < min(1 << 32, length):
        raise ValueError("bad lab image extent")
    header = cpio["record_header"]("card.img", used)
    trailer = record("TRAILER!!!")
    with image.open("rb") as src, gzip.open(archive, "ab", compresslevel=1) as out:
        out.write(header)
        left = used
        while left:
            block = src.read(min(left, 1 << 20))
            if not block:
                raise ValueError("short lab image")
            out.write(block)
            left -= len(block)
        out.write(trailer + bytes(-(len(header) + used + len(trailer)) % 512))


def handoff_initrd(boot, expected, multilib=False, packs=False, sectors=None, lab_usb=None, bird_init=None, clean=False):
    recipe = runpy.run_path(str(Path(__file__).with_name("check-boot.py")))
    native = expected == "v6.23-native"
    prepare, enter = PREPARE, ENTER
    if sectors:
        prepare = SPARE.replace(b"LAST_SECTOR", str(sectors - 1).encode())
        mounted = MOUNTED
        if lab_usb:
            slot, public = lab_usb
            key = Path(public).read_bytes()
            if (not re.fullmatch("[0-9]", slot) or not key.startswith(b"ssh-ed25519 ")
                    or len(key.splitlines()) != 1):
                raise ValueError("expected one USB slot and one developer public key")
            # Move only the guest copy before autostart. The test installs
            # an ephemeral owner below and never needs the Mac private key.
            mounted = mounted.replace(b"[ ! -d /birddata/Bird/dev ]",
                                      b'"$B" mv /birddata/Bird/dev/authorized_keys /guest-owner')
            enter = enter.replace(b"prepare_sysroot\n",
                                  b'prepare_sysroot\n"$B" cp /guest-owner /run/bird/guest-owner\n')
        enter = mounted + enter
    elif expected != "source-test":  # an installed layout A release
        prepare = prepare.replace(b"source-test", expected.encode()).replace(
            b"MUOS/runtime/ROCKNIX-STORAGE", b"Bird/runtime/storage.ext4")
    if bird_init:
        switch = b'SHIPPED_HANDOVER'
        if enter.count(switch) != 1:
            raise ValueError("unexpected handoff entry")
        enter = enter.replace(switch, BIRD_INIT_ENTER.lstrip(b"\n") + switch)
    if clean:
        for line in OWN_FILES:
            if enter.count(line) != 1:
                raise ValueError("unexpected card fixture")
            enter = enter.replace(line, b"")
    # /init runs without set -e, and reads what the hand-over answers. Its
    # fallback (2) is for a device in doubt and may not pass here.
    ask = b"\n/opt/bird/bird-hand-over /sysroot\nBIRD_HAND_OVER=$?\n"
    tail = shipped_handover(recipe["oracle"], boot / "overlay/card/bird-initramfs.cpio.gz")
    if tail.count(ask) != 1:
        raise ValueError("unexpected hand-over call")
    enter = enter.replace(b"SHIPPED_HANDOVER", tail.replace(
        ask, b"\nset +e" + ask + b'set -e\n[ "$BIRD_HAND_OVER" -le 1 ]\n'))
    release, overlay = recipe["release_overlay"](boot, boot / "fixture", handoff=(prepare, enter))
    if release != expected:
        raise ValueError("only the private source fixture can enter this guest")
    root = boot / ("console-packs" if packs else "console-native" if native else
                   "console-multilib" if multilib else "console-full")
    base = (boot / "early/base.cpio.gz").read_bytes()
    buf = bytearray(base + bytes(-len(base) % 512) + overlay)
    buf.extend(record("bird-init-check", (boot / "bird-init-check").read_bytes(), 0o100755))
    probe = CHECK.replace(b"/flash/bird/probe.lua", b"/run/bird/probe.lua").replace(
        b"/flash/bird/test.y4m", b"/run/bird/test.y4m")
    buf.extend(record("media-check", mode=0o40755))
    if native:
        buf.extend(record("media-check/check-charge.py",
                          Path(__file__).with_name("check-charge.py").read_bytes()))
        probe = probe.replace(b"set -ex\n", br"""set -ex
grep -Fxq 'ExecStart=/flash/bird/bird-powerstate --charge-policy' \
    /usr/lib/systemd/system/powerstate.service.d/charge.conf
TMPDIR=/run/bird python3 -I -B /run/bird/check-charge.py /flash/bird/bird-powerstate
test -x /usr/bin/ppsspp
test -x /usr/bin/OpenBOR
test -x /usr/lib/koreader/luajit
test ! -e /usr/config/PortMaster
test ! -e /usr/bin/start_drastic.sh
test ! -e /usr/bin/box64
grep -q '&& bird_prepare_provider && start_display_and_services' /flash/bird/run-content.sh
""", 1)
    if packs:
        add_selection(boot, buf, "media-check")
        probe = probe.replace(b"runtime/v6.23-source\n", b"runtime/" + expected.encode() + b"\n")
        probe = probe.replace(b"/flash/bird/route.sh", b"/run/bird/route.sh").replace(
            b"/flash/bird/*.birdpack", b"/run/bird/*.birdpack")
        for leaf in (b"check-profile", b"check-pair.py"):
            probe = probe.replace(b"/flash/bird/" + leaf, b"/run/bird/" + leaf)
    if multilib:
        # The same check requires the 32-bit parts exactly when it gets this.
        probe = probe.replace(b"/flash/bird/multilib", b"/run/bird/multilib")
        buf.extend(record("media-check/multilib", b""))
    direct = b"bird-handoff mark=overlays-direct"
    way = b"/usr/bin/busybox dmesg | grep -q '" + direct + b"'\n"
    if probe.count(b"set -ex\n") != 1:
        raise ValueError("unexpected guest probe")
    probe = probe.replace(b"set -ex\n", b"set -ex\n" + (way if clean else b"! " + way.rstrip() + b" || exit 1\n"), 1)
    if lab_usb:
        check = b"echo '" + hashlib.sha256(key).hexdigest().encode() + b"  /run/bird/guest-owner' | sha256sum -c -\n"
        if probe.count(b"set -ex\n") != 1 or b"10.55.0." not in probe:
            raise ValueError("unexpected USB guest probe")
        probe = probe.replace(b"set -ex\n", b"set -ex\n" + check, 1)
        probe = probe.replace(b"10.55.0.", b"10.55." + slot.encode() + b".")
    buf.extend(record("check", probe, 0o100755))
    if bird_init:
        for name in ("bird-init", "bird-dev"):
            buf.extend(record(name, (Path(bird_init) / name).read_bytes(), 0o100755))
        buf.extend(record("check-bird", CHECK_BIRD.encode(), 0o100755))
    media_probe(buf, "media-check")
    buf.extend(record("noop", b"#!/bin/sh\nexit 0\n", 0o100755))
    if not sectors:
        buf.extend(record("STORAGE.gz", gzip.compress((root / "STORAGE").read_bytes(), compresslevel=1, mtime=0)))
        buf.extend(record("SYSTEM", (root / "SYSTEM").read_bytes()))
    buf.extend(record("TRAILER!!!"))
    buf.extend(bytes(-len(buf) % 512))
    return buf


def add_selection(boot, buf, directory):
    buf.extend(record(directory + "/route.sh", (boot / "route.sh").read_bytes()))
    script = (STOCK / "run-content.sh").read_bytes()
    start = script.index(b"retroarch_save_profile() {")
    buf.extend(record(directory + "/check-profile", script[start:script.index(b"\n}", start)+2] + b"\n"))
    buf.extend(record(directory + "/check-pair.py", Path(__file__).with_name("check-saves.py").read_bytes()))
    for pack in ("core-gambatte", "mpv"):
        leaf = pack + ".birdpack"
        buf.extend(record(directory + "/" + leaf, (boot / "selection/packs" / leaf).read_bytes()))


def media_probe(buf, directory):
    buf.extend(record(directory + "/probe.lua", b"""mp.register_event("playback-restart", function()
    local f = assert(io.open("/tmp/mpv-ready", "w"))
    local w, h = mp.get_osd_size()
    f:write(string.format("%dx%d", w, h))
    f:close()
end)
"""))
    frame = b"FRAME\n" + bytes([128]) * (32 * 32 * 3 // 2)
    buf.extend(record(directory + "/test.y4m", b"YUV4MPEG2 W32 H32 F25:1 Ip A1:1 C420jpeg\n" + frame * 5))


def initrd(boot, overrides, providers=False, multilib=False, packs=False, native=False, fresh=False):
    base = (boot / "early/base.cpio.gz").read_bytes()
    buf = bytearray(base + bytes(-len(base) % 512))
    buf.extend(record("bird", mode=0o40755))
    for name in ("090-ui_service", "999-export", "bird-controller-profile", "bird-autostart",
                 "bird-fixed-platform.sh", "bird-fixed-controller.sh", "bird-fixed-setup.sh",
                 "bird-fixed-sway.sh", "bird-fixed-logging.sh", "fixed-storage.sh",
                 "bird-storage-policy.sh"):
        buf.extend(record("bird/" + name, (STOCK / name).read_bytes(), 0o100755))
    for name in ("bird-fixed-gpu-overclock.sh", "bird-fixed-performance.sh",
                 "bird-restore-suspend-policy.sh", "bird-fixed-pico8.sh", "bird-fixed-rumble.sh",
                 "bird-volume.sh", "bird-fixed-turbo.sh"):
        buf.extend(record("bird/" + name, b"#!/bin/sh\nexit 0\n", 0o100755))
    buf.extend(record("bird-init", (boot / "bird-init-check").read_bytes(), 0o100755))
    buf.extend(record("bird/check", CHECK, 0o100755))
    if packs:
        add_selection(boot, buf, "bird")
        buf.extend(record("bird/check-settings", SETTINGS))
        buf.extend(record("bird/check-pack.tsv", (boot / "check-pack.tsv").read_bytes()))
        buf.extend(record("bird/check-pack.py", Path(__file__).with_name("check-run.py").read_bytes()))
    if multilib:
        buf.extend(record("bird/multilib", b""))
        if not (overrides or fresh):
            for probe in ("check-compose64", "check-compose32"):
                buf.extend(record("bird/" + probe, (boot / probe).read_bytes(), 0o100755))
    if native:
        buf.extend(record("bird/native"))
        if not overrides:
            buf.extend(record("bird/check-saves.py", Path(__file__).with_name("check-saves.py").read_bytes()))
            buf.extend(record("bird/check-mpv.py", Path(__file__).with_name("check-mpv.py").read_bytes()))
            buf.extend(record("bird/mpv-input.conf", (STOCK / "mpv-input.conf").read_bytes()))
            buf.extend(record("bird/check-standby.py", Path(__file__).with_name("check-standby.py").read_bytes()))
            buf.extend(record("bird/bird-suspend.sh", (STOCK / "bird-suspend.sh").read_bytes(), 0o100755))
            buf.extend(record("bird/bird-fixed-control-exit.sh", (STOCK / "bird-fixed-control-exit.sh").read_bytes(), 0o100755))
    if (native or multilib) and not overrides:
        buf.extend(record("bird/check-volume.sh", (STOCK / "bird-volume.sh").read_bytes(), 0o100755))
        buf.extend(record("bird/check-gain", (boot / "check-gain").read_bytes(), 0o100755))
        for name in ("check-scope.py", "check-run.py", "check-behind-menu.py"):
            buf.extend(record("bird/" + name, Path(__file__).with_name(name).read_bytes()))
        # For its restart request. Under another name, so that nothing starts it.
        buf.extend(record("bird/check-supervisor.sh", (STOCK / "supervisor.sh").read_bytes(), 0o100755))
        if not native:
            buf.extend(record("bird/check-cartridge.py", Path(__file__).with_name("check-saves.py").read_bytes()))
        if multilib:
            buf.extend(record("bird/bird-fixed-control-exit.sh", (STOCK / "bird-fixed-control-exit.sh").read_bytes(), 0o100755))
    if providers:
        if not native:
            for name in ("prepare-ports.sh", "verify-portmaster-provider.sh", "portmaster-provider.manifest.tsv"):
                mode = 0o100755 if name.endswith(".sh") else 0o100644
                buf.extend(record("bird/" + name, (STOCK / name).read_bytes(), mode))
        buf.extend(record("bird/providers"))
        buf.extend(record("bird/check-ppsspp", (boot / "check-ppsspp").read_bytes(), 0o100755))
        buf.extend(record("bird/check-reader.lua", Path(__file__).with_name("check-reader.lua").read_bytes()))
        if not (overrides or fresh):
            buf.extend(record("bird/check-gamepad-wait.py", Path(__file__).with_name("check-gamepad-wait.py").read_bytes()))
    if overrides or fresh:
        buf.extend(record("fresh" if fresh else "overrides"))
        buf.extend(record("STORAGE.gz", gzip.compress((boot / "STORAGE").read_bytes(), compresslevel=1, mtime=0)))
    media_probe(buf, "bird")
    buf.extend(record("init", INIT, 0o100755))
    buf.extend(record("SYSTEM", (boot / "SYSTEM").read_bytes()))
    buf.extend(record("TRAILER!!!"))
    buf.extend(bytes(-len(buf) % 512))
    return buf


def journal(memory):
    """Journal messages still in guest RAM, in memory order."""
    found = {}
    for match in re.finditer(rb"MESSAGE=([\x20-\x7e\t]{1,400})", memory):
        found.setdefault(match[1].decode(), match.start())
    # bird-init's own log (/run/bird/log/init) has no journal fields.
    for match in re.finditer(rb"(?<=\n)([0-9]{1,3}\.[0-9]{3} (?:bird-init|[a-z0-9-]+ (?:start|exit|masked|skipped|stop|killed|failed|did not)|[a-z0-9-]+: )[\x20-\x7e]{0,200})(?=\n)", memory):
        found.setdefault("init: " + match[1].decode(), match.start())
    return sorted(found, key=found.get) if any(k.startswith("init: ") for k in found) else list(found)


def run_guest(cmd, bound, folder):
    """The production kernel has no serial console, so a failure is silent.
    Only a power off passes. On a restart or a timeout, read the journal
    out of the guest's memory."""
    path = folder / "qmp"
    guest = subprocess.Popen(cmd + ["-action", "reboot=shutdown,shutdown=pause",
                                    "-qmp", f"unix:{path},server=on,wait=off"], stdin=subprocess.DEVNULL)
    try:
        with socket.socket(socket.AF_UNIX) as link:
            while link.connect_ex(str(path)):
                if guest.poll() is not None:
                    raise SystemExit(f"guest failed with status {guest.returncode}")
                time.sleep(.1)
            stream = link.makefile("rw")

            def ask(name, **values):
                stream.write(json.dumps({"execute": name, "arguments": values}) + "\n")
                stream.flush()
                while "return" not in (reply := json.loads(stream.readline())):
                    if "error" in reply:
                        raise SystemExit(f"{name}: {reply}")

            stream.readline()
            ask("qmp_capabilities")
            ended = f"guest timed out after {bound} s"
            if select.select([link], [], [], bound)[0]:
                event = json.loads(stream.readline())
                reason = event.get("data", {}).get("reason")
                if reason == "guest-shutdown":
                    return
                ended = f"guest stopped: {reason or event}"
            ask("pmemsave", val=0x40000000, size=int(cmd[cmd.index("-m") + 1]) << 20,
                filename=str(folder / "memory"))
        print(*journal((folder / "memory").read_bytes()), sep="\n")
        raise SystemExit(ended)
    finally:
        guest.kill()
        guest.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boot", type=Path)
    parser.add_argument("--overrides", action="store_true")
    parser.add_argument("--fresh", action="store_true", help="boot the intact source STORAGE seed")
    parser.add_argument("--providers", action="store_true")
    parser.add_argument("--native", action="store_true")
    parser.add_argument("--multilib", action="store_true")
    parser.add_argument("--packs", action="store_true")
    parser.add_argument("--handoff", action="store_true")
    parser.add_argument("--release", help="installed layout A release, for handoff only")
    parser.add_argument("--lab-usb", nargs=2, metavar=("SLOT", "PUBLIC_KEY"))
    parser.add_argument("--bird-init", metavar="DIR",
                        help="handoff to bird-init and bird-dev from DIR, built with "
                             "BIRD_INIT_CHECK=/run/bird/check-bird and BIRD_DEV=/run/bird/bird-dev")
    parser.add_argument("--clean", action="store_true",
                        help="hand over with no firmware or hardware rules of the owner's on the card")
    parser.add_argument("--spare", nargs=2, metavar=("IMAGE", "USED"),
                        help="boot the populated extent of a freshly assembled multilib image")
    args = parser.parse_args()
    if args.clean and (not args.handoff or args.spare):
        parser.error("clean belongs to the plain handoff")
    if args.lab_usb and not args.spare:
        parser.error("--lab-usb requires a spare image")
    if args.spare and not (args.handoff and args.multilib and args.release):
        parser.error("a spare needs a multilib handoff with an explicit release")
    if args.fresh and (args.overrides or args.handoff):
        parser.error("fresh requires the unmodified system fixture")
    if args.native and (not (args.providers or args.handoff) or args.multilib or args.packs):
        parser.error("native requires the native provider set")
    if args.packs and (args.providers or args.multilib):
        parser.error("packs require the split source image")
    if args.bird_init and (not args.handoff or args.spare):
        parser.error("bird-init needs the plain handoff")
    if args.handoff and (args.overrides or args.providers):
        parser.error("handoff requires the complete source fixture only")
    with tempfile.TemporaryDirectory() as folder:
        archive = Path(folder) / "test-initrd"
        if args.handoff:
            expected = args.release or (
                "v6.23-source" if args.packs else "v6.23-native" if args.native else "source-test")
            append = "rdinit=/bird-check boot=LABEL=BIRD disk=FILE=BIRD-STORAGE quiet bird_release=" + expected
            sectors = None
            if args.spare:
                image = Path(args.spare[0])
                sectors = image.stat().st_size // 512
                append += " rootfstype=ramfs"
            archive.write_bytes(handoff_initrd(args.boot, expected, args.multilib, args.packs, sectors,
                                               args.lab_usb, args.bird_init, args.clean))
            if args.spare:
                append_spare(archive, image, int(args.spare[1]))
        else:
            archive.write_bytes(initrd(args.boot, args.overrides, args.providers, args.multilib, args.packs, args.native, args.fresh))
            # This fixture carries the whole SquashFS in its cpio. With the
            # initrd still reserved, default tmpfs truncated the multilib
            # image at unpack time. Only the test transport needs ramfs.
            append = "rdinit=/init rootfstype=ramfs"
            if args.packs:
                append += " bird_release=v6.23-source"
        cmd = ["qemu-system-aarch64", "-machine", "virt,gic-version=3", "-cpu", "cortex-a53",
               "-m", "2048" if args.handoff else "1024", "-smp", "4", "-nodefaults", "-nographic", "-serial", "stdio",
               "-nic", "none", "-kernel", str(args.boot / "linux/Image"), "-initrd", str(archive),
               "-append", append + " panic=0 console=tty0 console=ttyAMA0 systemd.log_target=console systemd.show_status=1"]
        # The production kernel has no PL011 console. Only the last successful
        # assertion powers off. A panic or service failure must time out.
        # Only the native handoff exercises the two real 10 s charge timers.
        # The session check starts and kills some fifty emulated launches.
        bound = 120 if args.handoff and args.native else 180 if args.multilib or args.native else 90
        run_guest(cmd, bound, Path(folder))
        print("PASS spare FAT and exFAT to source services" if args.spare else
              "PASS verified FAT to bird-init" if args.bird_init else
              "PASS verified FAT to source services" if args.handoff else
              "PASS source service handoff " + ("with fresh seed" if args.fresh else "with overrides" if args.overrides else "with defaults"))
