#!/bin/bash
# Host-side fault injection for birdOS's foreground scope exit contract.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
RUNNER=$ROOT/kernel/rocknix/stock-root/run-content.sh
EXIT_HELPER=$ROOT/kernel/rocknix/stock-root/bird-fixed-control-exit.sh
CONTRACT_PRODUCER=$ROOT/kernel/rocknix/stock-root/999-export
TIMEOUT_PROGRAM=$(command -v timeout)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-content-scope.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

grep -Fq 'PORT_PREP=/flash/bird/prepare-ports.sh' "$RUNNER"
grep -Fq 'NETWORK=/flash/bird/bird-network.sh' "$RUNNER"
grep -Fq '/flash/bird/bird-volume.sh restore' "$RUNNER"
grep -Fq 'bird-content-guard /flash/bird/bird-pidwait' "$RUNNER"
grep -Fq '"$PIDWAIT" --wait-exact "$PARENT" "$PARENT_START"' "$RUNNER"
grep -Fq '"--wait-exact"' "$ROOT/launcher/bird-pidwait.c"
grep -Fq 'sys_exit(result > 0 ? 0 : 7);' "$ROOT/launcher/bird-pidwait.c"
grep -Fq '0|5) ;;' "$RUNNER"
grep -Fq -- '--property=StartLimitIntervalSec=0' "$RUNNER"
grep -Fq '/flash/bird/bird-fixed-control-exit.sh "$NETWORK"' "$RUNNER"

wait_pid_bounded() {
	WAIT_TARGET=$1
	WAIT_SECONDS=$2
	WAIT_LABEL=$3
	WAIT_TIMEOUT=$TMP/wait-timeout-$WAIT_TARGET
	rm -f "$WAIT_TIMEOUT"
	(
		sleep "$WAIT_SECONDS"
		if kill -0 "$WAIT_TARGET" 2>/dev/null; then
			: >"$WAIT_TIMEOUT"
			kill -KILL "$WAIT_TARGET" 2>/dev/null || :
		fi
	) &
	WAIT_WATCHDOG=$!
	if wait "$WAIT_TARGET"; then WAIT_STATUS=0; else WAIT_STATUS=$?; fi
	kill "$WAIT_WATCHDOG" 2>/dev/null || :
	wait "$WAIT_WATCHDOG" 2>/dev/null || :
	if [ -e "$WAIT_TIMEOUT" ]; then
		printf 'timed out waiting for %s\n' "$WAIT_LABEL" >&2
		return 124
	fi
	return "$WAIT_STATUS"
}

mkdir -p "$TMP/bin" "$TMP/state"

cat >"$TMP/bin/usleep" <<'EOF'
#!/bin/bash
if [ -n "$BIRD_UPTIME_PATH" ] && [ -s "$MOCK_STATE_DIR/signals" ]; then
	case "$(<"$MOCK_STATE_DIR/mode")" in
		term-ignored)
			# Fifty fast polls cannot consume the grace. Advance the kernel
			# clock through the rounded 4 s mark and then one tick beyond.
			case "$(<"$MOCK_STATE_DIR/invocation-count")" in
				52) printf '5.08 0.00\n' >"$BIRD_UPTIME_PATH" ;;
				53) printf '5.09 0.00\n' >"$BIRD_UPTIME_PATH" ;;
			esac ;;
		bad-clock) printf '1.2.3 0.00\n' >"$BIRD_UPTIME_PATH" ;;
		backward-clock) printf '1.07 0.00\n' >"$BIRD_UPTIME_PATH" ;;
	esac
fi
exit 0
EOF

cat >"$TMP/bin/flock" <<'EOF'
#!/bin/sh
case "$1" in
	-x) exec python3 "$BIRD_TEST_FLOCK_PROBE" acquire-fd "$2" ;;
	-u) exec python3 "$BIRD_TEST_FLOCK_PROBE" unlock-fd "$2" ;;
	*) exit 2 ;;
esac
EOF

cat >"$TMP/bin/systemd-run" <<'EOF'
#!/bin/bash
exit 0
EOF

cat >"$TMP/flock-probe.py" <<'PY'
#!/usr/bin/env python3
import fcntl
import sys

if sys.argv[1] == "acquire-fd":
    fcntl.flock(int(sys.argv[2]), fcntl.LOCK_EX)
elif sys.argv[1] == "unlock-fd":
    fcntl.flock(int(sys.argv[2]), fcntl.LOCK_UN)
else:
    with open(sys.argv[2], "a+") as lock_file:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit(1)
PY
export BIRD_TEST_FLOCK_PROBE=$TMP/flock-probe.py

cat >"$TMP/bin/systemctl" <<'EOF'
#!/bin/sh
set -eu
STATE=$MOCK_STATE_DIR
case "$1" in
	show)
		printf '%s\n' "$*" >>"$STATE/queries"
		PROPERTY=
		for ARG in "$@"; do
			case "$ARG" in --property=*) PROPERTY=${ARG#--property=} ;; esac
		done
		[ "$(cat "$STATE/show-mode" 2>/dev/null || printf ok)" = ok ] || exit 1
		case "$*" in
			'show --property=InvocationID --property=ActiveState --property=LoadState --all '*)
				PROPERTY=snapshot ;;
		esac
		case "$PROPERTY" in
			InvocationID|snapshot)
				COUNT=$(cat "$STATE/invocation-count" 2>/dev/null || printf 0)
				COUNT=$((COUNT + 1))
				printf '%s\n' "$COUNT" >"$STATE/invocation-count"
				AFTER=$(cat "$STATE/replace-after" 2>/dev/null || printf 0)
				if [ "$AFTER" -gt 0 ] && [ "$COUNT" -gt "$AFTER" ]; then
					ID=$(cat "$STATE/replacement-invocation")
					LOAD=loaded
				else
					ID=$(cat "$STATE/invocation")
					LOAD=$(cat "$STATE/load-state")
				fi
				[ "$PROPERTY" = snapshot ] || { printf '%s\n' "$ID"; exit 0; }
				if [ -f "$STATE/snapshot-$COUNT" ]; then
					cat "$STATE/snapshot-$COUNT"
					exit 0
				fi
				ACTIVE=$(cat "$STATE/active")
				[ "$LOAD" != not-found ] || ACTIVE=inactive
				printf 'LoadState=%s\nInvocationID=%s\nActiveState=%s\n' "$LOAD" "$ID" "$ACTIVE"
				;;
			ActiveState) cat "$STATE/active" ;;
			ControlGroup) printf '%s\n' /bird-test.scope ;;
			LoadState) cat "$STATE/load-state" ;;
			*) exit 1 ;;
		esac
		;;
	list-units)
		[ "$(cat "$STATE/list-mode" 2>/dev/null || printf absent)" != fail ] || exit 1
		if [ "$(cat "$STATE/list-mode" 2>/dev/null || printf absent)" = present ]; then
			printf '%s\n' 'bird-content-11111111-42-100.scope loaded active running test'
		fi
		;;
	kill)
		SIGNAL=
		for ARG in "$@"; do
			case "$ARG" in --signal=*) SIGNAL=${ARG#--signal=} ;; esac
		done
		printf '%s\n' "$SIGNAL" >>"$STATE/signals"
		if [ "$SIGNAL" = KILL ]; then
			cat "$BIRD_UPTIME_PATH" >"$STATE/kill-time"
		fi
		case "$SIGNAL:$(cat "$STATE/mode")" in
			TERM:term-exits|KILL:*) printf '%s\n' inactive >"$STATE/active" ;;
		esac
		;;
	*) exit 1 ;;
esac
EOF

chmod 0755 "$TMP/bin/systemctl" "$TMP/bin/usleep" "$TMP/bin/flock" \
	"$TMP/bin/systemd-run"

assert_survivor_does_not_hold_fd8() {
	LOCK_FILE=$TMP/session-fd.lock
	READY_FILE=$TMP/session-fd.ready
	CHILD_FILE=$TMP/session-fd.child
	(
		exec 8>"$LOCK_FILE"
		python3 "$TMP/flock-probe.py" acquire-fd 8
		sleep 30 8>&- 9>&- &
		printf '%s\n' "$!" >"$CHILD_FILE"
		: >"$READY_FILE"
		while :; do sleep 1 8>&- 9>&-; done
	) &
	LOCK_PARENT=$!
	READY_COUNT=0
	while { [ ! -s "$CHILD_FILE" ] || [ ! -e "$READY_FILE" ]; } && \
		[ "$READY_COUNT" -lt 500 ]; do
		READY_COUNT=$((READY_COUNT + 1))
		sleep 0.01
	done
	if [ ! -s "$CHILD_FILE" ] || [ ! -e "$READY_FILE" ]; then
		kill -KILL "$LOCK_PARENT" 2>/dev/null || :
		wait "$LOCK_PARENT" 2>/dev/null || :
		printf '%s\n' 'fd8 fixture readiness timed out' >&2
		return 1
	fi
	LOCK_CHILD=$(cat "$CHILD_FILE")
	if python3 "$TMP/flock-probe.py" try-path "$LOCK_FILE"; then
		printf '%s\n' 'fd8 test parent did not hold its session lock' >&2
		kill "$LOCK_PARENT" "$LOCK_CHILD" 2>/dev/null || :
		exit 1
	fi
	kill -KILL "$LOCK_PARENT"
	wait "$LOCK_PARENT" 2>/dev/null || :
	kill -0 "$LOCK_CHILD"
	if ! python3 "$TMP/flock-probe.py" try-path "$LOCK_FILE"; then
		printf '%s\n' 'surviving child inherited fd8 session lock' >&2
		kill "$LOCK_CHILD" 2>/dev/null || :
		exit 1
	fi
	kill "$LOCK_CHILD" 2>/dev/null || :
}

assert_survivor_does_not_hold_fd9() {
	LOCK_FILE=$TMP/resource-fd.lock
	READY_FILE=$TMP/resource-fd.ready
	CHILD_FILE=$TMP/resource-fd.child
	(
		exec 9>"$LOCK_FILE"
		python3 "$TMP/flock-probe.py" acquire-fd 9
		sleep 30 8>&- 9>&- &
		printf '%s\n' "$!" >"$CHILD_FILE"
		: >"$READY_FILE"
		while :; do sleep 1 8>&- 9>&-; done
	) &
	LOCK_PARENT=$!
	READY_COUNT=0
	while { [ ! -s "$CHILD_FILE" ] || [ ! -e "$READY_FILE" ]; } && \
		[ "$READY_COUNT" -lt 500 ]; do
		READY_COUNT=$((READY_COUNT + 1))
		sleep 0.01
	done
	if [ ! -s "$CHILD_FILE" ] || [ ! -e "$READY_FILE" ]; then
		kill -KILL "$LOCK_PARENT" 2>/dev/null || :
		wait "$LOCK_PARENT" 2>/dev/null || :
		printf '%s\n' 'fd9 fixture readiness timed out' >&2
		return 1
	fi
	LOCK_CHILD=$(cat "$CHILD_FILE")
	if python3 "$TMP/flock-probe.py" try-path "$LOCK_FILE"; then
		printf '%s\n' 'fd9 test parent did not hold its resource lock' >&2
		kill "$LOCK_PARENT" "$LOCK_CHILD" 2>/dev/null || :
		exit 1
	fi
	kill -KILL "$LOCK_PARENT"
	wait "$LOCK_PARENT" 2>/dev/null || :
	kill -0 "$LOCK_CHILD"
	if ! python3 "$TMP/flock-probe.py" try-path "$LOCK_FILE"; then
		printf '%s\n' 'surviving child inherited fd9 resource lock' >&2
		kill "$LOCK_CHILD" 2>/dev/null || :
		exit 1
	fi
	kill "$LOCK_CHILD" 2>/dev/null || :
}

assert_survivor_does_not_hold_fd8
assert_survivor_does_not_hold_fd9

# Sway and network use independent lock files, and an accidental nested request
# for the other resource must fail rather than silently run under the wrong fd9.
LOCK_BODY=$TMP/resource-lock-functions.sh
python3 - "$RUNNER" "$LOCK_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("resource_lock() {")
end = source.index("\n\nowner_matches() {", start)
Path(sys.argv[2]).write_text(source[start:end] + "\n")
PY
sh -n "$LOCK_BODY"
cat >"$TMP/resource-lock-harness.sh" <<'EOF'
#!/bin/sh
set -eu
. "$1"
CASE_DIR=$2
SWAY_LOCK=$CASE_DIR/sway.lock
NETWORK_LOCK=$CASE_DIR/network.lock
RESOURCE_LOCK_HELD=0
RESOURCE_LOCK_PATH=
sway_lock
if network_lock; then
	printf '%s\n' 'network lock nested under Sway lock' >&2
	exit 1
fi
resource_unlock
network_lock
if sway_lock; then
	printf '%s\n' 'Sway lock nested under network lock' >&2
	exit 1
fi
resource_unlock
EOF
chmod 0755 "$TMP/resource-lock-harness.sh"
LOCK_CASE=$TMP/resource-lock-case
mkdir -p "$LOCK_CASE"
PATH="$TMP/bin:$PATH" "$TMP/resource-lock-harness.sh" "$LOCK_BODY" "$LOCK_CASE"

# The cleanup guard is a single-quoted program passed to `sh -c`, so parsing the
# outer runner cannot detect syntax errors inside it. Extract the exact payload,
# parse it independently, and execute its no-state early-exit path.
GUARD_BODY=$TMP/embedded-content-guard.sh
python3 - "$RUNNER" "$GUARD_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start_marker = "-- /bin/sh -c '\n"
end_marker = "\n\t' bird-content-guard "
start = source.index(start_marker) + len(start_marker)
end = source.index(end_marker, start)
# The guard sits inside single quotes, so any quote in it vanishes on the device.
assert "'" not in source[start:end], "single quote inside the content guard"
Path(sys.argv[2]).write_text(source[start:end] + "\n")
PY
[ -s "$GUARD_BODY" ]
sh -n "$GUARD_BODY"
GUARD_SOURCE=$(cat "$GUARD_BODY")
GUARD_PROC=$TMP/guard-proc
mkdir -p "$GUARD_PROC/sys/kernel/random"
printf '%s\n' host-test-boot >"$GUARD_PROC/sys/kernel/random/boot_id"
/bin/sh -c "$GUARD_SOURCE" bird-content-guard \
	/usr/bin/true "$$" "$TMP/missing-guard-state" 0 fake-boot \
	/usr/bin/true /usr/bin/true "$TMP/guard.log" "$TMP/exact.session" \
	"$TMP/global.session" token "$TMP/sway.lock" "$TMP/network.lock" \
	"$TMP/sway.owner" "$TMP/network.owner" \
	"$TMP/sway.sock" "$TMP/no-scope.start" \
	"$TMP/no-scope.ready" "$TMP/no-scope.cancel" "$GUARD_PROC"

# Model the SIGKILL edge with the real embedded guard body. The pid waiter is
# held until the assertion has observed an armed foreground state; only after
# the simulated parent-death edge may the guard remove that state, which is the
# supervisor's permission to resume the launcher.
GUARD_TEST_BODY=$TMP/embedded-content-guard-host.sh
GUARD_RELEASE=$TMP/guard-release
CRASH_STATE=$TMP/content-runner-crash.state
CRASH_TOKEN=crash-token
CRASH_KOREADER_WRAPPER=$TMP/KOReader-$CRASH_TOKEN.sh
cp "$GUARD_BODY" "$GUARD_TEST_BODY"
sh -n "$GUARD_TEST_BODY"
: >"$CRASH_KOREADER_WRAPPER"
: >"$CRASH_KOREADER_WRAPPER.tmp"
cat >"$TMP/pidwait-gate" <<'EOF'
#!/bin/bash
COUNT=0
while [ ! -e "$BIRD_TEST_GUARD_RELEASE" ] && [ "$COUNT" -lt 1000 ]; do
	COUNT=$((COUNT + 1))
	sleep 0.01
done
[ -e "$BIRD_TEST_GUARD_RELEASE" ]
EOF
chmod 0755 "$TMP/pidwait-gate"
cat >"$CRASH_STATE" <<EOF
version=2
armed=1
session_token=$CRASH_TOKEN
boot_id=host-test-boot
runner_pid=$$
runner_start_ticks=0
scope_expected=0
scope_unit=
scope_invocation=none
scope_runner_pid=
scope_runner_start_ticks=
sway_owned=0
network_owned=0
cleanup_mode=foreground
guard_unit=bird-content-guard-host-test.service
EOF
GUARD_TEST_SOURCE=$(cat "$GUARD_TEST_BODY")
PATH="$TMP/bin:$PATH" BIRD_TEST_GUARD_RELEASE="$GUARD_RELEASE" \
	/bin/sh -c "$GUARD_TEST_SOURCE" bird-content-guard \
	"$TMP/pidwait-gate" "$$" "$CRASH_STATE" 0 host-test-boot \
	/usr/bin/true /usr/bin/true "$TMP/crash-guard.log" \
	"$TMP/crash-exact.session" "$TMP/crash-global.session" \
	"$CRASH_TOKEN" "$TMP/crash-sway.lock" "$TMP/crash-network.lock" \
	"$TMP/crash-sway.owner" "$TMP/crash-network.owner" "$TMP/crash-sway.sock" \
	"$TMP/crash-scope.start" "$TMP/crash-scope.ready" \
	"$TMP/crash-scope.cancel" "$GUARD_PROC" \
	"$CRASH_KOREADER_WRAPPER" &
CRASH_GUARD_PID=$!
sleep 0.05
CRASH_GUARD_PRECHECK=0
[ -e "$CRASH_STATE" ] || CRASH_GUARD_PRECHECK=1
kill -0 "$CRASH_GUARD_PID" 2>/dev/null || CRASH_GUARD_PRECHECK=1
: >"$GUARD_RELEASE"
wait_pid_bounded "$CRASH_GUARD_PID" 10 crash-guard
[ "$CRASH_GUARD_PRECHECK" -eq 0 ]
[ ! -e "$CRASH_STATE" ]
[ ! -e "$CRASH_KOREADER_WRAPPER" ]
[ ! -e "$CRASH_KOREADER_WRAPPER.tmp" ]

# A normal PortMaster return publishes a pending network-only lease. The
# detached guard must acquire the dedicated network lock, atomically activate
# that lease before its first destructive helper call, retain exclusion across
# a failed attempt, and remove the owner/state only after a confirmed retry.
BG_CASE=$TMP/background-network-guard
BG_TOKEN=hosttest-9001-777
BG_STATE=$BG_CASE/content-runner-$BG_TOKEN.state
BG_NETWORK_OWNER=$BG_CASE/network.owner
BG_NETWORK_LOCK=$BG_CASE/network.lock
mkdir -p "$BG_CASE"
printf '%s\n' 0 >"$BG_CASE/count"
printf '%s\n' "$BG_TOKEN" >"$BG_NETWORK_OWNER"
cat >"$BG_STATE" <<EOF
version=2
armed=1
session_token=$BG_TOKEN
boot_id=host-test-boot
runner_pid=$$
runner_start_ticks=0
scope_expected=0
scope_unit=
scope_invocation=none
scope_runner_pid=
scope_runner_start_ticks=
sway_owned=0
network_owned=1
cleanup_mode=background-network-pending
guard_unit=bird-content-guard-host-test.service
session_log=$BG_CASE/stock-root-content-hosttest-portmaster.log
EOF
cat >"$BG_CASE/network-helper" <<'EOF'
#!/bin/bash
set -eu
COUNT=$(cat "$BIRD_TEST_BG_CASE/count")
COUNT=$((COUNT + 1))
printf '%s\n' "$COUNT" >"$BIRD_TEST_BG_CASE/count"
grep -Fxq cleanup_mode=background-network-active "$BIRD_TEST_BG_STATE"
: >"$BIRD_TEST_BG_CASE/entered-$COUNT"
WAIT=0
while [ ! -e "$BIRD_TEST_BG_CASE/release-$COUNT" ] && [ "$WAIT" -lt 500 ]; do
	WAIT=$((WAIT + 1))
	sleep 0.01
done
[ -e "$BIRD_TEST_BG_CASE/release-$COUNT" ]
[ "$COUNT" -ge 2 ]
EOF
chmod 0755 "$BG_CASE/network-helper"
BIRD_TEST_BG_CASE=$BG_CASE BIRD_TEST_BG_STATE=$BG_STATE \
	PATH="$TMP/bin:$PATH" /bin/sh -c "$GUARD_TEST_SOURCE" \
	bird-content-guard /usr/bin/true "$$" "$BG_STATE" 0 host-test-boot \
	/usr/bin/true "$BG_CASE/network-helper" "$BG_CASE/guard.log" \
	"$BG_CASE/exact.session" "$BG_CASE/global.session" "$BG_TOKEN" \
	"$BG_CASE/sway.lock" "$BG_NETWORK_LOCK" "$BG_CASE/sway.owner" \
	"$BG_NETWORK_OWNER" "$BG_CASE/sway.sock" "$BG_CASE/scope.start" \
	"$BG_CASE/scope.ready" "$BG_CASE/scope.cancel" "$GUARD_PROC" &
BG_GUARD_PID=$!
BG_WAIT=0
while [ ! -e "$BG_CASE/entered-1" ] && [ "$BG_WAIT" -lt 500 ]; do
	BG_WAIT=$((BG_WAIT + 1))
	sleep 0.01
done
[ -e "$BG_CASE/entered-1" ]
grep -Fxq cleanup_mode=background-network-active "$BG_STATE"
if python3 "$TMP/flock-probe.py" try-path "$BG_NETWORK_LOCK"; then
	printf '%s\n' 'background helper did not retain the network lock' >&2
	exit 1
fi
: >"$BG_CASE/release-1"
BG_WAIT=0
while [ ! -e "$BG_CASE/entered-2" ] && [ "$BG_WAIT" -lt 500 ]; do
	BG_WAIT=$((BG_WAIT + 1))
	sleep 0.01
done
[ -e "$BG_CASE/entered-2" ]
if python3 "$TMP/flock-probe.py" try-path "$BG_NETWORK_LOCK"; then
	printf '%s\n' 'network lock was released between cleanup retries' >&2
	exit 1
fi
: >"$BG_CASE/release-2"
wait_pid_bounded "$BG_GUARD_PID" 10 background-network-guard
[ "$(cat "$BG_CASE/count")" -eq 2 ]
[ ! -e "$BG_STATE" ]
[ ! -e "$BG_NETWORK_OWNER" ]
python3 "$TMP/flock-probe.py" try-path "$BG_NETWORK_LOCK"

# If the guard shell is killed while its bounded network helper is running, the
# helper must retain fd9. A restarted guard cannot enter the old transaction,
# and then finishes the still-active lease after the orphaned helper releases.
BG_KILL_CASE=$TMP/background-network-guard-kill
BG_KILL_TOKEN=hosttest-9002-778
BG_KILL_STATE=$BG_KILL_CASE/content-runner-$BG_KILL_TOKEN.state
BG_KILL_OWNER=$BG_KILL_CASE/network.owner
BG_KILL_LOCK=$BG_KILL_CASE/network.lock
mkdir -p "$BG_KILL_CASE"
printf '%s\n' 0 >"$BG_KILL_CASE/count"
printf '%s\n' "$BG_KILL_TOKEN" >"$BG_KILL_OWNER"
cat >"$BG_KILL_STATE" <<EOF
version=2
armed=1
session_token=$BG_KILL_TOKEN
boot_id=host-test-boot
runner_pid=$$
runner_start_ticks=0
scope_expected=0
scope_unit=
scope_invocation=none
scope_runner_pid=
scope_runner_start_ticks=
sway_owned=0
network_owned=1
cleanup_mode=background-network-pending
guard_unit=bird-content-guard-host-test.service
session_log=$BG_KILL_CASE/stock-root-content-hosttest-portmaster.log
EOF
cat >"$BG_KILL_CASE/network-helper" <<'EOF'
#!/bin/bash
set -eu
COUNT=$(cat "$BIRD_TEST_BG_KILL_CASE/count")
COUNT=$((COUNT + 1))
printf '%s\n' "$COUNT" >"$BIRD_TEST_BG_KILL_CASE/count"
grep -Fxq cleanup_mode=background-network-active "$BIRD_TEST_BG_KILL_STATE"
: >"$BIRD_TEST_BG_KILL_CASE/entered-$COUNT"
if [ "$COUNT" -eq 1 ]; then
	WAIT=0
	while [ ! -e "$BIRD_TEST_BG_KILL_CASE/release-1" ] && \
		[ "$WAIT" -lt 500 ]; do
		WAIT=$((WAIT + 1))
		sleep 0.01
	done
	[ -e "$BIRD_TEST_BG_KILL_CASE/release-1" ]
fi
EOF
chmod 0755 "$BG_KILL_CASE/network-helper"
BIRD_TEST_BG_KILL_CASE=$BG_KILL_CASE \
BIRD_TEST_BG_KILL_STATE=$BG_KILL_STATE PATH="$TMP/bin:$PATH" \
	/bin/sh -c "$GUARD_TEST_SOURCE" bird-content-guard /usr/bin/true "$$" \
	"$BG_KILL_STATE" 0 host-test-boot /usr/bin/true \
	"$BG_KILL_CASE/network-helper" "$BG_KILL_CASE/guard.log" \
	"$BG_KILL_CASE/exact.session" "$BG_KILL_CASE/global.session" \
	"$BG_KILL_TOKEN" "$BG_KILL_CASE/sway.lock" "$BG_KILL_LOCK" \
	"$BG_KILL_CASE/sway.owner" "$BG_KILL_OWNER" \
	"$BG_KILL_CASE/sway.sock" "$BG_KILL_CASE/scope.start" \
	"$BG_KILL_CASE/scope.ready" "$BG_KILL_CASE/scope.cancel" \
	"$GUARD_PROC" &
BG_KILL_GUARD_PID=$!
BG_KILL_WAIT=0
while [ ! -e "$BG_KILL_CASE/entered-1" ] && [ "$BG_KILL_WAIT" -lt 500 ]; do
	BG_KILL_WAIT=$((BG_KILL_WAIT + 1))
	sleep 0.01
done
[ -e "$BG_KILL_CASE/entered-1" ]
kill -KILL "$BG_KILL_GUARD_PID"
wait "$BG_KILL_GUARD_PID" 2>/dev/null || :
if python3 "$TMP/flock-probe.py" try-path "$BG_KILL_LOCK"; then
	printf '%s\n' 'killed guard released the live helper network lock' >&2
	exit 1
fi
BIRD_TEST_BG_KILL_CASE=$BG_KILL_CASE \
BIRD_TEST_BG_KILL_STATE=$BG_KILL_STATE PATH="$TMP/bin:$PATH" \
	/bin/sh -c "$GUARD_TEST_SOURCE" bird-content-guard /usr/bin/true "$$" \
	"$BG_KILL_STATE" 0 host-test-boot /usr/bin/true \
	"$BG_KILL_CASE/network-helper" "$BG_KILL_CASE/restart.log" \
	"$BG_KILL_CASE/exact.session" "$BG_KILL_CASE/global.session" \
	"$BG_KILL_TOKEN" "$BG_KILL_CASE/sway.lock" "$BG_KILL_LOCK" \
	"$BG_KILL_CASE/sway.owner" "$BG_KILL_OWNER" \
	"$BG_KILL_CASE/sway.sock" "$BG_KILL_CASE/scope.start" \
	"$BG_KILL_CASE/scope.ready" "$BG_KILL_CASE/scope.cancel" \
	"$GUARD_PROC" &
BG_KILL_RESTART_PID=$!
: >"$BG_KILL_CASE/release-1"
wait_pid_bounded "$BG_KILL_RESTART_PID" 10 background-network-guard-restart
[ "$(cat "$BG_KILL_CASE/count")" -eq 2 ]
[ ! -e "$BG_KILL_STATE" ]
[ ! -e "$BG_KILL_OWNER" ]
python3 "$TMP/flock-probe.py" try-path "$BG_KILL_LOCK"

# Generate the pending lease with the real publisher, then drive the exact-wait
# result matrix through the real embedded guard. Only confirmed exit (0) or PID
# replacement (5) may activate cleanup; identity/read/poll errors must leave the
# pending lease and owner untouched so systemd can restart the worker.
PUBLISH_STATE_BODY=$TMP/publish-runner-state.sh
python3 - "$RUNNER" "$PUBLISH_STATE_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("publish_runner_state() {")
end = source.index("\n\nstart_cleanup_guard() {", start)
Path(sys.argv[2]).write_text(source[start:end] + "\n")
PY
sh -n "$PUBLISH_STATE_BODY"
cat >"$TMP/publish-background-state-harness.sh" <<'EOF'
#!/bin/sh
set -eu
. "$1"
CASE_DIR=$2
BOOT_ID=hosttest
BOOT_ID_FULL=host-test-boot
RUNNER_START_TICKS=777
SESSION_TOKEN=$BOOT_ID-$$-$RUNNER_START_TICKS
RUNNER_STATE=$CASE_DIR/content-runner-$SESSION_TOKEN.state
SCOPE_EXPECTED=0
SCOPE_UNIT=
SCOPE_INVOCATION=
SCOPE_RUNNER_PID=
SCOPE_RUNNER_START_TICKS=
SWAY_OWNED=0
PORTMASTER_NETWORK=1
CLEANUP_MODE=background-network-pending
GUARD_UNIT=bird-content-guard-$SESSION_TOKEN.service
SESSION_LOG=$CASE_DIR/stock-root-content-hosttest-portmaster.log
publish_runner_state 1
printf '%s\n' "$$" >"$CASE_DIR/runner-pid"
printf '%s\n' "$SESSION_TOKEN" >"$CASE_DIR/token"
printf '%s\n' "$RUNNER_STATE" >"$CASE_DIR/state-path"
EOF
cat >"$TMP/pidwait-status" <<'EOF'
#!/bin/bash
[ "$1" = --wait-exact ]
exit "$BIRD_TEST_PIDWAIT_STATUS"
EOF
cat >"$TMP/network-status-helper" <<'EOF'
#!/bin/sh
set -eu
[ "$1" = stop ]
grep -Fxq cleanup_mode=background-network-active \
	"$BIRD_TEST_STATUS_STATE"
: >"$BIRD_TEST_STATUS_HELPER_CALLED"
EOF
chmod 0755 "$TMP/publish-background-state-harness.sh" \
	"$TMP/pidwait-status" "$TMP/network-status-helper"
for PIDWAIT_RESULT in 0 5 3 4 7; do
	STATUS_CASE=$TMP/pidwait-status-$PIDWAIT_RESULT
	mkdir -p "$STATUS_CASE"
	"$TMP/publish-background-state-harness.sh" "$PUBLISH_STATE_BODY" \
		"$STATUS_CASE"
	STATUS_PARENT=$(cat "$STATUS_CASE/runner-pid")
	STATUS_TOKEN=$(cat "$STATUS_CASE/token")
	STATUS_STATE=$(cat "$STATUS_CASE/state-path")
	STATUS_OWNER=$STATUS_CASE/network.owner
	STATUS_CALLED=$STATUS_CASE/helper-called
	[ "$(wc -l <"$STATUS_STATE" | tr -d ' ')" -eq 16 ]
	grep -Fxq session_log="$STATUS_CASE/stock-root-content-hosttest-portmaster.log" \
		"$STATUS_STATE"
	printf '%s\n' "$STATUS_TOKEN" >"$STATUS_OWNER"
	STATUS_GUARD_RESULT=0
	BIRD_TEST_PIDWAIT_STATUS=$PIDWAIT_RESULT \
	BIRD_TEST_STATUS_STATE=$STATUS_STATE \
	BIRD_TEST_STATUS_HELPER_CALLED=$STATUS_CALLED PATH="$TMP/bin:$PATH" \
		/bin/sh -c "$GUARD_TEST_SOURCE" bird-content-guard \
		"$TMP/pidwait-status" "$STATUS_PARENT" "$STATUS_STATE" 777 \
		host-test-boot /usr/bin/true "$TMP/network-status-helper" \
		"$STATUS_CASE/guard.log" "$STATUS_CASE/exact.session" \
		"$STATUS_CASE/global.session" "$STATUS_TOKEN" \
		"$STATUS_CASE/sway.lock" "$STATUS_CASE/network.lock" \
		"$STATUS_CASE/sway.owner" "$STATUS_OWNER" \
		"$STATUS_CASE/sway.sock" "$STATUS_CASE/scope.start" \
		"$STATUS_CASE/scope.ready" "$STATUS_CASE/scope.cancel" \
		"$GUARD_PROC" || STATUS_GUARD_RESULT=$?
	case "$PIDWAIT_RESULT" in
		0|5)
			[ "$STATUS_GUARD_RESULT" -eq 0 ]
			[ -e "$STATUS_CALLED" ]
			[ ! -e "$STATUS_STATE" ]
			[ ! -e "$STATUS_OWNER" ]
			;;
		*)
			[ "$STATUS_GUARD_RESULT" -eq 1 ]
			[ ! -e "$STATUS_CALLED" ]
			[ -e "$STATUS_STATE" ]
			[ -e "$STATUS_OWNER" ]
			grep -Fxq cleanup_mode=background-network-pending "$STATUS_STATE"
			;;
	esac
