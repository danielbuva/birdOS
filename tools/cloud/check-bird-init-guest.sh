#!/bin/bash
# Opt-in AArch64 guest contract. Does not need Docker, a card image, or SYSTEM.
set -euo pipefail
if [[ $# != 3 ]]; then
    echo "usage: $0 IMAGE EARLY_ROOT AARCH64_GLIBC_LIBDIR" >&2
    exit 2
fi
repo=$(cd "$(dirname "$0")/../.." && pwd)
image=$(realpath "$1")
early=$(realpath "$2")
lib=$(realpath "$3")
for file in "$image" "$early/usr/bin/busybox" "$lib/ld-linux-aarch64.so.1" "$lib/libc.so.6"; do
    [[ -s $file ]] || { echo "missing guest input: $file" >&2; exit 2; }
done
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
root=$tmp/root
mkdir "$root"
cp -a "$early/." "$root/"
# The early root's loader link points into a real SYSTEM. Here glibc
# belongs only to bird-init; the early tools keep their original musl.
rm -f "$root/usr/lib/ld-linux-aarch64.so.1"
install -m755 "$lib/ld-linux-aarch64.so.1" "$lib/libc.so.6" "$root/usr/lib/"
sysroot=()
if [[ -n ${BIRD_GUEST_SYSROOT:-} ]]; then sysroot+=("--sysroot=$BIRD_GUEST_SYSROOT"); fi
"${CC:-aarch64-linux-gnu-gcc}" "${sysroot[@]}" -std=gnu11 -O2 -Wall -Wextra -Werror \
    -Wno-missing-field-initializers -static-libgcc -DBIRD_INIT_GUEST '-DTROOT="/probe"' \
    "-DBIRD_INIT_TABLE=\"$repo/kernel/rocknix/tests/bird-init/table.h\"" \
    -o "$root/usr/sbin/bird-init" "$repo/tools/system/bird-init.c"
ln -s ../sbin/bird-init "$root/usr/bin/systemctl"
ln -s ../sbin/bird-init "$root/usr/bin/systemd-run"
ln -s busybox "$root/usr/bin/sleep"
scope=0
if [[ -n ${BIRD_GUEST_SCOPE_BINARY:-} || -n ${BIRD_GUEST_SCOPE_LIBDIR:-} ]]; then
    scope_lib=${BIRD_GUEST_SCOPE_LIBDIR:?set BIRD_GUEST_SCOPE_LIBDIR}
    install -m755 "${BIRD_GUEST_SCOPE_BINARY:?set BIRD_GUEST_SCOPE_BINARY}" "$root/usr/bin/bird-scope"
    cp -L "$scope_lib/libsystemd.so.0" "$scope_lib/libcap.so.2" "$lib/libm.so.6" "$root/usr/lib/"
    scope=1
fi
cat > "$root/init" <<'GUEST'
#!/bin/sh
export PATH=/usr/bin:/usr/sbin:/bin:/sbin
b=/usr/bin/busybox
ctl=/usr/bin/systemctl
runner=/usr/bin/systemd-run
p=/probe
log=/run/bird/log/init
$b mount -t devtmpfs dev /dev
$b mount -t proc proc /proc
$b mkdir -p "$p"
fail() {
    echo "BIRD_GUEST_FAIL: $*" >/dev/console
    "$b" tail -n 45 "$log" >/dev/console
    "$ctl" --no-block start poweroff.target
    exit 1
}
wait_for() {
    i=0
    until "$@" 2>/dev/null; do
        i=$((i+1))
        [ "$i" -lt 15 ] || fail "timed out: $*"
        "$b" sleep 1
    done
}
count() {
    [ -f "$1" ] && [ "$("$b" wc -l <"$1")" -eq "$2" ]
}
starts() {
    [ "$("$b" grep -c " $1 start" "$log")" -eq "$2" ]
}
(
    wait_for test -S /run/bird/init.sock
    wait_for "$b" grep -q 'boot-mark initial-schedule-done uptime_us=' "$log"
    "$b" awk '
        BEGIN { n=split("main-entry early-mounts-done directories-done links-done controls-done seed-dispatched machine-id-done control-setup-done initial-schedule-done", names, " ") }
        $2=="boot-mark" {
            if (++seen>n || $3!=names[seen] || $4!~/^uptime_us=[0-9]+$/) bad=1
            t=$4; sub(/^uptime_us=/,"",t)
            if (t+0<last) bad=1
            last=t+0
        }
        END { exit !(seen==n && !bad) }
    ' "$log" || fail "missing or out-of-order absolute boot marks"
    echo BIRD_GUEST_BOOT_MARKS=ok
    [ "$("$b" cat /proc/1/comm)" = bird-init ] && [ -c /dev/null ] || fail "PID 1 or devtmpfs"
    "$ctl" --no-block start after-slow || fail "queue after-slow"
    wait_for test -e "$p/after-slow"
    [ -e "$p/slow" ] || fail "after-slow ran early"
    [ "$("$b" sort "$p/order" | "$b" tr '\n' ' ')" = 'a b c ' ] || fail "run order markers"
    [ "$("$b" head -n 1 "$p/order")" = a ] || fail "a did not finish first"
    "$b" awk '/b start/{b=NR} /c start/{c=NR} END{exit !(b && c && b<c)}' "$log" || fail "b/c start order"
    [ ! -e "$p/ran-needs" ] && [ ! -e "$p/ran-skip" ] && [ ! -e "$p/ran-masked" ] || fail "failed requirement, condition or mask"
    count "$p/flaky" 3 && "$ctl" is-active --quiet flaky || fail "restart-on-failure count"
    if "$ctl" start missing >/dev/null 2>&1; then fail "unknown unit accepted"; fi
    [ ! -e "$p/demand" ] || fail "demand ran during boot"
    "$ctl" start demand || fail "start demand"
    wait_for test -e "$p/demand"
    "$ctl" is-active --quiet demand || fail "demand inactive"
    "$ctl" stop demand || fail "stop demand"
    wait_for "$b" grep -q ' demand exit' "$log"

    [ -e "$p/after-bus" ] && [ ! -e "$p/bus" ] || fail "ordering alone started the bus"
    for cycle in 1 2; do
        "$ctl" --no-block start needs-bus || fail "request needs-bus"
        wait_for count "$p/bus" "$cycle"
        [ ! -e "$p/bus-ready" ] && starts needs-bus "$((cycle-1))" || fail "consumer started before readiness in cycle $cycle"
        : >"$p/bus-release"
        wait_for "$ctl" is-active --quiet needs-bus
        starts needs-bus "$cycle" || fail "wrong consumer start count in cycle $cycle"
        "$ctl" stop needs-bus || fail "stop needs-bus"
        "$ctl" stop bus || fail "stop bus"
        # No replacement starts until both previous processes exit.
        wait_for sh -c 'test "$(grep -c " needs-bus exit" "$1")" -eq "$2" && test "$(grep -c " bus exit" "$1")" -eq "$2"' sh "$log" "$cycle"
        "$b" rm -f "$p/bus-ready" "$p/bus-release"
    done
    echo BIRD_GUEST_READY_CYCLES=2
    "$runner" --no-block --unit=guest-transient --setenv=EXPECTED=scope-test -- /bin/sh -c 'echo "$EXPECTED" >/probe/transient' || fail "transient request"
    wait_for "$b" grep -Fxq scope-test "$p/transient"

    if [ -x /usr/bin/bird-scope ]; then
        unit=bird-content-00000001-2-3.scope
        cg=/sys/fs/cgroup/system.slice/$unit
        "$runner" --scope --unit="$unit" -- /bin/sh -c 'trap "" TERM; : >/probe/scoped; exec /usr/bin/sleep 45' &
        child=$!
        "$b" sleep 45 &
        control=$!
        wait_for test -f "$p/scoped"
        "$b" grep -Fxq "$child" "$cg/cgroup.procs" || fail "scope PID"
        if "$runner" --scope --unit="$unit" -- /usr/bin/sleep 1 >/dev/null 2>&1; then fail "duplicate scope accepted"; fi
        inode=$("$b" stat -t "$cg" | "$b" awk '{print $8}') || fail "scope inode"
        invocation=$(printf '%016x%016x' "$inode" "$inode")
        /usr/bin/bird-scope active "$unit" "$invocation" || fail "exact scope not active"
        /usr/bin/bird-scope stop "$unit" 00000000000000010000000000000001; status=$?
        [ "$status" = 1 ] && kill -0 "$child" || fail "stale invocation changed the live scope"
        /usr/bin/bird-scope stop "$unit" "$invocation" >"$p/scope-stop"; status=$?
        "$b" cat "$p/scope-stop"
        [ "$status" = 1 ] && "$b" grep -q ' action=term$' "$p/scope-stop" && "$b" grep -q ' action=kill$' "$p/scope-stop" || fail "exact stop did not deliver TERM then cgroup kill"
        wait "$child"; rc=$?
        [ "$rc" = 137 ] && [ ! -d "$cg" ] && kill -0 "$control" || fail "scope survived or unrelated process killed"
        kill "$control"; wait "$control" 2>/dev/null || :
        echo BIRD_GUEST_NATIVE_SCOPE=ok
    else
        cg=/sys/fs/cgroup/system.slice/bird-guest-probe.scope
        "$runner" --scope --unit=bird-guest-probe -- /usr/bin/sleep 45 &
        child=$!
        wait_for "$b" grep -Fxq "$child" "$cg/cgroup.procs"
        if "$runner" --scope --unit=bird-guest-probe -- /usr/bin/sleep 1 >/dev/null 2>&1; then
            fail "duplicate scope accepted"
        fi
        if ! echo 1 >"$cg/cgroup.kill"; then
            kill "$child" 2>/dev/null || :
            wait "$child" 2>/dev/null || :
            fail "cgroup v2 kill"
        fi
        wait "$child"; rc=$?
        [ "$rc" = 137 ] && "$b" grep -Fxq 'populated 0' "$cg/cgroup.events" || fail "cgroup retained child"
        # The empty cgroup disappears with the disposable guest.
    fi
    echo BIRD_GUEST_CONTRACT=ok
    "$ctl" --no-block start poweroff.target || fail "request poweroff"
) &
exec /usr/sbin/bird-init
GUEST
chmod 0755 "$root/init"
(cd "$root" && find . -print0 | cpio -0 -o -H newc --owner=0:0 | gzip -n -9) >"$tmp/initrd"
rc=0
timeout 85s "${QEMU_AARCH64:-qemu-system-aarch64}" -machine virt,gic-version=3 -accel tcg \
    -cpu cortex-a53 -smp 2 -m 2048 -nodefaults -nographic -serial stdio -nic none -no-reboot \
    -kernel "$image" -initrd "$tmp/initrd" -append 'rdinit=/init console=ttyAMA0 earlycon=pl011,0x09000000 quiet panic=0' \
    >"$tmp/serial" 2>&1 || rc=$?
tr -d '\r' <"$tmp/serial" >"$tmp/report"
cat "$tmp/report"
[[ $rc = 0 ]] && ! grep -q 'BIRD_GUEST_FAIL:' "$tmp/report" &&
    grep -Fxq BIRD_GUEST_BOOT_MARKS=ok "$tmp/report" &&
    grep -Fxq BIRD_GUEST_READY_CYCLES=2 "$tmp/report" &&
    grep -Fxq BIRD_GUEST_CONTRACT=ok "$tmp/report" &&
    grep -Fxq BIRD_GUEST_STOP_POST=ok "$tmp/report" &&
    grep -q 'reboot: Power down' "$tmp/report" &&
    { [[ $scope = 0 ]] || grep -Fxq BIRD_GUEST_NATIVE_SCOPE=ok "$tmp/report"; }
