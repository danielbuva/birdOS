#!/bin/sh
# End only birdOS's current foreground content scope. Every destructive action
# requires the exact boot, session token, unit and systemd InvocationID. Query
# failures are unknown—not evidence that a cgroup is empty.

SESSION_PID=${BIRD_SESSION_PID:-/run/bird/content-session.pid}
EXPECTED_SESSION_TOKEN=${BIRD_EXPECTED_SESSION_TOKEN:-}
REQUIRE_SESSION_RECORD=${BIRD_REQUIRE_SESSION_RECORD:-0}
STABLE_NOT_FOUND_COUNT=${BIRD_STABLE_NOT_FOUND_COUNT:-1}
LOG=${BIRD_EXIT_LOG:-/storage/bird-data/Bird/log/content-exit-latest.log}
BOOT_ID_PATH=${BIRD_BOOT_ID_PATH:-/proc/sys/kernel/random/boot_id}
UPTIME_PATH=${BIRD_UPTIME_PATH:-/proc/uptime}
SESSION_LOCK=${BIRD_SESSION_LOCK:-/run/bird/content-session.lock}
SCOPE_CLIENT=${BIRD_SCOPE_CLIENT:-/usr/bin/bird-scope}

case "$STABLE_NOT_FOUND_COUNT" in
	''|*[!0-9]*) STABLE_NOT_FOUND_COUNT=1 ;;
	*)
		[ "$STABLE_NOT_FOUND_COUNT" -ge 1 ] 2>/dev/null || \
			STABLE_NOT_FOUND_COUNT=1
		[ "$STABLE_NOT_FOUND_COUNT" -le 100 ] 2>/dev/null || \
			STABLE_NOT_FOUND_COUNT=100
		;;
esac

IFS=' ' read -r REQUEST_TIME _ <"$UPTIME_PATH" || REQUEST_TIME=unknown

# The log is on the card, which can be busy. An active game gets its signal
# before anything writes there. The line keeps the time of the request.
REQUEST_LOGGED=0
log_request() {
	[ "$REQUEST_LOGGED" -eq 0 ] || return 0
	REQUEST_LOGGED=1
	[ -d "${LOG%/*}" ] || mkdir -p "${LOG%/*}"
	printf 'Bird foreground exit request uptime=%s\n' "$REQUEST_TIME" >"$LOG"
}

session_lock() {
	exec 8>"$SESSION_LOCK" || return 1
	flock -x 8 || { exec 8>&-; return 1; }
}

session_unlock() {
	# All children in the critical section have returned or closed fd 8.
	# Closing the last reference releases the lock without spawning flock.
	exec 8>&-
}

# A failed show may mean the transient unit has already been collected.
# Only an explicit not-found or a successful exact listing proves absence.
scope_absence_status() {
	if LOAD_STATE=$(systemctl show --property=LoadState --value "$UNIT" \
		8>&- 9>&- 2>/dev/null); then
		case "$LOAD_STATE" in
			not-found) return 1 ;;
			'') ;;
			*) return 2 ;;
		esac
	fi
	UNIT_LIST=$(systemctl list-units --all --full --plain --no-legend \
		"$UNIT" 8>&- 9>&- 2>/dev/null) || return 2
	while IFS=' ' read -r LISTED_UNIT _; do
		[ "$LISTED_UNIT" != "$UNIT" ] || return 2
	done <<EOF
$UNIT_LIST
EOF
	return 1
}

