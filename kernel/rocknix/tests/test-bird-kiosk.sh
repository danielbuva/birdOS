#!/bin/sh
# Host checks for bird-kiosk.
#
# Always: source contract greps. With the kiosk sysroot, clang/lld and a
# ROCKNIX SYSTEM tree present: build the exact release binary. With
# AArch64 Linux or qemu-aarch64 also present: run it on wlroots' headless
# backend against the pinned ROCKNIX libraries, connect a real xdg-shell
# client, and check readiness, fullscreen sizing, first frame, presentation
# feedback, the OSD
# datagram and SIGTERM cleanup.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
SOURCE=$ROOT/kernel/rocknix/stock-root/bird-kiosk.c
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-kiosk-test.XXXXXX")
KIOSK_PID=
cleanup() {
	[ -z "$KIOSK_PID" ] || kill -KILL "$KIOSK_PID" 2>/dev/null || :
	rm -rf "$TMP"
}
trap cleanup EXIT INT TERM HUP

grep -Fq '#define PANEL_OUTPUT "DSI-1"' "$SOURCE"
grep -Fq '#define WAYLAND_SOCKET "wayland-1"' "$SOURCE"
grep -Fq '#define READY_PATH "/run/bird/kiosk-ready"' "$SOURCE"
grep -Fq '#define OSD_SOCKET_NAME "bird-kiosk-osd"' "$SOURCE"
! grep -Fqi 'xwayland' "$SOURCE" || false # its libraries cost every PSP, DS and port start (docs/COMPONENTS.md#ports-that-open-an-x-display)
# Nor does bird-ready read them ahead: a name that SYSTEM lacks stops the build.
! grep -E '^kiosk .*/lib(xcb|X)' "$ROOT/tools/system/first-game.txt" || false
grep -Fq 'wlr_presentation_create(kiosk.display, kiosk.backend, 1)' "$SOURCE"
# A mouse (gptokeyb's, or a plugged one): nothing of it exists before a pointer
# device does, and the only cursor drawn is the program's, while the mouse moves.
POINTER=$ROOT/kernel/rocknix/stock-root/bird-kiosk-pointer.h
grep -Fq '#define POINTER_IDLE_MS 3000' "$POINTER"
! grep -Fq 'wlr_xcursor' "$POINTER" "$SOURCE" || false
grep -Fq 'kiosk->pointer = pointer_start(kiosk);' "$POINTER"
! grep -Eq 'wlr_(cursor|relative_pointer_manager_v1|pointer_constraints_v1)_create' "$SOURCE" || false
# Clients may connect only after the panel exists.
python3 - "$SOURCE" <<'PY'
import sys
s = open(sys.argv[1]).read()
main = s[s.index("int main(void)"):]
assert main.index("wlr_backend_start") < main.index("offer_scanout(") \
    < main.index("listen_display(") \
    < main.index("publish_ready(&kiosk)")
# wlroots' own offer would name the graphics chip's device beside ours.
assert "wlr_renderer_init_wl_display" not in s
for listener, owner in (
        ("new_toplevel", "wl_display_destroy("), ("new_popup", "wl_display_destroy("),
        ("new_input", "wlr_backend_destroy"), ("new_output", "wlr_backend_destroy")):
    assert main.index("wl_display_destroy_clients") < main.index(
        f"wl_list_remove(&kiosk.{listener}.link)") < main.index(owner)
# Latest-moment commit (docs/FRAME_LATENCY.md): while the kiosk waits, the
# flip only sends frame-done and holds idle frames off until the deadline.
# Holding frame-done back needs a commit, or no flip would ever send it.
frame = s[s.index("static void output_frame("):s.index("static void output_present(")]
assert frame.index("kiosk_commit_delay_ms(") < frame.index("frame_pending = true") \
    < frame.index("output_commit(output, scene_output) && delay > 0 &&") \
    < frame.index("kiosk_pace_start(") < frame.index("return;\n\t}\n\tif (delay > 0)") \
    < frame.index("wlr_scene_output_send_frame_done(")
commit = s[s.index("static int output_deadline("):s.index("static void output_frame(")]
assert commit.index("frame_pending = false") < commit.index("wlr_scene_output_commit(") \
    < commit.index("kiosk_pace_note(")
destroy = s[s.index("static void output_destroy("):s.index("static void new_output(")]
assert "wl_event_source_remove(output->deadline_timer)" in destroy
assert "wl_list_remove(&output->present.link)" in destroy
PY