done

# Kill the real gated-bootstrap control flow after its exact child identity is
# atomically published but before the gate is released. The detached guard must
# stop/wait that bootstrap, require stable manager absence, remove every gate
# artifact (including READY temporaries), and only then drop the foreground
# lease. The mocked systemd-run must never be contacted.
SCOPE_START_BODY=$TMP/scope-start-functions.sh
python3 - "$RUNNER" "$SCOPE_START_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
parts = []
for start_marker, end_marker in (
    ("process_stat_tail() {", "\nstop_and_reap_scope_runner() {"),
    ("stop_and_reap_scope_runner() {", "\nterminate_scope_until_gone() {"),
    ("start_scope_runner() {", "\nrun_managed() {"),
):
    start = source.index(start_marker)
    end = source.index(end_marker, start)
    parts.append(source[start:end])
body = "\n\n".join(parts).replace(
    "/usr/bin/systemd-run", '"$FAKE_SYSTEMD_RUN"')
Path(sys.argv[2]).write_text(body + "\n")
PY
bash -n "$SCOPE_START_BODY"

# READY is a canonical one-line handshake. EOF without its newline, an empty or
# different marker, and any trailing record must all fail closed.
READY_CASE=$TMP/ready-parser
mkdir -p "$READY_CASE"
cat >"$READY_CASE/harness.sh" <<'EOF'
#!/bin/bash
set -u
. "$1"
SCOPE_START_READY=$2
MODE=$3
case "$MODE" in
	valid) printf 'ready\n' >"$SCOPE_START_READY" ;;
	unterminated) printf ready >"$SCOPE_START_READY" ;;
	extra) printf 'ready\nextra\n' >"$SCOPE_START_READY" ;;
	empty) : >"$SCOPE_START_READY" ;;
	malformed) printf 'not-ready\n' >"$SCOPE_START_READY" ;;
esac
scope_start_ready_valid
EOF
chmod 0755 "$READY_CASE/harness.sh"
"$READY_CASE/harness.sh" "$SCOPE_START_BODY" "$READY_CASE/ready" valid
for READY_MODE in unterminated extra empty malformed; do
	if "$READY_CASE/harness.sh" "$SCOPE_START_BODY" "$READY_CASE/ready" \
		"$READY_MODE"; then
		printf 'scope READY accepted invalid mode=%s\n' "$READY_MODE" >&2
		exit 1
	fi
done

# Linux stat field 2 may contain spaces and right parentheses. Exact process
# identity must strip through the final `) ` before reading state/starttime.
STAT_CASE=$TMP/stat-parser
mkdir -p "$STAT_CASE/proc/4242"
printf '%s\n' \
	'4242 (bird helper ) with spaces) S 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 987654 20' \
	>"$STAT_CASE/proc/4242/stat"
cat >"$STAT_CASE/harness.sh" <<'EOF'
#!/bin/bash
set -u
. "$1"
PROCESS_PROC_ROOT=$2
[ "$(process_start_ticks 4242)" = 987654 ]
process_pid_running 4242
process_identity_alive 4242 987654
sed 's/) S/) Z/' "$PROCESS_PROC_ROOT/4242/stat" \
	>"$PROCESS_PROC_ROOT/4242/stat.next"
mv -f "$PROCESS_PROC_ROOT/4242/stat.next" "$PROCESS_PROC_ROOT/4242/stat"
if process_pid_running 4242; then exit 1; fi
EOF
chmod 0755 "$STAT_CASE/harness.sh"
"$STAT_CASE/harness.sh" "$SCOPE_START_BODY" "$STAT_CASE/proc"

SPAWN_CASE=$TMP/spawn-kill
mkdir -p "$SPAWN_CASE"
cat >"$SPAWN_CASE/fake-systemd-run" <<'EOF'
#!/bin/bash
: >"$BIRD_TEST_SYSTEMD_CONTACTED"
exit 0
EOF
cat >"$SPAWN_CASE/fake-pidwait" <<'EOF'
#!/bin/sh
process_alive() {
	STATE=$(ps -o stat= -p "$1" 2>/dev/null | awk 'NR == 1 { print $1 }')
	case "$STATE" in ''|Z*) return 1 ;; *) return 0 ;; esac
}
if [ "${1:-}" = --terminate ]; then
	printf 'terminate %s %s\n' "$2" "$3" >>"$BIRD_TEST_GUARD_EVENTS"
	[ "$3" = 777 ] || exit 7
	if ! kill -TERM "$2" 2>/dev/null; then
		printf '%s\n' wrapper-stopped >>"$BIRD_TEST_GUARD_EVENTS"
		exit 0
	fi
	COUNT=0
	while process_alive "$2" && [ "$COUNT" -lt 100 ]; do
		COUNT=$((COUNT + 1))
		sleep 0.01
	done
	process_alive "$2" && kill -KILL "$2" 2>/dev/null || :
	COUNT=0
	while process_alive "$2" && [ "$COUNT" -lt 100 ]; do
		COUNT=$((COUNT + 1))
		sleep 0.01
	done
	process_alive "$2" && exit 8
	printf '%s\n' wrapper-stopped >>"$BIRD_TEST_GUARD_EVENTS"
	exit 0
fi
if [ "${1:-}" = --wait-exact ]; then
	[ "$3" = 555 ] || exit 9
	WAIT_PID=$2
else
	WAIT_PID=$1
fi
COUNT=0
while process_alive "$WAIT_PID" && [ "$COUNT" -lt 1000 ]; do
	COUNT=$((COUNT + 1))
	sleep 0.01
done
process_alive "$WAIT_PID" && exit 1
exit 0
EOF
cat >"$SPAWN_CASE/fake-exit" <<'EOF'
#!/bin/sh
if ! grep -q '^wrapper-stopped$' "$BIRD_TEST_GUARD_EVENTS"; then
	printf '%s\n' helper-before-wrapper-gone >>"$BIRD_TEST_GUARD_EVENTS"
	exit 2
fi
printf 'helper stable=%s target=%s\n' \
	"${BIRD_STABLE_NOT_FOUND_COUNT:-missing}" "$BIRD_SESSION_PID" \
	>>"$BIRD_TEST_GUARD_EVENTS"
exit 0
EOF
chmod 0755 "$SPAWN_CASE/fake-systemd-run" "$SPAWN_CASE/fake-pidwait" \
	"$SPAWN_CASE/fake-exit"
cat >"$SPAWN_CASE/runner-harness.sh" <<'EOF'
#!/bin/bash
set -u
. "$1"
CASE_DIR=$2
RUNNER_STATE=$CASE_DIR/runner.state
PUBLISHED=$CASE_DIR/published
FAKE_SYSTEMD_RUN=$CASE_DIR/fake-systemd-run
RUNNER_START_TICKS=555
SESSION_TOKEN=spawn-kill
SCOPE_UNIT=bird-content-spawn-kill.scope
SCOPE_INVOCATION=
SCOPE_RUNNER_PID=
SCOPE_RUNNER_START_TICKS=
SCOPE_EXPECTED=1
SWAY_OWNED=0
PORTMASTER_NETWORK=0
SCOPE_START_GATE=$CASE_DIR/scope.start
SCOPE_START_READY=$CASE_DIR/scope.ready
SCOPE_START_CANCEL=$CASE_DIR/scope.cancel

process_start_ticks() { printf '%s\n' 777; }
process_pid_running() { kill -0 "$1" 2>/dev/null; }
process_identity_alive() {
	if [ "$1" = "$$" ]; then
		[ "$2" = 555 ] || return 1
	else
		[ "$2" = 777 ] || return 1
	fi
	kill -0 "$1" 2>/dev/null
}
usleep() { sleep 0.01; }
publish_runner_state() {
	TMP=$RUNNER_STATE.tmp.$$
	{
		printf '%s\n' version=2 armed=1 session_token=spawn-kill \
			boot_id=host-test-boot
		printf 'runner_pid=%s\n' "$$"
		printf '%s\n' runner_start_ticks=555 scope_expected=1 \
			scope_unit=bird-content-spawn-kill.scope \
			scope_invocation=pending
		printf 'scope_runner_pid=%s\n' "$SCOPE_RUNNER_PID"
		printf 'scope_runner_start_ticks=%s\n' \
			"$SCOPE_RUNNER_START_TICKS"
		printf '%s\n' sway_owned=0 network_owned=0 \
			cleanup_mode=foreground guard_unit=bird-content-guard-host-test.service
	} >"$TMP" && mv -f "$TMP" "$RUNNER_STATE"
	: >"$PUBLISHED"
	while :; do sleep 1; done
}
start_scope_runner /usr/bin/true
EOF
chmod 0755 "$SPAWN_CASE/runner-harness.sh"
BIRD_TEST_SYSTEMD_CONTACTED=$SPAWN_CASE/systemd-contacted \
	"$SPAWN_CASE/runner-harness.sh" "$SCOPE_START_BODY" "$SPAWN_CASE" \
	</dev/null >"$SPAWN_CASE/runner.log" 2>&1 &
SPAWN_PARENT=$!
SPAWN_WAIT=0
while [ ! -e "$SPAWN_CASE/published" ] && \
	kill -0 "$SPAWN_PARENT" 2>/dev/null && [ "$SPAWN_WAIT" -lt 500 ]; do
	SPAWN_WAIT=$((SPAWN_WAIT + 1))
	sleep 0.01
done
if [ ! -e "$SPAWN_CASE/published" ]; then
	cat "$SPAWN_CASE/runner.log" >&2
	printf '%s\n' 'gated bootstrap did not publish its exact identity' >&2
	kill -KILL "$SPAWN_PARENT" 2>/dev/null || :
	wait "$SPAWN_PARENT" 2>/dev/null || :
	exit 1
fi
SPAWN_WRAPPER=$(sed -n 's/^scope_runner_pid=//p' "$SPAWN_CASE/runner.state")
case "$SPAWN_WRAPPER" in ''|*[!0-9]*) exit 1 ;; esac
kill -0 "$SPAWN_WRAPPER"
[ ! -e "$SPAWN_CASE/scope.start" ]
[ ! -e "$SPAWN_CASE/systemd-contacted" ]
: >"$SPAWN_CASE/events"
GUARD_TEST_SOURCE=$(cat "$GUARD_TEST_BODY")
BIRD_TEST_GUARD_EVENTS=$SPAWN_CASE/events \
BIRD_TEST_SPAWN_STATE=$SPAWN_CASE/runner.state \
	PATH="$TMP/bin:$PATH" \
	/bin/sh -c "$GUARD_TEST_SOURCE" bird-content-guard \
	"$SPAWN_CASE/fake-pidwait" "$SPAWN_PARENT" \
	"$SPAWN_CASE/runner.state" 555 host-test-boot \
	"$SPAWN_CASE/fake-exit" /usr/bin/true "$SPAWN_CASE/guard.log" \
	"$SPAWN_CASE/exact.session" "$SPAWN_CASE/global.session" spawn-kill \
	"$SPAWN_CASE/sway.lock" "$SPAWN_CASE/network.lock" \
	"$SPAWN_CASE/sway.owner" "$SPAWN_CASE/network.owner" \
	"$SPAWN_CASE/sway.sock" \
	"$SPAWN_CASE/scope.start" "$SPAWN_CASE/scope.ready" \
	"$SPAWN_CASE/scope.cancel" "$GUARD_PROC" &
SPAWN_GUARD=$!
sleep 0.05
kill -KILL "$SPAWN_PARENT"
wait "$SPAWN_PARENT" 2>/dev/null || :
if ! wait_pid_bounded "$SPAWN_GUARD" 10 gated-bootstrap-guard; then
	cat "$SPAWN_CASE/events" >&2 || :
	cat "$SPAWN_CASE/guard.log" >&2 || :
	exit 1
fi
[ ! -e "$SPAWN_CASE/runner.state" ]
[ ! -e "$SPAWN_CASE/systemd-contacted" ]
if find "$SPAWN_CASE" -maxdepth 1 \( -name 'scope.start' -o \
	-name 'scope.ready' -o -name 'scope.cancel' -o \
	-name 'scope.ready.tmp.*' \) | grep -q .; then
	printf '%s\n' 'scope bootstrap artifacts survived SIGKILL recovery' >&2
	exit 1
fi
grep -q '^terminate ' "$SPAWN_CASE/events"
grep -q '^helper stable=20 ' "$SPAWN_CASE/events"
if grep -q '^helper-before-wrapper-gone$' "$SPAWN_CASE/events"; then
	printf '%s\n' 'guard reconciled scope before bootstrap termination' >&2
	exit 1
fi

# Drive the real wait_for_scope_registration -> run_managed branches with a
# mocked manager that remains unknown. Both live-wrapper status 2 and
# exited-wrapper status 3 must remain blocked until the fourth, confirmed
# scope-gone observation.
RECONCILE_BODY=$TMP/registration-reconcile.sh
python3 - "$RUNNER" "$RECONCILE_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("wait_for_scope_registration() {")
end = source.index("\nrocknix_tuple() {", start)
Path(sys.argv[2]).write_text(source[start:end] + "\n")
PY
sh -n "$RECONCILE_BODY"
cat >"$TMP/term-resistant-wrapper.py" <<'PY'
#!/usr/bin/env python3
from pathlib import Path
import signal
import sys
import time

events = Path(sys.argv[1])
ready = Path(sys.argv[2])

def on_term(_signum, _frame):
    with events.open("a") as stream:
        stream.write("late-registration-attempt\n")

signal.signal(signal.SIGTERM, on_term)
ready.touch()
while True:
    time.sleep(0.01)
PY
cat >"$TMP/reconcile-harness.sh" <<'EOF'
#!/bin/bash
set -eu
. "$1"
REGISTRATION_STATUS=$2
CASE_DIR=$3
EVENTS=$CASE_DIR/events
ATTEMPTS=$CASE_DIR/attempts
: >"$EVENTS"
printf '%s\n' 0 >"$ATTEMPTS"

session_unlock() { printf '%s\n' session-unlocked >>"$EVENTS"; }
usleep() { sleep 0.002; }
read_uptime() { BIRD_UPTIME_VALUE=1.00; }
session_lock() { printf '%s\n' session-locked >>"$EVENTS"; }
publish_runner_state() { :; }
scope_metadata_matches() { return 0; }
discard_unlaunched_metadata() { return 0; }
write_scope_metadata() { return 0; }
scope_query_property() {
	SCOPE_QUERY_RESULT=unknown
	SCOPE_QUERY_VALUE=
}
runner_process_alive() {
	[ "$REGISTRATION_STATUS" -eq 2 ]
}
process_identity_alive() {
	kill -0 "$1" 2>/dev/null
}
terminate_scope() {
	if kill -0 "$ORIGINAL_WRAPPER_PID" 2>/dev/null; then
		printf '%s\n' scope-query-before-wrapper-reaped >>"$EVENTS"
		exit 1
	fi
	COUNT=$(cat "$ATTEMPTS")
	COUNT=$((COUNT + 1))
	printf '%s\n' "$COUNT" >"$ATTEMPTS"
	printf 'scope-attempt-%s\n' "$COUNT" >>"$EVENTS"
	[ "$COUNT" -ge 4 ] || return 1
	printf '%s\n' scope-gone >>"$EVENTS"
	SCOPE_RUNNER_PID=
	return 0
}

start_scope_runner() {
	if [ "$REGISTRATION_STATUS" -eq 2 ]; then
		WRAPPER_READY=$CASE_DIR/wrapper.ready
		python3 "${CASE_DIR%/*}/term-resistant-wrapper.py" \
			"$EVENTS" "$WRAPPER_READY" &
		SCOPE_RUNNER_PID=$!
		WRAPPER_READY_COUNT=0
		while [ ! -e "$WRAPPER_READY" ] && \
			[ "$WRAPPER_READY_COUNT" -lt 500 ]; do
			WRAPPER_READY_COUNT=$((WRAPPER_READY_COUNT + 1))
			sleep 0.01
		done
		if [ ! -e "$WRAPPER_READY" ]; then
			kill -KILL "$SCOPE_RUNNER_PID" 2>/dev/null || :
			wait "$SCOPE_RUNNER_PID" 2>/dev/null || :
			printf '%s\n' 'registration wrapper readiness timed out' >&2
			exit 1
		fi
	else
		( exit 0 ) &
		SCOPE_RUNNER_PID=$!
	fi
	ORIGINAL_WRAPPER_PID=$SCOPE_RUNNER_PID
	SCOPE_RUNNER_START_TICKS=test-start
}

BOOT_ID=11111111
BOOT_ID_FULL=11111111-2222-3333-4444-555555555555
SESSION_TOKEN=test-session
SESSION_RECORD=$CASE_DIR/exact.session
SESSION_PID=$CASE_DIR/global.session
RUNNER_STATE=$CASE_DIR/runner.state
SCOPE_UNIT=
SCOPE_INVOCATION=
SCOPE_CONTROL_GROUP=
SCOPE_RUNNER_PID=
SCOPE_RUNNER_START_TICKS=
SCOPE_START_GATE=$CASE_DIR/scope.start
SCOPE_START_READY=$CASE_DIR/scope.ready
SCOPE_START_CANCEL=$CASE_DIR/scope.cancel
SCOPE_EXPECTED=0
if run_managed /usr/bin/true; then
	printf '%s\n' 'run_managed unexpectedly returned success' >&2
	exit 1
fi
printf '%s\n' runner-returned >>"$EVENTS"
[ "$(cat "$ATTEMPTS")" -eq 4 ]
[ "$(tail -n 2 "$EVENTS" | tr '\n' ' ')" = 'scope-gone runner-returned ' ]
if [ "$REGISTRATION_STATUS" -eq 2 ]; then
	grep -q '^late-registration-attempt$' "$EVENTS"
	LATE_LINE=$(grep -n '^late-registration-attempt$' "$EVENTS" | cut -d: -f1)
	QUERY_LINE=$(grep -n '^scope-attempt-1$' "$EVENTS" | cut -d: -f1)
	[ "$LATE_LINE" -lt "$QUERY_LINE" ]
fi
EOF
chmod 0755 "$TMP/reconcile-harness.sh"
for REGISTRATION_STATUS in 2 3; do
	CASE_DIR=$TMP/reconcile-$REGISTRATION_STATUS
	mkdir -p "$CASE_DIR"
	PATH="$TMP/bin:$PATH" "$TMP/reconcile-harness.sh" \
		"$RECONCILE_BODY" "$REGISTRATION_STATUS" "$CASE_DIR" \
		>"$CASE_DIR/harness.log" 2>&1
done

# Sway startup is a transaction: an early content request joins seatd before
# claiming ownership, and any later failure rolls that exact ownership back.
SWAY_START_BODY=$TMP/sway-start-functions.sh
python3 - "$RUNNER" "$SWAY_START_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("rollback_sway_start() {")
end = source.index("\nensure_content_services() {", start)
Path(sys.argv[2]).write_text(source[start:end] + "\n")
PY
sh -n "$SWAY_START_BODY"
cat >"$TMP/sway-start-harness.sh" <<'EOF'
#!/bin/sh
set -eu
. "$1"
MODE=$2
CASE_DIR=$3
EVENTS=$CASE_DIR/events
SWAY_OWNER=$CASE_DIR/sway.owner
SWAY_SOCKET=/tmp/bird-sway-start-$$.sock
SESSION_TOKEN=test-session
SWAY_OWNED=0
COMPOSITOR_UNIT=sway.service
KIOSK_UNIT=bird-kiosk.service
KIOSK_PROGRAM=/flash/bird/bird-kiosk
KIOSK_SHELL=kiosk-shell
KIOSK_READY=$CASE_DIR/kiosk-ready
TIMEOUT_PROGRAM=$CASE_DIR/timeout
cat >"$TIMEOUT_PROGRAM" <<'SCRIPT'
#!/bin/sh
printf 'timeout %s\n' "$*" >>"$BIRD_TEST_EVENTS"
case "$BIRD_TEST_MODE" in
	kiosk-success) : >"$BIRD_TEST_KIOSK_READY" ;;
	kiosk-fail) exit 1 ;;
esac
exit 0
SCRIPT
chmod 0755 "$TIMEOUT_PROGRAM"
export BIRD_TEST_EVENTS=$EVENTS BIRD_TEST_MODE=$MODE BIRD_TEST_KIOSK_READY=$KIOSK_READY
case "$MODE" in kiosk-*) COMPOSITOR_UNIT=$KIOSK_UNIT ;; esac
rm -f "$SWAY_SOCKET"
trap 'rm -f "$SWAY_SOCKET"' EXIT INT TERM HUP
: >"$EVENTS"
resource_lock() { printf '%s\n' lock >>"$EVENTS"; }
resource_unlock() { printf '%s\n' unlock >>"$EVENTS"; }
sway_lock() { resource_lock; }
claim_owner() {
	printf '%s\n' claim >>"$EVENTS"
	printf '%s\n' "$SESSION_TOKEN" >"$1"
}
publish_runner_state() { printf 'publish-%s\n' "$1" >>"$EVENTS"; }
content_stage() { printf 'stage-%s\n' "$1" >>"$EVENTS"; }
stop_sway() {
	printf '%s\n' rollback >>"$EVENTS"
	SWAY_OWNED=0
	rm -f "$SWAY_OWNER"
}
systemctl() {
	printf 'systemctl-%s\n' "$*" >>"$EVENTS"
	case "$MODE:$*" in
		seatd-fail:'start seatd.service'|sway-fail:'start --no-block sway.service') return 1 ;;
		*) return 0 ;;
	esac
}
POLL_COUNT=0
usleep() { [ "$1" = 25000 ] || exit 1; POLL_COUNT=$((POLL_COUNT + 1)); }

SOCKET_PID=
if [ "$MODE" = success ]; then
	python3 - "$SWAY_SOCKET" <<'PY' &
import socket
import sys
import time
s = socket.socket(socket.AF_UNIX)
s.bind(sys.argv[1])
s.listen(1)
time.sleep(10)
PY
	SOCKET_PID=$!
	COUNT=0
	while [ ! -S "$SWAY_SOCKET" ] && [ "$COUNT" -lt 100 ]; do
		COUNT=$((COUNT + 1))
		sleep 0.01
	done
	[ -S "$SWAY_SOCKET" ]
fi

