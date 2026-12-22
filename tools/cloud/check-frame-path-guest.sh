#!/usr/bin/env bash
# Follow pictures from a program to the panel in an emulated guest.
#   check-frame-path-guest.sh IMAGE ROOT KIOSK [COMMAND...]
# IMAGE: arm64 kernel with frame-path/{vkms-sun4i.patch,panfrost-stub.c,guest.config}.
# ROOT:  directory with an arm64 Ubuntu root (see README.md). It is only read.
# KIOSK: an arm64 bird-kiosk.
# COMMAND runs as the kiosk's only client, after VAR=VALUE words for it.
# "game FRAMES [OSD]" is the built-in one and the default. "mesa-cost" needs no
# kiosk and counts instructions instead.
# INCLUDE: directory with the EGL, GLES2, KHR, SDL2 and gbm.h headers.
# MESA: a directory in ROOT with another Mesa under usr/lib, such as /opt/m24.
set -euo pipefail
[[ $# -ge 3 ]] || { sed -n '2,12s/^# \{0,1\}//p' "$0"; exit 2; }
image=$(readlink -f "$1") root=$(readlink -f "$2") kiosk=$(readlink -f "$3")
shift 3
[[ $# -gt 0 ]] || set -- game 60
here=$(dirname "$(readlink -f "$0")")
work=$(mktemp -d "${TMPDIR:-/tmp}/frame-path.XXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work/run"
libs=$root/usr/lib/aarch64-linux-gnu
for name in game mesa-cost; do
    "${CC:-aarch64-linux-gnu-gcc}" -O2 -Wall -DEGL_NO_X11 -I"${INCLUDE:?}" "$here/frame-path/$name.c" \
        -o "$work/run/$name" -Wl,--unresolved-symbols=ignore-all \
        "$libs/libSDL2-2.0.so.0" "$libs/libEGL.so.1" "$libs/libGLESv2.so.2" "$libs/libgbm.so.1"
done
cp "$kiosk" "$work/run/bird-kiosk"
[[ -z ${FILM:-} ]] || cp "$FILM" "$work/run/film"
printf 'MESA=%q\nset --' "${MESA:-}" >"$work/run/client"
printf ' %q' "$@" >>"$work/run/client"
cat >"$work/run/init" <<'E2'
#!/usr/bin/busybox sh
b=/usr/bin/busybox PATH=/run/x:/usr/bin:/usr/sbin HOME=/root LANG=C.UTF-8
export PATH HOME LANG MESA_SHADER_CACHE_DISABLE=1 XDG_RUNTIME_DIR=/run/user
. /run/x/client
if [ "$MESA" ]; then
    l=$MESA/usr/lib/aarch64-linux-gnu
    export LD_LIBRARY_PATH=$l LIBGL_DRIVERS_PATH=$l/dri GBM_BACKENDS_PATH=$l/gbm
fi
if [ "$1" = mesa-cost ]; then
    for i in 1 2 3; do mesa-cost; done
else
    echo root:x:0: >/etc/group; echo root:x:0:0:root:/root:/bin/sh >/etc/passwd
    SEATD_VTBOUND=0 seatd -g root >/run/seatd.log 2>&1 &
    $b sleep 1
    env WLR_DRM_DEVICES=/dev/dri/card1 WLR_BACKENDS=drm,libinput WLR_LIBINPUT_NO_DEVICES=1 \
        XKB_CONFIG_ROOT=/usr/share/X11/xkb DRIRC_CONFIGDIR=/dev/null \
        BIRD_KIOSK_TEST_OUTPUT=Virtual-1 BIRD_KIOSK_DEBUG=1 bird-kiosk >/run/kiosk.log 2>&1 &
    for i in $($b seq 100); do [ -e /run/bird/kiosk-ready ] && break; $b sleep 0.2; done
    env WAYLAND_DISPLAY=wayland-1 SDL_VIDEODRIVER=wayland DISPLAY=:0 "$@"
    echo "client exit $?"
    $b cat /run/seatd.log /run/kiosk.log
    $b grep BIRD /sys/kernel/tracing/trace
fi
E2
cat >"$work/bird-init" <<'E2'
#!/usr/bin/busybox sh
b=/usr/bin/busybox
$b mount -t proc proc /proc; $b mount -t sysfs sysfs /sys; $b mount -t tmpfs run /run
$b mount -t tmpfs tmp /tmp; $b mount -t tracefs t /sys/kernel/tracing
$b mkdir -p /dev/shm /run/bird /run/user /run/x; $b mount -t tmpfs shm /dev/shm
$b chmod 700 /run/user
$b tar xf /dev/vdb -C /run/x
$b timeout 100 $b sh /run/x/init || echo "guest stopped"
$b sync; echo o >/proc/sysrq-trigger; $b sleep 9
E2
chmod +x "$work/bird-init" "$work/run/"{game,mesa-cost,bird-kiosk}
tar cf "$work/run.tar" -C "$work/run" .
truncate -s "${SIZE:-6G}" "$work/root.img"
mke2fs -q -F -t ext4 -d "$root" "$work/root.img"
debugfs -w -f - "$work/root.img" >/dev/null 2>&1 <<E2
write $work/bird-init bird-init
set_inode_field bird-init mode 0100755
E2
cores=(-smp 4)
[[ $1 != mesa-cost ]] || cores=(-smp 1 -icount shift=0,sleep=on)
timeout 170 qemu-system-aarch64 -M virt -cpu cortex-a53 "${cores[@]}" -m 2G -nographic -no-reboot \
    -kernel "$image" -append "console=ttyAMA0 root=/dev/vda rw init=/bird-init quiet" \
    -drive file="$work/root.img",if=virtio,format=raw,cache=unsafe \
    -drive file="$work/run.tar",if=virtio,format=raw,readonly=on 2>&1 | tr -d '\r' >"$work/log" || :
[[ -z ${LOG:-} ]] || cp "$work/log" "$LOG"
grep -aoE '^(game|mesa-cost).*|client exit.*|guest stopped' "$work/log" || { tail -20 "$work/log"; exit 1; }
[[ $1 != mesa-cost ]] || exit 0
echo "-- why a picture was drawn again, and when it was not"
{ grep -oE 'Buffer format .* cannot be scanned out|drmPrimeFDToHandle failed.*|Direct scan-out (en|dis)abled' "$work/log" || echo "none"; } | sort | uniq -c
echo "-- GPU jobs by program, and pictures on the panel"
sed -nE 's/ shared=[0-9]+//; s/.*BIRD (gpu|panel) /\1 /p' "$work/log" | sed -E 's/ little-endian \(0x[0-9a-f]+\)//' | sort | uniq -c
