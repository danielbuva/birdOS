#!/usr/bin/env python3
"""Boot the private read-only root with disposable storage. No card passthrough."""
import argparse
import gzip
from pathlib import Path
import runpy
import subprocess
import tempfile

REPO = Path(__file__).resolve().parents[2]
record = runpy.run_path(str(REPO / "kernel/rocknix/trim/test-lean-initramfs.py"))["record"]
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
/usr/bin/busybox mkdir -p bird-data/ROMS bird-data/MEDIA bird-data/Bird/log roms media .config/system.d
/usr/bin/busybox mount --bind bird-data/ROMS roms
/usr/bin/busybox mount --bind bird-data/MEDIA media
if [ -e /overrides ]; then
    /usr/bin/busybox mkdir -p .config/hwdb.d .config/firmware .config/retroarch
    echo fixture >.config/firmware/test.bin
    echo 'birdos:fixture' >.config/hwdb.d/90-test.hwdb
    echo ' BIRD_TEST=present' >>.config/hwdb.d/90-test.hwdb
    echo '# keep' >.config/retroarch/retroarch.cfg
    echo '# retained' >.config/system.d/fixture.conf
fi
cd /
# Same pre-systemd hardware masks as mount-storage.sh.
for unit in hdmi-hotplug.path video.service sixaxis@.service systemd-rfkill.socket; do
    /usr/bin/busybox mount --bind /dev/null "/sysroot/usr/lib/systemd/system/$unit"
done
# Disable only hardware owners in this VM and replace their endpoints.
# Keep the boot's real storage and application contract units.
for unit in essway input powerstate rocknix-report-stats; do
    /usr/bin/busybox ln -s /dev/null /run/systemd/system/$unit.service
done
/usr/bin/busybox cp /check.service /run/systemd/system/
/usr/bin/busybox ln -s ../check.service /run/systemd/system/rocknix.target.wants/check.service
for dir in dev sys proc run; do /usr/bin/busybox mount --move /$dir /sysroot/$dir; done
/usr/bin/busybox chroot /sysroot /usr/bin/busybox sh /usr/sbin/kernel-overlays-setup
exec /usr/bin/busybox switch_root /sysroot /usr/lib/systemd/systemd
"""
UNIT = b"""[Unit]
Description=Verify birdOS service handoff
Requires=rocknix-automount.service
After=rocknix-autostart.service rocknix-automount.service wireplumber.service pipewire-pulse.service seatd.service tmp-cores.mount tmp-assets.mount tmp-joypads.mount tmp-shaders.mount tmp-database.mount tmp-overlays.mount
[Service]
Type=oneshot
ExecStart=/flash/bird/check
StandardOutput=journal+console
StandardError=journal+console
"""
CHECK = br"""#!/bin/bash
set -ex
cat /var/log/boot.log || :
systemctl --failed --no-pager
test -z "$(systemctl --failed --no-legend --plain)"
for unit in dbus seatd pipewire pipewire-pulse wireplumber rocknix-autostart rocknix-automount; do
    systemctl is-active "$unit"
done
test -z "$(find /storage/.config/system.d -type l -print -quit)"
test -s /storage/.cache/systemd-machine-id
test -S /run/seatd.sock
test -S /run/pipewire/pipewire-0
test -S /run/pulse/native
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
test -s /tmp/cores/gambatte_libretro.so
test -s '/tmp/joypads/H700 Gamepad.cfg'
for unit in sshd NetworkManager iwd systemd-logind; do
    if systemctl -q is-active "$unit"; then exit 1; fi
done
test "$(systemctl is-enabled sshd || :)" = masked
test -x /usr/lib/openssh/sftp-server
export HOME=/storage XDG_RUNTIME_DIR=/var/run/0-runtime-dir
pactl info
LD_BIND_NOW=1 /usr/bin/retroarch --version
if [ -x /flash/bird/probe32 ]; then
    LD_BIND_NOW=1 /usr/bin/retroarch32 --version
    for plugin in /usr/lib32/{dri/panfrost_dri,alsa-lib/libasound_module_pcm_pipewire,pipewire-0.3/libpipewire-module-protocol-native,spa-0.2/support/libspa-support}.so; do
        /usr/lib32/ld-linux-armhf.so.3 --list "$plugin" >/dev/null
    done
    for core in gpsp pcsx_rearmed desmume; do
        /flash/bird/probe32 "/usr/lib32/libretro/${core}_libretro.so"
    done
    LD_BIND_NOW=1 /usr/bin/box86 -v
    test "$(BOX86_NOBANNER=1 BOX86_LOG=0 /usr/bin/box86 /usr/bin/bash-x86 --noprofile --norc -c 'echo $((21+21))')" = 42
else
    test ! -e /usr/bin/retroarch32