# The commit timing arithmetic and the two policies on a model panel.
HOST_CC=$(command -v cc || command -v clang || :)
if [ -n "$HOST_CC" ]; then
	"$HOST_CC" -std=c11 -Wall -Wextra -Werror -O1 \
		"$ROOT/kernel/rocknix/tests/check-kiosk-pace.c" -o "$TMP/check-kiosk-pace"
	"$TMP/check-kiosk-pace"
else
	printf '%s\n' 'skip - kiosk pace check: no host C compiler'
fi

# The short keymap for the handheld's own keys, against the full one.
if [ -n "$HOST_CC" ] && XKB=$(pkg-config --cflags --libs xkbcommon 2>/dev/null); then
	# shellcheck disable=SC2086
	"$HOST_CC" -std=c11 -Wall -Wextra -Werror \
		"$ROOT/kernel/rocknix/tests/check-kiosk-keymap.c" -o "$TMP/check-kiosk-keymap" $XKB
	STATUS=0
	"$TMP/check-kiosk-keymap" || STATUS=$?
	case "$STATUS" in
	0) ;;
	77) printf '%s\n' 'skip - kiosk keymap check: no xkb-data' ;;
	*) exit 1 ;;
	esac
else
	printf '%s\n' 'skip - kiosk keymap check: no libxkbcommon'
fi

# Use the pinned compositor headers for both the host pointer test and the
# handheld's frame-queue client (tools/a53/kiosk-latency.c).
PROBE_CLANG=$(command -v clang || :)
PROBE_SYSROOT=$ROOT/kernel/rocknix/kiosk/bird-kiosk-sysroot-v1.tar.gz
PSR=$TMP/probe-sysroot
if [ -f "$PROBE_SYSROOT" ]; then
	mkdir -p "$PSR"
	tar -xzf "$PROBE_SYSROOT" -C "$PSR"
fi
if [ -n "$HOST_CC" ] && [ -d "$PSR" ]; then
	# Leave the host's libc headers in place.
	INC=$PSR/usr/include
	mkdir "$TMP/headers"
	cp -R "$INC"/wayland-*.h "$INC/xkbcommon" "$TMP/headers/"
	"$HOST_CC" -std=gnu11 -O1 -Wall -Wextra -Werror \
		-I "$ROOT/kernel/rocknix/stock-root/kiosk-protocols" -isystem "$TMP/headers" \
		-isystem "$INC/wlroots-0.19" -isystem "$INC/pixman-1" \
		"$ROOT/kernel/rocknix/tests/check-kiosk-pointer.c" -o "$TMP/check-kiosk-pointer"
	"$TMP/check-kiosk-pointer"
	# What programs are offered for buffers (docs/FRAME_PATH.md#the-kiosk-change).
	sed -n '/^\/\* ---- client buffers /,/^\/\* ---- main /p' "$SOURCE" >"$TMP/scanout.h"
	grep -Fq 'static bool offer_scanout(' "$TMP/scanout.h"
	"$HOST_CC" -std=gnu11 -O1 -Wall -Wextra -Werror -DSCANOUT_SOURCE="\"$TMP/scanout.h\"" \
		-isystem "$TMP/headers" -isystem "$INC/wlroots-0.19" -isystem "$INC/pixman-1" \
		"$ROOT/kernel/rocknix/tests/check-kiosk-scanout.c" -o "$TMP/check-kiosk-scanout"
	"$TMP/check-kiosk-scanout"
else
	printf '%s\n' 'skip - kiosk pointer and buffers: host compiler or kiosk sysroot absent'
fi
if [ -n "$PROBE_CLANG" ] && [ -d "$PSR" ]; then
	"$PROBE_CLANG" --target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 -std=c11 \
		-Wall -Wextra -Werror --sysroot="$PSR" -isystem "$PSR/usr/include" \
		-I "$PSR/gen" -c "$ROOT/tools/a53/kiosk-latency.c" -o "$TMP/kiosk-latency.o"
	rm -rf "$PSR"
else
	printf '%s\n' 'skip - kiosk latency client: clang or kiosk sysroot absent'
fi

