#!/bin/sh
# Deterministic starting-to-active publication race for the global exit path.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
HELPER=$ROOT/kernel/rocknix/stock-root/bird-fixed-control-exit.sh
. "$ROOT/kernel/rocknix/tests/host_wait.sh"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-exit-publication.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
mkdir -p "$TMP/bin" "$TMP/state" "$TMP/log"

BOOT_ID=11111111-2222-3333-4444-555555555555
TOKEN=11111111-42-100
INVOCATION=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
UNIT=bird-content-11111111-42-100.scope
SESSION=$TMP/content-session.pid
LOCK=$TMP/content-session.lock
READY=$TMP/publisher.ready
RELEASE=$TMP/publisher.release
SIGNALS=$TMP/state/signals
LOG=$TMP/log/content-exit.log
printf '%s\n' "$BOOT_ID" >"$TMP/boot-id"
printf '%s\n' '1.00 0.00' >"$TMP/uptime"
printf '%s\n' active >"$TMP/state/active"
: >"$SIGNALS"

cat >"$TMP/bin/usleep" <<'EOF'
#!/bin/sh
exit 0
EOF
cat >"$TMP/bin/flock" <<'PY'
#!/usr/bin/env python3
import fcntl
import sys

fd = int(sys.argv[-1])
fcntl.flock(fd, fcntl.LOCK_UN if "-u" in sys.argv[1:] else fcntl.LOCK_EX)
PY
cat >"$TMP/bin/systemctl" <<'EOF'
#!/bin/sh
set -eu
case "$1" in
	show)
		printf 'ActiveState=%s\nLoadState=loaded\nInvocationID=%s\n' \
			"$(cat "$MOCK_STATE/active")" "$MOCK_INVOCATION"
		;;
	list-units)
		printf '%s loaded active running test\n' "$MOCK_UNIT"
		;;
	kill)
		SIGNAL=
		for ARG in "$@"; do
			case "$ARG" in --signal=*) SIGNAL=${ARG#--signal=} ;; esac
		done
		printf '%s\n' "$SIGNAL" >>"$MOCK_STATE/signals"
		printf '%s\n' inactive >"$MOCK_STATE/active"
		;;
	*) exit 1 ;;
esac
EOF
cat >"$TMP/publisher.py" <<'PY'
#!/usr/bin/env python3
import fcntl
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, sys.argv[-1])
from host_wait import wait_until

lock_path, session_path, ready_path, release_path = map(Path, sys.argv[1:5])
boot_id, token, invocation, unit = sys.argv[5:9]

def publish(state, invocation_id, control_group):
    temporary = session_path.with_name(session_path.name + ".publisher")
    temporary.write_text(
        "version=2\n"
        "boundary=systemd-scope\n"
        f"state={state}\n"
        f"session_token={token}\n"
        f"boot_id={boot_id}\n"
        f"unit={unit}\n"
        f"invocation_id={invocation_id}\n"
        f"control_group={control_group}\n"
    )
    os.replace(temporary, session_path)

with lock_path.open("a+") as lock_file:
    fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
    publish("starting", "pending", "")
    ready_path.touch()
    wait_until(release_path.exists, "publisher release file", 60, interval=.005)
    publish("active", invocation, "/bird-test.scope")
    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
PY
chmod 0755 "$TMP/bin/usleep" "$TMP/bin/flock" "$TMP/bin/systemctl" \
	"$TMP/publisher.py"

run_helper() {
	REQUIRE_RECORD=${1:-0}
	PATH="$TMP/bin:$PATH" MOCK_STATE="$TMP/state" \
	MOCK_INVOCATION="$INVOCATION" MOCK_UNIT="$UNIT" \
	BIRD_SESSION_PID="$SESSION" BIRD_SESSION_LOCK="$LOCK" \
	BIRD_REQUIRE_SESSION_RECORD="$REQUIRE_RECORD" \
	BIRD_EXIT_LOG="$LOG" BIRD_BOOT_ID_PATH="$TMP/boot-id" \
	BIRD_UPTIME_PATH="$TMP/uptime" "$HELPER"
}

# Command substitution normally erases trailing newlines. An unterminated
# eighth field must remain malformed, produce no signal and preserve the only
# recovery record rather than being normalized into a valid snapshot.
{
	printf '%s\n' 'version=2' 'boundary=systemd-scope' 'state=active'
	printf 'session_token=%s\nboot_id=%s\nunit=%s\ninvocation_id=%s\n' \
		"$TOKEN" "$BOOT_ID" "$UNIT" "$INVOCATION"
	printf '%s' 'control_group=/bird-test.scope'
} >"$SESSION"
if run_helper 1; then
	printf '%s\n' 'unterminated metadata unexpectedly passed validation' >&2
	exit 1
else
	[ "$?" -eq 2 ]
fi
[ ! -s "$SIGNALS" ]
[ -e "$SESSION" ]
grep -q 'none-or-invalid action=none' "$LOG"
grep -Fxq 'Bird foreground exit request uptime=1.00' "$LOG"

# The boot ID must come from one complete record. Do not signal on a
# missing final newline or a valid ID followed by a second partial record.
printf '\n' >>"$SESSION"
for tail in '' '\nother'; do
	printf '%s%b' "$BOOT_ID" "$tail" >"$TMP/boot-id"
	if run_helper 1; then exit 1; else [ "$?" -eq 2 ]; fi
	[ ! -s "$SIGNALS" ]
	[ -e "$SESSION" ]
done
printf '%s\n' "$BOOT_ID" >"$TMP/boot-id"