if start_sway; then START_STATUS=0; else START_STATUS=$?; fi
[ -z "$SOCKET_PID" ] || {
	kill "$SOCKET_PID" 2>/dev/null || :
	wait "$SOCKET_PID" 2>/dev/null || :
}
rm -f "$SWAY_SOCKET"
case "$MODE" in
	seatd-fail)
		[ "$START_STATUS" -eq 1 ]
		[ "$SWAY_OWNED" -eq 0 ]
		[ "$(grep -c '^claim$' "$EVENTS" || :)" -eq 0 ]
		[ "$(grep -c '^rollback$' "$EVENTS" || :)" -eq 0 ]
		;;
	sway-fail|socket-timeout)
		[ "$START_STATUS" -eq 1 ]
		[ "$MODE" != socket-timeout ] || [ "$POLL_COUNT" -eq 200 ]
		[ "$SWAY_OWNED" -eq 0 ]
		[ ! -e "$SWAY_OWNER" ]
		[ "$(grep -c '^rollback$' "$EVENTS")" -eq 1 ]
		;;
	success)
		[ "$START_STATUS" -eq 0 ]
		[ "$SWAY_OWNED" -eq 1 ]
		[ -s "$SWAY_OWNER" ]
		[ "$(grep -c '^rollback$' "$EVENTS" || :)" -eq 0 ]
		grep -q '^systemctl-start --no-block sway.service$' "$EVENTS"
		grep -q '^stage-sway-ready$' "$EVENTS"
		! grep -q '^timeout ' "$EVENTS"
		;;
	kiosk-success)
		[ "$START_STATUS" -eq 0 ]
		[ "$SWAY_OWNED" -eq 1 ]
		[ -s "$SWAY_OWNER" ]
		! grep -q 'sway.service' "$EVENTS"
		grep -q '^timeout .*/usr/bin/systemd-run .*--no-block .*--unit=bird-kiosk.service .*--setenv=WLR_DRM_DEVICES=/dev/dri/card1 .*/flash/bird/bird-kiosk$' "$EVENTS"
		grep -q '^stage-kiosk-ready$' "$EVENTS"
		;;
	kiosk-fail)
		[ "$START_STATUS" -eq 1 ]
		[ "$SWAY_OWNED" -eq 0 ]
		[ ! -e "$SWAY_OWNER" ]
		[ "$(grep -c '^rollback$' "$EVENTS")" -eq 1 ]
		;;
esac
EOF
chmod 0755 "$TMP/sway-start-harness.sh"

STREAM_STATUS=0
STREAM_RESULT=$(cd "$TMP" && python3 "$ROOT/kernel/rocknix/tests/probe-host-socket.py" \
	unix-stream probe.sock) || STREAM_STATUS=$?
case "$STREAM_STATUS" in 0|77) ;; *) exit "$STREAM_STATUS" ;; esac
for MODE in seatd-fail sway-fail socket-timeout success kiosk-success \
	kiosk-fail; do
	if [ "$MODE" = success ] && [ "$STREAM_STATUS" -eq 77 ]; then continue; fi
	CASE_DIR=$TMP/sway-start-$MODE
	mkdir -p "$CASE_DIR"
	if ! "$TMP/sway-start-harness.sh" "$SWAY_START_BODY" "$MODE" "$CASE_DIR" \
			>"$CASE_DIR/harness.log" 2>&1; then
		printf 'Sway startup transaction case failed: %s\n' "$MODE" >&2
		cat "$CASE_DIR/harness.log" >&2
		exit 1
	fi
done

# Every systemd client call in the foreground runner passes through a bounded
# wrapper. A timeout remains a failure; it is never treated as completed state.
SYSTEMCTL_WRAPPER=$TMP/systemctl-wrapper.sh
python3 - "$RUNNER" "$SYSTEMCTL_WRAPPER" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("systemctl() {")
end = source.index("\n}\n\ncontent_stage() {", start) + 2
Path(sys.argv[2]).write_text(source[start:end] + "\n")
PY
sh -n "$SYSTEMCTL_WRAPPER"
cat >"$TMP/systemctl-wrapper-harness.sh" <<'EOF'
#!/bin/sh
set -eu
. "$1"
CASE_DIR=$2
TIMEOUT_PROGRAM=$CASE_DIR/timeout
SYSTEMCTL_PROGRAM=$CASE_DIR/systemctl
cat >"$TIMEOUT_PROGRAM" <<'SCRIPT'
#!/bin/sh
printf '%s\n' "$*" >"$BIRD_TEST_TIMEOUT_ARGS"
exit 124
SCRIPT
cat >"$SYSTEMCTL_PROGRAM" <<'SCRIPT'
#!/bin/sh
exit 0
SCRIPT
chmod 0755 "$TIMEOUT_PROGRAM" "$SYSTEMCTL_PROGRAM"
if BIRD_TEST_TIMEOUT_ARGS=$CASE_DIR/args systemctl start sway.service; then
	printf '%s\n' 'bounded systemctl accepted timeout as success' >&2
	exit 1
else
	STATUS=$?
fi
[ "$STATUS" -eq 124 ]
grep -Fq -- '--signal=TERM --kill-after=1s 3s' "$CASE_DIR/args"
grep -Fq "$SYSTEMCTL_PROGRAM start sway.service" "$CASE_DIR/args"
EOF
chmod 0755 "$TMP/systemctl-wrapper-harness.sh"
SYSTEMCTL_CASE=$TMP/systemctl-wrapper
mkdir -p "$SYSTEMCTL_CASE"
"$TMP/systemctl-wrapper-harness.sh" "$SYSTEMCTL_WRAPPER" "$SYSTEMCTL_CASE"

grep -Fq 'systemctl stop --no-block "$COMPOSITOR_UNIT"' "$RUNNER"
grep -Fq '/usr/bin/timeout --signal=TERM --kill-after=1s 3s \' "$RUNNER"
for STAGE in session-start guard-ready contract-ready sway-start-request \
	sway-ready services-ready provider-start provider-returned cleanup-start \
	cleanup-complete; do
	grep -Fq "content_stage $STAGE" "$RUNNER"
done

SWAY_STOP_CONFIRM_BODY=$TMP/sway-stop-confirm-functions.sh
python3 - "$RUNNER" "$SWAY_STOP_CONFIRM_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("scope_query_property() {")
end = source.index("\n# Return 0 only for this exact invocation", start)
Path(sys.argv[2]).write_text(source[start:end] + "\n")
PY
sh -n "$SWAY_STOP_CONFIRM_BODY"
cat >"$TMP/sway-stop-confirm-harness.sh" <<'EOF'
#!/bin/sh
set -eu
. "$1"
MODE=$2
SWAY_SOCKET=$3
COMPOSITOR_UNIT=sway.service
KIOSK_READY=${4:-/nonexistent/kiosk-ready}
case "$MODE" in
	kiosk-*)
		COMPOSITOR_UNIT=bird-kiosk.service
		MODE=${MODE#kiosk-}
		;;
esac
systemctl() {
	COMMAND=$1
	shift
	PROPERTY=
	for ARG in "$@"; do
		case "$ARG" in --property=*) PROPERTY=${ARG#--property=} ;; esac
	done
	case "$COMMAND:$PROPERTY:$MODE" in
		show:ActiveState:inactive) printf '%s\n' inactive ;;
		show:ActiveState:failed) printf '%s\n' failed ;;
		show:ActiveState:active) printf '%s\n' active ;;
		show:LoadState:*) printf '%s\n' loaded ;;
		list-units::*) printf '%s\n' 'sway.service loaded active running test' ;;
		*) return 1 ;;
	esac
}
case "$MODE" in
	inactive|failed) sway_stopped_confirmed ;;
	active) ! sway_stopped_confirmed ;;
esac
EOF
chmod 0755 "$TMP/sway-stop-confirm-harness.sh"
for MODE in inactive failed active; do
	"$TMP/sway-stop-confirm-harness.sh" "$SWAY_STOP_CONFIRM_BODY" "$MODE" \
		"$TMP/nonexistent-sway.sock"
done
# A SIGKILLed kiosk leaves its readiness file; the unit state alone confirms
# the stop and the stale file is removed. A live kiosk is never confirmed.
: >"$TMP/stale-kiosk-ready"
"$TMP/sway-stop-confirm-harness.sh" "$SWAY_STOP_CONFIRM_BODY" kiosk-inactive \
	"$TMP/nonexistent-sway.sock" "$TMP/stale-kiosk-ready"
[ ! -e "$TMP/stale-kiosk-ready" ]
: >"$TMP/live-kiosk-ready"
"$TMP/sway-stop-confirm-harness.sh" "$SWAY_STOP_CONFIRM_BODY" kiosk-active \
	"$TMP/nonexistent-sway.sock" "$TMP/live-kiosk-ready"
[ -e "$TMP/live-kiosk-ready" ]

cat >"$TMP/resource-release-harness.sh" <<'EOF'
#!/bin/sh
set -eu
. "$1"
CASE_DIR=$2
EVENTS=$CASE_DIR/events
SWAY_COUNT=$CASE_DIR/sway-count
NETWORK_COUNT=$CASE_DIR/network-count
: >"$EVENTS"
printf '%s\n' 0 >"$SWAY_COUNT"
printf '%s\n' 0 >"$NETWORK_COUNT"
SWAY_OWNED=1
PORTMASTER_NETWORK=1
usleep() { :; }
stop_sway() {
	COUNT=$(cat "$SWAY_COUNT")
	COUNT=$((COUNT + 1))
	printf '%s\n' "$COUNT" >"$SWAY_COUNT"
	printf 'sway-attempt-%s\n' "$COUNT" >>"$EVENTS"
	[ "$COUNT" -ge 3 ] || return 1
	SWAY_OWNED=0
}
stop_portmaster_network() {
	COUNT=$(cat "$NETWORK_COUNT")
	COUNT=$((COUNT + 1))
	printf '%s\n' "$COUNT" >"$NETWORK_COUNT"
	printf 'network-attempt-%s\n' "$COUNT" >>"$EVENTS"
	[ "$COUNT" -ge 2 ] || return 1
	PORTMASTER_NETWORK=0
}
release_owned_resources_until_done
printf '%s\n' resources-released >>"$EVENTS"
[ "$(cat "$SWAY_COUNT")" -eq 3 ]
[ "$(cat "$NETWORK_COUNT")" -eq 2 ]
[ "$SWAY_OWNED" -eq 0 ]
[ "$PORTMASTER_NETWORK" -eq 0 ]
[ "$(tail -n 1 "$EVENTS")" = resources-released ]
[ "$(grep -n '^sway-attempt-1$' "$EVENTS" | cut -d: -f1)" -gt \
	"$(grep -n '^network-attempt-2$' "$EVENTS" | cut -d: -f1)" ]
EOF
chmod 0755 "$TMP/resource-release-harness.sh"
RESOURCE_CASE=$TMP/resource-release
mkdir -p "$RESOURCE_CASE"
"$TMP/resource-release-harness.sh" "$RECONCILE_BODY" "$RESOURCE_CASE" \
	>"$RESOURCE_CASE/harness.log" 2>&1

# Normal PortMaster cleanup keeps exact scope and Sway teardown in the
# foreground, then publishes only the network token as a pending guard lease.
# If that atomic publication fails, cleanup must remain fully synchronous.
BACKGROUND_HANDOFF_BODY=$TMP/background-handoff-functions.sh
python3 - "$RUNNER" "$BACKGROUND_HANDOFF_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("handoff_portmaster_network_cleanup() {")
end = source.index("\n\ncleanup_on_exit() {", start)
Path(sys.argv[2]).write_text(source[start:end] + "\n")
PY
bash -n "$BACKGROUND_HANDOFF_BODY"
cat >"$TMP/background-handoff-harness.sh" <<'EOF'
#!/bin/bash
set -eu
. "$1"
MODE=$2
CASE_DIR=$3
EVENTS=$CASE_DIR/events
: >"$EVENTS"
CLEANUP_STATE=not-started
CLEANUP_MODE=foreground
SESSION_MODE=portmaster
GUARD_STARTED=1
PORTMASTER_NETWORK=1
SWAY_OWNED=1
SCOPE_EXPECTED=1
SCOPE_RUNNER_PID=
SCOPE_RUNNER_START_TICKS=
BOOT_ID=hosttest
RUNNER_START_TICKS=777
SESSION_TOKEN=$BOOT_ID-$$-$RUNNER_START_TICKS
GUARD_UNIT=bird-content-guard-hosttest-$$-777.service
RUNNER_STATE=$CASE_DIR/content-runner-$SESSION_TOKEN.state
SESSION_LOG=$CASE_DIR/stock-root-content-hosttest-portmaster.log
NETWORK_OWNER=$CASE_DIR/network.owner
printf '%s\n' "$SESSION_TOKEN" >"$NETWORK_OWNER"
stop_and_reap_scope_runner() { return 99; }
terminate_scope_until_gone() {
	printf '%s\n' scope-gone >>"$EVENTS"
	SCOPE_EXPECTED=0
	SCOPE_RUNNER_PID=
	SCOPE_RUNNER_START_TICKS=
}
release_sway_until_done() {
	printf '%s\n' sway-gone >>"$EVENTS"
	SWAY_OWNED=0
}
release_owned_resources_until_done() {
	printf '%s\n' synchronous-resources >>"$EVENTS"
	PORTMASTER_NETWORK=0
}
remove_koreader_port_script() { :; }
network_lock() { printf '%s\n' network-lock >>"$EVENTS"; }
resource_unlock() { printf '%s\n' network-unlock >>"$EVENTS"; }
owner_relation() {
	OWNER_RELATION=ours
}
publish_runner_state() {
	printf 'publish-%s-%s-%s-%s-%s\n' "$1" "$CLEANUP_MODE" \
		"$SCOPE_EXPECTED" "$SWAY_OWNED" "$PORTMASTER_NETWORK" >>"$EVENTS"
	[ "$MODE" != publish-fail ]
}
uptime_now() { printf '%s\n' host; }
cleanup_runtime >"$CASE_DIR/harness.log"
case "$MODE" in
	success)
		[ "$CLEANUP_STATE" = background-network ]
		[ "$CLEANUP_MODE" = background-network-pending ]
		[ "$PORTMASTER_NETWORK" -eq 1 ]
		[ "$(tr '\n' ' ' <"$EVENTS")" = \
			'scope-gone sway-gone network-lock publish-1-background-network-pending-0-0-1 network-unlock ' ]
		;;
	publish-fail)
		[ "$CLEANUP_STATE" = succeeded ]
		[ "$CLEANUP_MODE" = foreground ]
		[ "$PORTMASTER_NETWORK" -eq 0 ]
		grep -Fxq synchronous-resources "$EVENTS"
		;;
esac
EOF
chmod 0755 "$TMP/background-handoff-harness.sh"
for MODE in success publish-fail; do
	CASE_DIR=$TMP/background-handoff-$MODE
	mkdir -p "$CASE_DIR"
	"$TMP/background-handoff-harness.sh" "$BACKGROUND_HANDOFF_BODY" \
		"$MODE" "$CASE_DIR"
done

# Exercise the real owner-token transfer branches. An older cleanup retries its
# own failures, but must immediately release local ownership without stopping a
# newer session's Sway or network resources.
TRANSFER_BODY=$TMP/resource-transfer-functions.sh
python3 - "$RUNNER" "$TRANSFER_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
parts = []
for start_marker, end_marker in (
    ("owner_relation() {", "\nclaim_owner() {"),
    ("stop_sway() {", "\nbios_any() {"),  # bash from there on
    ("stop_portmaster_network() {", "\nprepare_portmaster_python_cache() {"),
):
    start = source.index(start_marker)
    end = source.index(end_marker, start)
    parts.append(source[start:end])
Path(sys.argv[2]).write_text("\n\n".join(parts) + "\n")
PY
sh -n "$TRANSFER_BODY"
cat >"$TMP/resource-transfer-harness.sh" <<'EOF'
#!/bin/sh
set -eu
. "$1"
. "$2"
CASE_DIR=$3
EVENTS=$CASE_DIR/events
: >"$EVENTS"
SESSION_TOKEN=old-session
SWAY_OWNER=$CASE_DIR/sway.owner
NETWORK_OWNER=$CASE_DIR/network.owner
SWAY_OWNED=1
PORTMASTER_NETWORK=1
printf '%s\n' newer-session >"$SWAY_OWNER"
printf '%s\n' newer-session >"$NETWORK_OWNER"
resource_lock() { printf '%s\n' lock >>"$EVENTS"; }
resource_unlock() { printf '%s\n' unlock >>"$EVENTS"; }
sway_lock() { resource_lock; }
network_lock() { resource_lock; }
publish_runner_state() { printf '%s\n' publish >>"$EVENTS"; }
systemctl() { printf '%s\n' forbidden-systemctl >>"$EVENTS"; return 1; }
NETWORK=/forbidden-network-helper
usleep() { :; }
: >"$EVENTS"
release_owned_resources_until_done
[ "$SWAY_OWNED" -eq 0 ]
[ "$PORTMASTER_NETWORK" -eq 0 ]
[ "$(grep -c '^lock$' "$EVENTS")" -eq 2 ]
[ "$(grep -c '^publish$' "$EVENTS")" -eq 2 ]
if grep -q '^forbidden-systemctl$' "$EVENTS"; then
	printf '%s\n' 'older owner touched transferred Sway' >&2
	exit 1
fi
EOF
chmod 0755 "$TMP/resource-transfer-harness.sh"
TRANSFER_CASE=$TMP/resource-transfer
mkdir -p "$TRANSFER_CASE"
"$TMP/resource-transfer-harness.sh" "$RECONCILE_BODY" "$TRANSFER_BODY" \
	"$TRANSFER_CASE" >"$TRANSFER_CASE/harness.log" 2>&1

# A failed helper stop must report its real status and retain both the local
# cleanup bit and exact owner token. A later retry may release them only after
# the helper itself confirms the fixed stack and radio are stopped.
NETWORK_STOP_BODY=$TMP/network-stop-functions.sh
python3 - "$RUNNER" "$NETWORK_STOP_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
parts = []
for start_marker, end_marker in (
    ("owner_matches() {", "\nclaim_owner() {"),
    ("remove_owned_token() {", "\nrollback_sway_start() {"),
	    ("stop_portmaster_network() {", "\nprepare_portmaster_python_cache() {"),
):
    start = source.index(start_marker)
    end = source.index(end_marker, start)
    parts.append(source[start:end])
Path(sys.argv[2]).write_text("\n\n".join(parts) + "\n")
PY
sh -n "$NETWORK_STOP_BODY"
cat >"$TMP/network-stop-retry-harness.sh" <<'EOF'
#!/bin/sh
set -eu
. "$1"
CASE_DIR=$2
SESSION_TOKEN=retry-owner
NETWORK_OWNER=$CASE_DIR/network.owner
PORTMASTER_NETWORK=1
printf '%s\n' "$SESSION_TOKEN" >"$NETWORK_OWNER"
printf '%s\n' 0 >"$CASE_DIR/count"
resource_lock() { :; }
resource_unlock() { :; }
network_lock() { resource_lock; }
owner_relation() {
	OWNER_RELATION=unknown
	[ -s "$1" ] || return 0
	IFS= read -r OWNER_TOKEN <"$1" || return 0
	if [ "$OWNER_TOKEN" = "$SESSION_TOKEN" ]; then
		OWNER_RELATION=ours
	else
		OWNER_RELATION=transferred
	fi
}
publish_runner_state() { :; }
run_network_helper() {
	COUNT=$(cat "$CASE_DIR/count")
	COUNT=$((COUNT + 1))
	printf '%s\n' "$COUNT" >"$CASE_DIR/count"
	[ "$COUNT" -ge 2 ] || return 7
}
if stop_portmaster_network >"$CASE_DIR/first.log" 2>&1; then
	printf '%s\n' 'partial network stop unexpectedly succeeded' >&2
	exit 1
else
	FIRST_STATUS=$?
fi
[ "$FIRST_STATUS" -eq 7 ]
[ "$PORTMASTER_NETWORK" -eq 1 ]
[ "$(cat "$NETWORK_OWNER")" = "$SESSION_TOKEN" ]
grep -Fq 'Bird portmaster network stop status=7' "$CASE_DIR/first.log"
if ! stop_portmaster_network >"$CASE_DIR/second.log" 2>&1; then
	printf '%s\n' 'retry after confirmed stop failed' >&2
	exit 1
fi
[ "$PORTMASTER_NETWORK" -eq 0 ]
[ ! -e "$NETWORK_OWNER" ]
grep -Fq 'Bird portmaster network stop status=ok' "$CASE_DIR/second.log"
EOF
chmod 0755 "$TMP/network-stop-retry-harness.sh"
NETWORK_STOP_CASE=$TMP/network-stop-retry
mkdir -p "$NETWORK_STOP_CASE"
if ! "$TMP/network-stop-retry-harness.sh" "$NETWORK_STOP_BODY" \
	"$NETWORK_STOP_CASE"; then
	printf '%s\n' 'network stop retry fixture failed' >&2
	for RETRY_LOG in "$NETWORK_STOP_CASE"/*.log; do
		[ -e "$RETRY_LOG" ] && cat "$RETRY_LOG" >&2
	done
	exit 1
fi

# A new PortMaster session may observe the old owner during the guard-restart
# gap. Exercise the real start function: it must wait without overwriting the
# token, begin only after release, and fail closed on timeout or unsafe files.
NETWORK_START_BODY=$TMP/network-start-functions.sh
python3 - "$RUNNER" "$NETWORK_START_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
parts = []
for start_marker, end_marker in (
    ("owner_relation() {", "\nrollback_sway_start() {"),
    ("start_portmaster_network() {", "\n\nstop_portmaster_network() {"),
):
    start = source.index(start_marker)
    end = source.index(end_marker, start)
    parts.append(source[start:end])
Path(sys.argv[2]).write_text("\n\n".join(parts) + "\n")
PY
sh -n "$NETWORK_START_BODY"
cat >"$TMP/network-start-reentry-harness.sh" <<'EOF'
#!/bin/sh
set -eu
. "$1"
MODE=$2
CASE_DIR=$3
NETWORK_OWNER=$CASE_DIR/network.owner
SESSION_TOKEN=new-session
PORTMASTER_NETWORK=0
WAIT_COUNT=0
HELPER_COUNT=0
PUBLISH_COUNT=0
NETWORK_HELPER_HARD_BOUND=host-test
network_lock() { :; }
resource_unlock() { :; }
uptime_now() { printf '%s\n' host; }
publish_runner_state() {
	PUBLISH_COUNT=$((PUBLISH_COUNT + 1))
}
run_network_helper() {
	HELPER_COUNT=$((HELPER_COUNT + 1))
	[ "$(cat "$NETWORK_OWNER")" = "$SESSION_TOKEN" ]
	NETWORK_HELPER_HARD_BOUND=host-test
}
usleep() {
	WAIT_COUNT=$((WAIT_COUNT + 1))
	[ ! -L "$NETWORK_OWNER" ] || return 0
	if [ "$MODE" = release ] && [ "$WAIT_COUNT" -eq 3 ]; then
		[ "$(cat "$NETWORK_OWNER")" = old-session ]
		rm -f "$NETWORK_OWNER"
	fi
}
case "$MODE" in
	release|timeout) printf '%s\n' old-session >"$NETWORK_OWNER" ;;
	empty) : >"$NETWORK_OWNER" ;;
	symlink)
		printf '%s\n' old-session >"$CASE_DIR/symlink-target"
		ln -s "$CASE_DIR/symlink-target" "$NETWORK_OWNER"
		;;
esac
START_STATUS=0
start_portmaster_network start >"$CASE_DIR/start.log" 2>&1 || START_STATUS=$?
case "$MODE" in
	release)
		[ "$START_STATUS" -eq 0 ]
		[ "$WAIT_COUNT" -eq 3 ]
		[ "$HELPER_COUNT" -eq 1 ]
		[ "$PUBLISH_COUNT" -eq 1 ]
		[ "$PORTMASTER_NETWORK" -eq 1 ]
		[ "$(cat "$NETWORK_OWNER")" = "$SESSION_TOKEN" ]
		;;
	timeout|symlink)
		[ "$START_STATUS" -eq 1 ]
		[ "$WAIT_COUNT" -eq 59 ]
		[ "$HELPER_COUNT" -eq 0 ]
		[ "$PUBLISH_COUNT" -eq 0 ]
		[ "$PORTMASTER_NETWORK" -eq 0 ]
		[ "$(cat "$NETWORK_OWNER")" = old-session ]
		;;
	empty)
		[ "$START_STATUS" -eq 1 ]
		[ "$WAIT_COUNT" -eq 0 ]
		[ "$HELPER_COUNT" -eq 0 ]
		[ "$PUBLISH_COUNT" -eq 0 ]
		[ "$PORTMASTER_NETWORK" -eq 0 ]
		[ ! -s "$NETWORK_OWNER" ]
		;;
esac
EOF
chmod 0755 "$TMP/network-start-reentry-harness.sh"
for REENTRY_MODE in release timeout empty symlink; do
	REENTRY_CASE=$TMP/network-start-reentry-$REENTRY_MODE
	mkdir -p "$REENTRY_CASE"
	"$TMP/network-start-reentry-harness.sh" "$NETWORK_START_BODY" \
		"$REENTRY_MODE" "$REENTRY_CASE"
done

BOOT_ID=11111111-2222-3333-4444-555555555555
INVOCATION=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
REPLACEMENT=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
SESSION=$TMP/session
GLOBAL_SESSION=$TMP/global-session
LOG=$TMP/exit.log
SESSION_TOKEN=11111111-42-100

reset_case() {
	MODE=$1
	rm -f "$TMP/state"/* "$SESSION" "$GLOBAL_SESSION" "$LOG"
	printf '%s\n' "$BOOT_ID" >"$TMP/boot-id"
	printf '%s\n' '1.08 0.00' >"$TMP/uptime"
	printf '%s\n' "$INVOCATION" >"$TMP/state/invocation"
	printf '%s\n' "$REPLACEMENT" >"$TMP/state/replacement-invocation"
	printf '%s\n' 0 >"$TMP/state/replace-after"
	printf '%s\n' active >"$TMP/state/active"
	printf '%s\n' loaded >"$TMP/state/load-state"
	printf '%s\n' "$MODE" >"$TMP/state/mode"
	printf '%s\n' ok >"$TMP/state/show-mode"
	printf '%s\n' present >"$TMP/state/list-mode"
	: >"$TMP/state/signals"
}

write_metadata() {
	RECORDED_INVOCATION=$1
	RECORDED_BOOT=${2:-$BOOT_ID}
	RECORDED_STATE=active
	RECORDED_CONTROL_GROUP=/bird-test.scope
	if [ "$RECORDED_INVOCATION" = pending ]; then
		RECORDED_STATE=starting
		RECORDED_CONTROL_GROUP=
	fi
	cat >"$SESSION" <<EOF
version=2
boundary=systemd-scope
state=$RECORDED_STATE
session_token=$SESSION_TOKEN
boot_id=$RECORDED_BOOT
unit=bird-content-11111111-42-100.scope
invocation_id=$RECORDED_INVOCATION
control_group=$RECORDED_CONTROL_GROUP
EOF
}

run_helper() {
	TARGET_SESSION=${1:-$SESSION}
	EXPECTED_TOKEN=${2:-}
	REQUIRE_RECORD=${3:-0}
	STABLE_NOT_FOUND=${4:-1}
	PATH="$TMP/bin:$PATH" \
	MOCK_STATE_DIR="$TMP/state" \
	BIRD_SESSION_PID="$TARGET_SESSION" \
	BIRD_EXPECTED_SESSION_TOKEN="$EXPECTED_TOKEN" \
	BIRD_REQUIRE_SESSION_RECORD="$REQUIRE_RECORD" \
	BIRD_STABLE_NOT_FOUND_COUNT="$STABLE_NOT_FOUND" \
	BIRD_EXIT_LOG="$LOG" \
	BIRD_BOOT_ID_PATH="$TMP/boot-id" \
	BIRD_UPTIME_PATH="$TMP/uptime" \
	BIRD_SESSION_LOCK="$TMP/session.lock" \
		"$EXIT_HELPER"
}

assert_signals() {
	EXPECTED=$1
	ACTUAL=$(tr '\n' ' ' <"$TMP/state/signals" | sed 's/ $//')
	[ "$ACTUAL" = "$EXPECTED" ] || {
		printf 'expected signals "%s", got "%s"\n' "$EXPECTED" "$ACTUAL" >&2
		exit 1
	}
}

reset_case term-exits
write_metadata "$INVOCATION"
run_helper
assert_signals TERM
[ ! -e "$SESSION" ]
grep -q 'state=empty' "$LOG"
# Two identity checks before TERM, one poll, one recheck under lock. The
# previous helper queried ActiveState separately for both of the latter.
[ "$(wc -l <"$TMP/state/queries")" -eq 4 ]
[ "$(grep -c -- '--property=ActiveState' "$TMP/state/queries")" -eq 4 ]

reset_case term-ignored
write_metadata "$INVOCATION"
run_helper
assert_signals 'TERM KILL'
[ "$(cat "$TMP/state/kill-time")" = '5.09 0.00' ]
[ ! -e "$SESSION" ]

for MODE in bad-clock backward-clock; do
	reset_case "$MODE"
	write_metadata "$INVOCATION"
	if run_helper; then exit 1; else [ "$?" -eq 2 ]; fi
	assert_signals TERM
	[ -e "$SESSION" ]
	grep -q 'clock-unknown metadata=preserved' "$LOG"
done

# Torn, ambiguous and contradictory snapshots must not authorize unlink.
# The fourth observation is the final, locked recheck after inactivity.
for BAD in missing duplicate unknown contradiction; do
	reset_case term-exits
	write_metadata "$INVOCATION"
	{
		printf 'InvocationID=%s\n' "$INVOCATION"
		case "$BAD" in
			missing) printf 'ActiveState=inactive\n' ;;
			duplicate) printf 'LoadState=loaded\nActiveState=inactive\nActiveState=active\n' ;;
			unknown) printf 'LoadState=loaded\nActiveState=unrecognized\n' ;;
			contradiction) printf 'LoadState=not-found\nActiveState=inactive\n' ;;
		esac
	} >"$TMP/state/snapshot-4"
	if run_helper; then exit 1; else [ "$?" -eq 2 ]; fi
	assert_signals TERM
	[ -e "$SESSION" ]
done

reset_case term-exits
write_metadata pending
run_helper
assert_signals TERM

# systemd uses the all-zero InvocationID while a transient scope is not fully
# registered. It is pending/unknown, never an identity that can be adopted or
# classified as replaced when the real InvocationID appears on the next query.
reset_case term-exits
printf '%s\n' 00000000000000000000000000000000 >"$TMP/state/invocation"
printf '%s\n' "$INVOCATION" >"$TMP/state/replacement-invocation"
printf '%s\n' 1 >"$TMP/state/replace-after"
write_metadata pending
run_helper
assert_signals TERM

reset_case term-exits
write_metadata "$REPLACEMENT"
run_helper
assert_signals ''
grep -q 'state=gone-or-replaced' "$LOG"

reset_case term-exits
write_metadata "$INVOCATION" 99999999-2222-3333-4444-555555555555
run_helper
assert_signals ''

# The old invocation receives TERM, then systemd reports a later unit with the
# same name. Immediate InvocationID checks must never send KILL to that unit.
reset_case term-ignored
printf '%s\n' 10 >"$TMP/state/replace-after"
write_metadata "$INVOCATION"
run_helper
assert_signals TERM

reset_case term-exits
printf '%s\n' 12345 >"$SESSION"
run_helper
assert_signals ''

# A manager/bus failure is unknown, never inactive. It must not signal or
# remove the only record that can be retried later.
reset_case term-exits
printf '%s\n' fail >"$TMP/state/show-mode"
printf '%s\n' fail >"$TMP/state/list-mode"
write_metadata "$INVOCATION"
if run_helper; then
	printf '%s\n' 'query failure unexpectedly succeeded' >&2
	exit 1
else
	[ "$?" -eq 2 ]
fi
assert_signals ''
[ -e "$SESSION" ]
grep -q 'query-unknown metadata=preserved' "$LOG"

# A successful unit-list query with no exact unit is confirmed gone and may
# remove the old record even when `systemctl show` returns not-found.
reset_case term-exits
printf '%s\n' fail >"$TMP/state/show-mode"
printf '%s\n' absent >"$TMP/state/list-mode"
write_metadata "$INVOCATION"
run_helper
assert_signals ''
[ ! -e "$SESSION" ]

# Simulate an old SIGKILL guard after a new session has replaced the global
# record. Exact old cleanup succeeds, but the token-constrained global pass
# cannot signal or unlink the newer session.
reset_case term-exits
write_metadata "$INVOCATION"
cp "$SESSION" "$GLOBAL_SESSION"
sed 's/session_token=.*/session_token=newer-session/' "$SESSION" >"$GLOBAL_SESSION"
run_helper "$SESSION" "$SESSION_TOKEN"
[ ! -e "$SESSION" ]
: >"$TMP/state/signals"
run_helper "$GLOBAL_SESSION" "$SESSION_TOKEN"
assert_signals ''
[ -e "$GLOBAL_SESSION" ]
grep -q 'newer-session action=none' "$LOG"