# Prefer the Homebrew LLVM the canonical builder uses on the Mac.
BREW=/opt/homebrew/opt
[ -x "$BREW/llvm/bin/clang" ] && : "${CLANG:=$BREW/llvm/bin/clang}"
[ -x "$BREW/lld/bin/ld.lld" ] && : "${LLD:=$BREW/lld/bin/ld.lld}"
[ -x "$BREW/llvm/bin/llvm-readelf" ] && : "${READELF:=$BREW/llvm/bin/llvm-readelf}"
CLANG=${CLANG:-$(command -v clang || :)}
LLD=${LLD:-$(command -v ld.lld || :)}
READELF=${READELF:-$(command -v llvm-readelf || command -v readelf || :)}
SYSTEM_TREE=${SYSTEM_TREE:-$ROOT/kernel/work/rocknix-system-exact-20260701}
SYSROOT=${BIRD_KIOSK_SYSROOT_TARBALL:-$ROOT/kernel/rocknix/kiosk/bird-kiosk-sysroot-v1.tar.gz}
if [ -z "$CLANG" ] || [ -z "$LLD" ] || [ ! -f "$SYSROOT" ] || \
	[ ! -e "$SYSTEM_TREE/usr/lib/libwlroots-0.19.so" ]; then
	printf '%s\n' 'skip - build and run: toolchain, sysroot or SYSTEM tree absent' 'bird-kiosk tests: source PASS'
	exit 0
fi
build_kiosk() {
	CLANG=$CLANG LLD=$LLD READELF=$READELF SYSTEM_TREE=$SYSTEM_TREE \
	BIRD_KIOSK_SYSROOT_TARBALL=$SYSROOT BIRD_DEVICE=$1 \
		sh "$ROOT/kernel/rocknix/build-bird-kiosk.sh" "$2"
}
# Choosing the narrow panel must reach the standalone builder too.
build_kiosk "" "$TMP/kiosk-720"
build_kiosk rg35xxsp "$TMP/kiosk-640"
if cmp -s "$TMP/kiosk-720" "$TMP/kiosk-640"; then
	echo 'the standalone kiosk ignored the selected panel' >&2
	exit 1
fi
case "${BIRD_DEVICE:-}" in
	"") mv "$TMP/kiosk-720" "$TMP/bird-kiosk" ;;
	rg35xxsp) mv "$TMP/kiosk-640" "$TMP/bird-kiosk" ;;
	*) build_kiosk "$BIRD_DEVICE" "$TMP/bird-kiosk" ;;
esac

LIB=$SYSTEM_TREE/usr/lib
if [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ]; then
	# Use the same loader and libraries on a native ARM64 test host.
	set -- "$LIB/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$LIB"
elif QEMU=$(command -v qemu-aarch64); then
	QROOT=$TMP/qroot
	mkdir -p "$QROOT/usr"
	ln -s "$LIB" "$QROOT/lib"
	ln -s ../lib "$QROOT/usr/lib"
	set -- "$QEMU" -L "$QROOT"
else
	printf '%s\n' 'skip - run: qemu-aarch64 absent' 'bird-kiosk tests: build PASS'
	exit 0
fi

# Client, built against the same sysroot and ROCKNIX libwayland-client.
mkdir -p "$TMP/sysroot"
tar -xzf "$SYSROOT" -C "$TMP/sysroot"
SR=$TMP/sysroot
CRT=$SR/usr/lib/aarch64-linux-gnu
"$CLANG" --target=aarch64-linux-gnu -O1 -std=c11 -Wall -Wextra -Werror \
	--sysroot="$SR" -isystem "$SR/usr/include" -I "$SR/gen" \
	-c "$ROOT/kernel/rocknix/tests/kiosk-client.c" -o "$TMP/client.o"
"$CLANG" --target=aarch64-linux-gnu -O1 --sysroot="$SR" \
	-isystem "$SR/usr/include" -c "$SR/gen/xdg-shell-protocol.c" \
	-o "$TMP/xdg.o"
"$LLD" -o "$TMP/kiosk-client" -dynamic-linker /lib/ld-linux-aarch64.so.1 \
	"$CRT/crt1.o" "$CRT/crti.o" "$TMP/client.o" "$TMP/xdg.o" \
	"$LIB/libwayland-client.so.0" "$LIB/libc.so.6" "$CRT/libc_nonshared.a" \
	"$LIB/ld-linux-aarch64.so.1" "$CRT/crtn.o" --allow-shlib-undefined

mkdir -p "$TMP/xdg"
chmod 0700 "$TMP/xdg"

SOCKET_PROBE=$ROOT/kernel/rocknix/tests/probe-host-socket.py
STREAM_STATUS=0
python3 "$SOCKET_PROBE" unix-stream "$TMP/xdg/wayland-1" || STREAM_STATUS=$?
if [ "$STREAM_STATUS" -eq 77 ]; then
	printf '%s\n' 'bird-kiosk source and build: PASS'
fi
[ "$STREAM_STATUS" -eq 0 ] || exit "$STREAM_STATUS"

