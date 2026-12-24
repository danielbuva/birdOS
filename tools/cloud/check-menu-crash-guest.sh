#!/bin/bash
# What a menu that crashes leaves behind, with the real bird-init and
# supervisor.sh on an emulated ARM64 machine. The menu, the game and the
# message screen are stand-ins that say on the console what they did.
#
#   check-menu-crash-guest.sh build ROOT INITRD    ROOT: a SYSTEM tree with Bash,
#                                                  BusyBox and coreutils
#   check-menu-crash-guest.sh run IMAGE INITRD     needs only QEMU
#
# IMAGE is grow-guest.config with cgroups. SUPERVISOR=file builds with another
# supervisor, for example the one of an installed build.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)

build() {
    local from=$1 out=$2
    root=$(mktemp -d)
    trap 'rm -rf -- "$root"' EXIT
    mkdir -p "$root"/{usr/{bin,lib/systemd},dev,proc,sys,run,tmp,var,storage/bird-data/Bird/log,etc,flash/bird}
    for name in bin lib; do ln -s usr/$name "$root/$name"; done
    ln -s usr/lib "$root/lib64"
    ln -s lib "$root/usr/lib64"
    ln -s bin "$root/usr/sbin"
    cp -L "$from"/usr/bin/{bash,busybox,coreutils} "$root/usr/bin/"
    cp -L "$from"/usr/lib/{ld-linux-aarch64.so.1,libc.so.6,libresolv.so.2} "$root/usr/lib/"
    cp -L "$from"/usr/lib/libtinfo.so.6 "$root/usr/lib/" 2>/dev/null || :  # A distribution's Bash needs it.
    for name in sh cat rm mkdir ls sleep usleep grep cp readlink mount poweroff; do
        ln -s busybox "$root/usr/bin/$name"
    done
    ln -s coreutils "$root/usr/bin/timeout"
    "${CC:-aarch64-linux-gnu-gcc}" -std=gnu11 -O2 -static -o "$root/usr/lib/systemd/systemd" \
        "$repo/tools/system/bird-init.c"
    ln -s ../lib/systemd/systemd "$root/usr/bin/systemctl"
    install -m755 "${SUPERVISOR:-$repo/kernel/rocknix/stock-root/supervisor.sh}" "$root/flash/bird/supervisor.sh"
    install -m755 "$repo/kernel/rocknix/stock-root/first-frame-prep.sh" "$root/flash/bird/"
    printf '#!/bin/sh\nexit 0\n' | tee "$root/flash/bird/fixed-storage.sh" >"$root/usr/bin/bird-ready"
    printf '#!/bin/sh\necho "GUEST game" >/dev/console\n' >"$root/flash/bird/run-content.sh"
    printf '#!/bin/sh\necho "GUEST screen $2" >/dev/console\n' >"$root/flash/bird/bird-input-tester"
    # plan= on the command line: what the first, second, ... menu does.
    cat >"$root/flash/bird/bird-launcher" <<'GUEST'
#!/bin/bash
read -r line </proc/cmdline
plan=${line##*plan=} plan=${plan%% *} n=0
[ ! -r /run/menus ] || read -r n </run/menus
echo $((n + 1)) >/run/menus
IFS=, read -ra steps <<<"$plan"
step=${steps[n]:-stay}
read -r up _ </proc/uptime
case $0 in /flash/*) menu=menu ;; *) menu='menu of another' ;; esac
echo "GUEST $menu $((n + 1)) $step uptime=$up" >/dev/console
case $step in undrawn) kill -SEGV $$ ;; hang) exec sleep 1000 ;; esac
: >/run/bird/bird-first-frame-ready
sleep 1
case $step in
    game) : >/run/bird/bird-launch-request; exit 10 ;;
    crash) kill -SEGV $$ ;;
    killed) kill -KILL $$ ;;
    late) sleep 65; kill -SEGV $$ ;;
    off) exit 11 ;;
    asked) systemctl --no-block start poweroff.target ;;
esac
exec sleep 1000
GUEST
    # The program for later of a theme, whose early one has just left, and a
    # stand-in for bird-scope, which mounts its package and says where it is.
    cp "$root/flash/bird/bird-launcher" "$root/usr/bin/other"
    printf '#!/bin/sh\n[ "$1 $2" != "menu other" ] || echo /usr/bin/other\n' >"$root/usr/bin/bird-scope"
    cat >"$root/init" <<'GUEST'
#!/bin/sh
mount -t devtmpfs dev /dev
mount -t proc proc /proc
mount -t sysfs sys /sys
mount -t tmpfs run /run
if grep -q other=1 /proc/cmdline; then
    mkdir -p /run/bird
    echo other >/run/bird/bird-first-frame-ready
    echo 13 >/run/bird/bird-launch-action
fi
(
    # Supervisor gone for five seconds: the last picture stays for good.
    gone=0
    while [ $gone -lt 5 ]; do
        sleep 1
        [ -e /run/menus ] || continue
        if grep -qs '[s]upervisor.sh' /proc/[0-9]*/cmdline; then gone=0; else gone=$((gone + 1)); fi
    done
    echo 'GUEST FROZEN no menu and nothing to start one' >/dev/console
    grep launcher /storage/bird-data/Bird/log/*supervisor* >/dev/console
    poweroff -f
) &
exec /usr/lib/systemd/systemd
GUEST
    chmod 755 "$root/init" "$root"/flash/bird/* "$root"/usr/bin/{other,bird-scope,bird-ready}
    (cd "$root" && find . -print0 | cpio -0 -o -H newc --quiet --owner=0:0 | gzip -n) >"$out"
}

guest() {
    "${QEMU_AARCH64:-qemu-system-aarch64}" -machine virt,gic-version=3 -accel tcg -cpu cortex-a53 -smp 2 \
        -m 1024 -nodefaults -nographic -serial stdio -nic none -no-reboot -kernel "$1" -initrd "$2" \
        -append "rdinit=/init console=ttyAMA0 loglevel=6 panic=-1 plan=$3 ${4:-}" </dev/null | tr -d '\r' |
        grep -aE 'GUEST|Power down|panic|supervisor' || :
}

expect() {
    local name=$1 plan=$2 menus=$3 want=$4
    got=$(guest "$image" "$initrd" "$plan" "${5:-}")
    printf '== %s (%s)\n%s\n' "$name" "$plan" "$got"
    [[ $(grep -c 'GUEST menu' <<<"$got") = "$menus" && $got == *'Power down'* && $got == $want ]] || {
        echo "FAIL $name"
        failed=1
    }
}

case ${1:-} in
    build) build "$2" "$3" ;;
    run)
        image=$2 initrd=$3 failed=0
        [[ $initrd = /* ]] || initrd=$PWD/$initrd
        for plan in 'after a game|game,crash,off|3|*' 'killed|killed,off|2|*' \
            'keeps crashing|game,crash,undrawn,crash,off|4|*KEEPS STOPPING*' \
            'never draws|hang,hang,hang,off|3|*KEEPS STOPPING*' \
            'a minute apart|crash,crash,late,off|4|*' 'power off asked elsewhere|asked|1|*'; do
            IFS='|' read -r name steps menus want <<<"$plan"
            expect "$name" "$steps" "$menus" "$want"
            [[ $want != '*' || $got != *KEEPS* ]] || failed=1
            [[ $got != *FROZEN* ]] || failed=1
        done
        expect 'another menu' game,game,off 3 '*another 1*another 2*another 3*' other=1
        expect 'another menu crashes once' crash,game,off 3 '*another 1*THE MENU STOPPED*menu 2*menu 3*' other=1
        [[ $got != *'another 2'* ]] || failed=1
        expect 'another menu never draws' undrawn,off 2 '*another 1*THE MENU STOPPED*menu 2*' other=1
        expect 'another menu hangs' hang,off 2 '*another 1*THE MENU STOPPED*menu 2*' other=1
        [[ $failed = 0 ]] && echo ok
        ;;
    *) sed -n 2,13p "$0" >&2; exit 2 ;;
esac