# A token-specific crash-guard record is mandatory and therefore retryable
# when missing; the shared latest-session pointer is optional after exact
# cleanup and must not trap the guard in an infinite retry.
reset_case term-exits
if run_helper "$SESSION" "$SESSION_TOKEN" 1; then
	printf '%s\n' 'missing required exact record unexpectedly succeeded' >&2
	exit 1
else
	[ "$?" -eq 2 ]
fi
run_helper "$GLOBAL_SESSION" "$SESSION_TOKEN" 0

reset_case term-exits
write_metadata "$INVOCATION"
sed 's/session_token=.*/session_token=wrong-exact-token/' "$SESSION" >"$SESSION.tmp"
mv "$SESSION.tmp" "$SESSION"
if run_helper "$SESSION" "$SESSION_TOKEN" 1; then
	printf '%s\n' 'mismatched required exact record unexpectedly succeeded' >&2
	exit 1
else
	[ "$?" -eq 2 ]
fi
[ -e "$SESSION" ]

# An empty property plus LoadState=not-found is a confirmed absent unit, not a
# manager error. This covers systemctl versions that succeed with empty output.
reset_case term-exits
: >"$TMP/state/invocation"
printf '%s\n' not-found >"$TMP/state/load-state"
write_metadata "$INVOCATION"
run_helper
[ ! -e "$SESSION" ]

# Stable absence is required after killing the gated bootstrap because its
# already-queued manager request can become visible late. A real InvocationID
# appearing during that window must be adopted and terminated, not discarded.
reset_case term-exits
: >"$TMP/state/invocation"
printf '%s\n' not-found >"$TMP/state/load-state"
printf '%s\n' 5 >"$TMP/state/replace-after"
write_metadata pending
run_helper "$SESSION" "" 0 20
assert_signals TERM
[ ! -e "$SESSION" ]

# Execute the real producer against a temporary fixed-profile tree, then feed
# its genuine two-line marker through the runner's actual wait path. This keeps
# producer and consumer formats coupled instead of testing either in isolation.
CONTRACT_ROOT=$TMP/contract
PROFILE_DIR=$CONTRACT_ROOT/storage/.config/profile.d
SWAY_DIR=$CONTRACT_ROOT/storage/.config/sway
PLATFORM_STAGE=$CONTRACT_ROOT/run/bird/fixed-platform
SWAY_STAGE=$CONTRACT_ROOT/run/bird/fixed-sway
READY_DIR=$CONTRACT_ROOT/run/bird
SYSTEM_EXPORT=$CONTRACT_ROOT/etc/profile.d/999-export
CONTROLLER_PROFILE=$CONTRACT_ROOT/flash/bird/bird-controller-profile
CONTRACT_UPTIME=$CONTRACT_ROOT/proc/uptime
CONTRACT_READY=$READY_DIR/application-contract-ready
CONTRACT_UNDER_TEST=$CONTRACT_ROOT/999-export
mkdir -p "$PROFILE_DIR" "$SWAY_DIR" "$PLATFORM_STAGE" "$SWAY_STAGE" \
	"${SYSTEM_EXPORT%/*}" "${CONTROLLER_PROFILE%/*}" \
	"${CONTRACT_UPTIME%/*}" "$READY_DIR"
printf '%s\n' 'export BIRD_TEST_PROFILE=ready' >"$SYSTEM_EXPORT"
cp "$ROOT/kernel/rocknix/stock-root/bird-controller-profile" \
	"$CONTROLLER_PROFILE"
cp "$CONTROLLER_PROFILE" "$PROFILE_DIR/098-controller"
printf '%s\n' '1.25 0.50' >"$CONTRACT_UPTIME"
for PROFILE_NAME in 001-device_config 002-turbo-mode_config 010-governors \
	010-led_control 020-fan_control 050-modifiers 091-ui_shader; do
	printf 'profile=%s\n' "$PROFILE_NAME" >"$PLATFORM_STAGE/$PROFILE_NAME"
	cp "$PLATFORM_STAGE/$PROFILE_NAME" "$PROFILE_DIR/$PROFILE_NAME"
done
printf '%s\n' 'sway fixed config' >"$SWAY_STAGE/config"
cp "$SWAY_STAGE/config" "$SWAY_DIR/config"
printf '%s\n' 'sway fixed profile' >"$SWAY_STAGE/095-sway"
cp "$SWAY_STAGE/095-sway" "$PROFILE_DIR/095-sway"
printf '%s\n' 'UI_SERVICE="essway.service"' >"$PROFILE_DIR/090-ui_service"
sed \
	-e "s#^PROFILE_DIR=.*#PROFILE_DIR=$PROFILE_DIR#" \
	-e "s#^SWAY_DIR=.*#SWAY_DIR=$SWAY_DIR#" \
	-e "s#^PLATFORM_STAGE=.*#PLATFORM_STAGE=$PLATFORM_STAGE#" \
	-e "s#^SWAY_STAGE=.*#SWAY_STAGE=$SWAY_STAGE#" \
	-e "s#^SYSTEM_EXPORT=.*#SYSTEM_EXPORT=$SYSTEM_EXPORT#" \
	-e "s#^CONTROLLER_PROFILE_SOURCE=.*#CONTROLLER_PROFILE_SOURCE=$CONTROLLER_PROFILE#" \
	-e "s#^READY_DIR=.*#READY_DIR=$READY_DIR#" \
	-e 's#^VOLUME_HELPER=.*#VOLUME_HELPER=/usr/bin/true#' \
	-e "s#/proc/uptime#$CONTRACT_UPTIME#g" \
	"$CONTRACT_PRODUCER" >"$CONTRACT_UNDER_TEST"
chmod 0755 "$CONTRACT_UNDER_TEST"
"$CONTRACT_UNDER_TEST"
(
export BIRD_SYSTEMCTL_PROGRAM="$TMP/bin/systemctl" BIRD_TIMEOUT_PROGRAM="$TIMEOUT_PROGRAM"
BIRD_APPLICATION_READY="$CONTRACT_READY" \
	BIRD_TEST_WAIT_APPLICATION_CONTRACT=1 "$RUNNER"
cp "$CONTRACT_READY" "$CONTRACT_READY.good"
printf '%s\n' 'unexpected=third-line' >>"$CONTRACT_READY"
if PATH="$TMP/bin:$PATH" MOCK_STATE_DIR="$TMP/state" \
	BIRD_APPLICATION_READY="$CONTRACT_READY" \
	BIRD_TEST_WAIT_APPLICATION_CONTRACT=1 "$RUNNER"; then
	printf '%s\n' 'consumer accepted an extended contract marker' >&2
	exit 1
fi
cp "$CONTRACT_READY.good" "$CONTRACT_READY"
sed 's/^published_uptime=.*/published_uptime=1.2.3/' \
	"$CONTRACT_READY.good" >"$CONTRACT_READY"
if PATH="$TMP/bin:$PATH" MOCK_STATE_DIR="$TMP/state" \
	BIRD_APPLICATION_READY="$CONTRACT_READY" \
	BIRD_TEST_WAIT_APPLICATION_CONTRACT=1 "$RUNNER"; then
	printf '%s\n' 'consumer accepted a malformed contract uptime' >&2
	exit 1
fi
sed -n '1p' "$CONTRACT_READY.good" >"$CONTRACT_READY"
if PATH="$TMP/bin:$PATH" MOCK_STATE_DIR="$TMP/state" \
	BIRD_APPLICATION_READY="$CONTRACT_READY" \
	BIRD_TEST_WAIT_APPLICATION_CONTRACT=1 "$RUNNER"; then
	printf '%s\n' 'consumer accepted a one-line contract marker' >&2
	exit 1
fi
)

bash -n "$RUNNER"
sh -n "$EXIT_HELPER"
grep -Fq '/usr/bin/systemd-run --quiet --scope --collect' "$RUNNER"
# Every transient unit (guard, content scope, kiosk) disables $ expansion.
[ "$(grep -Fc -- '--expand-environment=no' "$RUNNER")" -eq 3 ]
[ "$(grep -Fc -- '/usr/bin/systemd-run --quiet' "$RUNNER")" -eq 3 ]
if grep -Eq "cut -d ['\"] ['\"] -f 1 /proc/uptime" "$RUNNER"; then
	printf '%s\n' 'content path still forks cut only to read uptime' >&2
	exit 1
fi
if grep -Fq "printf '%s' \"\$HOST_PATH\" | wc -c" "$RUNNER" || \
	grep -Fq "printf '%s' \"\$HOST_PATH\" | grep" "$RUNNER"; then
	printf '%s\n' 'content path still forks to validate a catalog path' >&2
	exit 1
fi
if grep -Fq "sed -n 's/^session_token=//p'" "$RUNNER" || \
	grep -Fq '$(cat "$NETWORK_OWNER")' "$RUNNER"; then
	printf '%s\n' 'content metadata or owner logging still forks parsers' >&2
	exit 1
fi
grep -Fq 'contract_valid "$APPLICATION_READY" "$APPLICATION_CONTRACT_REVISION"' "$RUNNER"
grep -Fq 'systemctl kill --kill-whom=all --signal=KILL' "$EXIT_HELPER"
grep -Fq 'for TARGET in "$SESSION_RECORD" "$GLOBAL_SESSION"' "$RUNNER"
grep -Fq 'owner_relation "$SWAY_OWNER"' "$RUNNER"
grep -Fq 'CATALOG_PATH_MAX_BYTES=4095' "$RUNNER"
grep -Fq '*[[:cntrl:]]*) HOST_PATH_CONTROL=1 ;;' "$RUNNER"
grep -Fq '*/../*|*/..|../*|..)' "$RUNNER"
grep -Fq 'scope_expected=%s' "$RUNNER"
grep -Fq 'if ! session_lock; then' "$RUNNER"
grep -Fq 'GUARD_STARTED=1' "$RUNNER"
python3 - "$RUNNER" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
guard_start = source.index("start_cleanup_guard() {")
guard_end = source.index("\n}\n\ncleanup_runtime() {", guard_start)
guard = source[guard_start:guard_end]
service_exec = guard.index("/usr/bin/systemd-run --quiet --collect --service-type=exec")
no_expand = guard.index("--expand-environment=no", service_exec)
shell_exec = guard.index("-- /bin/sh -c", no_expand)
guard_ready = guard.index("GUARD_STARTED=1", service_exec)
lease_armed = guard.index("publish_runner_state 1 || return 1", guard_ready)
assert service_exec < no_expand < shell_exec < guard_ready < lease_armed

scope_exec = source.index("/usr/bin/systemd-run --quiet --scope --collect")
scope_no_expand = source.index("--expand-environment=no", scope_exec)
scope_command = source.index(' -- "$@" 8>&- 9>&-', scope_no_expand)
assert scope_exec < scope_no_expand < scope_command

services_start = source.index("ensure_content_services() {")
services_end = source.index("\n}", services_start)
services = source[services_start:services_end]
assert services.count("systemctl start") == 2
dbus = services.index("systemctl start dbus.service")
audio = services.index("systemctl start pipewire.service 8>&- 9>&-")
assert dbus < audio
# One process carries all audio (docs/AUDIO_SESSION.md).
assert "wireplumber" not in services and "pipewire-pulse" not in services

# The only permitted pre-guard work is validation and local bookkeeping. The
# first compositor, network, or content-scope acquisition must remain behind
# the successful guard/lease handshake in the top-level dispatch path.
dispatch = source.index("if ! start_cleanup_guard; then", guard_end)
first_sway = source.index("start_display_and_services", dispatch)
assert dispatch < first_sway
PY

STATUS_CLASSIFIER=$TMP/status-classifier.sh
sed -n '/^classify_exit_status() {/,/^}/p' "$RUNNER" >"$STATUS_CLASSIFIER"
# shellcheck source=/dev/null
. "$STATUS_CLASSIFIER"
classify_exit_status 0
[ "$BIRD_EXIT_CLASS" = success ]
classify_exit_status 7
[ "$BIRD_EXIT_CLASS" = exit-7 ]
classify_exit_status 137
[ "$BIRD_EXIT_CLASS" = sigkill ]
classify_exit_status 143
[ "$BIRD_EXIT_CLASS" = sigterm ]
classify_exit_status 130
[ "$BIRD_EXIT_CLASS" = signal-2 ]
classify_exit_status 128
[ "$BIRD_EXIT_CLASS" = exit-128 ]
classify_exit_status 192
[ "$BIRD_EXIT_CLASS" = signal-64 ]
classify_exit_status 193
[ "$BIRD_EXIT_CLASS" = exit-193 ]
classify_exit_status 255
[ "$BIRD_EXIT_CLASS" = exit-255 ]

METADATA_MATCHER=$TMP/scope-metadata-matcher.sh
sed -n '/^scope_metadata_matches() {/,/^}/p' "$RUNNER" >"$METADATA_MATCHER"
# shellcheck source=/dev/null
. "$METADATA_MATCHER"
SESSION_TOKEN=test-session
SCOPE_UNIT=bird-content-test.scope
SCOPE_INVOCATION=0123456789abcdef
METADATA_RECORD=$TMP/scope-metadata
printf '%s\n' \
	version=2 \
	session_token="$SESSION_TOKEN" \
	unit="$SCOPE_UNIT" \
	invocation_id="$SCOPE_INVOCATION" >"$METADATA_RECORD"
scope_metadata_matches "$METADATA_RECORD"
printf '%s\n' \
	session_token="$SESSION_TOKEN" \
	session_token=wrong-later-value \
	unit="$SCOPE_UNIT" \
	invocation_id="$SCOPE_INVOCATION" >"$METADATA_RECORD"
scope_metadata_matches "$METADATA_RECORD"
printf '%s\n' \
	session_token=wrong-first-value \
	session_token="$SESSION_TOKEN" \
	unit="$SCOPE_UNIT" \
	invocation_id="$SCOPE_INVOCATION" >"$METADATA_RECORD"
if scope_metadata_matches "$METADATA_RECORD"; then
	printf '%s\n' 'metadata matcher ignored first-value semantics' >&2
	exit 1
fi
printf '%s\n' \
	session_token="$SESSION_TOKEN" \
	unit="$SCOPE_UNIT" \
	invocation_id=pending >"$METADATA_RECORD"
SCOPE_GONE_INVOCATION=wrong
if scope_metadata_matches "$METADATA_RECORD"; then exit 1; fi
SCOPE_GONE_INVOCATION=$SCOPE_INVOCATION
scope_metadata_matches "$METADATA_RECORD"
unset SCOPE_GONE_INVOCATION
SCOPE_INVOCATION=
scope_metadata_matches "$METADATA_RECORD"
rm -f "$METADATA_RECORD"
grep -Fq 'reconcile_registration_failure 2 || :' "$RUNNER"
grep -Fq 'reconcile_registration_failure 3 || :' "$RUNNER"
grep -Fq '2) stop_and_reap_scope_runner "$UNRESOLVED_RUNNER_PID" \' "$RUNNER"
grep -Fq '"$UNRESOLVED_RUNNER_START" ;;' "$RUNNER"
grep -Fq '3) wait "$UNRESOLVED_RUNNER_PID" 2>/dev/null || : ;;' "$RUNNER"
grep -Fq 'terminate_scope_until_gone cleanup' "$RUNNER"
grep -Fq 'release_owned_resources_until_done' "$RUNNER"
grep -Fq -- '--description='"'"'birdOS foreground content'"'"' -- "$@" 8>&- 9>&-' "$RUNNER"
grep -Fq 'scope_runner_pid=%s' "$RUNNER"
grep -Fq 'scope_runner_start_ticks=%s' "$RUNNER"
grep -Fq 'if ! : >"$SCOPE_START_GATE"; then' "$RUNNER"
grep -Fq 'BIRD_STABLE_NOT_FOUND_COUNT=' "$RUNNER"
grep -Fq 'run_network_helper "$NETWORK_START_MODE"' "$RUNNER"
grep -Fq '"$NETWORK_HELPER" stop 8>&-' "$RUNNER"
if grep -Fq '"$NETWORK_HELPER" stop 8>&- 9>&-' "$RUNNER"; then
	printf '%s\n' 'network guard still drops its inherited transaction lock' >&2
	exit 1
fi
grep -Fq 'Bird portmaster prepare start' "$RUNNER"
grep -Fq 'Bird portmaster prepare status=' "$RUNNER"
grep -Fq 'Bird portmaster network-start status=' "$RUNNER"
grep -Fq 'Bird portmaster launch start' "$RUNNER"
grep -Fq 'Bird portmaster launch status=' "$RUNNER"
grep -Fq 'Bird portmaster network start mode=' "$RUNNER"
grep -Fq 'Bird portmaster network owner relation=' "$RUNNER"
grep -Fq 'Bird network request flag present before start' "$RUNNER"
grep -Fq 'Bird network request flag absent before stop' "$RUNNER"
grep -Fq 'Bird portmaster network stop status=' "$RUNNER"
grep -Fq 'network_unit_summary() {' \
	"$ROOT/kernel/rocknix/stock-root/bird-network.sh"
grep -Fq 'Bird network services active=' \
	"$ROOT/kernel/rocknix/stock-root/bird-network.sh"
grep -Fq 'Bird network step=systemctl-start-systemd-rfkill status=' \
	"$ROOT/kernel/rocknix/stock-root/bird-network.sh"
grep -Fq 'Bird network step=systemctl-start-networkmanager status=' \
	"$ROOT/kernel/rocknix/stock-root/bird-network.sh"
grep -Fq 'Bird network step=nm-online status=' \
	"$ROOT/kernel/rocknix/stock-root/bird-network.sh"
grep -Fq 'Bird network step=systemctl-stop-network-stack status=' \
	"$ROOT/kernel/rocknix/stock-root/bird-network.sh"
grep -Fq 'shareability=private-raw' "$RUNNER"
if grep -Eq -- '--rocknix|start_es[.]sh|start-interactive|stock_rocknix_diagnostics|write_shareable_stock_diagnostics' \
	"$RUNNER"; then
	printf '%s\n' 'temporary stock frontend path remained in content runner' >&2
	exit 1
fi

# Execute the installed network helper against fixed command fixtures. This
# covers strict direct readiness and a partial stop whose request survives for
# a safe retry.
NETWORK_SCRIPT=$ROOT/kernel/rocknix/stock-root/bird-network.sh
NETWORK_FIXTURE=$TMP/network-fixture
mkdir -p "$NETWORK_FIXTURE/bin"
cat >"$NETWORK_FIXTURE/bin/systemctl" <<'EOF'
#!/bin/sh
set -eu
MODE=$BIRD_NETWORK_TEST_MODE
STATE=$BIRD_NETWORK_TEST_STATE
case "$1" in
	start)
		# Publish sole activation ownership before either cold or warm start.
		: >"$STATE/start-requested"
		grep -Fqx '[device-bird-wifi]' "$BIRD_NM_POLICY_DIR/90-bird-wifi.conf"
		grep -Fqx 'match-device=interface-name:wlan*' "$BIRD_NM_POLICY_DIR/90-bird-wifi.conf"
		grep -Fqx 'wifi.iwd.autoconnect=false' "$BIRD_NM_POLICY_DIR/90-bird-wifi.conf"
		if [ -e "$STATE/recovery-stop" ]; then
			# Recovery owns NetworkManager only. IWD/radio remain untouched.
			[ "$*" = 'start NetworkManager.service' ]
			printf '%s\n' start >>"$STATE/recovery-events"
			[ -e "$STATE/stopped-confirmed" ]
			[ "$MODE" != auto-restart-start-failed ] || exit 1
			: >"$STATE/restarted"
		fi
		exit 0 ;;
	stop)
		case "$MODE" in
			auto-*)
				[ "$*" = 'stop NetworkManager.service' ]
				printf '%s\n' stop >>"$STATE/recovery-events"
				: >"$STATE/recovery-stop"
				[ "$MODE" != auto-restart-stop-failed ] || exit 124
				;;
		esac
		exit 0 ;;
	is-active)
		if [ "$*" = 'is-active NetworkManager.service' ] &&
			[ -e "$STATE/recovery-stop" ] && [ ! -e "$STATE/restarted" ]; then
			printf '%s\n' confirm >>"$STATE/recovery-events"
			case "$MODE" in
				auto-restart-query-running) printf '%s\n' active; exit 0 ;;
				auto-restart-query-unknown) printf '%s\n' unknown; exit 4 ;;
				auto-restart-query-timeout) printf '%s\n' inactive; exit 124 ;;
				auto-restart-query-wrong-status) printf '%s\n' inactive; exit 0 ;;
				auto-restart-query-failed-unit) printf '%s\n' failed ;;
				*) printf '%s\n' inactive ;;
			esac
			: >"$STATE/stopped-confirmed"
			exit 3
		fi
		shift
		STATUS=0
		for UNIT in "$@"; do
			UNIT_STATE=active
			case "$MODE:$UNIT" in
				manager-down:NetworkManager.service) UNIT_STATE=inactive ;;
				sdio-*:*) UNIT_STATE=inactive ;;
				stop-partial:*)
					ATTEMPT=$(cat "$STATE/attempt" 2>/dev/null || printf 0)
					if [ "$ATTEMPT" -ge 2 ]; then UNIT_STATE=inactive; fi
					;;
			esac
			printf '%s\n' "$UNIT_STATE"
			[ "$UNIT_STATE" = active ] || STATUS=3
		done
		exit "$STATUS" ;;
	*) exit 1 ;;
esac
EOF
cat >"$NETWORK_FIXTURE/bin/nmcli" <<'EOF'
#!/bin/sh
set -eu
trap 'exit 143' TERM
MODE=$BIRD_NETWORK_TEST_MODE
STATE=$BIRD_NETWORK_TEST_STATE
[ "$MODE" != hung-nmcli ] || sleep 20
case " $* " in
	*" device set wlan0 autoconnect "*)
		: >"$STATE/forbidden-fence"
		exit 1 ;;
	*" -g GENERAL.STATE device show wlan0 "*)
		case "$MODE" in
			auto-restart-*)
				if [ -e "$STATE/restarted" ] && [ "$MODE" != auto-restart-wifi-pending ]; then
					printf '%s\n' '100 (connected)'
				else
					printf '%s\n' '70 (connecting (getting IP configuration))'
				fi ;;
			auto-inflight)
				[ -e "$STATE/online-observed" ]
				printf '%s\n' '100 (connected)' ;;
			reentry-query-failed|auto-query-failed) exit 1 ;;
			reentry-malformed|auto-malformed) printf '%s\n' '1000 (invalid)' ;;
			reentry-connecting|auto-connecting|explicit-connecting|direct-activation-fail)
				printf '%s\n' '70 (connecting (getting IP configuration))' ;;
			*) printf '%s\n' '100 (connected)' ;;
		esac ;;
	*" connection show "*)
		case "$MODE" in
			auto-profile-query-failed) exit 1 ;;
			auto-no-profile|auto-reload-failed) : ;;
			auto-second)
				printf '%s\n' '11111111-1111-1111-1111-111111111111:wifi:no' \
					'22222222-2222-2222-2222-222222222222:wifi:yes' ;;
			auto-*) printf '%s\n' '11111111-1111-1111-1111-111111111111:wifi:yes' ;;
			*) printf '%s\n' '11111111-1111-1111-1111-111111111111:wifi:no' ;;
		esac ;;
	*" connection reload "*) [ "$MODE" != auto-reload-failed ] || exit 1 ;;
	*" connection up "*)
		: >"$STATE/explicit-activation"
		case " $* " in
			*" connection up uuid 11111111-1111-1111-1111-111111111111 ifname wlan0 "*) : ;;
			*) exit 2 ;;
		esac
		case "$MODE" in
			# NM's automatic scheduling owns every initial and recovery attempt.
			# An explicit replacement reproduced the eef8a811 collision.
			auto-*) : >"$STATE/auto-aborted"; exit 1 ;;
			direct-activation-fail|reentry-*) exit 1 ;;
		esac ;;
	*) : ;;
esac
EOF
cat >"$NETWORK_FIXTURE/bin/nm-online" <<'EOF'
#!/bin/sh
set -eu
MODE=$BIRD_NETWORK_TEST_MODE
STATE=$BIRD_NETWORK_TEST_STATE
[ ! -e "$STATE/auto-aborted" ]
case "$MODE" in
	auto-profile-query-failed|auto-no-profile|auto-reload-failed) [ "$*" = '-q --timeout=10' ] ;;
	auto-*) [ "$*" = '-q --timeout=30' ] ;;
	*) [ "$*" = '-q --timeout=10' ] ;;