XDG_RUNTIME_DIR=$TMP/xdg WLR_BACKENDS=headless WLR_RENDERER=pixman \
WLR_HEADLESS_OUTPUTS=1 BIRD_KIOSK_TEST_OUTPUT=HEADLESS-1 \
BIRD_KIOSK_TEST_READY=$TMP/ready BIRD_GAME='/x/A Port.sh' BIRD_GAME_KIND=port \
	"$@" "$TMP/bird-kiosk" >"$TMP/kiosk.log" 2>&1 &
KIOSK_PID=$!
COUNT=0
while [ ! -e "$TMP/ready" ] && [ "$COUNT" -lt 300 ]; do
	kill -0 "$KIOSK_PID" 2>/dev/null || break
	COUNT=$((COUNT + 1))
	sleep 0.1
done
[ -e "$TMP/ready" ] || { cat "$TMP/kiosk.log" >&2; exit 1; }
[ -S "$TMP/xdg/wayland-1" ]

XDG_RUNTIME_DIR=$TMP/xdg WAYLAND_DISPLAY=wayland-1 \
	timeout 60 "$@" "$TMP/kiosk-client" >"$TMP/client.log" 2>&1 || {
	cat "$TMP/client.log" "$TMP/kiosk.log" >&2
	exit 1
}
# Headless default output is 1280x720; the panel is 640x480 on the device.
[ "$(sed -n 1p "$TMP/client.log")" = 'configure 1280 720 fullscreen=1' ] || {
	cat "$TMP/client.log" >&2
	exit 1
}
[ "$(sed -n 2p "$TMP/client.log")" = frame-done ]
# wp_presentation reports that the frame reached the output.
[ "$(sed -n 3p "$TMP/client.log")" = presented ] || {
	cat "$TMP/client.log" >&2
	exit 1
}

DGRAM_STATUS=0
DGRAM_RESULT=$(python3 "$SOCKET_PROBE" unix-datagram) || DGRAM_STATUS=$?
case "$DGRAM_STATUS" in 0|77) ;; *) exit "$DGRAM_STATUS" ;; esac
if [ "$DGRAM_STATUS" -eq 0 ]; then
python3 - <<'PY'
import socket
s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
s.sendto(b"Volume 40\n", "\0bird-kiosk-osd")
s.sendto(b"Brightness 250\n", "\0bird-kiosk-osd")
s.sendto(b"garbage\n", "\0bird-kiosk-osd")
PY

# The menu first (docs/RETURN_PATH.md): the port loses the panel and goes on with paced
# pictures, which the compositor counts. This backend has no real panel to give back.
XDG_RUNTIME_DIR=$TMP/xdg WAYLAND_DISPLAY=wayland-1 python3 - \
	"$@" "$TMP/kiosk-client" go-on <<'PY'
import socket
import subprocess
import sys

s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
s.bind("")
s.settimeout(20)

def leave():
    s.sendto(b"LEAVE\n", "\0bird-kiosk-osd")
    word, pid, pictures, path = s.recv(5000).decode().split(" ", 3)
    assert word == "left" and path == "/x/A Port.sh\n", path
    return int(pid), int(pictures)

port = subprocess.Popen(sys.argv[1:], stdout=subprocess.PIPE, text=True)
try:
    while (line := port.stdout.readline()) != "going-on\n":
        assert line, "the client ended"
    first = leave()
    port.terminate()
    last = port.communicate(timeout=30)[0].split()
    assert port.returncode == 0 and last[0] == "pictures", last
    assert first[1] == 0 and 20 < int(last[1]) < 200, (first, last)
    again = leave()
    assert again[0] == first[0] and 20 < again[1] <= int(last[1]), (again, last)
finally:
    port.kill()
PY
fi
sleep 1
kill -0 "$KIOSK_PID"

kill -TERM "$KIOSK_PID"
COUNT=0
while kill -0 "$KIOSK_PID" 2>/dev/null && [ "$COUNT" -lt 100 ]; do
	COUNT=$((COUNT + 1))
	sleep 0.1
done
if kill -0 "$KIOSK_PID" 2>/dev/null; then
	printf '%s\n' 'bird-kiosk ignored SIGTERM' >&2
	exit 1
fi
wait "$KIOSK_PID" || { cat "$TMP/kiosk.log" >&2; exit 1; }
KIOSK_PID=
[ ! -e "$TMP/ready" ]
if [ "$DGRAM_STATUS" -eq 77 ]; then
	printf '%s\n' 'bird-kiosk headless Wayland and shutdown: PASS' "$DGRAM_RESULT"
	exit 77
fi
printf '%s\n' 'bird-kiosk tests: build and headless runtime PASS'