# Read the record with builtins only. Publishers always replace it by a rename,
# so one open file is one complete record. Return 0 valid, 1 invalid,
# 2 unreadable, 3 another session.
parse_metadata() {
	[ -s "$SESSION_PID" ] || return 1
	[ -r "$SESSION_PID" ] || return 2
	VERSION=
	BOUNDARY=
	RECORDED_STATE=
	RECORDED_SESSION_TOKEN=
	RECORDED_BOOT_ID=
	UNIT=
	INVOCATION=
	CONTROL_GROUP=
	SEEN_VERSION=0
	SEEN_BOUNDARY=0
	SEEN_STATE=0
	SEEN_SESSION_TOKEN=0
	SEEN_BOOT_ID=0
	SEEN_UNIT=0
	SEEN_INVOCATION=0
	SEEN_CONTROL_GROUP=0
	METADATA_FIELDS=0
	METADATA_LINE=
	while IFS= read -r METADATA_LINE; do
		METADATA_FIELDS=$((METADATA_FIELDS + 1))
		case "$METADATA_LINE" in
			version=*)
				[ "$SEEN_VERSION" -eq 0 ] || return 1
				SEEN_VERSION=1
				VERSION=${METADATA_LINE#version=}
				;;
			boundary=*)
				[ "$SEEN_BOUNDARY" -eq 0 ] || return 1
				SEEN_BOUNDARY=1
				BOUNDARY=${METADATA_LINE#boundary=}
				;;
			state=*)
				[ "$SEEN_STATE" -eq 0 ] || return 1
				SEEN_STATE=1
				RECORDED_STATE=${METADATA_LINE#state=}
				;;
			session_token=*)
				[ "$SEEN_SESSION_TOKEN" -eq 0 ] || return 1
				SEEN_SESSION_TOKEN=1
				RECORDED_SESSION_TOKEN=${METADATA_LINE#session_token=}
				;;
			boot_id=*)
				[ "$SEEN_BOOT_ID" -eq 0 ] || return 1
				SEEN_BOOT_ID=1
				RECORDED_BOOT_ID=${METADATA_LINE#boot_id=}
				;;
			unit=*)
				[ "$SEEN_UNIT" -eq 0 ] || return 1
				SEEN_UNIT=1
				UNIT=${METADATA_LINE#unit=}
				;;
			invocation_id=*)
				[ "$SEEN_INVOCATION" -eq 0 ] || return 1
				SEEN_INVOCATION=1
				INVOCATION=${METADATA_LINE#invocation_id=}
				;;
			control_group=*)
				[ "$SEEN_CONTROL_GROUP" -eq 0 ] || return 1
				SEEN_CONTROL_GROUP=1
				CONTROL_GROUP=${METADATA_LINE#control_group=}
				;;
			*) return 1 ;;
		esac
	done 2>/dev/null <"$SESSION_PID"
	# A last line without its newline is a torn record.
	[ -z "$METADATA_LINE" ] || return 1
	[ "$METADATA_FIELDS" -eq 8 ] || return 1
	[ "$SEEN_VERSION$SEEN_BOUNDARY$SEEN_STATE$SEEN_SESSION_TOKEN" = 1111 ] ||
		return 1
	[ "$SEEN_BOOT_ID$SEEN_UNIT$SEEN_INVOCATION$SEEN_CONTROL_GROUP" = 1111 ] ||
		return 1

	[ "$VERSION" = 2 ] && [ "$BOUNDARY" = systemd-scope ] || return 1
	[ -n "$RECORDED_SESSION_TOKEN" ] || return 1
	if [ -n "$EXPECTED_SESSION_TOKEN" ] && \
		[ "$RECORDED_SESSION_TOKEN" != "$EXPECTED_SESSION_TOKEN" ]; then
		return 3
	fi
	case "$UNIT" in
		bird-content-*.scope) ;;
		*) return 1 ;;
	esac
	case "$UNIT" in
		*[!A-Za-z0-9_.-]*) return 1 ;;
	esac
	case "$RECORDED_STATE" in
		starting)
			[ "$INVOCATION" = pending ] || return 1
			;;
		active)
			case "$INVOCATION" in
				00000000000000000000000000000000|''|*[!0-9a-fA-F]*) return 1 ;;
			esac
			[ "${#INVOCATION}" -eq 32 ] || return 1
			case "$CONTROL_GROUP" in /*) ;; *) return 1 ;; esac
			;;
		*) return 1 ;;
	esac
	# The kernel publishes a single newline-terminated boot ID.
	{
		IFS= read -r CURRENT_BOOT_ID || return 1
		EXTRA=
		if IFS= read -r EXTRA || [ -n "$EXTRA" ]; then return 1; fi
	} 2>/dev/null <"$BOOT_ID_PATH" || return 1
	[ -n "$CURRENT_BOOT_ID" ] && \
		[ "$RECORDED_BOOT_ID" = "$CURRENT_BOOT_ID" ]
}

load_metadata() {
	# An active record names one invocation that can never be reused, and the
	# client checks it again before it signals. It needs no lock. Everything
	# else waits for the publisher, which swaps starting and active records
	# while holding the lock. Release it before any manager query or later
	# remove_our_metadata lock acquisition.
	parse_metadata && [ "$RECORDED_STATE" = active ] && return 0
	session_lock || return 2
	parse_metadata
	LOAD_METADATA_STATUS=$?
	session_unlock
	return "$LOAD_METADATA_STATUS"
}

# Return 0 exact match, 1 confirmed gone/replaced, 2 query unknown.
scope_identity_status() {
	# One manager query for each observation, including the final one under
	# the session lock. A partial, duplicated or contradictory reply is unknown.
	if ! SNAPSHOT=$(systemctl show --property=InvocationID --property=ActiveState \
		--property=LoadState --all "$UNIT" 8>&- 9>&- 2>/dev/null); then
		scope_absence_status
		return $?
	fi
	unset CURRENT_INVOCATION ACTIVE_STATE LOAD_STATE
	while IFS= read -r FIELD; do
		case "$FIELD" in
			InvocationID=*)
				[ -z "${CURRENT_INVOCATION+x}" ] || return 2
				CURRENT_INVOCATION=${FIELD#InvocationID=} ;;
			ActiveState=*)
				[ -z "${ACTIVE_STATE+x}" ] || return 2
				ACTIVE_STATE=${FIELD#ActiveState=} ;;
			LoadState=*)
				[ -z "${LOAD_STATE+x}" ] || return 2
				LOAD_STATE=${FIELD#LoadState=} ;;
			*) return 2 ;;
		esac
	done <<EOF
$SNAPSHOT
EOF
	[ "${CURRENT_INVOCATION+x}${ACTIVE_STATE+x}${LOAD_STATE+x}" = xxx ] || return 2
	case "$LOAD_STATE:$ACTIVE_STATE" in
		not-found:inactive) [ -z "$CURRENT_INVOCATION" ] && return 1; return 2 ;;
		loaded:active|loaded:activating|loaded:deactivating|loaded:reloading|loaded:inactive) ;;
		*) return 2 ;;
	esac
	case "$CURRENT_INVOCATION" in
		00000000000000000000000000000000|''|*[!0-9a-fA-F]*) return 2 ;;
	esac
	[ "${#CURRENT_INVOCATION}" -eq 32 ] || return 2
	if [ "$INVOCATION" = pending ]; then
		# The unit name contains the exact boot/session identity. Adoption is only
		# for the short atomic publication race and is rechecked before signaling.
		INVOCATION=$CURRENT_INVOCATION
	fi
	[ "$INVOCATION" = "$CURRENT_INVOCATION" ] && return 0
	return 1
}

# Return 0 active, 1 confirmed inactive/gone/replaced, 2 query unknown.
scope_activity_status() {
	if [ "$INVOCATION" != pending ] && [ -x "$SCOPE_CLIENT" ]; then
		"$SCOPE_CLIENT" active "$UNIT" "$INVOCATION" 8>&- 9>&-
		case $? in 0) return 0 ;; 1) return 1 ;; *) return 2 ;; esac
	fi
	scope_identity_status
	IDENTITY_STATUS=$?
	[ "$IDENTITY_STATUS" -eq 0 ] || return "$IDENTITY_STATUS"
	[ "$ACTIVE_STATE" != inactive ]
}

# Linux reports /proc/uptime in truncated centiseconds. Prefix the fractional
# part with 1 so POSIX shells never parse 08 or 09 as octal.
read_uptime_cs() {
	IFS=' ' read -r UPTIME_VALUE _ <"$UPTIME_PATH" || return 1
	UPTIME_SEC=${UPTIME_VALUE%.*}
	UPTIME_FRAC=${UPTIME_VALUE#*.}
	case "$UPTIME_SEC" in ''|*[!0-9]*|0?*) return 1 ;; esac
	[ "${#UPTIME_SEC}" -le 10 ] || return 1
	case "$UPTIME_VALUE" in *.[0-9][0-9]) ;; *) return 1 ;; esac
	UPTIME_CS=$((UPTIME_SEC * 100 + 1$UPTIME_FRAC - 100))
}

# Whether the record still names our unit and invocation. A record that is gone
# or belongs to a newer session needs nothing from us.
record_is_ours() {
	[ -f "$SESSION_PID" ] || return 1
	FILE_TOKEN=
	FILE_UNIT=
	FILE_INVOCATION=
	while IFS= read -r FILE_LINE; do
		case "$FILE_LINE" in
			session_token=*) FILE_TOKEN=${FILE_LINE#*=} ;;
			unit=*) FILE_UNIT=${FILE_LINE#*=} ;;
			invocation_id=*) FILE_INVOCATION=${FILE_LINE#*=} ;;
		esac
	done 2>/dev/null <"$SESSION_PID"
	[ "$FILE_TOKEN" = "$RECORDED_SESSION_TOKEN" ] && \
		[ "$FILE_UNIT" = "$UNIT" ] || return 1
	case "$FILE_INVOCATION" in pending|"$INVOCATION") return 0 ;; esac
	return 1
}

remove_our_metadata() {
	session_lock || return 2
	# Revalidate immediately before unlink. A manager query failure preserves
	# the record so a later control request or crash guard can retry safely.
	scope_activity_status
	REMOVE_ACTIVITY=$?
	case "$REMOVE_ACTIVITY" in
		0) session_unlock; return 3 ;;
		1) ;;
		*) session_unlock; return 2 ;;
	esac
	if record_is_ours && ! rm -f "$SESSION_PID"; then
		session_unlock
		return 2
	fi
	session_unlock
	return 0
}

# After the client confirmed that the exact invocation is gone. That answer is
# final, so nothing is asked again. The runner removes its own record as the
# game ends and must not find us holding the lock on the way to the menu. Leave
# it to a runner that is still finishing, for a moment.
retire_our_metadata() {
	COUNT=0
	while record_is_ours; do
		if [ "$COUNT" -lt 5 ] && [ -e "$RUNNER_LEASE" ]; then
			COUNT=$((COUNT + 1))
			usleep 20000
			continue
		fi
		session_lock || return 2
		if record_is_ours && ! rm -f "$SESSION_PID"; then
			session_unlock
			return 2
		fi
		session_unlock
		return 0
	done
	return 0
}

load_metadata
LOAD_STATUS=$?
[ "$LOAD_STATUS" -eq 0 ] || log_request
case "$LOAD_STATUS" in
	0) ;;
	2)
		printf '%s\n' 'content_scope=metadata-query-unknown action=retry' >>"$LOG"
		exit 2
		;;
	3)
		printf '%s\n' 'content_scope=newer-session action=none' >>"$LOG"
		[ "$REQUIRE_SESSION_RECORD" = 1 ] && exit 2
		exit 0
		;;
	*)
		printf '%s\n' 'content_scope=none-or-invalid action=none' >>"$LOG"
		[ "$REQUIRE_SESSION_RECORD" = 1 ] && exit 2
		exit 0
		;;
esac

# A session is on record: run its save, exit and the way back to the menu at
# full CPU speed. The supervisor restores the configured governor once the
# menu's first frame is up.
CPU_GOVERNOR=${BIRD_CPU_GOVERNOR_PATH:-/sys/devices/system/cpu/cpufreq/policy0/scaling_governor}
if [ -w "$CPU_GOVERNOR" ]; then
	printf 'performance\n' >"$CPU_GOVERNOR" 2>/dev/null || :
fi

# Active records already carry the exact invocation. The source helper
# revalidates and signals it directly, then waits for confirmation. Its reply
# goes to memory and reaches the log afterwards. Pending records still need the
# registration race handling below, including stable absence after a bootstrap
# crash.
SCOPE_REPLY=${SESSION_PID%/*}/content-exit.reply.$$
RUNNER_LEASE=${SESSION_PID%/*}/content-runner-$RECORDED_SESSION_TOKEN.state
stop_invocation() {
	case "$UNIT" in
		"bird-content-${RECORDED_SESSION_TOKEN%-*}-"*.scope) ;;
		*) exit 2 ;;
	esac
	if [ "$RECORDED_STATE" = active ] && [ "$CONTROL_GROUP" != "/system.slice/$UNIT" ]; then
		exit 2
	fi
	# Open it first. A failed redirection must not look like the client's 1.
	exec 7>"$SCOPE_REPLY" || exit 2
	"$SCOPE_CLIENT" stop "$UNIT" "$INVOCATION" >&7 7>&- 8>&- 9>&- &
	STOP_PID=$!
	exec 7>&-
	log_request
	wait "$STOP_PID"
	STOP_STATUS=$?
	while IFS= read -r REPLY_LINE; do
		printf '%s\n' "$REPLY_LINE"
	done <"$SCOPE_REPLY" >>"$LOG"
	rm -f "$SCOPE_REPLY"
	case "$STOP_STATUS" in
		1)
			if retire_our_metadata; then
				printf 'content_scope=%s invocation=%s state=empty\n' "$UNIT" "$INVOCATION" >>"$LOG"
				exit 0
			fi
			;;
		0)
			printf 'content_scope=%s invocation=%s state=not-empty\n' "$UNIT" "$INVOCATION" >>"$LOG"
			exit 1
			;;
	esac
	printf 'content_scope=%s state=query-unknown metadata=preserved\n' "$UNIT" >>"$LOG"
	exit 2
}

if [ "$INVOCATION" != pending ] && [ "$STABLE_NOT_FOUND_COUNT" -eq 1 ] && \
	[ -x "$SCOPE_CLIENT" ]; then
	stop_invocation
fi
log_request

# Cover the exact launch/exit registration race. Unknown after the bounded
# foreground wait is retryable status 2 and never removes the record.
COUNT=0
while [ "$COUNT" -lt 50 ]; do
	scope_identity_status
	IDENTITY_STATUS=$?
	[ "$IDENTITY_STATUS" -ne 2 ] && break
	COUNT=$((COUNT + 1))
	usleep 10000
done

# A killed scope-bootstrap client may already have queued its manager request.
# Crash recovery therefore requires consecutive confirmed-absent observations
# after that exact client is gone; a late InvocationID wins and is terminated.
if [ "$IDENTITY_STATUS" -eq 1 ] && [ "$STABLE_NOT_FOUND_COUNT" -gt 1 ]; then
	ABSENT_COUNT=1
	while [ "$ABSENT_COUNT" -lt "$STABLE_NOT_FOUND_COUNT" ]; do
		usleep 25000
		scope_identity_status
		IDENTITY_STATUS=$?
		[ "$IDENTITY_STATUS" -eq 1 ] || break
		ABSENT_COUNT=$((ABSENT_COUNT + 1))
	done
fi

case "$IDENTITY_STATUS" in
	1)
		remove_our_metadata
		REMOVE_STATUS=$?
		if [ "$REMOVE_STATUS" -eq 0 ]; then
			printf 'content_scope=%s state=gone-or-replaced\n' "$UNIT" >>"$LOG"
			exit 0
		fi
		if [ "$REMOVE_STATUS" -ne 3 ]; then
			printf 'content_scope=%s state=query-unknown metadata=preserved\n' \
				"$UNIT" >>"$LOG"
			exit 2
		fi
		;;
	2)
		printf 'content_scope=%s state=query-unknown metadata=preserved\n' \
			"$UNIT" >>"$LOG"
		exit 2
		;;
esac

[ ! -x "$SCOPE_CLIENT" ] || stop_invocation
printf 'content_scope=%s invocation=%s action=term\n' \
	"$UNIT" "$INVOCATION" >>"$LOG"
scope_identity_status
IDENTITY_STATUS=$?
case "$IDENTITY_STATUS" in
	0)
		systemctl kill --kill-whom=all --signal=TERM "$UNIT" \
			8>&- 9>&- 2>/dev/null || {
			scope_activity_status
			[ "$?" -eq 1 ] || exit 2
		}
		;;
	1) ;;
	2) exit 2 ;;
esac

# Start the save grace after TERM. Allow one extra tick for truncation so
# even the fastest manager cannot cause escalation before four full seconds.
# A broken or stalled clock leaves the exact record available for retry.
read_uptime_cs || exit 2
SAVE_DEADLINE=$((UPTIME_CS + 401))
COUNT=0
while :; do
	scope_activity_status
	ACTIVITY_STATUS=$?
	[ "$ACTIVITY_STATUS" -ne 0 ] && break
	LAST_CS=$UPTIME_CS
	if ! read_uptime_cs || [ "$UPTIME_CS" -lt "$LAST_CS" ] || [ "$COUNT" -ge 500 ]; then
		printf 'content_scope=%s state=clock-unknown metadata=preserved\n' "$UNIT" >>"$LOG"
		exit 2
	fi
	[ "$UPTIME_CS" -lt "$SAVE_DEADLINE" ] || break
	COUNT=$((COUNT + 1))
	usleep 10000
done

if [ "$ACTIVITY_STATUS" -eq 2 ]; then
	printf 'content_scope=%s state=query-unknown metadata=preserved\n' \
		"$UNIT" >>"$LOG"
	exit 2
fi

if [ "$ACTIVITY_STATUS" -eq 0 ]; then
	printf 'content_scope=%s invocation=%s action=kill\n' \
		"$UNIT" "$INVOCATION" >>"$LOG"
	scope_identity_status
	IDENTITY_STATUS=$?
	case "$IDENTITY_STATUS" in
		0)
			systemctl kill --kill-whom=all --signal=KILL "$UNIT" \
				8>&- 9>&- 2>/dev/null || {
				scope_activity_status
				[ "$?" -eq 1 ] || exit 2
			}
			;;
		1) ;;
		2) exit 2 ;;
	esac
	COUNT=0
	while [ "$COUNT" -lt 100 ]; do
		scope_activity_status
		ACTIVITY_STATUS=$?
		[ "$ACTIVITY_STATUS" -ne 0 ] && break
		COUNT=$((COUNT + 1))
		usleep 10000
	done
fi

case "$ACTIVITY_STATUS" in
	0)
		printf 'content_scope=%s invocation=%s state=not-empty\n' \
			"$UNIT" "$INVOCATION" >>"$LOG"
		exit 1
		;;
	2)
		printf 'content_scope=%s state=query-unknown metadata=preserved\n' \
			"$UNIT" >>"$LOG"
		exit 2
		;;
esac

if ! remove_our_metadata; then
	printf 'content_scope=%s state=query-unknown metadata=preserved\n' \
		"$UNIT" >>"$LOG"
	exit 2
fi
printf 'content_scope=%s invocation=%s state=empty\n' \
	"$UNIT" "$INVOCATION" >>"$LOG"
exit 0