python3 "$TMP/publisher.py" "$LOCK" "$SESSION" "$READY" "$RELEASE" \
	"$BOOT_ID" "$TOKEN" "$INVOCATION" "$UNIT" "$ROOT/kernel/rocknix/tests" &
PUBLISHER_PID=$!
if ! host_wait_path "$READY" 20 "publisher ready file"; then
    kill "$PUBLISHER_PID" 2>/dev/null || :
    host_wait_pid "$PUBLISHER_PID" 5 "unready publisher exit" || :
    exit 1
fi

run_helper 0 &
EXIT_PID=$!

# A helper that reads unlocked fields can run before the active publication.
# The fixed helper must still be blocked and must not have signaled anything.
sleep 0.10
if [ -s "$SIGNALS" ] || ! kill -0 "$EXIT_PID" 2>/dev/null; then
	printf '%s\n' 'exit helper bypassed coherent metadata publication' >&2
	kill "$PUBLISHER_PID" "$EXIT_PID" 2>/dev/null || :
	exit 1
fi

: >"$RELEASE"
host_wait_pid "$PUBLISHER_PID" 20 "publisher exit after release"
host_wait_pid "$EXIT_PID" 20 "exit helper after publication"
[ "$(cat "$SIGNALS")" = TERM ]
[ ! -e "$SESSION" ]
grep -q 'state=empty' "$LOG"

# An active record names one exact invocation. Its game gets the signal even
# while another process holds the publication lock, and a runner that is still
# finishing removes its own record without meeting the helper on that lock.
CLIENT=$TMP/bin/bird-scope
cat >"$CLIENT" <<'CLIENT_END'
#!/bin/sh
printf '%s\n' "$*" >>"$MOCK_STATE/client"
printf '%s\n' 'mock action=term'
exit "${MOCK_CLIENT_STATUS:-1}"
CLIENT_END
cat >"$TMP/bin/usleep" <<'USLEEP_END'
#!/bin/sh
printf '%s\n' wait >>"$MOCK_STATE/waits"
[ "$(wc -l <"$MOCK_STATE/waits")" -lt "${MOCK_RUNNER_AFTER:-99}" ] || rm -f "$BIRD_SESSION_PID"
USLEEP_END
chmod 0755 "$CLIENT" "$TMP/bin/usleep"
LEASE=$TMP/content-runner-$TOKEN.state

write_active() {
	printf '%s\n' version=2 boundary=systemd-scope state=active \
		"session_token=$TOKEN" "boot_id=$BOOT_ID" "unit=$UNIT" \
		"invocation_id=$INVOCATION" "control_group=/system.slice/$UNIT" >"$SESSION"
	rm -f "$TMP/state/client" "$TMP/state/waits" "$LOG"
}
client_helper() {
	BIRD_SCOPE_CLIENT=$CLIENT run_helper 1
}

# Held lock: signaled at once, and the runner's removal ends the helper.
write_active
: >"$LEASE"
python3 - "$LOCK" "$TMP/held" <<'HOLD_END' &
import fcntl, pathlib, sys, time
with open(sys.argv[1], "a+") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    pathlib.Path(sys.argv[2]).touch()
    time.sleep(60)
HOLD_END
HOLDER=$!
if ! host_wait_path "$TMP/held" 20 "publication lock held file"; then
    kill "$HOLDER" 2>/dev/null || :
    host_wait_pid "$HOLDER" 5 "unready lock holder exit" || :
    exit 1
fi
MOCK_RUNNER_AFTER=2 BIRD_SCOPE_CLIENT=$CLIENT run_helper 1 &
EXIT_PID=$!
COUNT=0
while kill -0 "$EXIT_PID" 2>/dev/null && [ "$COUNT" -lt 500 ]; do
	COUNT=$((COUNT + 1))
	sleep 0.01
done
kill "$HOLDER"
HOLDER_STATUS=0
host_wait_pid "$HOLDER" 5 "publication lock holder exit" || HOLDER_STATUS=$?
[ "$HOLDER_STATUS" -ne 124 ] || exit 1
if [ "$COUNT" -ge 500 ]; then
    printf '%s\n' 'exit helper waited for the lock' >&2
    kill "$EXIT_PID" 2>/dev/null || :
    host_wait_pid "$EXIT_PID" 5 "blocked exit helper exit" || :
    exit 1
fi
host_wait_pid "$EXIT_PID" 20 "exit helper with held publication lock"
[ "$(cat "$TMP/state/client")" = "stop $UNIT $INVOCATION" ]
[ ! -e "$SESSION" ]
[ "$(sed -n 1p "$LOG")" = 'Bird foreground exit request uptime=1.00' ]
[ "$(sed -n 2p "$LOG")" = 'mock action=term' ]
grep -q 'state=empty' "$LOG"

# A runner that never returns, or has already gone, leaves the record to us.
for STALE_LEASE in 1 0; do
	write_active
	[ "$STALE_LEASE" = 1 ] || rm -f "$LEASE"
	client_helper
	[ ! -e "$SESSION" ]
	if [ "$STALE_LEASE" = 1 ]; then
		[ "$(wc -l <"$TMP/state/waits")" -eq 5 ]
	else
		[ ! -e "$TMP/state/waits" ]
	fi
done

# A live or unknown scope keeps the record.
for PAIR in 0:1 2:2; do
	write_active
	if MOCK_CLIENT_STATUS=${PAIR%:*} client_helper; then exit 1; else
		[ "$?" -eq "${PAIR#*:}" ]
	fi
	[ -e "$SESSION" ]
done
[ -z "$(find "$TMP" -name 'content-exit.reply.*')" ]
sh -n "$HELPER"
printf '%s\n' 'fixed-control exit publication tests: PASS'
