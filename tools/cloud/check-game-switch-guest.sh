#!/bin/bash
# From game to game without the menu (docs/GAME_SWITCH.md), by the chord and by
# two taps on Menu, on an emulated ARM64 machine: the real bird-init,
# supervisor.sh, bird-fixed-controls, bird-scope and in-game menu, and a pad the
# kernel made. The main menu, the games, the compositor and the save writer are stand-ins (game-switch-guest.c) that count how often
# each game was played, so a lost save shows.
#
#   check-game-switch-guest.sh IMAGE ROOT
#
# IMAGE: arm64 kernel with PL011, evdev, uinput and cgroups built in, such as
# Ubuntu's. ROOT: a tree with arm64 Bash, a static BusyBox, coreutils, glibc and
# libsystemd, such as those packages unpacked. It is only read. Needs clang, lld,
# aarch64-linux-gnu-gcc and libsystemd's headers. One run is about half a minute. The
# times are an emulator's and say nothing about a handheld.
set -euo pipefail
[[ $# = 2 ]] || { sed -n '2,16s/^# \{0,1\}//p' "$0" >&2; exit 2; }
image=$(readlink -f "$1") from=$(readlink -f "$2")
repo=$(cd "$(dirname "$0")/../.." && pwd)
cc=${CC:-aarch64-linux-gnu-gcc}
work=$(mktemp -d "${TMPDIR:-/tmp}/game-switch.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
root=$work/root
mkdir -p "$root"/{usr/{bin,lib/{systemd,libretro,bird/core-id}},dev,proc,sys,run,tmp,var/log,etc,flash/bird} \
    "$root"/storage/{bird-data/Bird/{state,log},roms/{GB,SNES,PSP,savestates/psp},.config/{profile.d,system/configs,ppsspp/PSP/SYSTEM}} \
    "$root/storage/.config/retroarch/config/Gambatte"
for name in bin lib; do ln -s usr/$name "$root/$name"; done
ln -s usr/lib "$root/lib64"
ln -s bin "$root/usr/sbin"
ln -s ../run "$root/var/run"
libs=$from/usr/lib/aarch64-linux-gnu
[[ -e $libs ]] || libs=$from/usr/lib
cp -L "$from"/usr/bin/bash "$from"/usr/bin/timeout "$root/usr/bin/" 2>/dev/null || cp -L "$from"/bin/{bash,timeout} "$root/usr/bin/"
cp -L "$(find "$from" -name busybox -type f | head -1)" "$root/usr/bin/busybox"
for name in ld-linux-aarch64.so.1 libc.so.6 libm.so.6 libtinfo.so.6 libsystemd.so.0 libcap.so.2 libgcrypt.so.20 \
    libgpg-error.so.0 liblz4.so.1 liblzma.so.5 libzstd.so.1; do
    [[ ! -e $libs/$name ]] || cp -L "$libs/$name" "$root/usr/lib/"
done
for name in sh cat rm mkdir ls sleep usleep grep cp readlink mount poweroff sed chmod touch; do
    ln -s busybox "$root/usr/bin/$name"
done

# What is tested.
"$cc" -std=gnu11 -O2 -static -o "$root/usr/lib/systemd/systemd" "$repo/tools/system/bird-init.c"
ln -s ../lib/systemd/systemd "$root/usr/bin/systemctl"
bash "$repo/tools/system/content-tuples.sh" "$repo/kernel/rocknix/stock-root/run-content.sh" >"$work/content-tuples.h"
"$cc" -mcpu=cortex-a53 -Os -std=gnu11 -Wall -Wextra -Wno-format-truncation -idirafter /usr/include -I"$work" \
    -o "$root/usr/bin/bird-scope" "$repo/tools/system/bird-scope.c" -L"$libs" -l:libsystemd.so.0 -Wl,--allow-shlib-undefined
clang --target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 -ffreestanding -fno-builtin -fno-stack-protector -fvisibility=hidden \
    -nostdlib -I"$repo/launcher" -c "$repo/kernel/rocknix/stock-root/bird-fixed-controls.c" -o "$work/controls.o"
ld.lld -static --gc-sections -e _start "$work/controls.o" -o "$root/flash/bird/bird-fixed-controls"
for name in supervisor.sh first-frame-prep.sh bird-fixed-control-exit.sh; do
    install -m755 "$repo/kernel/rocknix/stock-root/$name" "$root/flash/bird/"
done

"$cc" -O1 -std=gnu11 -static -Wall -DMENU_NO_GUIDE ${GROW_MS:+-DGROW_MS=$GROW_MS} -I"$repo/apps/kit" -I"$repo/tools/phone" \
    -I"$repo/tools/system" -o "$root/usr/bin/bird-game-menu" "$repo"/apps/{game-menu/game-menu.c,kit/bird-kit.c,kit/qrcodegen.c,notes/notes.c,patches/patches.c} -lm

# What is not.
"$cc" -static -O2 -Wall -Wno-unused-function -I"$repo/apps/game-menu" -o "$root/usr/bin/pad" "$repo/tools/cloud/game-switch-guest.c"
for name in retroarch ppsspp; do ln "$root/usr/bin/pad" "$root/usr/bin/$name"; done
ln "$root/usr/bin/pad" "$root/flash/bird/bird-kiosk"
printf '#!/bin/sh\nexit 0\n' | tee "$root"/flash/bird/{fixed-storage.sh,bird-volume.sh,bird-input-tester} >"$root/usr/bin/bird-ready"
printf '#!/bin/sh\necho "GUEST FAIL the script ran a game" >/dev/console\nexit 1\n' >"$root/flash/bird/run-content.sh"
printf '#!/bin/sh\nmkdir -p /var/run/0-runtime-dir/pulse\n: >/var/run/0-runtime-dir/pulse/native\nexec sleep 10000\n' >"$root/usr/bin/pipewire"
cat >"$root/flash/bird/bird-launcher" <<'GUEST'
#!/bin/bash
n=0
[ ! -r /run/menus ] || read -r n </run/menus
echo $((n + 1)) >/run/menus
while [ ! -e /run/bird/pad-ready ]; do sleep .1; done
read -r up _ </proc/uptime
echo "GUEST $up menu $((n + 1)) after=${1##*/}" >/dev/console
: >/run/bird/bird-first-frame-ready
sleep 1
case $n in
    0) printf '\n%s\n' /storage/roms/GB/One.gb >>/storage/bird-data/Bird/state/recent.txt
       printf '1\ngambatte\nONE\n/storage/roms/GB/One.gb\n' >/run/bird/bird-launch-request; exit 10 ;;
    1) printf '\n%s\n' /storage/roms/SNES/Two.sfc >>/storage/bird-data/Bird/state/recent.txt
       printf '1\nsnes9x\nTWO\n/storage/roms/SNES/Two.sfc\n' >/run/bird/bird-launch-request; exit 10 ;;
esac
exec sleep 1000
GUEST
storage=$root/storage
echo game | tee "$storage"/roms/{GB/One.gb,SNES/Two.sfc,PSP/Three.iso} >"$storage/.config/retroarch/config/Gambatte/Gambatte.opt"
mkdir "$storage/roms/savestates/psp/ppsspp-sa"
: >"$storage/.config/system/configs/system.cfg"
printf 'FrameSkip = 0\n' >"$storage/.config/ppsspp/PSP/SYSTEM/ppsspp.ini"
printf 'bird-saves-v1\n' >"$storage/bird-data/Bird/state/save-profile"
printf '\n%s\n' /storage/roms/PSP/Three.iso /storage/roms/SNES/Two.sfc >"$storage/bird-data/Bird/state/recent.txt"
printf '%s\n' 'video_fullscreen_x = "0"' 'video_fullscreen_y = "0"' 'network_cmd_enable = "true"' \
    'network_cmd_port = "55355"' 'config_save_on_exit = "false"' >"$storage/.config/retroarch/retroarch.cfg"
for core in gambatte snes9x; do
    echo core | tee "$root/usr/lib/libretro/${core}_libretro.so" >"$root/usr/lib/libretro/${core}_libretro.info"
    printf '%064d_%064d\n' 1 2 >"$root/usr/lib/bird/core-id/$core"
done
cat >"$root/init" <<'GUEST'
#!/bin/sh
mount -t devtmpfs dev /dev
mount -t proc proc /proc
mount -t sysfs sys /sys
mount -t tmpfs run /run
mkdir -p /run/bird/log
for name in profile-contract-ready:bird-profiles-v1 application-contract-ready:bird-application-v1; do
    printf 'contract_revision=%s\npublished_uptime=1.00\n' ${name#*:} >/run/bird/${name%:*}
done
/usr/bin/pad &
(sleep 100; echo 'GUEST FAIL no end' >/dev/console; cat /run/bird/log/essway /storage/bird-data/Bird/log/*.log >/dev/console; poweroff -f) &
exec /usr/lib/systemd/systemd
GUEST
chmod 755 "$root/init" "$root"/flash/bird/* "$root"/usr/bin/{bird-ready,pipewire}
(cd "$root" && find . -print0 | cpio -0 -o -H newc --quiet --owner=0:0 | gzip -1n) >"$work/initrd"
rm -rf "$root"

timeout 170 "${QEMU_AARCH64:-qemu-system-aarch64}" -machine virt,gic-version=3 -accel tcg -cpu cortex-a53 -smp 4 \
    -m 1024 -nodefaults -nographic -serial stdio -nic none -no-reboot -kernel "$image" -initrd "$work/initrd" \
    -append "rdinit=/init console=ttyAMA0 loglevel=4 panic=-1" </dev/null | tr -d '\r' >"$work/log" || :
[[ -z ${KEEP_LOG:-} ]] || cp "$work/log" "$KEEP_LOG"
grep -a GUEST "$work/log" | grep -av ' button ' || :
python3 - "$work/log" <<'CHECK'
import re
import sys
text = open(sys.argv[1], errors="replace").read()
got = []
# From A to the game's end: the growing card must not be in it. GROW_MS=0 builds
# the menu without it, to compare. An emulator's times, so only the difference says anything.
pressed = None
for when, what in re.findall(r"GUEST +([\d.]+) (button a down|end \w+|step .*)", text):
    if what == "button a down":
        pressed = int(when)
    elif what.startswith("end ") and pressed:
        print("from A to the game's end:", int(when) - pressed, "ms", what[4:])
        pressed = None
for line in re.findall(r"GUEST +([\d.]+ .*)", text):
    when, what = line.split(" ", 1)
    if re.match("game|end|saved|menu|shows|switcher|FAIL|step", what):
        got.append((when, what))
events = [what for _, what in got]
assert not [e for e in events if e.startswith("FAIL")], "see FAIL above"
order = [re.sub(" from=.*", "", e) for e in events if re.match("game|menu", e)]
assert order == ["menu 1 after=", "game One played=0", "game Two played=0", "game One played=1",
                 "game Three played=0", "menu 2 after=Three.iso", "game Two played=1",
                 "game Three played=1", "game One played=2"], order
off = events.index("step off, so nothing may happen")
assert events[off + 1] == "step to the game before", events[off:off + 3]
shown = [e[6:] for e in events[:events.index("step a switch while the power goes off")] if e.startswith("shows")]
assert shown == ["SHOW_MSG NEXT: TWO", "SHOW_MSG NEXT: ONE", "SHOW_MSG NEXT: TWO", "SHOW_MSG NEXT: THREE",
                 "NEXT ONE", "STAY THREE"], shown  # the switcher says nothing more
# B left the switcher and the game; A and A after a step to the right went on.
assert events.count("switcher up") == 3, events
saved = {}
for e in events:
    if e.startswith("saved"):
        _, name, count = e.split()
        saved[name] = int(count)
print("on the card at the end:", saved)
assert saved == {"One": 3, "Two": 2, "Three": 2}, saved
CHECK
echo 'game switch guest: PASS'