fi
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
kill -TERM "$server"
wait "$server"
test ! -e /tmp/kiosk/ready
test ! -S /tmp/kiosk/wayland-1
test ! -e /storage/.config/PortMaster/release
if [ -e /flash/bird/providers ]; then
    for file in /usr/bin/{ppsspp,box64,OpenBOR,oga_controls,gptokeyb,control-gen,list-guid} \
        /usr/config/drastic/drastic; do
        /usr/lib/ld-linux-aarch64.so.1 --list "$file" >/dev/null
    done
    test "$(BOX64_NOBANNER=1 BOX64_LOG=0 /usr/bin/box64 /usr/bin/bash-x64 --noprofile --norc -c 'echo $((21+21))')" = 42
    echo hello >/tmp/book.txt
    env -C /usr/lib/koreader KO_HOME=/storage/.config/koreader KO_MULTIUSER=1 \
        BIRD_READER_INPUT=1 BIRD_READER_PIXELS=/tmp/page.raw \
        ./luajit /flash/bird/check-reader.lua /tmp/book.txt
    echo '394bb24cae063e6bdc7f66fb62f97b9ad548021935a0aee50742afe4cfba790f  /tmp/page.raw' | sha256sum -c -
    mkdir -p /storage/roms/ports
    cd /roms/ports
    test /system -ef /storage/.config/system
    grep -qx 'OS_NAME="ROCKNIX"' /etc/os-release
    unzip -q /usr/config/PortMaster/release/PortMaster.zip 'PortMaster/exlibs/*' 'PortMaster/pylibs/*'
    cd PortMaster
    PYSDL2_DLL_PATH=/usr/lib PYTHONPATH=pylibs:exlibs python3 -B -c \
        'import ctypes, sqlite3, ssl, requests, png, sdl2.ext, sdl2.sdlimage, sdl2.sdlmixer, sdl2.sdlttf, harbourmaster
from harbourmaster.config import HM_DEFAULT_PORTS_DIR
assert HM_DEFAULT_PORTS_DIR.samefile("/storage/roms/ports")'
fi
echo BIRD-SYSTEM-PASS
exec /usr/bin/busybox poweroff -f
"""


def initrd(boot, overrides, providers=False, multilib=False):
    base = (boot / "early/base.cpio.gz").read_bytes()
    buf = bytearray(base + bytes(-len(base) % 512))
    buf.extend(record("bird", mode=0o40755))
    for name in ("090-ui_service", "999-export", "bird-controller-profile", "bird-autostart",
                 "bird-fixed-platform.sh", "bird-fixed-controller.sh", "bird-fixed-setup.sh",
                 "bird-fixed-sway.sh", "bird-fixed-logging.sh", "fixed-storage.sh"):
        buf.extend(record("bird/" + name, (STOCK / name).read_bytes(), 0o100755))
    for name in ("bird-fixed-gpu-overclock.sh", "bird-fixed-performance.sh",
                 "bird-restore-suspend-policy.sh", "bird-fixed-pico8.sh", "bird-fixed-rumble.sh",
                 "bird-volume.sh", "bird-fixed-turbo.sh"):
        buf.extend(record("bird/" + name, b"#!/bin/sh\nexit 0\n", 0o100755))
    buf.extend(record("check.service", UNIT))
    buf.extend(record("bird/check", CHECK, 0o100755))
    if multilib:
        buf.extend(record("bird/probe32", (boot / "probe32").read_bytes(), 0o100755))
    if providers:
        buf.extend(record("bird/providers"))
        buf.extend(record("bird/check-reader.lua", Path(__file__).with_name("check-reader.lua").read_bytes()))
    if overrides:
        buf.extend(record("overrides"))
        buf.extend(record("STORAGE.gz", gzip.compress((boot / "STORAGE").read_bytes(), compresslevel=1, mtime=0)))
    buf.extend(record("bird/probe.lua", b"""mp.register_event("playback-restart", function()
    local f = assert(io.open("/tmp/mpv-ready", "w"))
    f:close()
end)
"""))
    frame = b"FRAME\n" + bytes([128]) * (32 * 32 * 3 // 2)
    buf.extend(record("bird/test.y4m", b"YUV4MPEG2 W32 H32 F25:1 Ip A1:1 C420jpeg\n" + frame * 5))
    buf.extend(record("init", INIT, 0o100755))
    buf.extend(record("SYSTEM", (boot / "SYSTEM").read_bytes()))
    buf.extend(record("TRAILER!!!"))
    buf.extend(bytes(-len(buf) % 512))
    return buf


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boot", type=Path)
    parser.add_argument("--overrides", action="store_true")
    parser.add_argument("--providers", action="store_true")
    parser.add_argument("--multilib", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        archive = Path(folder) / "test-initrd"
        archive.write_bytes(initrd(args.boot, args.overrides, args.providers, args.multilib))
        cmd = ["qemu-system-aarch64", "-machine", "virt,gic-version=3", "-cpu", "cortex-a53",
               "-m", "1024", "-smp", "2", "-nodefaults", "-nographic", "-serial", "stdio",
               "-nic", "none", "-kernel", str(args.boot / "linux/Image"), "-initrd", str(archive),
               "-append", "rdinit=/init panic=0 console=ttyAMA0 systemd.log_target=console systemd.show_status=1"]
        # The production kernel has no PL011 console. Only the last successful
        # assertion powers off. A panic or service failure must time out.
        subprocess.run(cmd, check=True, timeout=90, stdin=subprocess.DEVNULL)
        print("PASS source service handoff", "with overrides" if args.overrides else "with defaults")