esac
case "$MODE" in
	auto-*)
		if [ -e "$STATE/online-observed" ]; then
			[ -e "$STATE/restarted" ]
			printf '%s\n' online >>"$STATE/recovery-events"
		fi ;;
esac
: >"$STATE/online-observed"
case "$MODE" in
	auto-restart-global-ready|auto-restart-wifi-pending) : ;;
	auto-restart-timeout) exit 1 ;;
	auto-restart-*) [ -e "$STATE/restarted" ] || exit 1 ;;
	direct-offline|auto-offline|auto-profile-query-failed|auto-no-profile|auto-reload-failed) exit 1 ;;
	direct-deadline) exit 124 ;;
	direct-online-error) exit 2 ;;
esac
EOF
cat >"$NETWORK_FIXTURE/bin/iwctl" <<'EOF'
#!/bin/sh
printf '%s\n' wlan0
EOF
cat >"$NETWORK_FIXTURE/bin/rfkill" <<'EOF'
#!/bin/sh
set -eu
STATE=$BIRD_NETWORK_TEST_STATE
case "$1" in
	block)
		ATTEMPT=$(cat "$STATE/attempt" 2>/dev/null || printf 0)
		printf '%s\n' $((ATTEMPT + 1)) >"$STATE/attempt"
		;;
	list)
		case "$BIRD_NETWORK_TEST_MODE" in
			sdio-rfkill-failed) exit 1 ;;
			sdio-unblocked) printf '%s\n' 'Soft blocked: no'; exit 0 ;;
			sdio-*) exit 0 ;;
		esac
		ATTEMPT=$(cat "$STATE/attempt" 2>/dev/null || printf 0)
		printf '%s\n' '0: phy0: Wireless LAN'
		if [ "$BIRD_NETWORK_TEST_MODE" = stop-partial ] && \
			[ "$ATTEMPT" -lt 2 ]; then
			printf '%s\n' 'Soft blocked: no'
		else
			printf '%s\n' 'Soft blocked: yes'
		fi
		;;
	unblock) : ;;
	*) exit 1 ;;
esac
EOF
cat >"$NETWORK_FIXTURE/bin/ip" <<'EOF'
#!/bin/sh
printf '%s\n' 'default dev wlan0'
EOF
cat >"$NETWORK_FIXTURE/bin/journalctl" <<'EOF'
#!/bin/sh
printf '%s\n' 'bounded journal fixture'
EOF
chmod 0755 "$NETWORK_FIXTURE/bin"/*

# Older Bash cannot allocate {TURN}. Use the helper's caller-held lock
# contract in that case, with the same real flock as the FD checks above.
CALLER_LOCK=0
EXTGLOB=
bash -c 'exec {fd}>/dev/null' 2>/dev/null || { CALLER_LOCK=1; EXTGLOB='-O extglob'; }
run_network_fixture() (
	NETWORK_CASE_MODE=$1
	NETWORK_CASE_COMMAND=$2
	NETWORK_EXPECTED_STATUS=$3
	NETWORK_CASE=$NETWORK_FIXTURE/$NETWORK_CASE_MODE-$NETWORK_CASE_COMMAND
	mkdir -p "$NETWORK_CASE/state" "$NETWORK_CASE/sys-net"
	printf '%s\n' '1.00 0.00' >"$NETWORK_CASE/uptime"
	case "$NETWORK_CASE_MODE" in
		sdio-*|no-device) ;;
		*) mkdir -p "$NETWORK_CASE/sys-net/wlan0" ;;
	esac
	NETWORK_CASE_STATUS=0
	if [ "$CALLER_LOCK" -eq 1 ]; then
		exec 9>"$NETWORK_CASE/network.lock"
		python3 "$TMP/flock-probe.py" acquire-fd 9
		export BIRD_NETWORK_TURN=held
	fi
	"$TIMEOUT_PROGRAM" 5s env \
		BIRD_NETWORK_TEST_MODE="$NETWORK_CASE_MODE" \
		BIRD_NETWORK_TEST_STATE="$NETWORK_CASE/state" \
		BIRD_NETWORK_FLAG="$NETWORK_CASE/network-request" \
		BIRD_WIFI_WANTED="$NETWORK_CASE/wifi-on" \
		BIRD_NM_TIMESTAMPS="$NETWORK_CASE/timestamps" \
		BIRD_NETWORK_LOG="$NETWORK_CASE/network.log" \
		BIRD_NM_POLICY_DIR="$NETWORK_CASE/nm-conf.d" \
		BIRD_UPTIME_PATH="$NETWORK_CASE/uptime" \
		BIRD_SYS_CLASS_NET="$NETWORK_CASE/sys-net" \
		BIRD_SDIO_BUS="$NETWORK_CASE/sdio" \
		BIRD_TIMEOUT_PROGRAM="$TIMEOUT_PROGRAM" \
		BIRD_SYSTEMCTL_PROGRAM="$NETWORK_FIXTURE/bin/systemctl" \
		BIRD_NMCLI_PROGRAM="$NETWORK_FIXTURE/bin/nmcli" \
		BIRD_NM_ONLINE_PROGRAM="$NETWORK_FIXTURE/bin/nm-online" \
		BIRD_IWCTL_PROGRAM="$NETWORK_FIXTURE/bin/iwctl" \
		BIRD_RFKILL_PROGRAM="$NETWORK_FIXTURE/bin/rfkill" \
		BIRD_IPV6_PATH="$NETWORK_CASE/if_inet6" \
		BIRD_IPV6_STATE="$NETWORK_CASE/initstate" \
		BIRD_MODPROBE_PROGRAM="$NETWORK_FIXTURE/bin/modprobe" \
		BIRD_IP_PROGRAM="$NETWORK_FIXTURE/bin/ip" \
		BIRD_JOURNALCTL_PROGRAM="$NETWORK_FIXTURE/bin/journalctl" \
		BIRD_LS_PROGRAM=/bin/ls BIRD_HEAD_PROGRAM=/usr/bin/head \
		BIRD_USLEEP_PROGRAM=/usr/bin/true \
		bash $EXTGLOB "$NETWORK_SCRIPT" "$NETWORK_CASE_COMMAND" || NETWORK_CASE_STATUS=$?
	[ "$NETWORK_CASE_STATUS" -eq "$NETWORK_EXPECTED_STATUS" ] || {
		printf 'network fixture %s/%s status=%s expected=%s\n' \
			"$NETWORK_CASE_MODE" "$NETWORK_CASE_COMMAND" \
			"$NETWORK_CASE_STATUS" "$NETWORK_EXPECTED_STATUS" >&2
		cat "$NETWORK_CASE/network.log" >&2
		exit 1
	}
)

cat >"$NETWORK_FIXTURE/bin/modprobe" <<'EOF'
#!/bin/sh
[ ! -e "$BIRD_NETWORK_TEST_STATE/start-requested" ] || set -- "$@" too late
[ ! -e "$BIRD_NETWORK_TEST_STATE/slow-card" ] || sleep 1
echo "$*" >>"$BIRD_NETWORK_TEST_STATE/modules"
EOF
chmod 0755 "$NETWORK_FIXTURE/bin/modprobe"
run_network_fixture ready start 0
[ -e "$NETWORK_FIXTURE/ready-start/state/explicit-activation" ]
# IPv6 as a module is loaded before the services look for it, and only if it isn't there.
[ -e "$NETWORK_FIXTURE/ready-start/state/start-requested" ]
[ "$(cat "$NETWORK_FIXTURE/ready-start/state/modules")" = "-q ipv6" ]
rm "$NETWORK_FIXTURE/ready-start/state/modules"
# Each time as a first start: one that finds itself connected already asks for nothing.
again() {
	rm -f "$NETWORK_FIXTURE/ready-start/network-request" "$NETWORK_FIXTURE/ready-start/state/start-requested"
	run_network_fixture ready start 0
	[ -e "$NETWORK_FIXTURE/ready-start/state/start-requested" ]
}
: >"$NETWORK_FIXTURE/ready-start/if_inet6"
again
[ ! -e "$NETWORK_FIXTURE/ready-start/state/modules" ]
printf 'live\n' >"$NETWORK_FIXTURE/ready-start/initstate"
again
[ ! -e "$NETWORK_FIXTURE/ready-start/state/modules" ]
# Its file is there while the rest of it still comes up. Then wait for it.
printf 'coming\n' >"$NETWORK_FIXTURE/ready-start/initstate"
again
[ "$(cat "$NETWORK_FIXTURE/ready-start/state/modules")" = "-q ipv6" ]
# The first module of a start is slow to read. The Wi-Fi page's half second for
# other commands would end it and start the services without IPv6.
mkdir -p "$NETWORK_FIXTURE/ready-start-interactive/state"
: >"$NETWORK_FIXTURE/ready-start-interactive/state/slow-card"
run_network_fixture ready start-interactive 0
[ "$(cat "$NETWORK_FIXTURE/ready-start-interactive/state/modules")" = "-q ipv6" ]
grep -Fxq 'Bird network step=ipv6 status=0' "$NETWORK_FIXTURE/ready-start-interactive/network.log"
rm -rf "$NETWORK_FIXTURE/ready-start-interactive"
# The fixed radio can be present but unbound after a firmware timeout.
# A successful write to drivers_probe alone does not prove registration.
sdio_fixture() {
	SDIO_CASE=$NETWORK_FIXTURE/$1-$2
	SDIO_DEVICE=$SDIO_CASE/sdio/devices/mmc2:0001:1
	mkdir -p "$SDIO_DEVICE" "$SDIO_CASE/sdio/drivers/rtw88_8821cs"
	printf 'sdio:c07v024CdC821\n' >"$SDIO_DEVICE/modalias"
	: >"$SDIO_CASE/sdio/drivers_probe"
	: >"$SDIO_CASE/network-request"
}
sdio_fixture sdio-unbound start
run_network_fixture sdio-unbound start 69
[ "$(cat "$SDIO_CASE/sdio/drivers_probe")" = mmc2:0001:1 ]
grep -Fq 'link=no-radio status=69' "$SDIO_CASE/network.log"
[ ! -e "$SDIO_CASE/state/start-requested" ]
[ -e "$SDIO_CASE/network-request" ]
sdio_fixture sdio-unbound stop
run_network_fixture sdio-unbound stop 0
[ ! -e "$SDIO_CASE/network-request" ]
[ ! -s "$SDIO_CASE/sdio/drivers_probe" ]
for MODE in sdio-wrong sdio-bound sdio-rfkill-failed sdio-unblocked sdio-other-interface; do
	sdio_fixture "$MODE" stop
	case "$MODE" in
		sdio-wrong) printf 'sdio:c07v024CdFFFF\n' >"$SDIO_DEVICE/modalias" ;;
		sdio-bound) ln -s "$SDIO_CASE/missing" "$SDIO_DEVICE/driver" ;;
		sdio-other-interface) mkdir -p "$SDIO_CASE/sys-net/wlan1" ;;
	esac
	run_network_fixture "$MODE" stop 1
	[ -e "$SDIO_CASE/network-request" ]
done
sdio_fixture ready start
run_network_fixture ready start 0
[ ! -s "$SDIO_CASE/sdio/drivers_probe" ]
# Automatic activation may be racing, already ready, or still pending after
# another interface makes nm-online succeed. Never interrupt it with "up".
run_network_fixture auto-inflight start 0
run_network_fixture auto-connected start 0
run_network_fixture auto-second start 0
run_network_fixture auto-connecting start 1
run_network_fixture auto-query-failed start 1
run_network_fixture auto-malformed start 1
run_network_fixture auto-offline start 69
run_network_fixture auto-profile-query-failed start 1
run_network_fixture auto-reload-failed start 1
run_network_fixture auto-no-profile start 69
[ ! -e "$NETWORK_FIXTURE/auto-no-profile-start/state/online-observed" ]
grep -Fq 'link=no-profile status=69' "$NETWORK_FIXTURE/auto-no-profile-start/network.log"
for AUTO_CASE in "$NETWORK_FIXTURE"/auto-*-start; do
	[ ! -e "$AUTO_CASE/state/explicit-activation" ]
done
# Ordinary success and missing/invalid profile metadata must not restart NM.
for AUTO_MODE in auto-inflight auto-connected auto-second auto-profile-query-failed auto-no-profile; do
	[ ! -e "$NETWORK_FIXTURE/$AUTO_MODE-start/state/recovery-events" ]
done
# de2f75bd: an association timeout leaves automatic activation blocked. A
# verified NM-only restart clears that daemon state without racing its scheduler.
for RESTART_MODE in success query-failed-unit global-ready; do
	run_network_fixture "auto-restart-$RESTART_MODE" start 0
done
run_network_fixture auto-restart-timeout start 69
run_network_fixture auto-restart-wifi-pending start 1
for RESTART_MODE in success query-failed-unit global-ready timeout wifi-pending; do
	RESTART_STATE=$NETWORK_FIXTURE/auto-restart-$RESTART_MODE-start/state
	printf '%s\n' stop confirm start online >"$RESTART_STATE/expected-events"
	cmp "$RESTART_STATE/expected-events" "$RESTART_STATE/recovery-events"
	[ "$(grep -c '^start$' "$RESTART_STATE/recovery-events")" -eq 1 ]
done
for RESTART_MODE in query-running query-unknown query-timeout query-wrong-status; do
	run_network_fixture "auto-restart-$RESTART_MODE" start 1
	RESTART_STATE=$NETWORK_FIXTURE/auto-restart-$RESTART_MODE-start/state
	printf '%s\n' stop confirm >"$RESTART_STATE/expected-events"
	cmp "$RESTART_STATE/expected-events" "$RESTART_STATE/recovery-events"
	[ ! -e "$RESTART_STATE/restarted" ]
done
run_network_fixture auto-restart-stop-failed start 1
RESTART_STATE=$NETWORK_FIXTURE/auto-restart-stop-failed-start/state
printf '%s\n' stop >"$RESTART_STATE/expected-events"
cmp "$RESTART_STATE/expected-events" "$RESTART_STATE/recovery-events"
[ ! -e "$RESTART_STATE/restarted" ]
run_network_fixture auto-restart-start-failed start 1
RESTART_STATE=$NETWORK_FIXTURE/auto-restart-start-failed-start/state
printf '%s\n' stop confirm start >"$RESTART_STATE/expected-events"
cmp "$RESTART_STATE/expected-events" "$RESTART_STATE/recovery-events"
[ ! -e "$RESTART_STATE/restarted" ]
for AUTO_CASE in "$NETWORK_FIXTURE"/auto-*-start; do
	[ ! -e "$AUTO_CASE/state/explicit-activation" ]
	[ ! -e "$AUTO_CASE/state/forbidden-fence" ]
done
run_network_fixture explicit-connecting start 1
# Simulate a completed shutdown and a later cold reopen. Both must install
# the same policy before starting NetworkManager, without editing profiles.
rm -rf "$NETWORK_FIXTURE/ready-start/nm-conf.d"
run_network_fixture ready start 0
run_network_fixture ready start 0
mkdir -p "$NETWORK_FIXTURE/policy-unwritable-start"
: >"$NETWORK_FIXTURE/policy-unwritable-start/nm-conf.d"
run_network_fixture policy-unwritable start 1
[ ! -e "$NETWORK_FIXTURE/policy-unwritable-start/state/start-requested" ]
grep -Fq 'failed stage=activation-policy' \
	"$NETWORK_FIXTURE/policy-unwritable-start/network.log"
# Returned boot 99a503e7: explicit activation failed while IWD autoconnect
# succeeded. Global nm-online alone is insufficient: verify wlan0 itself.
run_network_fixture reentry-connected start 0
grep -Fq 'step=nmcli-activation-reconciled device_state=100' \
	"$NETWORK_FIXTURE/reentry-connected-start/network.log"
run_network_fixture reentry-connecting start 1
run_network_fixture reentry-query-failed start 1
run_network_fixture reentry-malformed start 1
run_network_fixture direct-activation-fail start 1
run_network_fixture direct-deadline start 1
run_network_fixture direct-online-error start 1
grep -Fq 'request readiness=degraded mode=start' \
	"$NETWORK_FIXTURE/direct-deadline-start/network.log"
run_network_fixture direct-offline start 69
[ -e "$NETWORK_FIXTURE/direct-offline-start/network-request" ]
grep -Fq 'request readiness=offline mode=start' \
	"$NETWORK_FIXTURE/direct-offline-start/network.log"
# The readiness line is sufficient for launches that can enter the UI.
# A real infrastructure failure still gets the bounded diagnostic set.
for NETWORK_MODE in ready auto-connected auto-no-profile direct-offline; do
	NETWORK_LOG=$NETWORK_FIXTURE/$NETWORK_MODE-start/network.log
	grep -Fq 'Bird network request readiness=' "$NETWORK_LOG"
	if grep -Fq 'Bird network diagnostic probe=' "$NETWORK_LOG"; then
		printf 'unnecessary probes before PortMaster launch: %s\n' "$NETWORK_MODE" >&2
		exit 1
	fi
done
[ "$(grep -c '^Bird network diagnostic probe=' \
	"$NETWORK_FIXTURE/direct-deadline-start/network.log")" -eq 7 ]

STOP_RETRY_CASE=$NETWORK_FIXTURE/stop-partial-stop
mkdir -p "$STOP_RETRY_CASE/state" "$STOP_RETRY_CASE/sys-net/wlan0"
: >"$STOP_RETRY_CASE/network-request"
# Turned off by hand, so a connection does not keep it up.
: >"$STOP_RETRY_CASE/wifi-off"
run_network_fixture stop-partial stop 1
[ -e "$STOP_RETRY_CASE/network-request" ]
grep -Fq 'release unresolved request=retained' "$STOP_RETRY_CASE/network.log"
run_network_fixture stop-partial stop 0
[ ! -e "$STOP_RETRY_CASE/network-request" ]
grep -Fq 'stop confirmation units=1 radio=1' "$STOP_RETRY_CASE/network.log"
grep -Fq 'release ready request=removed' "$STOP_RETRY_CASE/network.log"

# Exercise the active run-content deadline and provider gating, rather than
# relying only on source ordering. A helper ignoring TERM is killed within the
# direct bound, and PortMaster never starts after readiness failure.
NETWORK_BOUND_BODY=$TMP/network-bound-function.sh
python3 - "$RUNNER" "$NETWORK_BOUND_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("run_network_helper() {")
end = source.index("\n}\n\nstart_portmaster_network() {", start) + 2
Path(sys.argv[2]).write_text(source[start:end] + "\n")
PY
sh -n "$NETWORK_BOUND_BODY"
NETWORK_BOUND_CASE=$TMP/network-hard-bound
mkdir -p "$NETWORK_BOUND_CASE"
cat >"$NETWORK_BOUND_CASE/hung-helper" <<'EOF'
#!/bin/sh
trap 'exit 143' TERM
sleep 20
EOF
chmod 0755 "$NETWORK_BOUND_CASE/hung-helper"
cat >"$NETWORK_BOUND_CASE/harness.sh" <<'EOF'
#!/bin/sh
set -eu
. "$1"
TIMEOUT_PROGRAM=$2
NETWORK=$3
NETWORK_DIRECT_BOUND=0.2s
NETWORK_DIRECT_HARD_BOUND=1.2s
NETWORK_STOP_BOUND=2s
NETWORK_STOP_HARD_BOUND=3s
if run_network_helper start; then
	printf '%s\n' 'hung direct helper unexpectedly succeeded' >&2
	exit 1
else
	STATUS=$?
fi
[ "$STATUS" -eq 124 ]
[ "$NETWORK_HELPER_HARD_BOUND" = 1.2s ]
EOF
chmod 0755 "$NETWORK_BOUND_CASE/harness.sh"
"$TIMEOUT_PROGRAM" 3s "$NETWORK_BOUND_CASE/harness.sh" \
	"$NETWORK_BOUND_BODY" "$TIMEOUT_PROGRAM" "$NETWORK_BOUND_CASE/hung-helper"

# The foreground network transaction uses the same inheritance rule. Killing
# its owning shell must not release fd9 while the timeout/helper subtree is
# still changing network state.
NETWORK_FD_CASE=$TMP/network-foreground-fd9
mkdir -p "$NETWORK_FD_CASE"
cat >"$NETWORK_FD_CASE/helper" <<'EOF'
#!/bin/sh
set -eu
: >"$BIRD_TEST_NETWORK_FD_ENTERED"
WAIT=0
while [ ! -e "$BIRD_TEST_NETWORK_FD_RELEASE" ] && [ "$WAIT" -lt 500 ]; do
	WAIT=$((WAIT + 1))
	sleep 0.01
done
[ -e "$BIRD_TEST_NETWORK_FD_RELEASE" ]
EOF
cat >"$NETWORK_FD_CASE/harness.sh" <<'EOF'
#!/bin/sh
set -eu
. "$1"
TIMEOUT_PROGRAM=$2
NETWORK=$3
NETWORK_DIRECT_BOUND=10s
NETWORK_DIRECT_HARD_BOUND=11s
NETWORK_STOP_BOUND=10s
NETWORK_STOP_HARD_BOUND=11s
exec 9>"$4"
flock -x 9
run_network_helper stop
EOF
chmod 0755 "$NETWORK_FD_CASE/helper" "$NETWORK_FD_CASE/harness.sh"
BIRD_TEST_NETWORK_FD_ENTERED=$NETWORK_FD_CASE/entered \
BIRD_TEST_NETWORK_FD_RELEASE=$NETWORK_FD_CASE/release \
	PATH="$TMP/bin:$PATH" "$NETWORK_FD_CASE/harness.sh" \
	"$NETWORK_BOUND_BODY" "$TIMEOUT_PROGRAM" \
	"$NETWORK_FD_CASE/helper" "$NETWORK_FD_CASE/network.lock" &
NETWORK_FD_PARENT=$!
NETWORK_FD_WAIT=0
while [ ! -e "$NETWORK_FD_CASE/entered" ] && [ "$NETWORK_FD_WAIT" -lt 500 ]; do
	NETWORK_FD_WAIT=$((NETWORK_FD_WAIT + 1))
	sleep 0.01
done
[ -e "$NETWORK_FD_CASE/entered" ]
kill -KILL "$NETWORK_FD_PARENT"
wait "$NETWORK_FD_PARENT" 2>/dev/null || :
if python3 "$TMP/flock-probe.py" try-path "$NETWORK_FD_CASE/network.lock"; then
	printf '%s\n' 'killed foreground owner released live helper network lock' >&2
	exit 1
fi
: >"$NETWORK_FD_CASE/release"
NETWORK_FD_WAIT=0
while ! python3 "$TMP/flock-probe.py" try-path \
	"$NETWORK_FD_CASE/network.lock" && [ "$NETWORK_FD_WAIT" -lt 500 ]; do
	NETWORK_FD_WAIT=$((NETWORK_FD_WAIT + 1))
	sleep 0.01
done
[ "$NETWORK_FD_WAIT" -lt 500 ]

# PortMaster opens while Wi-Fi connects: the start returns at once, the child
# holds the lock until the helper is gone, and leaving early ends the helper.
cat >"$NETWORK_FD_CASE/slow-helper" <<'EOF'
#!/bin/sh
trap 'echo ended >>"$BIRD_TEST_CALLS"; exit 143' TERM
echo "$1" >>"$BIRD_TEST_CALLS"
[ ! -e "$BIRD_TEST_CALLS.offline" ] || exit 69
[ -e "$BIRD_TEST_CALLS.slow" ] || exit 0
for _ in $(seq 1 400); do sleep 0.05; done
EOF
chmod 0755 "$NETWORK_FD_CASE/slow-helper"
cat >"$NETWORK_FD_CASE/background.sh" <<'EOF'
#!/bin/bash
set -u
. "$1"
TIMEOUT_PROGRAM=$2 NETWORK=$3 LOCK=$4 PROBE=$5
NETWORK_DIRECT_BOUND=30s NETWORK_DIRECT_HARD_BOUND=31s
NETWORK_RESULT=$LOCK.result
uptime_now() { echo 1.00; }
trap 'echo parent-exit >>"$BIRD_TEST_CALLS"' EXIT
exec 9>"$LOCK"
flock -x 9
start_network_behind_portmaster
[ "$RESOURCE_LOCK_HELD" = 0 ] || exit 1
if [ -e "$BIRD_TEST_CALLS.slow" ]; then
	while ! grep -q start "$BIRD_TEST_CALLS" 2>/dev/null; do sleep 0.02; done
	[ ! -e "$NETWORK_RESULT" ] || exit 2
	! python3 "$PROBE" try-path "$LOCK" || exit 3
	SECONDS=0
	end_network_behind_portmaster
	[ "$SECONDS" -le 3 ] || exit 4
	grep -q ended "$BIRD_TEST_CALLS" || exit 5
	[ "$(cat "$NETWORK_RESULT")" != 0 ] || exit 6
else
	wait "$PORTMASTER_NETWORK_PID"
	cat "$NETWORK_RESULT"
fi
python3 "$PROBE" try-path "$LOCK" || exit 7
EOF
export BIRD_TEST_CALLS=$NETWORK_FD_CASE/calls
run_background() {
	rm -f "$BIRD_TEST_CALLS"*
	[ "$1" = online ] || : >"$BIRD_TEST_CALLS.$1"
	PATH="$TMP/bin:$PATH" bash "$NETWORK_FD_CASE/background.sh" "$NETWORK_BOUND_BODY" \
		"$TIMEOUT_PROGRAM" "$NETWORK_FD_CASE/slow-helper" "$NETWORK_FD_CASE/background.lock" \
		"$TMP/flock-probe.py"
	[ "$(grep -c parent-exit "$BIRD_TEST_CALLS")" -eq 1 ]
}
run_background online | grep -qx 0
run_background offline | grep -qx 69
run_background slow >/dev/null
unset BIRD_TEST_CALLS

# PortMaster's compiled files survive a clean session only.
sed -n '/^PORTMASTER_KEPT_PYCACHE=/,/^prepare_portmaster_battery_cache/p' "$RUNNER" |
	sed '$d' >"$TMP/kept-cache.sh"
(
	BIRD_PORTMASTER_KEPT_PYCACHE=$TMP/kept/pycache
	. "$TMP/kept-cache.sh"
	mkdir -p "$TMP/kept/bin"
	printf '%s\n' '#!/bin/sh' '[ ! -e "$0.fail" ]' >"$TMP/kept/bin/sync"
	chmod 0755 "$TMP/kept/bin/sync"
	PATH=$TMP/kept/bin:$PATH
	open_portmaster_kept_cache
	: >"$PORTMASTER_KEPT_PYCACHE/one.pyc"
	close_portmaster_kept_cache
	wait
	open_portmaster_kept_cache
	[ -e "$PORTMASTER_KEPT_PYCACHE/one.pyc" ]
	[ ! -e "$PORTMASTER_KEPT_PYCACHE/whole" ]
	# Power lost here, or a card that refused the sync: start afresh.
	open_portmaster_kept_cache
	[ -d "$PORTMASTER_KEPT_PYCACHE" ] && [ ! -e "$PORTMASTER_KEPT_PYCACHE/one.pyc" ] || false
	: >"$TMP/kept/bin/sync.fail"
	close_portmaster_kept_cache
	wait
	[ ! -e "$PORTMASTER_KEPT_PYCACHE/whole" ]
)

RUN_SELECTED_BODY=$TMP/run-selected-function.sh
python3 - "$RUNNER" "$RUN_SELECTED_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("find_port_libraries() {")
end = source.index("\n}\n\npublish_runner_state() {", start) + 2
prep = source.index("prepare_port_launch() {")
prep_end = source.index("\n}\n", prep) + 2
checks = source.index("bios_any() {")
checks_end = source.index("\n}\n", source.index("missing_disc_file() {")) + 2
Path(sys.argv[2]).write_text(source[checks:checks_end] + "\n" + source[prep:prep_end] + "\n" + source[start:end] + "\n")
PY
bash -n "$RUN_SELECTED_BODY"
cat >"$TMP/run-selected-network-harness.sh" <<'EOF'
#!/bin/bash
set -eu
. "$1"
MODE=$2
CASE_DIR=$3
TIMEOUT_PROGRAM=$4
PORT_PREP=/usr/bin/true
uptime_now() { printf '%s\n' 1.00; }
unset PORTMASTER_CMDS
start_portmaster_network() {
	PORTMASTER_NETWORK=1
	case "$MODE" in
		direct-fail) return 7 ;;
		deadline) return 124 ;;
		not-owned) PORTMASTER_NETWORK=0; return 69 ;;
	esac
	[ "$1" = background ] || exit 1
}
open_portmaster_kept_cache() { printf '%s\n' open >>"$CASE_DIR/events"; }
close_portmaster_kept_cache() { printf '%s\n' close >>"$CASE_DIR/events"; }
open_portmaster_sooner() { printf '%s\n' sooner >>"$CASE_DIR/events"; }
PORTMASTER_KEPT_PYCACHE=/kept
prepare_portmaster_python_cache() { :; }
prepare_portmaster_battery_cache() { :; }
run_managed() {
	[ "$*" = 'env XCOMPOSEFILE=/dev/null PYTHONPYCACHEPREFIX=/kept PYTHONDONTWRITEBYTECODE= /usr/bin/start_portmaster.sh' ] || exit 1
	printf '%s\n' frontend >>"$CASE_DIR/events"
	return 0
}
: >"$CASE_DIR/events"
SESSION_MODE=portmaster
STATUS=0
prepare_port_launch >"$CASE_DIR/prepare" 2>&1
run_selected >"$CASE_DIR/output" 2>&1 || STATUS=$?
[ -z "${PORTMASTER_CMDS+x}" ]
case "$MODE" in
	direct-fail) [ "$STATUS" = 7 ]; [ ! -s "$CASE_DIR/events" ] ;;
	deadline) [ "$STATUS" = 124 ]; [ ! -s "$CASE_DIR/events" ] ;;
	not-owned) [ "$STATUS" = 69 ]; [ ! -s "$CASE_DIR/events" ] ;;
	online)
		[ "$STATUS:$PORTMASTER_NETWORK" = 0:1 ]
		[ "$(tr '\n' ' ' <"$CASE_DIR/events")" = 'open sooner frontend close ' ] ;;
esac
EOF
chmod 0755 "$TMP/run-selected-network-harness.sh"
for MODE in online direct-fail deadline not-owned; do
	RUN_SELECTED_CASE=$TMP/run-selected-$MODE
	mkdir -p "$RUN_SELECTED_CASE"
	"$TMP/run-selected-network-harness.sh" "$RUN_SELECTED_BODY" \
		"$MODE" "$RUN_SELECTED_CASE" "$TIMEOUT_PROGRAM"
done

# Kind 7 keeps the downloaded PortMaster launcher, its archive and the selected
# ebook immutable. Only a session-specific /run copy is transformed, and the
# transform accepts exactly the audited upstream extraction block and launch
# line. A Bird-owned atomic completion record plus the multi-file completeness
# check safely resumes a partial first unzip.
grep -Fq \
	'KOREADER_ARCHIVE_SHA=be706d106d80063ec7471249011da6ee483ac18b77adb8d61571f272c88d3a57' \
	"$RUNNER"
KOREADER_FUNCTIONS=$TMP/koreader-functions.sh
python3 - "$RUNNER" "$KOREADER_FUNCTIONS" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("remove_koreader_port_script() {")
end = source.index("\n\nrun_selected() {", start)
Path(sys.argv[2]).write_text(source[start:end] + "\n")
PY
bash -n "$KOREADER_FUNCTIONS"
KOREADER_CASE=$TMP/koreader-transform
KOREADER_APP=$KOREADER_CASE/app
KOREADER_SOURCE=$KOREADER_CASE/KOReader.sh
KOREADER_SOURCE_REFERENCE=$KOREADER_CASE/KOReader.reference
KOREADER_ARCHIVE_REFERENCE=$KOREADER_CASE/koreader.reference.zip
KOREADER_SCRIPT=$KOREADER_CASE/run/KOReader-session.sh
KOREADER_TEMP=$KOREADER_SCRIPT.tmp
mkdir -p "$KOREADER_APP/koreader" "$KOREADER_CASE/bin"
cat >"$KOREADER_SOURCE" <<'EOF'
#!/bin/bash
GAMEDIR="$BIRD_TEST_GAMEDIR/"
cd "$GAMEDIR"
ZIPFILE="koreader.zip"
TARGET_DIR="./koreader"

if [ -f "$ZIPFILE" ]; then
    echo "Unzipping $ZIPFILE to $TARGET_DIR..."
    unzip "$ZIPFILE" -d "$TARGET_DIR"
elif [ -f "$GAMEDIR/koreader/luajit" ]; then
    echo "ZIP IS ALREADY EXTRACTED"
    rm $ZIPFILE
else
    echo "File $ZIPFILE does not exist 😢"
fi

cd koreader
LD_PRELOAD=$GAMEDIR/libcrusty.so CRUSTY_BLOCK_INPUT=1 ./luajit reader.lua ../books
EOF
printf '%s\n' archive-must-remain >"$KOREADER_APP/koreader.zip"
cp "$KOREADER_SOURCE" "$KOREADER_SOURCE_REFERENCE"
cp "$KOREADER_APP/koreader.zip" "$KOREADER_ARCHIVE_REFERENCE"
cat >"$KOREADER_CASE/bin/unzip" <<'EOF'
#!/bin/sh
set -eu
[ "$1" = -o ]
[ "$2" = koreader.zip ]
[ "$3" = -d ]
[ "$4" = ./koreader ]
printf '%s\n' "$*" >>"$BIRD_TEST_UNZIP_LOG"
TARGET=$BIRD_TEST_GAMEDIR/koreader
mkdir -p "$TARGET/frontend/apps/reader" "$TARGET/libs"
: >"$TARGET/reader.lua"
: >"$TARGET/frontend/apps/reader/readerui.lua"
: >"$TARGET/libs/libkoreader-cre.so"
: >"$TARGET/libs/libwrap-mupdf.so"
: >"$TARGET/defaults.custom.lua"
cat >"$TARGET/luajit" <<'SCRIPT'
#!/bin/sh
printf '%s\n' "$@" >"$BIRD_TEST_LUA_ARGS"
printf '%s\n' "$BIRD_EBOOK_PATH" >"$BIRD_TEST_LUA_PATH"
SCRIPT
chmod 0755 "$TARGET/luajit"
exit "${BIRD_TEST_UNZIP_STATUS:-0}"
EOF
chmod 0755 "$KOREADER_CASE/bin/unzip"

. "$KOREADER_FUNCTIONS"
KOREADER_PORT_SOURCE=$KOREADER_SOURCE
KOREADER_SHA256_PROGRAM=$(command -v sha256sum)
KOREADER_ARCHIVE_SHA=$(
	"$KOREADER_SHA256_PROGRAM" "$KOREADER_APP/koreader.zip" | awk '{print $1}'
)
KOREADER_EXTRACTION_STATE_DIR=$KOREADER_CASE/extraction-state
KOREADER_PORT_SOURCE_SHA=$(
	"$KOREADER_SHA256_PROGRAM" "$KOREADER_SOURCE" | awk '{print $1}'
)
KOREADER_PORT_SCRIPT=$KOREADER_SCRIPT
KOREADER_PORT_TEMP=$KOREADER_TEMP
prepare_koreader_port_script
[ -f "$KOREADER_SCRIPT" ]
[ ! -e "$KOREADER_TEMP" ]
bash -n "$KOREADER_SCRIPT"
cmp "$KOREADER_SOURCE" "$KOREADER_SOURCE_REFERENCE"
cmp "$KOREADER_APP/koreader.zip" "$KOREADER_ARCHIVE_REFERENCE"
grep -Fq 'unzip -o "$ZIPFILE" -d "$TARGET_DIR" || exit 1' \
	"$KOREADER_SCRIPT"
grep -Fq './luajit reader.lua "$BIRD_EBOOK_PATH"' "$KOREADER_SCRIPT"
grep -Fq "BIRD_KOREADER_ARCHIVE_SHA=\"$KOREADER_ARCHIVE_SHA\"" \
	"$KOREADER_SCRIPT"
if grep -Fq 'rm $ZIPFILE' "$KOREADER_SCRIPT"; then
	printf '%s\n' 'volatile KOReader wrapper still deletes its archive' >&2
	exit 1
fi

KOREADER_EBOOK="$KOREADER_CASE/Book's exact title.epub"
KOREADER_EBOOK_REFERENCE=$KOREADER_CASE/ebook.reference
printf '%s\n' 'selected ebook must remain byte-identical' >"$KOREADER_EBOOK"
cp "$KOREADER_EBOOK" "$KOREADER_EBOOK_REFERENCE"
KOREADER_COMPLETE=$KOREADER_EXTRACTION_STATE_DIR/$KOREADER_ARCHIVE_SHA.complete
KOREADER_COMPLETE_TEMP=$KOREADER_COMPLETE.tmp
for KOREADER_RUN in first complete; do
	PATH="$KOREADER_CASE/bin:$PATH" \
		BIRD_TEST_GAMEDIR="$KOREADER_APP" \
		BIRD_TEST_UNZIP_LOG="$KOREADER_CASE/unzip.log" \
		BIRD_TEST_LUA_ARGS="$KOREADER_CASE/lua.args" \
		BIRD_TEST_LUA_PATH="$KOREADER_CASE/lua.path" \
		BIRD_EBOOK_PATH="$KOREADER_EBOOK" \
		"$KOREADER_SCRIPT" >/dev/null 2>&1
done
[ "$(wc -l <"$KOREADER_CASE/unzip.log" | tr -d ' ')" -eq 1 ]
[ "$(cat "$KOREADER_COMPLETE")" = "$KOREADER_ARCHIVE_SHA" ]
[ ! -e "$KOREADER_COMPLETE_TEMP" ]
[ "$(sed -n '1p' "$KOREADER_CASE/lua.args")" = reader.lua ]
[ "$(sed -n '2p' "$KOREADER_CASE/lua.args")" = "$KOREADER_EBOOK" ]
[ "$(cat "$KOREADER_CASE/lua.path")" = "$KOREADER_EBOOK" ]

# A missing late sentinel models power loss after luajit was written. The next
# invocation must rerun overwrite extraction once and then open the same path.
rm -f "$KOREADER_APP/koreader/reader.lua"
PATH="$KOREADER_CASE/bin:$PATH" \
	BIRD_TEST_GAMEDIR="$KOREADER_APP" \
	BIRD_TEST_UNZIP_LOG="$KOREADER_CASE/unzip.log" \
	BIRD_TEST_LUA_ARGS="$KOREADER_CASE/lua.args" \
	BIRD_TEST_LUA_PATH="$KOREADER_CASE/lua.path" \
	BIRD_EBOOK_PATH="$KOREADER_EBOOK" \
	"$KOREADER_SCRIPT" >/dev/null 2>&1
[ "$(wc -l <"$KOREADER_CASE/unzip.log" | tr -d ' ')" -eq 2 ]
[ "$(cat "$KOREADER_COMPLETE")" = "$KOREADER_ARCHIVE_SHA" ]
cmp "$KOREADER_SOURCE" "$KOREADER_SOURCE_REFERENCE"
cmp "$KOREADER_APP/koreader.zip" "$KOREADER_ARCHIVE_REFERENCE"
cmp "$KOREADER_EBOOK" "$KOREADER_EBOOK_REFERENCE"

# A failed unzip may have written every sentinel. Because it cannot publish
# the atomic completion record, the next invocation must still unzip again.
rm -f "$KOREADER_COMPLETE" "$KOREADER_COMPLETE_TEMP" \
	"$KOREADER_CASE/lua.args" "$KOREADER_CASE/lua.path"
KOREADER_UNZIP_BEFORE=$(wc -l <"$KOREADER_CASE/unzip.log" | tr -d ' ')
if PATH="$KOREADER_CASE/bin:$PATH" \
	BIRD_TEST_GAMEDIR="$KOREADER_APP" \
	BIRD_TEST_UNZIP_LOG="$KOREADER_CASE/unzip.log" \
	BIRD_TEST_UNZIP_STATUS=23 \
	BIRD_TEST_LUA_ARGS="$KOREADER_CASE/lua.args" \
	BIRD_TEST_LUA_PATH="$KOREADER_CASE/lua.path" \
	BIRD_EBOOK_PATH="$KOREADER_EBOOK" \
	"$KOREADER_SCRIPT" >/dev/null 2>&1; then
	printf '%s\n' 'failed KOReader unzip unexpectedly launched the reader' >&2
	exit 1
fi
[ "$(wc -l <"$KOREADER_CASE/unzip.log" | tr -d ' ')" -eq \
	$((KOREADER_UNZIP_BEFORE + 1)) ]
for KOREADER_REQUIRED in luajit reader.lua \
	frontend/apps/reader/readerui.lua libs/libkoreader-cre.so \
	libs/libwrap-mupdf.so defaults.custom.lua; do
	[ -f "$KOREADER_APP/koreader/$KOREADER_REQUIRED" ]
done
[ ! -e "$KOREADER_COMPLETE" ]
[ ! -e "$KOREADER_COMPLETE_TEMP" ]
[ ! -e "$KOREADER_CASE/lua.args" ]
cmp "$KOREADER_SOURCE" "$KOREADER_SOURCE_REFERENCE"
cmp "$KOREADER_APP/koreader.zip" "$KOREADER_ARCHIVE_REFERENCE"
cmp "$KOREADER_EBOOK" "$KOREADER_EBOOK_REFERENCE"

PATH="$KOREADER_CASE/bin:$PATH" \
	BIRD_TEST_GAMEDIR="$KOREADER_APP" \
	BIRD_TEST_UNZIP_LOG="$KOREADER_CASE/unzip.log" \
	BIRD_TEST_LUA_ARGS="$KOREADER_CASE/lua.args" \
	BIRD_TEST_LUA_PATH="$KOREADER_CASE/lua.path" \
	BIRD_EBOOK_PATH="$KOREADER_EBOOK" \
	"$KOREADER_SCRIPT" >/dev/null 2>&1
[ "$(wc -l <"$KOREADER_CASE/unzip.log" | tr -d ' ')" -eq \
	$((KOREADER_UNZIP_BEFORE + 2)) ]
[ "$(cat "$KOREADER_COMPLETE")" = "$KOREADER_ARCHIVE_SHA" ]
[ "$(cat "$KOREADER_CASE/lua.path")" = "$KOREADER_EBOOK" ]
cmp "$KOREADER_SOURCE" "$KOREADER_SOURCE_REFERENCE"
cmp "$KOREADER_APP/koreader.zip" "$KOREADER_ARCHIVE_REFERENCE"
cmp "$KOREADER_EBOOK" "$KOREADER_EBOOK_REFERENCE"

# Extraction also fails before unzip when the archive does not match the
# pinned identity. This deliberately corrupts and restores only the fixture.
rm -f "$KOREADER_COMPLETE"
printf '%s\n' tampered >>"$KOREADER_APP/koreader.zip"
cp "$KOREADER_APP/koreader.zip" "$KOREADER_CASE/koreader.tampered.reference"
KOREADER_UNZIP_BEFORE=$(wc -l <"$KOREADER_CASE/unzip.log" | tr -d ' ')
if PATH="$KOREADER_CASE/bin:$PATH" \
	BIRD_TEST_GAMEDIR="$KOREADER_APP" \
	BIRD_TEST_UNZIP_LOG="$KOREADER_CASE/unzip.log" \
	BIRD_TEST_LUA_ARGS="$KOREADER_CASE/lua.args" \
	BIRD_TEST_LUA_PATH="$KOREADER_CASE/lua.path" \
	BIRD_EBOOK_PATH="$KOREADER_EBOOK" \
	"$KOREADER_SCRIPT" >/dev/null 2>&1; then
	printf '%s\n' 'mismatched KOReader archive unexpectedly accepted' >&2
	exit 1
fi
[ "$(wc -l <"$KOREADER_CASE/unzip.log" | tr -d ' ')" -eq \
	"$KOREADER_UNZIP_BEFORE" ]
[ ! -e "$KOREADER_COMPLETE" ]
cmp "$KOREADER_APP/koreader.zip" \
	"$KOREADER_CASE/koreader.tampered.reference"
cmp "$KOREADER_SOURCE" "$KOREADER_SOURCE_REFERENCE"
cmp "$KOREADER_EBOOK" "$KOREADER_EBOOK_REFERENCE"
cp "$KOREADER_ARCHIVE_REFERENCE" "$KOREADER_APP/koreader.zip"

# Even a one-line upstream structural change refuses publication and removes
# both possible volatile artifacts.
sed 's/^    rm \$ZIPFILE$/    :/' "$KOREADER_SOURCE_REFERENCE" \
	>"$KOREADER_CASE/KOReader.changed.sh"
KOREADER_PORT_SOURCE=$KOREADER_CASE/KOReader.changed.sh
KOREADER_PORT_SOURCE_SHA=$(
	"$KOREADER_SHA256_PROGRAM" "$KOREADER_PORT_SOURCE" | awk '{print $1}'
)
if prepare_koreader_port_script; then
	printf '%s\n' 'changed KOReader source unexpectedly transformed' >&2
	exit 1
fi
[ ! -e "$KOREADER_SCRIPT" ]
[ ! -e "$KOREADER_TEMP" ]
KOREADER_PORT_SOURCE=$KOREADER_SOURCE
KOREADER_PORT_SOURCE_SHA=$(
	"$KOREADER_SHA256_PROGRAM" "$KOREADER_PORT_SOURCE" | awk '{print $1}'
)
prepare_koreader_port_script
remove_koreader_port_script
[ ! -e "$KOREADER_SCRIPT" ]
[ ! -e "$KOREADER_TEMP" ]

# Exercise the exact kind-7 run_selected contract independently of the
# transform. EPUB/PDF paths are restricted to MEDIA/READ, the selected path is
# one environment argument, networking is untouched, and the wrapper is
# removed after both provider success and failure.
cat >"$TMP/run-selected-koreader-harness.sh" <<'EOF'
#!/bin/bash
set -eu
. "$1"
RUN_CONTENT_SOURCE=$1
CASE_DIR=$2
SESSION_MODE=content
KIND=7
HOST_PATH='/storage/media/READ/Book With Space.EPUB'
CONTENT="$CASE_DIR/Book's exact title.epub"
KOREADER_NATIVE=$CASE_DIR/native
KOREADER_PORT_SOURCE=$CASE_DIR/ports/KOReader.sh
KOREADER_PORT_SCRIPT=$CASE_DIR/KOReader-session.sh
KOREADER_PORT_TEMP=$KOREADER_PORT_SCRIPT.tmp
PORT_PREP=$CASE_DIR/port-prep
: >"$CONTENT"
cat >"$PORT_PREP" <<'SCRIPT'
#!/bin/sh
printf '%s\n' port-prep >>"$BIRD_TEST_EVENTS"
exit "${BIRD_TEST_PREP_STATUS:-0}"
SCRIPT
chmod 0755 "$PORT_PREP"
prepare_koreader_port_script() {
	printf '%s\n' wrapper-prepare >>"$CASE_DIR/events"
	: >"$KOREADER_PORT_SCRIPT"
}
remove_koreader_port_script() {
	printf '%s\n' wrapper-remove >>"$CASE_DIR/events"
	rm -f "$KOREADER_PORT_SCRIPT" "$KOREADER_PORT_TEMP"
}
run_managed() {
	printf '%s\n' managed >>"$CASE_DIR/events"
	: >"$CASE_DIR/args"
	for ARG in "$@"; do printf '%s\n' "$ARG" >>"$CASE_DIR/args"; done
	return "${BIRD_TEST_RUN_STATUS:-0}"
}
start_portmaster_network() {
	printf '%s\n' network-called >>"$CASE_DIR/events"
	return 99
}
prepare_portmaster_python_cache() { :; }
prepare_portmaster_battery_cache() { :; }

: >"$CASE_DIR/events"
BIRD_TEST_EVENTS=$CASE_DIR/events run_selected
[ ! -e "$KOREADER_PORT_SCRIPT" ]
[ "$(sed -n '1p' "$CASE_DIR/args")" = env ]
[ "$(sed -n '2p' "$CASE_DIR/args")" = "BIRD_EBOOK_PATH=$CONTENT" ]
[ "$(sed -n '3p' "$CASE_DIR/args")" = /usr/bin/runemu.sh ]
[ "$(sed -n '4p' "$CASE_DIR/args")" = "$KOREADER_PORT_SCRIPT" ]
[ "$(sed -n '5p' "$CASE_DIR/args")" = -Pports ]
[ "$(grep -c '^network-called$' "$CASE_DIR/events" || :)" -eq 0 ]
[ "$(sed -n '1p' "$CASE_DIR/events")" = port-prep ]
[ "$(sed -n '2p' "$CASE_DIR/events")" = wrapper-prepare ]
[ "$(sed -n '3p' "$CASE_DIR/events")" = managed ]
[ "$(sed -n '4p' "$CASE_DIR/events")" = wrapper-remove ]

# Every port that this script starts gets what the Vulkan add-on lends.
SCOPE_CLIENT=$CASE_DIR/scope-client
printf '%s\n' '#!/bin/sh' '[ "$*" = port-libraries ] && printf "%s\n" "LD_LIBRARY_PATH=/a b/lib" VK_DRIVER_FILES=/v.json' >"$SCOPE_CLIENT"
chmod 0755 "$SCOPE_CLIENT"
BIRD_TEST_EVENTS=$CASE_DIR/events run_selected
grep -qx 'LD_LIBRARY_PATH=/a b/lib' "$CASE_DIR/args"
grep -qx VK_DRIVER_FILES=/v.json "$CASE_DIR/args"
KIND=3
PORTS_PREPARED=1
CONTENT="$CASE_DIR/Test Port.sh"
for SCOPE_CLIENT in "$SCOPE_CLIENT" "$CASE_DIR/absent"; do
	run_selected
	[ "$(sed -n '1p' "$CASE_DIR/args")" = env ]
	if [ -x "$SCOPE_CLIENT" ]; then
		[ "$(sed -n '2p' "$CASE_DIR/args")" = 'LD_LIBRARY_PATH=/a b/lib' ]
		[ "$(sed -n '3p' "$CASE_DIR/args")" = VK_DRIVER_FILES=/v.json ]
		sed -i.old '2,3d' "$CASE_DIR/args"
	fi
	[ "$(sed -n '2p' "$CASE_DIR/args")" = /usr/bin/runemu.sh ]
	[ "$(sed -n '3p' "$CASE_DIR/args")" = "$CASE_DIR/ports/Test Port.sh" ]
done
# A new way to start a port has to do the same.
[ "$(grep -c -- '-Pports' "$RUN_CONTENT_SOURCE")" -eq "$(grep -c 'find_port_libraries$' "$RUN_CONTENT_SOURCE")" ]
KIND=7
CONTENT="$CASE_DIR/Book's exact title.epub"

: >"$CASE_DIR/events"
if BIRD_TEST_EVENTS=$CASE_DIR/events BIRD_TEST_RUN_STATUS=7 run_selected; then
	printf '%s\n' 'failed KOReader provider unexpectedly succeeded' >&2
	exit 1
else
	STATUS=$?
fi
[ "$STATUS" -eq 7 ]
[ ! -e "$KOREADER_PORT_SCRIPT" ]
grep -q '^wrapper-remove$' "$CASE_DIR/events"

mkdir -p "$CASE_DIR/ports" "$KOREADER_NATIVE"
ln -s ports "$CASE_DIR/Ports"
touch "$KOREADER_NATIVE/luajit"
chmod 755 "$KOREADER_NATIVE/luajit"
for LEGACY in "$KOREADER_PORT_SOURCE" "$CASE_DIR/ports/koreader"; do
	ln -s missing "$LEGACY"
	: >"$CASE_DIR/events"
	BIRD_TEST_EVENTS=$CASE_DIR/events run_selected
	grep -q '^wrapper-prepare$' "$CASE_DIR/events"
	rm "$LEGACY"
done
for STATUS in 0 19; do
	: >"$CASE_DIR/events"
	RESULT=0
	BIRD_TEST_EVENTS=$CASE_DIR/events BIRD_TEST_RUN_STATUS=$STATUS run_selected || RESULT=$?
	[ "$RESULT" = "$STATUS" ]
	[ "$(cat "$CASE_DIR/events")" = managed ]
	[ "$(sed -n '2p' "$CASE_DIR/args")" = -C ]
	[ "$(sed -n '3p' "$CASE_DIR/args")" = "$KOREADER_NATIVE" ]
	grep -qx 'SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=1' "$CASE_DIR/args"
	grep -qx 'KO_HOME=/storage/.config/koreader' "$CASE_DIR/args"
	[ "$(tail -3 "$CASE_DIR/args")" = "$(printf '%s\n' ./luajit reader.lua "$CONTENT")" ]
done

for INVALID_HOST in \
	'/storage/media/READ/not-a-book.txt' \
	'/storage/media/WATCH/not-a-book.epub'; do
	HOST_PATH=$INVALID_HOST
	: >"$CASE_DIR/events"
	if BIRD_TEST_EVENTS=$CASE_DIR/events run_selected; then
		printf 'invalid KOReader host path accepted: %s\n' "$INVALID_HOST" >&2
		exit 1
	fi
	[ ! -s "$CASE_DIR/events" ]
done
EOF
sed 's|/storage/roms/|$CASE_DIR/|g' \
	"$RUN_SELECTED_BODY" >"$TMP/reader-function.sh"
chmod 0755 "$TMP/run-selected-koreader-harness.sh"
RUN_SELECTED_KOREADER_CASE=$TMP/run-selected-koreader
mkdir -p "$RUN_SELECTED_KOREADER_CASE"
"$TMP/run-selected-koreader-harness.sh" "$TMP/reader-function.sh" \
	"$RUN_SELECTED_KOREADER_CASE"

# Foreground signal/exit cleanup removes a prepared wrapper after the managed
# scope is gone. The embedded guard test above covers the SIGKILL edge.
KOREADER_CLEANUP_BODY=$TMP/koreader-cleanup-function.sh
python3 - "$RUNNER" "$KOREADER_CLEANUP_BODY" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("cleanup_runtime() {")
end = source.index("\n\ncleanup_on_exit() {", start)
Path(sys.argv[2]).write_text(source[start:end] + "\n")
PY
bash -n "$KOREADER_CLEANUP_BODY"
cat >"$TMP/koreader-cleanup-harness.sh" <<'EOF'
#!/bin/bash
set -eu
. "$1"
. "$2"
CASE_DIR=$3
CLEANUP_STATE=not-started
SESSION_MODE=content
GUARD_STARTED=1
PORTMASTER_NETWORK=0
SCOPE_RUNNER_PID=
SCOPE_RUNNER_START_TICKS=
KOREADER_PORT_SCRIPT=$CASE_DIR/KOReader-cleanup.sh
KOREADER_PORT_TEMP=$KOREADER_PORT_SCRIPT.tmp
: >"$KOREADER_PORT_SCRIPT"
: >"$KOREADER_PORT_TEMP"
terminate_scope_until_gone() { :; }
release_owned_resources_until_done() { :; }
cleanup_runtime
[ "$CLEANUP_STATE" = succeeded ]
[ ! -e "$KOREADER_PORT_SCRIPT" ]
[ ! -e "$KOREADER_PORT_TEMP" ]
EOF
chmod 0755 "$TMP/koreader-cleanup-harness.sh"
KOREADER_CLEANUP_CASE=$TMP/koreader-cleanup
mkdir -p "$KOREADER_CLEANUP_CASE"
"$TMP/koreader-cleanup-harness.sh" "$KOREADER_FUNCTIONS" \
	"$KOREADER_CLEANUP_BODY" "$KOREADER_CLEANUP_CASE"

grep -Fq '8>&- 9>&- </dev/null >/dev/null 2>&1' "$RUNNER"
grep -Fq -- '--property=LoadState --all "$UNIT" 8>&- 9>&- 2>/dev/null' "$EXIT_HELPER"
python3 - "$RUNNER" <<'PY'
from pathlib import Path
import sys

lines = Path(sys.argv[1]).read_text().splitlines()
for index, line in enumerate(lines):
    if line.strip() != "SCOPE_RUNNER_PID=":
        continue
    assert index + 1 < len(lines)
    assert lines[index + 1].strip() == "SCOPE_RUNNER_START_TICKS="
PY
if grep -Fq 'systemctl start --wait "$SCOPE_UNIT"' "$RUNNER"; then
	printf '%s\n' 'scope still joins the completed start job' >&2
	exit 1
fi

# A child surviving for twenty seconds causes at most 106 backed-off manager
# observations, rather than a CPU-tight loop around an already-complete job.
POLL_COUNT=$(BIRD_TEST_SCOPE_POLL_STEPS=200 "$RUNNER" | awk '
	{ total += $1; count += 1 }
	total >= 20000000 { print count; exit }
')
[ -n "$POLL_COUNT" ] && [ "$POLL_COUNT" -le 106 ] || {
	printf 'scope poll wake bound exceeded: %s\n' "${POLL_COUNT:-none}" >&2
	exit 1
}

BIRD_TEST_VALIDATE_HOST_PATH=1 \
	BIRD_TEST_HOST_PATH='/storage/roms/SNES/game.sfc' "$RUNNER"
if BIRD_TEST_VALIDATE_HOST_PATH=1 \
	BIRD_TEST_HOST_PATH='/storage/roms/../secret' "$RUNNER"; then
	printf '%s\n' 'traversal path unexpectedly accepted' >&2
	exit 1
fi
if BIRD_TEST_VALIDATE_HOST_PATH=1 \
	BIRD_TEST_HOST_PATH="$(printf '/storage/roms/bad\rname')" "$RUNNER"; then
	printf '%s\n' 'control-delimited path unexpectedly accepted' >&2
	exit 1
fi
LONG_PATH=/storage/roms/$(awk 'BEGIN { for (i = 0; i < 4082; i++) printf "x" }')
if BIRD_TEST_VALIDATE_HOST_PATH=1 BIRD_TEST_HOST_PATH="$LONG_PATH" "$RUNNER"; then
	printf '%s\n' 'overlong path unexpectedly accepted' >&2
	exit 1
fi
if BIRD_TEST_VALIDATE_HOST_PATH=1 BIRD_TEST_EXTRA_LINE=1 \
	BIRD_TEST_HOST_PATH='/storage/roms/SNES/game.sfc' "$RUNNER"; then
	printf '%s\n' 'newline-extended request unexpectedly accepted' >&2
	exit 1
fi

[ "$(BIRD_TEST_SESSION_MODE=1 BIRD_TEST_SESSION_REQUEST=--rocknix \
	"$RUNNER")" = content ]
[ "$(BIRD_TEST_SESSION_MODE=1 BIRD_TEST_SESSION_REQUEST=--portmaster \
	"$RUNNER")" = portmaster ]
[ "$(BIRD_TEST_SESSION_MODE=1 \
	BIRD_TEST_SESSION_REQUEST=/run/bird/bird-launch-request "$RUNNER")" = \
	content ]

# Direct PortMaster must prepare its provider and resolve network ownership
# before entering its managed foreground scope.
python3 - "$RUNNER" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
cache_start = source.index('prepare_portmaster_python_cache() {')
cache_end = source.index('\n}\n', cache_start) + 2
cache_helper = source[cache_start:cache_end]
assert 'PORTMASTER_PYCACHE=/run/bird/portmaster-pycache' in cache_helper
assert 'export PYTHONPYCACHEPREFIX="$PORTMASTER_PYCACHE"' in cache_helper
assert 'export PYTHONDONTWRITEBYTECODE=1' in cache_helper
assert source.count('prepare_portmaster_python_cache || return 1') == 3
battery_start = source.index('prepare_portmaster_battery_cache() {')
battery_end = source.index('\n}\n', battery_start) + 2
battery_helper = source[battery_start:battery_end]
assert 'BIRD_PORTMASTER_POWER_LOG' in battery_helper
assert 'BIRD_PORTMASTER_BATTERY_CACHE' in battery_helper
assert 'capacity=([0-9]{1,3})' in battery_helper
assert 'PORTMASTER_BATTERY_CACHE}.bird-new.$$' in battery_helper
port_start = source.index('prepare_port_launch() {')
port_end = source.index('\n\tcase "$KIND" in', port_start)
port_branch = source[port_start:port_end]
prepare = port_branch.index('"$PORT_PREP"')
cache_call = port_branch.index('prepare_portmaster_python_cache || return 1')
battery_call = port_branch.index('prepare_portmaster_battery_cache || {')
direct_network = port_branch.index('start_portmaster_network background')
readiness_gate = port_branch.index('[ "$PORTMASTER_NETWORK_STATUS" -eq 0 ] ||')
portmaster = port_branch.index('/usr/bin/start_portmaster.sh')
wait = port_branch.index('wait_sway_ready', port_branch.index('prepare_port_launch ||'))
assert cache_call < prepare < wait < battery_call < direct_network < readiness_gate < portmaster
PY

# The provider handoff chooses the newest valid power-owner sample, publishes
# one exact regular tmpfs file, and fails closed on path substitution.
PORTMASTER_BATTERY_FUNCTION=$TMP/portmaster-battery-function.sh
python3 - "$RUNNER" "$PORTMASTER_BATTERY_FUNCTION" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index('prepare_portmaster_battery_cache() {')
end = source.index('\n}\n', start) + 2
Path(sys.argv[2]).write_text(source[start:end] + '\n')
PY
bash -n "$PORTMASTER_BATTERY_FUNCTION"
PORTMASTER_BATTERY_CASE=$TMP/portmaster-battery
mkdir -p "$PORTMASTER_BATTERY_CASE"
cat >"$PORTMASTER_BATTERY_CASE/power.log" <<'EOF'
initial status=discharging capacity=51 low=no
event status=external-power capacity=unavailable low=no
event status=discharging capacity=49 low=no
EOF
(
	set -eu
	. "$PORTMASTER_BATTERY_FUNCTION"
	BIRD_PORTMASTER_POWER_LOG=$PORTMASTER_BATTERY_CASE/power.log
	BIRD_PORTMASTER_BATTERY_CACHE=$PORTMASTER_BATTERY_CASE/battery.percent
	export BIRD_PORTMASTER_POWER_LOG BIRD_PORTMASTER_BATTERY_CACHE
	prepare_portmaster_battery_cache
)
[ "$(cat "$PORTMASTER_BATTERY_CASE/battery.percent")" = 49 ]
[ "$(stat -c '%a' "$PORTMASTER_BATTERY_CASE/battery.percent" 2>/dev/null || stat -f '%Lp' "$PORTMASTER_BATTERY_CASE/battery.percent")" = 644 ]
ln -s "$PORTMASTER_BATTERY_CASE/elsewhere" \
	"$PORTMASTER_BATTERY_CASE/battery-link"
if BIRD_PORTMASTER_POWER_LOG=$PORTMASTER_BATTERY_CASE/power.log \
	BIRD_PORTMASTER_BATTERY_CACHE=$PORTMASTER_BATTERY_CASE/battery-link \
	bash -c '. "$1"; prepare_portmaster_battery_cache' _ \
	"$PORTMASTER_BATTERY_FUNCTION"; then
	printf '%s\n' 'PortMaster battery cache accepted a symlink target' >&2
	exit 1
fi
printf '%s\n' 'capacity=unavailable' >"$PORTMASTER_BATTERY_CASE/power.log"
printf '%s\n' 47 >"$PORTMASTER_BATTERY_CASE/existing.percent"
BIRD_PORTMASTER_POWER_LOG=$PORTMASTER_BATTERY_CASE/power.log \
	BIRD_PORTMASTER_BATTERY_CACHE=$PORTMASTER_BATTERY_CASE/existing.percent \
	bash -c '. "$1"; prepare_portmaster_battery_cache' _ \
	"$PORTMASTER_BATTERY_FUNCTION" >/dev/null
[ "$(cat "$PORTMASTER_BATTERY_CASE/existing.percent")" = 47 ]

REQUEST_CASE=$TMP/request-record
printf '1\nsnes9x\nGame\n/storage/roms/SNES/game.sfc\n' >"$REQUEST_CASE"
BIRD_TEST_PARSE_LAUNCH_REQUEST=1 \
	BIRD_TEST_REQUEST_PATH="$REQUEST_CASE" "$RUNNER"
printf '1\nsnes9x\nGame\n/storage/roms/SNES/game.sfc\nfifth' \
	>"$REQUEST_CASE"
if BIRD_TEST_PARSE_LAUNCH_REQUEST=1 \
	BIRD_TEST_REQUEST_PATH="$REQUEST_CASE" "$RUNNER"; then
	printf '%s\n' 'unterminated fifth request line unexpectedly accepted' >&2
	exit 1
fi
printf '1\nsnes9x\nGame\n/storage/roms/SNES/game.sfc' >"$REQUEST_CASE"
if BIRD_TEST_PARSE_LAUNCH_REQUEST=1 \
	BIRD_TEST_REQUEST_PATH="$REQUEST_CASE" "$RUNNER"; then
	printf '%s\n' 'unterminated required request line unexpectedly accepted' >&2
	exit 1
fi

# Combined observations preserve invocation identity, including a replacement
# between activity observation and the immediate pre-signal identity check.
SNAPSHOT_FUNCTIONS=$TMP/scope-snapshot-functions.sh
python3 - "$RUNNER" "$SNAPSHOT_FUNCTIONS" <<'PY'
from pathlib import Path
import sys
source = Path(sys.argv[1]).read_text()
start = source.index('scope_query_property() {')
end = source.index('\nwrite_scope_metadata() {', start)
signal_start = source.index('signal_scope() {')
signal_end = source.index('\nwait_scope_inactive_bounded() {', signal_start)
Path(sys.argv[2]).write_text(source[start:end] + '\n' + source[signal_start:signal_end])
PY
cat >"$TMP/scope-snapshot-test.sh" <<'EOF_TEST'
#!/bin/sh
set -eu
. "$1"
EVENTS=$2
INVOCATION=123456789abcdef0123456789abcdef0
REPLACEMENT=abcdef0123456789abcdef0123456789
SCOPE_UNIT=bird-test.scope
SCOPE_INVOCATION=$INVOCATION
SNAPSHOT_MODE=normal
LIVE_ID=$INVOCATION
LIVE_ACTIVE=active
LIVE_LOAD=loaded
SINGLE_MODE=normal
LIST_MODE=fail
write_scope_metadata() { printf '%s\n' metadata >>"$EVENTS"; }
systemctl() {
    printf '%s\n' "$*" >>"$EVENTS"
    case "$*" in
        'show --property=InvocationID --property=ActiveState --property=LoadState --all '* )
            case "$SNAPSHOT_MODE" in
                error) return 1 ;;
                duplicate) printf 'InvocationID=%s\n' "$LIVE_ID" ;;
                missing) printf 'InvocationID=%s\nActiveState=%s\n' "$LIVE_ID" "$LIVE_ACTIVE"; return ;;
                extra) printf '%s\n' 'Unexpected=field' ;;
            esac
            # Different order from the command must be accepted.
            printf 'LoadState=%s\nActiveState=%s\nInvocationID=%s\n' \
                "$LIVE_LOAD" "$LIVE_ACTIVE" "$LIVE_ID"
            ;;
        'show --property=InvocationID --value '*)
            [ "$SINGLE_MODE" != error ] || return 1
            printf '%s\n' "$LIVE_ID" ;;
        'show --property=ActiveState --value '*)
            [ "$SINGLE_MODE" != error ] || return 1
            printf '%s\n' "$LIVE_ACTIVE" ;;
        'show --property=LoadState --value '*)
            [ "$SINGLE_MODE" != error ] || return 1
            printf '%s\n' "$LIVE_LOAD" ;;
        'list-units '*) [ "$LIST_MODE" = absent ] ;;
        'kill '*) printf '%s\n' SIGNAL_SENT >>"$EVENTS" ;;
        *) return 1 ;;
    esac
}
observe() {
    EXPECTED_STATUS=$1
    EXPECTED_QUERIES=$2
    : >"$EVENTS"
    if scope_activity_status; then STATUS=0; else STATUS=$?; fi
    [ "$STATUS" -eq "$EXPECTED_STATUS" ] || {
        printf 'snapshot mode=%s returned %s, expected %s\n' "$SNAPSHOT_MODE" "$STATUS" "$EXPECTED_STATUS" >&2
        exit 1
    }
    [ "$(grep -c '^show ' "$EVENTS")" -eq "$EXPECTED_QUERIES" ]
}
for LIVE_ACTIVE in active activating deactivating reloading; do observe 0 1; done
LIVE_ACTIVE=inactive; observe 1 1
LIVE_ACTIVE=failed; observe 2 1
LIVE_ACTIVE=unknown; observe 2 1
LIVE_ACTIVE=active
LIVE_ID=$REPLACEMENT; observe 1 1
LIVE_ID=; LIVE_LOAD=not-found; observe 1 1
LIVE_ID=$INVOCATION; LIVE_LOAD=loaded
for SNAPSHOT_MODE in duplicate missing extra; do observe 2 1; done
SNAPSHOT_MODE=error; observe 2 2
LIVE_LOAD=not-found; observe 1 2
LIVE_LOAD=loaded
SNAPSHOT_MODE=normal
LIVE_ID=00000000000000000000000000000000; observe 2 1
LIVE_ID=invalid; observe 2 1
LIVE_ID=1234; observe 2 1
LIVE_ID=; observe 2 1
LIVE_ID=$INVOCATION
SNAPSHOT_MODE=error; SINGLE_MODE=error; observe 2 2
[ "$(wc -l <"$EVENTS")" -eq 3 ]
# Execute the unchanged legacy observation body for the same failed manager.
# Both paths may use only three bounded requests, including exact list fallback.
scope_activity_snapshot() { return 3; }
observe 2 2
[ "$(wc -l <"$EVENTS")" -eq 3 ]
LIST_MODE=absent; observe 1 2
. "$1"
observe 1 2
[ "$(wc -l <"$EVENTS")" -eq 3 ]
LIST_MODE=fail
SNAPSHOT_MODE=normal; SINGLE_MODE=normal
# Initial registration must still adopt identity and publish its metadata.
SCOPE_INVOCATION=; observe 0 2
grep -q '^metadata$' "$EVENTS"
[ "$SCOPE_INVOCATION" = "$INVOCATION" ]
# Fast-path observation must not authorize a later signal to a replaced unit.
observe 0 1
LIVE_ID=$REPLACEMENT
if signal_scope TERM; then STATUS=0; else STATUS=$?; fi
[ "$STATUS" -eq 1 ]
! grep -q '^SIGNAL_SENT$' "$EVENTS"
printf '%s\n' 'scope activity snapshot: healthy observations 2 -> 1 manager command; identity/error cases PASS'
EOF_TEST
sh "$TMP/scope-snapshot-test.sh" "$SNAPSHOT_FUNCTIONS" "$TMP/scope-snapshot-events"

# A source client must supply both the invocation and the exact cgroup.
# Exercise the real shell boundary without getting a live system bus.
cat >"$TMP/source-scope" <<'EOF'
#!/bin/bash
case "$1" in
    launch)
        printf 'ready\n' >&3
        IFS= read -r -n 1 -t 2 gate <&4 && [ "$gate" = G ] || exit 125
        [ -f "$EVENTS.lease" ] || exit 9
        printf '%s\n' "$REPLY" >&3
        IFS= read -r -n 1 -t 2 gate <&4 && [ "$gate" = A ] || exit 125
        [ -f "$EVENTS.active" ] || exit 10
        printf 'exec\n' >>"$EVENTS"
        exit 41 ;;
    active|wait)
        [ "$3" = "$INVOCATION" ] || exit 2
        printf '%s\n' "$1" >>"$EVENTS" ;;
    *) exit 2 ;;
esac
exit "$CLIENT_RC"
EOF
chmod +x "$TMP/source-scope"
sed -n '/^scope_metadata_matches() {/,/^}/p; /^remove_scope_metadata() {/,/^}/p' \
    "$RUNNER" >"$TMP/retire-scope"
bash -eu - "$RECONCILE_BODY" "$SNAPSHOT_FUNCTIONS" "$TMP/source-scope" "$TMP/source-events" "$TMP/retire-scope" <<'EOF'
. "$1"
. "$2"
SCOPE_CLIENT=$3
export EVENTS=$4
export INVOCATION=abcdef0123456789abcdef0123456789 CLIENT_RC=0
SCOPE_START_GATE=$EVENTS.gate
SCOPE_START_READY=$EVENTS.ready
SCOPE_START_CANCEL=$EVENTS.cancel
SCOPE_INVOCATION=
SCOPE_UNIT=bird-content-01234567-23-456.scope
GROUP_PATH=/system.slice/$SCOPE_UNIT
export REPLY="$INVOCATION $GROUP_PATH"
scope_query_property() {
    echo 'A gated launch must not authorize exec by reusable name' >&2
    exit 1
}
process_start_ticks() { echo 456; }
process_identity_alive() { kill -0 "$1" 2>/dev/null; }
publish_runner_state() { [ "${LEASE_FAIL:-0}" = 0 ] && : >"$EVENTS.lease"; }
write_scope_metadata() {
    [ "$1" = active ] || exit 1
    printf '%s %s\n' "$SCOPE_INVOCATION" "${2:-fallback}" >>"$EVENTS"
    if [ "$FAILURES" -gt 0 ]; then FAILURES=$((FAILURES - 1)); return 1; fi
    : >"$EVENTS.active"
}
usleep() { :; }
FAILURES=1
start_scope_runner provider
wait_for_scope_registration
if wait "$SCOPE_RUNNER_PID"; then exit 1; else [ "$?" -eq 41 ]; fi
[ "$SCOPE_INVOCATION" = "$INVOCATION" ]
[ "$(grep -cFx "$REPLY" "$EVENTS")" = 2 ]
grep -qx exec "$EVENTS"
rm -f "$EVENTS.active" "$EVENTS.lease"
LEASE_FAIL=1
if start_scope_runner provider; then exit 1; fi
LEASE_FAIL=0
FAILURES=100
if start_scope_runner provider; then exit 1; fi
! grep -q fallback "$EVENTS"
for CLIENT_RC in 0 1 2 127; do
    if scope_activity_status wait; then rc=0; else rc=$?; fi
    case "$CLIENT_RC" in 0|1) [ "$rc" = "$CLIENT_RC" ] ;; *) [ "$rc" = 2 ] ;; esac
done
[ "$(grep -cx wait "$EVENTS")" = 4 ]
CLIENT_RC=0
for REPLY in "" "00000000000000000000000000000000 $GROUP_PATH" "bad $GROUP_PATH" \
    "$INVOCATION" "$INVOCATION $GROUP_PATH extra" "$INVOCATION /system.slice/other.scope"; do
    SCOPE_INVOCATION=
    if start_scope_runner provider; then exit 1; fi
    [ -z "$SCOPE_INVOCATION" ]
done
[ ! -e "$EVENTS.active" ] && [ "$(grep -cx exec "$EVENTS")" = 1 ]
# A rejected name has no children to join. Retire only our pending
# token, without querying or signalling an existing same-name scope.
. "$5"
[ "$SCOPE_START_FAILURE" = unlaunched ]
SESSION_LOCK_HELD=1
SESSION_TOKEN=01234567-23-1
SESSION_RECORD=$EVENTS.record
SESSION_PID=$EVENTS.global
printf 'session_token=%s\nunit=%s\ninvocation_id=pending\n' "$SESSION_TOKEN" "$SCOPE_UNIT" >"$SESSION_RECORD"
printf 'session_token=other\nunit=%s\ninvocation_id=%s\n' "$SCOPE_UNIT" "$INVOCATION" >"$SESSION_PID"
remove_scope_metadata "$SCOPE_START_FAILURE"
[ ! -e "$SESSION_RECORD" ] && grep -qx 'session_token=other' "$SESSION_PID"
EOF

# RetroArch sessions drive KMS directly; every other provider, an opt-out
# flag, or a compositor still owned by another session keeps the Sway path.
# The Sway path overlaps service preparation between request and readiness.
DISPLAY_FUNCTIONS=$TMP/display-path-functions.sh
python3 - "$RUNNER" "$DISPLAY_FUNCTIONS" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("select_display_path() {")
end = source.index("\nstop_sway() {", start)
tuple_start = source.index("rocknix_tuple() {")
tuple_end = source.index("\n}\n", tuple_start) + 3
stat_start = source.index("load_runner_start_ticks() {")
stat_end = source.index("\n}\n", stat_start) + 3
choice_start = source.index("other_cores() {")
choice_end = source.index("\n}\n", source.index("chosen_core() {")) + 3
Path(sys.argv[2]).write_text(
    source[start:end] + "\n" + source[tuple_start:tuple_end] + source[stat_start:stat_end]
    + source[choice_start:choice_end])
PY
bash -n "$DISPLAY_FUNCTIONS"
cat >"$TMP/display-path-test.sh" <<'EOF_TEST'
#!/bin/bash
set -eu
STREAM_STATUS=$4
. "$1"
CASE_DIR=$2
. "$3"
EVENTS=$CASE_DIR/events
mkdir -p "$CASE_DIR"
# The exact runner identity goes to the detached crash guard. A process
# name can contain spaces and closing parentheses. Keep field 22 intact.
printf '%s\n' '42 (a) b) S 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 123456 23' >"$CASE_DIR/stat"
load_runner_start_ticks "$CASE_DIR/stat"
[ "$RUNNER_START_TICKS" = 123456 ]
printf '%s\n' '42 (runner) S 4' >"$CASE_DIR/stat"
if load_runner_start_ticks "$CASE_DIR/stat"; then exit 1; fi
RETROARCH_SWAY_FLAG=$CASE_DIR/retroarch-sway
SWAY_SOCKET=$CASE_DIR/sway.sock
SWAY_OWNER=$CASE_DIR/sway.owner
RETROARCH_CONFIG=$CASE_DIR/retroarch.cfg
OSD_TARGET=$CASE_DIR/osd-target
KIOSK_PROGRAM=$CASE_DIR/bird-kiosk
KIOSK_READY=$CASE_DIR/kiosk-ready
KIOSK_UNIT=bird-kiosk.service
COMPOSITOR_SWAY_FLAG=$CASE_DIR/compositor-sway
printf '%s\n' '#!/bin/sh' >"$KIOSK_PROGRAM"
chmod 0755 "$KIOSK_PROGRAM"
printf '%s\n' 'video_driver = "glcore"' 'network_cmd_enable = "false"' \
	>"$RETROARCH_CONFIG"
content_stage() { printf 'stage-%s\n' "$1" >>"$EVENTS"; }
start_sway_request() { printf '%s\n' sway-request >>"$EVENTS"; }
wait_sway_ready() { printf '%s\n' sway-wait >>"$EVENTS"; }
ensure_content_services() { printf '%s\n' services >>"$EVENTS"; }

expect_path() {
	EXPECTED=$1
	SESSION_MODE=$2
	KIND=$3
	HOST_PATH=$4
	select_display_path
	case "$DISPLAY_PATH:$COMPOSITOR_UNIT" in
		kms:*|kiosk:bird-kiosk.service|sway:sway.service) ;;
		*) printf 'unit %s does not match path %s\n' \
			"$COMPOSITOR_UNIT" "$DISPLAY_PATH" >&2; exit 1 ;;
	esac
	if [ "$DISPLAY_PATH" != "$EXPECTED" ]; then
		printf 'display path %s for %s %s %s, expected %s\n' \
			"$DISPLAY_PATH" "$SESSION_MODE" "$KIND" "$HOST_PATH" \
			"$EXPECTED" >&2
		exit 1
	fi
}

# The player's own core for a game or a system, only one the folder offers,
# installed, and with saves kept per core.
BIRD_RETROARCH_ROOT=$CASE_DIR/card
mkdir -p "$BIRD_RETROARCH_ROOT/storage/bird-data/Bird/state" "$BIRD_RETROARCH_ROOT/usr/lib/libretro"
CHOICES=$BIRD_RETROARCH_ROOT/storage/bird-data/Bird/state/play-choices
printf 'x\n' >"$BIRD_RETROARCH_ROOT/usr/lib/libretro/mgba_libretro.so"
expect_core() {
	GOT=$(chosen_core "/storage/roms/$2" "$3")
	[ "$GOT" = "$1" ] || { printf 'core %s for %s, expected %s\n' "$GOT" "$2" "$1" >&2; exit 1; }
}
printf 'system:GB\tmgba\t-\n/storage/roms/GB/Own Way.gb\tgambatte\t-\n/storage/roms/GB/Faster.gb\t-\tperformance' >"$CHOICES"
expect_core gambatte 'GB/a.gb' gambatte # saves are not kept per core yet
: >"$BIRD_RETROARCH_ROOT/storage/bird-data/Bird/state/save-profile"
expect_core mgba 'GB/a.gb' gambatte
BIRD_NETPLAY_DIR=$CASE_DIR/netplay
mkdir -p "$BIRD_NETPLAY_DIR"
: >"$BIRD_NETPLAY_DIR/args"
expect_core gambatte 'GB/a.gb' gambatte # two handhelds use the same core
rm -r "$BIRD_NETPLAY_DIR"
unset BIRD_NETPLAY_DIR
expect_core mgba 'GB/Faster.gb' gambatte
expect_core gambatte 'GB/Own Way.gb' gambatte
expect_core snes9x 'SNES/a.sfc' snes9x
printf 'system:GB\tsnes9x\t-\nsystem:MD\tpicodrive\t-\n' >"$CHOICES"
expect_core gambatte 'GB/a.gb' gambatte # not one the folder offers
expect_core genesis_plus_gx 'MD/a.md' genesis_plus_gx # not on the card
rm -r "$BIRD_RETROARCH_ROOT"
unset BIRD_RETROARCH_ROOT
expect_path kms content 1 /storage/roms/SNES/game.sfc
expect_path kms content 2 /storage/roms/DREAMCAST/game.chd
expect_path kms content 5 /storage/roms/GBA/game.gba
# Everything else that needs a display server gets the kiosk compositor.
expect_path kiosk content 1 /storage/roms/PSP/game.iso
expect_path kiosk content 1 /storage/roms/NDS/game.nds
expect_path kiosk content 1 /storage/roms/OPENBOR/game.pak
expect_path kiosk content 1 /storage/roms/UNKNOWN/game.bin
expect_path kiosk content 3 /storage/roms/ports/Game.sh
expect_path kiosk content 6 /storage/media/VIDEO/clip.mp4
expect_path kiosk portmaster '' ''
# The RetroArch fallback selects Sway even with the kiosk installed.
: >"$RETROARCH_SWAY_FLAG"
expect_path sway content 1 /storage/roms/SNES/game.sfc
expect_path kiosk content 1 /storage/roms/PSP/game.iso
: >"$COMPOSITOR_SWAY_FLAG"
expect_path sway content 1 /storage/roms/SNES/game.sfc
expect_path sway content 1 /storage/roms/PSP/game.iso
rm -f "$RETROARCH_SWAY_FLAG"
expect_path kms content 1 /storage/roms/SNES/game.sfc
rm -f "$COMPOSITOR_SWAY_FLAG"
chmod 0644 "$KIOSK_PROGRAM"
expect_path sway content 1 /storage/roms/PSP/game.iso
chmod 0755 "$KIOSK_PROGRAM"
# Unreleased ownership blocks the KMS path but not the compositor choice.
printf '%s\n' other-session >"$SWAY_OWNER"
expect_path kiosk content 1 /storage/roms/SNES/game.sfc
rm -f "$SWAY_OWNER"
# A compositor still running from another session is joined, never raced.
# Bind a relative name so macOS's long test TMPDIR fits sockaddr_un.
if [ "$STREAM_STATUS" -eq 0 ]; then
	(cd "$CASE_DIR" && python3 -c 'import socket; s=socket.socket(socket.AF_UNIX); s.bind("sway.sock")')
	expect_path sway content 1 /storage/roms/SNES/game.sfc
	expect_path sway content 1 /storage/roms/PSP/game.iso
	rm -f "$SWAY_SOCKET"
fi
: >"$KIOSK_READY"
expect_path kiosk content 1 /storage/roms/SNES/game.sfc
: >"$COMPOSITOR_SWAY_FLAG"
expect_path kiosk content 1 /storage/roms/PSP/game.iso
rm -f "$KIOSK_READY" "$COMPOSITOR_SWAY_FLAG"

: >"$EVENTS"
DISPLAY_PATH=kms
start_display_and_services
[ "$(tr '\n' ' ' <"$EVENTS")" = \
	'stage-kms-direct stage-services-start services ' ]
[ "$(cat "$RETROARCH_CONFIG")" = 'video_driver = "glcore"
network_cmd_enable = "true"
video_fullscreen_x = "0"
video_fullscreen_y = "0"
network_cmd_port = "55355"' ]
[ "$(cat "$OSD_TARGET")" = retroarch ]
# A second launch finds the keys already set and does not rewrite the file.
touch -t 200001010000 "$RETROARCH_CONFIG"
: >"$EVENTS"
grep() { printf '%s\n' unexpected-grep >>"$EVENTS"; return 1; }
start_display_and_services
unset -f grep
[ "$(tr '\n' ' ' <"$EVENTS")" = 'stage-kms-direct stage-services-start services ' ]
if [ "$(python3 -c 'import os,sys; print(int(os.stat(sys.argv[1]).st_mtime))' \
	"$RETROARCH_CONFIG")" -gt 946771200 ]; then
	printf '%s\n' 'RetroArch config rewritten on a warm launch' >&2
	exit 1
fi
mv "$RETROARCH_CONFIG" "$RETROARCH_CONFIG.saved"
prepare_retroarch_osd >/dev/null
[ ! -e "$OSD_TARGET" ] && [ ! -e "$RETROARCH_CONFIG" ]
mv "$RETROARCH_CONFIG.saved" "$RETROARCH_CONFIG"

: >"$EVENTS"
DISPLAY_PATH=sway
start_display_and_services >/dev/null
[ "$(tr '\n' ' ' <"$EVENTS")" = \
	'stage-sway-start-request sway-request stage-services-start services sway-wait ' ]
[ ! -e "$OSD_TARGET" ]

: >"$EVENTS"
DISPLAY_PATH=kiosk
start_display_and_services >/dev/null
[ "$(tr '\n' ' ' <"$EVENTS")" = \
	'stage-sway-start-request sway-request stage-services-start services sway-wait ' ]
[ "$(cat "$OSD_TARGET")" = kiosk ]
rm -f "$OSD_TARGET"

# The command uses the exact tuple already selected for the display.
RUN_CONTENT=/flash/bird/run-content.sh
run_managed() {
	printf '%s\n' managed >>"$EVENTS"
	printf '%s\n' "$@" >"$CASE_DIR/args"
}
for TARGET in GBA PSP; do
	CONTENT="/storage/roms/$TARGET/With spaces.zip"
	: >"$KIOSK_READY"
	expect_path kiosk content 1 "$CONTENT"
	rm -f "$KIOSK_READY"
	( rocknix_tuple() { return 1; }; run_selected )
	case "$TARGET" in
		GBA) printf '%s\n' /bin/bash "$RUN_CONTENT" --retroarch gba mgba "$CONTENT" ;;
		PSP) printf '%s\n' /usr/bin/runemu.sh "$CONTENT" -Ppsp --core=ppsspp-sa --emulator=ppsspp --controllers= ;;
	esac >"$CASE_DIR/expected"
	cmp "$CASE_DIR/expected" "$CASE_DIR/args"
done
expect_path kiosk content 1 /storage/roms/UNKNOWN/missing.bin
if run_selected; then exit 1; fi

# All shared Ports preparation stays in the guarded foreground, exactly
# once, after services and before readiness. Networking remains behind it.
PORT_PREP=fixture_port_prep
uptime_now() { printf '%s\n' 1.00; }
prepare_portmaster_python_cache() { printf '%s\n' pycache >>"$EVENTS"; }
fixture_port_prep() { printf '%s\n' prep >>"$EVENTS"; return "${PREP_RESULT:-0}"; }
prepare_portmaster_battery_cache() { printf '%s\n' battery >>"$EVENTS"; }
open_portmaster_kept_cache() { :; }
close_portmaster_kept_cache() { :; }
open_portmaster_sooner() { :; }
PORTMASTER_KEPT_PYCACHE=/kept
start_portmaster_network() { printf '%s\n' network >>"$EVENTS"; }
CONTENT='/storage/roms/ports/Example Game.sh'
PREFIX='stage-sway-start-request sway-request stage-services-start services pycache prep'
expect_path kiosk content 3 "$CONTENT"
: >"$EVENTS"
start_display_and_services >/dev/null
run_selected
[ "$(tr '\n' ' ' <"$EVENTS")" = "$PREFIX sway-wait managed " ]
grep -Fqx "$CONTENT" "$CASE_DIR/args"
expect_path kiosk portmaster '' ''
unset KIND
: >"$EVENTS"
start_display_and_services >/dev/null
run_selected >/dev/null
[ "$(tr '\n' ' ' <"$EVENTS")" = "$PREFIX sway-wait battery network managed " ]
: >"$EVENTS"
if PREP_RESULT=7 start_display_and_services >/dev/null; then exit 1; else [ "$?" = 7 ]; fi
if run_selected >/dev/null; then exit 1; fi
[ "$(tr '\n' ' ' <"$EVENTS")" = "$PREFIX " ]
(
	wait_sway_ready() { printf '%s\n' display-fail >>"$EVENTS"; return 1; }
	: >"$EVENTS"
	if start_display_and_services >/dev/null && run_selected >/dev/null; then exit 1; fi
	[ "$(tr '\n' ' ' <"$EVENTS")" = "$PREFIX display-fail " ]
)

: >"$EVENTS"
ensure_content_services() { printf '%s\n' services-fail >>"$EVENTS"; return 1; }
if start_display_and_services >/dev/null; then exit 1; fi
! grep -Eq '^(sway-wait|pycache|prep)$' "$EVENTS"
printf '%s\n' 'display path: RetroArch KMS, kiosk default, Sway fallbacks, overlapped services PASS'
EOF_TEST
bash "$TMP/display-path-test.sh" "$DISPLAY_FUNCTIONS" "$TMP/display-path" "$RUN_SELECTED_BODY" "$STREAM_STATUS"

# RetroArch starts without runemu.sh, and setsettings.sh runs once per input set.
RA_ROOT=$TMP/retroarch-direct
RA_CPU=$RA_ROOT/sys/devices/system/cpu/cpufreq/policy0/scaling_governor
mkdir -p "${RA_CPU%/*}"
printf '%s\n' ondemand >"$RA_CPU"
mkdir -p "$RA_ROOT/storage/.config/system/configs" "$RA_ROOT/proc/bus/input" \
	"$RA_ROOT/storage/.config/retroarch" "$RA_ROOT/tmp" "$RA_ROOT/etc" \
	"$RA_ROOT/var/log" "$RA_ROOT/usr/bin"
printf '%s\n' 'global.netplay=0' 'system.cpugovernor=performance' \
	'audio.volume=60' 'display.brightness=50' \
	>"$RA_ROOT/storage/.config/system/configs/system.cfg"
printf '%s\n' 'video_driver = "glcore"' \
	>"$RA_ROOT/storage/.config/retroarch/retroarch.cfg"
printf '%s\n' 'OS_VERSION=test' >"$RA_ROOT/etc/os-release"
printf '%s\n' 'N: Name="H700 Gamepad"' 'H: Handlers=js0 event4' \
	>"$RA_ROOT/proc/bus/input/devices"
# Real ROCKNIX functions leak unprefixed globals into their caller.
cat >"$RA_ROOT/etc/profile" <<'EOF_PROFILE'
printf x >>"$RAD_ROOT/profile.calls"
performance() { exit 88; }
get_setting() { OUTPUT=; printf '%s\n' "${BIRD_TEST_GOVERNOR:-performance}"; }
OUTPUT=
EOF_PROFILE
cat >"$RA_ROOT/usr/bin/setsettings.sh" <<EOF_SETTINGS
#!/bin/sh
printf x >>"$RA_ROOT/setsettings.calls"
if [ -n "\${BIRD_TEST_EXPAND:-}" ]; then
	printf '%s\n' minimal >"$RA_ROOT/storage/.config/retroarch/config/Gambatte/Gambatte.opt"
fi
printf '%s\n' 'video_filter = "/usr/share/retroarch/filters/64bit/video/"' 'menu_driver = "ozone"' \
	'savestate_auto_load = "true"' \
	'fps_show = ""' >"$RA_ROOT/tmp/.retroarch.cfg"
if [ -n "\${BIRD_TEST_EDIT_PAD:-}" ]; then
	printf during >"$RA_ROOT/tmp/joypads/H700 Gamepad.cfg"
fi
printf ' --set-shader /tmp/shaders/'
EOF_SETTINGS
cat >"$RA_ROOT/usr/bin/retroarch" <<EOF_RETROARCH
#!/bin/sh
[ "\$(cat '$RA_CPU')" = performance ] || exit 88
if [ -n "\${BIRD_TEST_GOVERNOR:-}" ]; then
	i=0
	while [ "\$(cat '$RA_CPU')" = performance ] && [ "\$i" -lt 60 ]; do
		sleep 0.1
		i=\$((i + 1))
	done
	[ "\$(cat '$RA_CPU')" = "\$BIRD_TEST_GOVERNOR" ] || exit 89
fi
for ARG in "\$@"; do printf '%s\n' "\$ARG"; done >"$RA_ROOT/args"
printf '%s\n' "\${LIBRETRO_DIRECTORY:-}" "\${BIRD_PROVIDER_STATES:-}" "\${BIRD_PROVIDER_SAVES:-}" >"$RA_ROOT/locations"
printf '%s\n' started
if [ -n "\${BIRD_TEST_EXPAND:-}" ]; then
	printf '%s\n' "\$BIRD_TEST_EXPAND" >"$RA_ROOT/storage/.config/retroarch/config/Gambatte/Gambatte.opt"
fi
exit \${BIRD_TEST_RA_STATUS:-0}
EOF_RETROARCH
chmod 0755 "$RA_ROOT/usr/bin/"*
ra_direct() {
	BIRD_RETROARCH_ROOT=$RA_ROOT bash "$RUNNER" --retroarch "$1" "$2" "$3"
}
[ "$(ra_direct gba mgba '/storage/roms/GBA/A Game.gba')" = \
	'Bird RetroArch settings=computed' ]
printf '%s\n' powersave >"$RA_CPU"
[ "$(ra_direct gba mgba '/storage/roms/GBA/Other.gba')" = \
	'Bird RetroArch settings=cached' ]
[ "$(cat "$RA_ROOT/profile.calls")" = x ]
[ "$(cat "$RA_CPU")" = performance ]
[ "$(cat "$RA_ROOT/setsettings.calls")" = x ]
grep -Fqx 'video_filter = ""' "$RA_ROOT/tmp/.retroarch.cfg"
grep -Fqx 'menu_driver = "rgui"' "$RA_ROOT/tmp/.retroarch.cfg"
grep -Fqx 'savestate_auto_load = "true"' "$RA_ROOT/tmp/.retroarch.cfg"
grep -Fqx started "$RA_ROOT/var/log/exec.log"
grep -Fqx /storage/roms/GBA/Other.gba "$RA_ROOT/args"
grep -Fqx /tmp/cores/mgba_libretro.so "$RA_ROOT/args"
! grep -q set-shader "$RA_ROOT/args" || false
if (BIRD_TEST_RA_STATUS=3; export BIRD_TEST_RA_STATUS
	ra_direct gba mgba /storage/roms/GBA/Other.gba >/dev/null); then
	printf '%s\n' 'failed RetroArch reported success' >&2
	exit 1
fi
# Another core, a changed setting and a changed RetroArch config all recompute.
ra_direct snes snes9x /storage/roms/SNES/a.sfc >/dev/null
[ "$(cat "$RA_ROOT/setsettings.calls")" = xx ]
RA_SETTINGS=$RA_ROOT/storage/.config/system/configs/system.cfg
# The ROCKNIX helpers delete then append these controls. Neither affects RA.
printf '%s\n' 'global.netplay=0' 'system.cpugovernor=performance' \
	'display.brightness=55' 'audio.volume=65' 'sleep.cpugovernor=ondemand' \
	'sleep.gpugovernor=simple_ondemand' >"$RA_SETTINGS"
[ "$(ra_direct gba mgba /storage/roms/GBA/Other.gba)" = 'Bird RetroArch settings=cached' ]
[ "$(cat "$RA_ROOT/setsettings.calls")" = xx ]
printf '%s\n' 'global.rewind=1' >>"$RA_ROOT/storage/.config/system/configs/system.cfg"
ra_direct gba mgba /storage/roms/GBA/Other.gba >/dev/null
[ "$(cat "$RA_ROOT/setsettings.calls")" = xxx ]
printf '%s\n' 'x = "1"' >>"$RA_ROOT/storage/.config/retroarch/retroarch.cfg"
ra_direct gba mgba /storage/roms/GBA/Other.gba >/dev/null
[ "$(cat "$RA_ROOT/setsettings.calls")" = xxxx ]
# Restore the SNES settings. A different core's refresh cannot validate
# the old SNES entry against the changed retroarch.cfg.
sed '/^global\.rewind=/d' "$RA_SETTINGS" >"$RA_SETTINGS.new"
mv "$RA_SETTINGS.new" "$RA_SETTINGS"
[ "$(ra_direct snes snes9x /storage/roms/SNES/a.sfc)" = 'Bird RetroArch settings=computed' ]
[ "$(ra_direct snes snes9x /storage/roms/SNES/a.sfc)" = 'Bird RetroArch settings=cached' ]
printf '%s\n' 'H: Handlers=js1 event5' >>"$RA_ROOT/proc/bus/input/devices"
[ "$(ra_direct snes snes9x /storage/roms/SNES/a.sfc)" = 'Bird RetroArch settings=computed' ]
printf '%s\n' 'gba.audio.volume=42' >>"$RA_SETTINGS"
[ "$(ra_direct snes snes9x /storage/roms/SNES/a.sfc)" = 'Bird RetroArch settings=computed' ]
RA_GAMBATTE=$RA_ROOT/storage/.config/retroarch/config/Gambatte
mkdir -p "$RA_GAMBATTE"
printf '%s\n' 'gb options' >"$RA_GAMBATTE/Gambatte.opt"
ra_direct gb gambatte /storage/roms/GB/a.gb >/dev/null
printf '%s\n' 'gbc options' >"$RA_GAMBATTE/Gambatte.opt"
[ "$(ra_direct gb gambatte /storage/roms/GB/a.gb)" = 'Bird RetroArch settings=computed' ]
[ "$(ra_direct gb gambatte /storage/roms/GB/a.gb)" = 'Bird RetroArch settings=cached' ]
# Real Gambatte writes expanded options at exit. A successful round trip
# may be reused, but an exit-time edit or unsuccessful run cannot be learned.
printf '%s\n' expanded >"$RA_GAMBATTE/Gambatte.opt"
gb_expand() {
	BIRD_TEST_EXPAND=$1 ra_direct gb gambatte /storage/roms/GB/a.gb
}
[ "$(gb_expand expanded)" = 'Bird RetroArch settings=computed' ]
[ "$(gb_expand expanded)" = 'Bird RetroArch settings=cached' ]
[ "$(gb_expand edited)" = 'Bird RetroArch settings=cached' ]
[ "$(gb_expand different)" = 'Bird RetroArch settings=computed' ]
[ "$(gb_expand different)" = 'Bird RetroArch settings=computed' ]
[ "$(gb_expand different)" = 'Bird RetroArch settings=cached' ]
printf '%s\n' failed >"$RA_GAMBATTE/Gambatte.opt"
if BIRD_TEST_RA_STATUS=3 gb_expand failed >/dev/null; then exit 1; fi
[ "$(gb_expand failed)" = 'Bird RetroArch settings=computed' ]
if BIRD_TEST_RA_STATUS=74 gb_expand failed >/dev/null; then exit 1; else [ "$?" = 74 ]; fi
# Cached automatic controls belong to the effective profile, not just the
# js handler name. Inventory changes and edits to the winning file
# invalidate the entry. Unrelated profiles leave it usable.
RA_PADS=$RA_ROOT/tmp/joypads
RA_DEVICES=$RA_ROOT/proc/bus/input/devices
RA_PAD="$RA_PADS/H700 Gamepad.cfg"
RA_DS5="Sony Interactive Entertainment DualSense Wireless Controller"
mkdir -p "$RA_PADS"
cp "$RA_DEVICES" "$RA_DEVICES.orig"
cp "$RA_SETTINGS" "$RA_SETTINGS.orig"
printf '%s\n' system.autohotkeys=1 >>"$RA_SETTINGS"
pad_launch() {
	[ "$(ra_direct gb gambatte /storage/roms/GB/a.gb)" = "Bird RetroArch settings=$1" ]
}
pad_launch computed
printf 'load4-save5\n' >"$RA_PAD"
pad_launch computed
pad_launch cached
printf 'load5-save4\n' >"$RA_PAD"
pad_launch computed
pad_launch cached
printf '%s\n' 'N: Name="H700 Gamepad"' 'H: Handlers=js1 event6' >>"$RA_DEVICES"
pad_launch computed
printf '%s\n' 'N: Name="Other"' 'P: Phys=joypad/input0' 'H: Handlers=js2 event7' >>"$RA_DEVICES"
printf 'other' >"$RA_PADS/Other.cfg"
pad_launch computed
printf 'unrelated' >"$RA_PADS/Other.cfg"
pad_launch cached
printf 'N: Name="%s"\nH: Handlers=js3 event8\n' "$RA_DS5" >>"$RA_DEVICES"
printf 'dual' >"$RA_PADS/$RA_DS5.cfg"
pad_launch computed
printf changed >"$RA_PAD"
pad_launch cached
rm "$RA_PADS/$RA_DS5.cfg"
pad_launch computed
printf '%s\n' 'N: Name="Other"' 'P: Phys=joypad/input0' 'H: Handlers=event7' >"$RA_DEVICES"
pad_launch computed
printf updated >"$RA_PADS/Other.cfg"
pad_launch computed
printf '%s\n' 'N: Name="Other"' 'P: Phys=other/input0' 'H: Handlers=event7' >"$RA_DEVICES"
pad_launch computed
printf 'ignored' >"$RA_PADS/Other.cfg"
pad_launch cached
mv "$RA_DEVICES.orig" "$RA_DEVICES"
rm "$RA_PAD"
mkdir "$RA_PAD"
if ra_direct gb gambatte /storage/roms/GB/a.gb >/dev/null; then exit 1; fi
rmdir "$RA_PAD"
printf 'before' >"$RA_PAD"
rm -f "$RA_ROOT/args"
if BIRD_TEST_EDIT_PAD=1 ra_direct gb gambatte /storage/roms/GB/a.gb >/dev/null; then exit 1; fi
[ ! -e "$RA_ROOT/args" ]
pad_launch computed
rm "$RA_PAD" "$RA_PADS/Other.cfg"
pad_launch computed
mv "$RA_SETTINGS.orig" "$RA_SETTINGS"
RA_REMAP="$RA_ROOT/storage/remappings/MAME 2003-Plus"
mkdir -p "$RA_REMAP"
ra_direct mame mame2003_plus /storage/roms/MAME/a.zip >/dev/null
printf '%s\n' 'tate' >"$RA_REMAP/MAME 2003-Plus.rmp"
[ "$(ra_direct mame mame2003_plus /storage/roms/MAME/a.zip)" = 'Bird RetroArch settings=computed' ]
rm "$RA_REMAP/MAME 2003-Plus.rmp"
[ "$(ra_direct mame mame2003_plus /storage/roms/MAME/a.zip)" = 'Bird RetroArch settings=computed' ]
# DOSBox Pure freezes when RetroArch resumes an autosave.
BIRD_TEST_GOVERNOR=ondemand ra_direct atari2600 stella /storage/roms/A2600/a.a26 >/dev/null
[ "$(cat "$RA_CPU")" = performance ]
ra_direct pc dosbox_pure /storage/roms/DOS/a.zip >/dev/null
grep -Fqx 'savestate_auto_load = "false"' "$RA_ROOT/tmp/.retroarch.cfg"
RA_DATA=$RA_ROOT/storage/bird-data
mkdir -p "$RA_DATA/Bird/state"
printf 'bird-saves-v1\n' >"$RA_DATA/Bird/state/save-profile"
for folder in "A & B" "C's #2"; do
	ra_direct gba mgba "/storage/roms/GBA/$folder/Other.gba" >/dev/null
	state="$RA_DATA/States/mgba/GBA/$folder/Other.gba"
	save="$RA_DATA/Saves/GBA/$folder/Other.gba"
	[ -d "$state" ] && [ -d "$save" ] || false
	grep -Fqx "savestate_directory = \"$state\"" "$RA_ROOT/tmp/.retroarch.cfg"
	grep -Fqx "savefile_directory = \"$save\"" "$RA_ROOT/tmp/.retroarch.cfg"
	grep -Fqx 'savefiles_in_content_dir = "false"' "$RA_ROOT/tmp/.retroarch.cfg"
	! grep -q Other.gba "$RA_ROOT/storage/.cache/bird-retroarch/gba-mgba.cfg" || false
done
for path in '/storage/roms/GBA/../Other.gba' '/storage/roms/GBA/a".gba'; do
	if ra_direct gba mgba "$path" >/dev/null 2>&1; then exit 1; fi
done
(
	export BIRD_PROVIDER_DIR=/verified BIRD_PROVIDER_CORE=mgba
	BIRD_PROVIDER_ID=$(printf '%064d_%064d' 1 2)
	export BIRD_PROVIDER_ID
	ra_direct gba mgba /storage/roms/GBA/Other.gba >/dev/null
	grep -Fqx /verified/mgba_libretro.so "$RA_ROOT/args"
	state="$RA_DATA/States/mgba_p2_s1/GBA/Other.gba"
	printf '%s\n' /verified "$state" "$RA_DATA/Saves/mgba_p2/GBA/Other.gba" | cmp - "$RA_ROOT/locations"
	grep -Fqx "savestate_directory = \"$state\"" "$RA_ROOT/tmp/.retroarch.cfg"
	: >"$RA_ROOT/args"
	if ra_direct gb gambatte /storage/roms/GB/Other.gb >/dev/null 2>&1; then exit 1; fi
	if BIRD_PROVIDER_ID=invalid ra_direct gba mgba /storage/roms/GBA/Other.gba >/dev/null 2>&1; then exit 1; fi
	rm "$RA_DATA/Bird/state/save-profile"
	if ra_direct gba mgba /storage/roms/GBA/Other.gba >/dev/null 2>&1; then exit 1; fi
	[ ! -s "$RA_ROOT/args" ]
)
printf 'bird-saves-v2\n' >"$RA_DATA/Bird/state/save-profile"
if ra_direct gba mgba /storage/roms/GBA/Other.gba >/dev/null 2>&1; then exit 1; fi
rm "$RA_DATA/Bird/state/save-profile"
# Anything only runemu.sh applies goes to it (absent here, so exec fails).
for OVERRIDE in 'gba["Other.gba"].ratio=4/3' 'gba.cores=big' 'global.netplay=1'; do
	cp "$RA_ROOT/storage/.config/system/configs/system.cfg" "$RA_ROOT/system.saved"
	printf '%s\n' "$OVERRIDE" >>"$RA_ROOT/storage/.config/system/configs/system.cfg"
	: >"$RA_ROOT/args"
	if ra_direct gba mgba /storage/roms/GBA/Other.gba >/dev/null 2>&1; then
		printf 'override bypassed runemu.sh: %s\n' "$OVERRIDE" >&2
		exit 1
	fi
	[ ! -s "$RA_ROOT/args" ]
	cp "$RA_ROOT/system.saved" "$RA_ROOT/storage/.config/system/configs/system.cfg"
done
printf '%s\n' 'RetroArch direct launch: cached settings and runemu fallback PASS'

if [ -d /proc/self/fd ]; then
	(
	# Stock wrapper selection, private descriptor and exact helper lifetime.
	set -eu
	t=$(mktemp -d /tmp/bird-stock-pak.XXXXXX)
	trap 'rm -rf "$t"' EXIT
	mkdir -p "$t/bin" "$t/game" "$t/home/Paks/other" "$t/home/Saves"
	printf 'existing\n' >"$t/home/Paks/other/save"
	printf 'seed\n' >"$t/default"
	ln -s other "$t/home/Paks/link"
	sed -e "s@/flash/bird/run-content.sh@$t/runner@g" -e "s@/storage/openbor@$t/home@g" \
		-e "s@/usr/config/openbor/master.cfg@$t/default@g" -e "s@/run/bird/bor\.@$t/bor.@g" \
		-e "s@/usr/bin/\(gptokeyb\|OpenBOR\|runemu.sh\)@$t/bin/\1@g" \
		"$RUNNER" >"$t/runner"
	export BOR_TEST=$t
	cat >"$t/bin/runemu.sh" <<-'WRAP'
	RUN_SHELL=/bin/bash
	ROMNAME=$1
	CORE=OpenBOR
	RUNTHIS='${RUN_SHELL} "/usr/bin/start_${CORE%-*}.sh" "${ROMNAME}" "${PLATFORM}"'
	eval ${RUNTHIS}
	WRAP
	cat >"$t/bin/OpenBOR" <<-'APP'
	#!/bin/bash
	set -eu
	[ "$#" -eq 1 ] && [ "${1##*/}" = 'A $b • (2).pak' ] || exit 2
	[ "$(cat "$1")" = PACKoriginal ] || exit 3
	mv "$BOR_TEST/selected" "$BOR_TEST/moved"
	printf replacement >"$BOR_TEST/selected"
	[ "$(cat "$1")" = PACKoriginal ] || exit 4
	printf '%s' "$1" >"$BOR_TEST/seen"
	exit "$BOR_RC"
	APP
	printf '%s\n' '#!/bin/sh' 'exec sleep 20' >"$t/bin/gptokeyb"
	chmod +x "$t/bin/gptokeyb" "$t/bin/OpenBOR"
	name='A $b • (2).pak'
	dir="$t/game/$(printf '%0160d' 0)/$(printf '%0160d' 0)"
	mkdir -p "$dir"
	pak=$dir/$name
	cfg=$t/home/Saves/${name%.*}.cfg
	ln -s "$t/selected" "$pak"
	check_pak() { bash "$t/runner" --stock-openbor "$pak" -Popenbor --core=OpenBOR --emulator=OpenBOR --controllers=""; }
	if check_pak; then exit 1; fi
	[ ! -e "$t/seen" ]
	printf PACKoriginal >"$t/selected"
	BOR_RC=0 check_pak
	[ -L "$cfg" ]
	[ "$(cat "$cfg")" = seed ]
	[ ! -L "$(cat "$t/seen")" ]
	rm "$cfg"
	printf 'custom\n' >"$cfg"
	printf PACKoriginal >"$t/selected"
	if BOR_RC=7 check_pak; then exit 1; else [ "$?" = 7 ]; fi
	[ "$(cat "$cfg")" = custom ]
	[ "$(cat "$t/home/master.cfg")" = seed ]
	[ "$(cat "$t/home/Paks/link/save")" = existing ]
	[ ! -L "$(cat "$t/seen")" ]
	rm "$cfg" "$t/seen"
	ln -s missing "$cfg"
	printf PACKoriginal >"$t/selected"
	if check_pak; then exit 1; fi
	[ -L "$cfg" ] && [ ! -e "$t/seen" ] || false
	pak="$dir/$(printf '%0220d' 0).pak"
	printf PACKoriginal >"$pak"
	if check_pak; then exit 1; fi
	if compgen -G "$t/bor.*" >/dev/null; then exit 1; fi
	echo 'stock OpenBOR selection and cleanup PASS'
	)
else
	printf '%s\n' 'skip - stock OpenBOR descriptor handoff needs Linux procfs'
fi

if [ "$STREAM_STATUS" -eq 77 ]; then
	printf 'skip - %s\n' "${STREAM_RESULT#SKIP: }"
	printf '%s\n' 'stock-root content-scope non-socket cases: PASS'
	exit 0
fi
printf '%s\n' 'stock-root content-scope tests: PASS'
