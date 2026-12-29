#!/bin/bash
# Bird stays a small UI process. ROCKNIX owns all hardware, service and content
# setup; this supervisor begins at the stable graphical boundary, adopts the
# original initramfs process and dispatches each request exactly once.

set -u

LAUNCHER=/flash/bird/bird-launcher
RUNNER=/flash/bird/run-content.sh
CONTENT_CLIENT=${BIRD_CONTENT_CLIENT:-/usr/bin/bird-scope}
CONTENT_DECLINED=75
INPUT_TESTER=/flash/bird/bird-input-tester
SUSPEND=/flash/bird/bird-suspend.sh
BLUETOOTH=/usr/bin/bird-bluetooth
LICENSES=/usr/bin/bird-licenses
CRASHLOG=/usr/bin/bird-crashlog
IMPORT_SAVES=/usr/lib/bird-import/import_screen.py
REQUEST=/run/bird/bird-launch-request
FIRST_FRAME=/run/bird/bird-first-frame-ready
HANDOFF_ACTION=/run/bird/bird-launch-action
EARLY_LOG=/run/bird/initramfs-launcher.log
EARLY_PID=/run/bird/initramfs-launcher.pid
PIDWAIT=/flash/bird/bird-pidwait
FIRST_GAME=${BIRD_FIRST_GAME:-/run/bird/first-game}
FIRST_GAME_LOG=${BIRD_FIRST_GAME_LOG:-/run/bird/log/bird-first-game}
RELEASE_ID=v0.0.0-unbuilt
LOG_DIR=/storage/bird-data/Bird/log
LOG=$LOG_DIR/stock-root-supervisor.log
LOG_BOOT_ID=$LOG_DIR/stock-root-supervisor.boot-id
FIRST_LOG=/run/bird/stock-root-supervisor.log
EARLY_LATEST=$LOG_DIR/early-initramfs-latest.log
SHUTDOWN_LOG=$LOG_DIR/shutdown-latest.log
CONTENT_STATE_DIR=/run/bird
NETWORK_OWNER=/run/bird/network-owner
PROCESS_PROC_ROOT=${BIRD_PROCESS_PROC_ROOT:-/proc}
CONTENT_SYSTEMCTL_PROGRAM=${BIRD_SYSTEMCTL_PROGRAM:-/usr/bin/systemctl}
CONTENT_TIMEOUT_PROGRAM=${BIRD_TIMEOUT_PROGRAM:-/usr/bin/timeout}
HEALTH_REASON=
BACKGROUND_NETWORK_CLEANUP_STATE=
BACKGROUND_NETWORK_CLEANUP_TOKEN=
BACKGROUND_NETWORK_CLEANUP_GUARD=
BACKGROUND_NETWORK_CLEANUP_LOG=
LAUNCHER_RESULT=0
EARLY_LAUNCHER_PID=
EARLY_ACCEPT_REASON=
EARLY_HEALTH_COMMITTED=0

uptime_now() {
	local uptime_path=${BIRD_UPTIME_PATH:-/proc/uptime}
	local uptime_value ignored
	[ -r "$uptime_path" ] && \
		IFS=' ' read -r uptime_value ignored <"$uptime_path" || uptime_value=unknown
	# A supplied prefix makes each shutdown marker a single log write.
	printf '%s%s\n' "${1-}" "$uptime_value"
}

classify_exit_status() {
	local status=$1 signal
	case "$status" in
		0) CONTENT_EXIT_CLASS=success ;;
		129|1[3-8][0-9]|19[0-2])
			signal=$((status - 128))
			case "$signal" in
				9) CONTENT_EXIT_CLASS=sigkill ;;
				15) CONTENT_EXIT_CLASS=sigterm ;;
				*) CONTENT_EXIT_CLASS=signal-$signal ;;
			esac
			;;
		*) CONTENT_EXIT_CLASS=exit-$status ;;
	esac
}

read_single_line_file() {
	local path=$1 trailing=
	SINGLE_LINE_VALUE=
	[ -s "$path" ] || return 1
	{
		# The producer contract includes a terminating newline. Reject a torn
		# final record and any second line instead of accepting a valid prefix.
		IFS= read -r SINGLE_LINE_VALUE || return 1
		if IFS= read -r trailing || [ -n "$trailing" ]; then
			return 1
		fi
	} <"$path"
}

# Development entry (bird-bench.py shutdown): run only the launcher's
# power-off or reboot request, exactly as the menu would, and report to the
# caller's stdout instead of the supervisor log.
REQUEST_MODE=
case "${1:-}" in
	--request-poweroff) REQUEST_MODE=poweroff ;;
	--request-reboot) REQUEST_MODE=reboot ;;
	# bird-standby, switching off with an empty battery (docs/LOW_BATTERY.md).
	--keep-saves) REQUEST_MODE=keep ;;
esac

# Only the stock service with its separate panel pre-start removed opts in.
if [ -z "$REQUEST_MODE" ] && [ "${BIRD_INLINE_PANEL:-}" = 1 ]; then
	unset BIRD_INLINE_PANEL
	. /flash/bird/first-frame-prep.sh || exit 1
fi

[ -d /run/bird ] && [ -d "$LOG_DIR" ] || mkdir -p /run/bird "$LOG_DIR"
IFS= read -r BOOT_ID_FULL </proc/sys/kernel/random/boot_id || BOOT_ID_FULL=
BOOT_ID=${BOOT_ID_FULL:0:8}
[ -n "$BOOT_ID" ] || BOOT_ID=unknown
# The last boot's logs stand under the names of this one's. Copying them runs
# three programs, and a game chosen early would wait for that. So this boot's
# first lines go to memory, and the copies are made once a menu is up. A power
# cut before that loses only those lines, never the last boot's.
LOGS_DUE=
EARLY_DUE=
settle_logs() {
	if [ -n "$LOGS_DUE" ]; then
		LOGS_DUE=
		case "$OLD_BOOT_ID" in
			????????)
				[ -s "$LOG" ] && cp -f "$LOG" \
					"$LOG_DIR/stock-root-supervisor-$OLD_BOOT_ID.log"
				[ -s "$EARLY_LATEST" ] && cp -f "$EARLY_LATEST" \
					"$LOG_DIR/early-initramfs-$OLD_BOOT_ID.log"
				if [ -s "$SHUTDOWN_LOG" ] && cp -f "$SHUTDOWN_LOG" \
					"$LOG_DIR/shutdown-$OLD_BOOT_ID.log"; then
					# A later forced reset must not attribute this older trace to
					# the boot that is starting now.
					: >"$SHUTDOWN_LOG"
				fi
				;;
		esac
		# A card that takes no log leaves it in memory.
		if { : >"$LOG"; } 2>/dev/null; then
			printf '%s\n' "$BOOT_ID" >"$LOG_BOOT_ID"
			exec >>"$LOG" 2>&1
			printf '%s\n' "$(<"$FIRST_LOG")"
		fi
	fi
	if [ -n "$EARLY_DUE" ]; then
		[ -f "$EARLY_LOG" ] && cp -f "$EARLY_LOG" "$EARLY_LATEST"
		[ "$EARLY_DUE" != ended ] || rm -f "$EARLY_PID"
		EARLY_DUE=
	fi
}

# Ended before a menu was up, mostly by a power off in the first game. That may
# not wait for the copies: one write, to the name the next start would give
# this log. The last boot's logs stay where they are, and the next start keeps them.
leave_logs() {
	[ -z "$LOGS_DUE" ] ||
		{ printf '%s\n' "$(<"$FIRST_LOG")" >"$LOG_DIR/stock-root-supervisor-$BOOT_ID.log"; } 2>/dev/null || :
}

if [ -z "$REQUEST_MODE" ]; then
OLD_BOOT_ID=
[ ! -r "$LOG_BOOT_ID" ] || IFS= read -r OLD_BOOT_ID <"$LOG_BOOT_ID" || :
if [ "$OLD_BOOT_ID" = "$BOOT_ID" ]; then
	exec >>"$LOG" 2>&1
else
	LOGS_DUE=1
	exec >>"$FIRST_LOG" 2>&1
fi
printf 'bird supervisor boot_id=%s release_id=%s start uptime=' \
	"$BOOT_ID" "$RELEASE_ID"
uptime_now
fi

# The first game is no child of ours. It still ends with us: PID 1 stops its
# owner as it stops us, and kills one that is stuck. We stay until it is gone.
stop_first_game() {
	local pid= start= began= result=
	[ -s "$FIRST_GAME" ] || return 0
	IFS=' ' read -r pid start began result <"$FIRST_GAME" || return 0
	[ -z "$result" ] || return 0
	systemctl --no-block stop bird-first-game
	"$PIDWAIT" --wait-exact "$pid" "$start"
}

supervisor_signal() {
	printf 'bird supervisor signal=%s uptime=' "$1"
	uptime_now
	stop_first_game
	leave_logs
	[ -z "${AFTER_GAME:-}" ] || after_game_keep
	exit 0
}
trap 'supervisor_signal TERM' TERM
trap 'supervisor_signal HUP' HUP
trap 'supervisor_signal INT' INT

poweroff_client() {
	/usr/bin/timeout --signal=TERM --kill-after=1s 3s \
		systemctl --no-block start poweroff.target
}

reboot_client() {
	/usr/bin/timeout --signal=TERM --kill-after=1s 3s \
		systemctl --no-block start reboot.target
}

# Fast shutdown (Stage 12 L2/L2p). Nothing runs in content when the launcher
# asks for power-off, so the only state worth an orderly step is the config
# checkpoint that bird-save-config.service ran from shutdown.target. Run that
# checkpoint here, then ask the manager for a forced power-off: systemd skips
# stopping each unit but systemd-shutdown still kills every process, syncs,
# unmounts or remounts read-only, and detaches the storage loop device before
# the kernel powers off. Touch ORDERED_SHUTDOWN_FLAG to walk the whole
# poweroff.target again (ABBA timing runs) without a rebuild.
ORDERED_SHUTDOWN_FLAG=${BIRD_ORDERED_SHUTDOWN_FLAG:-/storage/bird-data/Bird/dev/ordered-shutdown}
SAVE_CONFIG_PROGRAM=${BIRD_SAVE_CONFIG_PROGRAM:-/flash/bird/bird-save-config.sh}
BACKLIGHT_POWER=${BIRD_BACKLIGHT_POWER:-/sys/class/backlight/backlight/bl_power}
SHUTDOWN_MODE=

# Whether a program still runs in a game's or an app's group.
CONTENT_GROUPS=${BIRD_CONTENT_GROUPS:-/sys/fs/cgroup/system.slice}
RUNNING_GROUP=
content_running() {
	local group key value
	for group in "$CONTENT_GROUPS"/bird-content-*.scope/cgroup.events; do
		while read -r key value; do
			[ "$key:$value" = populated:1 ] || continue
			RUNNING_GROUP=$group
			return 0
		done 2>/dev/null <"$group"
	done
	return 1
}

# Whether the game with this ID still runs. An ID is the inode number of the
# game's group, twice (bird-scope.c).
claim_running() {
	local group key value inode
	for group in "$CONTENT_GROUPS"/bird-content-*.scope; do
		inode=$(stat -c %i "$group" 2>/dev/null) || continue
		printf -v inode '%016x%016x' "$inode" "$inode"
		[ "$inode" = "$1" ] || continue
		while read -r key value; do
			[ "$key:$value" != populated:1 ] || return 0
		done 2>/dev/null <"$group/cgroup.events"
	done
	return 1
}

# Work on a card that may no longer answer. A program stuck in the card's driver
# can't be killed, and whoever waits for it is stuck too. With KILL as its first
# signal `timeout` ends with the group and waits for nobody. Once a card was
# silent, a small file shows whether it answers again: then the work gets its
# full time, as a slow card is not a dead one. If not, the request goes on at once.
CARD_SILENT=${BIRD_CARD_SILENT:-/run/bird/shutdown-card-silent}
CARD_SILENT_LIMIT=${BIRD_CARD_SILENT_LIMIT:-5}
CARD_GIVEN_UP=
card_work() {
	local limit=$1 result=0
	shift
	[ -z "$CARD_GIVEN_UP" ] || return 1
	if [ -e "$CARD_SILENT" ]; then
		# shellcheck disable=SC2016
		/usr/bin/timeout --signal=KILL "${CARD_SILENT_LIMIT}s" /bin/sh -c '
			echo >"$1"; sync "$1"; rm -f "$1"' probe "${KEPT_SAVES%/*}/.card-answers" || result=$?
		if [ "$result" -eq 137 ]; then
			CARD_GIVEN_UP=1
			return 1
		fi
		rm -f "$CARD_SILENT"
		result=0
	fi
	/usr/bin/timeout --signal=KILL "${limit}s" "$@" || result=$?
	[ "$result" -ne 137 ] || : >"$CARD_SILENT"
	return "$result"
}

# What a game that has gone left in /run/bird/unsaved-ID holds up a power off, as
# RAM is the only place that has it. An empty folder is a game that crashed or was
# killed before it wrote anything. Anything else is copied to the card, under its
# own name and never over a save, whole or not at all. The ID is the number of the
# game's group, which comes back in other starts, so the start is in the name too.
KEPT_SAVES=${BIRD_KEPT_SAVES:-/storage/bird-data/Bird/unsaved}
KEPT_LIMIT=${BIRD_KEPT_LIMIT:-60}
SAVE_ROOM=${KEPT_SAVES%/*}/room-for-saves
claim_settled() {
	local id=$BOOT_ID-${1##*/unsaved-} file who=${PLAYER_LOST:+-}
	who=${who:-$PLAYER}
	[ -d "$1" ] && [ ! -L "$1" ] || return 1
	# The folder of a game that hangs. Its request was already refused and goes on.
	claim_running "${1##*/unsaved-}" && return 0
	for file in "$1"/* "$1"/.[!.]*; do
		[ -e "$file" ] || continue
		# shellcheck disable=SC2016
		card_work "$KEPT_LIMIT" /bin/sh -c '
			[ ! -d "$2/$3" ] || exit 0
			while :; do
				rm -rf "$2/new-$3"
				mkdir -p "$2" && cp -r "$1" "$2/new-$3" &&
					{ [ -z "$4" ] || [ -e "$2/new-$3/player" ] || printf "%s\n" "$4" >"$2/new-$3/player"; } && sync &&
					mv "$2/new-$3" "$2/$3" && exit 0
				rm -rf "$2/new-$3"
				# A full card has 64 MB held back for this (bird-room.h).
				[ -e "$5" ] && rm -f "$5" || exit 1
			done' keep "$1" "$KEPT_SAVES" "$id" "$who" "$SAVE_ROOM" || return 1
		printf 'bird shutdown kept an unwritten save=%s\n' "$KEPT_SAVES/$id"
		return 0
	done
	return 0
}

# The save's file name for the screen, without its folder and endings.
claim_name() {
	local name= file
	# A battery save alone that could not be written has no 0.path.
	for file in "$1"/*.path; do
		{ IFS= read -r -d '' name <"$file"; } 2>/dev/null || :
		break
	done
	name=${name##*/}
	name=${name%%$'\n'*}
	name=${name%.auto}
	name=${name%.*}
	printf '%s' "${name:0:44}"
}

# The menu is not up while a request runs, and a refusal must say why. The next
# request then goes on: otherwise only holding the power button would switch the
# handheld off, which loses the same.
SAVE_REFUSED=${BIRD_SAVE_REFUSED:-/run/bird/shutdown-refused-save}
tell_refused() {
	panel_wake
	[ -n "$REQUEST_MODE" ] ||
		/usr/bin/timeout 60s "$INPUT_TESTER" --notice "$1" "$2" || :
}

# What the card has of a claim that holds battery saves alone, which no writer ever marks
# `superseded`: the same bytes, a newer save, or neither (fails). A save dated later than $2,
# a file made just now, comes from a time when the clock was ahead, and isn't newer. The card
# may be dying: it gets a moment to answer (137 when it doesn't). Not through card_work, as
# its CARD_SILENT would stay, and then nobody waits for what is written to the start files.
CARD_ASK_LIMIT=${BIRD_CARD_ASK_LIMIT:-3}
battery_on_card() {
	local file save result answer=same
	[ ! -e "$1/0.path" ] || return 1
	for file in "$1"/*.path; do
		save= result=0
		{ IFS= read -r -d '' save <"$file"; } 2>/dev/null || :
		file=${file%path}data
		[ -n "$save" ] && [ -f "$file" ] || return 1
		# Not our output: one stuck in the card outlives KILL, and whoever reads us would wait for it.
		# shellcheck disable=SC2016
		/usr/bin/timeout --signal=KILL "${CARD_ASK_LIMIT}s" "$BASH" -c '
			[ -f "$1" ] || exit 3
			cmp -s "$1" "$2" && exit 0
			[ "$1" -nt "$2" ] && [ ! "$1" -nt "$3" ] || exit 3
			exit 2' ask "$save" "$file" "$2" >/dev/null || result=$?
		case "$result" in 0) ;; 2) answer=newer ;; *) return "$result" ;; esac
	done
	printf '%s' "$answer"
}

# A save that never reached the card, most likely a full one, would otherwise
# only be heard of at power off, perhaps hours of play later. Said once, after a
# game. A claim with a `job` is still the writer's. While one has a later save of
# the same game, an earlier failure waits, but only once: that one may land, and
# a game played again and again always has one. Without a failed claim this
# starts no program and no subshell.
# The menu isn't held up for a battery save that is there, or for one with a newer save there.
SAVE_TOLD=${BIRD_SAVE_TOLD:-/run/bird/save-told}
SAVE_WAITED=${BIRD_SAVE_WAITED:-/run/bird/save-waited}
MENU_NOTICE=${BIRD_MENU_NOTICE:-/run/bird/menu-notice}
save_notice() {
	local claim id file name answer silent= names= writing=$'\n' failed=()
	for claim in "$CONTENT_STATE_DIR"/unsaved-*; do
		id=${claim##*/unsaved-}
		[ -d "$claim" ] && [ ! -f "$claim/job" ] && [ ! -e "$claim/superseded" ] &&
			[ ! -e "$SAVE_TOLD-$id" ] || continue
		# An empty one is a game that crashed before it wrote anything.
		for file in "$claim"/*; do
			[ ! -e "$file" ] || claim_running "$id" || failed+=("$claim")
			break
		done
	done
	[ "${#failed[@]}" -gt 0 ] || return 0
	for claim in "$CONTENT_STATE_DIR"/unsaved-*; do
		[ ! -f "$claim/job" ] || writing+=$(claim_name "$claim")$'\n'
	done
	# A game that still closes behind the menu may be about to leave one.
	if [ -f "$CLOSING" ]; then
		while IFS= read -r name; do
			case "$name" in
				path=*)
					name=${name##*/} name=${name%.*}
					writing+=${name:0:44}$'\n'
					;;
			esac
		done <"$CLOSING"
	fi 2>/dev/null
	for claim in "${failed[@]}"; do
		id=${claim##*/unsaved-}
		name=$(claim_name "$claim")
		case "$writing" in
			*$'\n'"$name"$'\n'*)
				[ -e "$SAVE_WAITED-$id" ] || { : >"$SAVE_WAITED-$id"; continue; }
				;;
		esac
		# The writer marks this before it drops the claim that saved it.
		[ -d "$claim" ] && [ ! -e "$claim/superseded" ] || continue
		: >"$SAVE_TOLD-$id"
		answer=
		[ -n "$silent" ] || answer=$(battery_on_card "$claim" "$SAVE_TOLD-$id") || [ "$?" -ne 137 ] || silent=1
		case "$answer" in
			same) : >"$claim/superseded"; continue ;;
			newer)
				# It may lack what this one holds, so the menu says it, and a power off keeps it.
				printf 'warning 8000 save-not-on-card\n' >"$MENU_NOTICE.new" &&
					mv "$MENU_NOTICE.new" "$MENU_NOTICE" || :
				continue
				;;
		esac
		case $'\n'"$names" in *$'\n'"$name"$'\n'*) ;; *) names+=$name$'\n' ;; esac
	done
	[ -n "$names" ] || return 0
	/usr/bin/timeout 60s "$INPUT_TESTER" --notice 'A SAVE IS NOT ON THE CARD' \
		"$names"$'\nTHE CARD MAY BE FULL. MAKE ROOM.' || :
}

# Every unwritten save, for an empty battery: nothing refuses, as staying on
# would lose it. Fails when one could not be copied.
keep_saves() {
	local pending result=0
	CARD_GIVEN_UP=
	for pending in "$CONTENT_STATE_DIR"/unsaved-*; do
		[ -e "$pending" ] || [ -L "$pending" ] || continue
		claim_settled "$pending" || result=1
	done
	return "$result"
}

# A game that runs and can't be ended refuses, once per start.
GAME_REFUSED=${BIRD_GAME_REFUSED:-/run/bird/shutdown-refused-game}
game_refused_once() {
	[ ! -e "$GAME_REFUSED" ] && content_running || return 1
	: >"$GAME_REFUSED"
	printf 'bird shutdown refused open game=%s\n' "$RUNNING_GROUP"
	tell_refused 'A GAME IS STILL OPEN' 'CHOOSE IT AGAIN TO GO ON ANYWAY.'
}

select_shutdown_mode() {
	local pending refused=0 names=
	for pending in "$CONTENT_STATE_DIR"/unsaved-*; do
		if [ "${1:-}" = writing ] && [ -f "$pending/job" ]; then
			continue
		elif [ -e "$pending" ] || [ -L "$pending" ]; then
			# A game without a session record, which close_game can't see.
			game_refused_once && return 74
			claim_settled "$pending" && continue
			if [ -e "$SAVE_REFUSED-${pending##*/unsaved-}" ]; then
				printf 'bird shutdown goes on without save=%s\n' "$pending"
				continue
			fi
			: >"$SAVE_REFUSED-${pending##*/unsaved-}"
			printf 'bird shutdown refused pending save recovery=%s\n' "$pending"
			names+=$(claim_name "$pending")$'\n'
			refused=1
		fi
	done
	# All of them at once: one refusal, whatever their number.
	if [ "$refused" -eq 1 ]; then
		if [ -e "$CARD_SILENT" ]; then
			names+=$'\nTHE CARD DOES NOT ANSWER.'
		else
			names+=$'\nTHE CARD MAY BE FULL. MAKE ROOM.'
		fi
		tell_refused 'A SAVE IS NOT ON THE CARD' "$names"$'\n
CHOOSE IT AGAIN TO GO ON
WITHOUT THIS SAVE.'
		return 74
	fi
	if [ -e "$ORDERED_SHUTDOWN_FLAG" ]; then
		SHUTDOWN_MODE=ordered
	else
		SHUTDOWN_MODE=fast
	fi
}

# The playtime journal (docs/PLAYTIME.md): "g" a start, "e" its end, "q" a
# shutdown. Written only while an installed app says "use play-log", and with
# builtins, so no launch waits for another program. Without apps it is one
# failed open. /run/bird/playing holds the address while something runs.
APPS_LIST=${BIRD_APPS_LIST:-/storage/bird-data/Bird/apps/installed.tsv}
PLAY_LOG=${BIRD_PLAY_LOG:-/storage/bird-data/Bird/state/play-log}
PLAYING=${BIRD_PLAYING:-/run/bird/playing}

# Who is playing (docs/PLAYERS.md). The first person's files are where they always
# were, and a card without another player pays three lookups, behind the menu. For
# anyone else this puts their folders in place before anything can start a game.
# If that fails nothing starts, as it would write into the first person's saves.
PLAYERS=${BIRD_PLAYERS:-/usr/bin/bird-players}
PLAYER_CHOICE=${BIRD_PLAYER_CHOICE:-/storage/bird-data/Bird/state/player}
PLAYER_NOW=${BIRD_PLAYER_NOW:-/run/bird/player}
PLAYER=
PLAYER_LOST=
# For a request beside the supervisor: whose a save is that a power off keeps.
# "-" says that it is not known. No folder is touched.
player_known() {
	{ IFS= read -r PLAYER <"$PLAYER_NOW"; } 2>/dev/null || PLAYER=
	[ -n "$PLAYER" ] || [ ! -e "$PLAYER_CHOICE" ] || PLAYER=-
}
player_enter() {
	PLAYER=
	PLAYER_LOST=
	[ -e "$PLAYER_CHOICE" ] || [ -L "$PLAYER_CHOICE" ] || [ -e "$PLAYER_NOW" ] || return 0
	if ! "$PLAYERS" enter; then
		PLAYER_LOST=1
		printf 'bird player folders unavailable\n'
		return 0
	fi
	{ IFS= read -r PLAYER <"$PLAYER_NOW"; } 2>/dev/null || PLAYER=
	printf 'bird player=%s\n' "${PLAYER:-1}"
}
# Whether this may start now. $1 is the request's kind, or --portmaster.
player_may_start() {
	if [ -n "$PLAYER_LOST" ]; then
		"$INPUT_TESTER" --notice 'WHO IS PLAYING?' \
			$'YOUR SAVES ARE SAFE, BUT NOT READY.\nCHOOSE YOUR NAME IN SETTINGS > PROFILES.' || :
		return 1
	fi
	case "$PLAYER:$1" in
		guest:3|guest:--portmaster)
			"$INPUT_TESTER" --notice 'NOT FOR GUESTS' \
				$'PORTS KEEP ONE SET OF SAVES FOR ALL.\nA GUEST COULD PLAY OVER YOURS.' || :
			return 1
			;;
	esac
}
# A reading says the battery is as good as empty (docs/LOW_BATTERY.md): the
# file is there only in a build with that switch on. $1 as above.
battery_may_start() {
	case "$1" in [1-5]) ;; *) return 0 ;; esac
	"$INPUT_TESTER" --notice 'BATTERY EMPTY' 'PLUG IN.' || :
	return 1
}
# The card did not store something it was given (tools/system/bird-refuses.h).
# Asked until the answer is to play, then not again in this start. Without an
# answer, such as from a kit that can't draw, the game starts.
CARD_ASKED=
card_may_start() {
	local what= say='The card failed to save something. Copy your saves to a computer, then use a new card.'
	case "$1" in [1-5]|--portmaster) ;; *) return 0 ;; esac
	[ -z "$CARD_ASKED" ] || return 0
	{ read -r what <"${CARD_REFUSES:-/run/bird/card-refuses}"; } 2>/dev/null || :
	# The card is good, only what is on it is damaged, as after pulled power.
	[ "$what" != files ] || say='Nothing can be saved, because files on the card are damaged. Copy your saves to a computer and repair the card there. If this happens again, use a new card.'
	"$GAME_NOTICE_PROGRAM" confirm "SAVES MAY BE LOST" "$say" \
		'PLAY ANYWAY' 'BACK' >/dev/null || [ "$?" -ne 1 ] || return 1
	CARD_ASKED=1
}
# The installed list is read once for each start of something: without apps
# that is the one failed open it costs.
APPS_TEXT=
read_apps() {
	APPS_TEXT=
	{ IFS= read -r -d '' APPS_TEXT <"$APPS_LIST"; } 2>/dev/null || :
}
play_enabled() {
	case "$APPS_TEXT" in *$'\tplay-log\n'*) return 0 ;; esac
	return 1
}
play_note() {
	local up= ignored who=
	play_enabled || return 0
	IFS='. ' read -r up ignored <"${BIRD_UPTIME_PATH:-/proc/uptime}" || return 0
	# "u" says who starts what the next line names. The first person is not named.
	[ "$1" != g ] || [ -z "$PLAYER" ] ||
		printf -v who '\nu %s %s %(%s)T %s' "$BOOT_ID" "$up" -1 "$PLAYER"
	{ printf '%s\n%s %s %s %(%s)T%s\n' "$who" "$1" "$BOOT_ID" "$up" -1 "${2:+ $2}" >>"$PLAY_LOG"; } 2>/dev/null || :
	case "$1" in
		g) printf '%s\n' "$2" >"$PLAYING" || : ;;
		e) : >"$PLAYING" || : ;;
	esac
}

# Screen limits, only with that app and a limit set. The gate may refuse a
# start; the watcher sleeps beside it until the limit is near. No game is ever
# closed. After it, finished days move into the app's totals.
PLAY_LIMIT=${BIRD_PLAY_LIMIT:-/storage/bird-data/Bird/state/play-limit}
PLAY_LIMITER=${BIRD_PLAY_LIMITER:-/usr/bin/bird-playlimit}
PLAY_WATCH=
play_limit_begin() {
	local result=0
	PLAY_WATCH=
	play_enabled && [ -f "$PLAY_LIMIT" ] && [ -x "$PLAY_LIMITER" ] || return 0
	"$PLAY_LIMITER" gate || result=$?
	# A gate that failed for any other reason locks nobody out.
	[ "$result" -ne 10 ] || return 1
	"$PLAY_LIMITER" watch </dev/null >/dev/null 2>&1 &
	PLAY_WATCH=$!
}
play_limit_end() {
	[ -n "$PLAY_WATCH" ] || return 0
	kill "$PLAY_WATCH" 2>/dev/null || :
	wait "$PLAY_WATCH" 2>/dev/null || :
	PLAY_WATCH=
	nice -n 19 "$PLAY_LIMITER" fold </dev/null >/dev/null 2>&1 &
}

# What installed apps do after a game, such as syncing saves (docs/APPS.md,
# "on after-game"). Nothing of them is touched until the next menu has been up
# for a while, and bird-scope then opens only those that are set up. Stopped
# before anything else runs, and by standby (bird-standby.c).
# After a switch there are several games, a line each, one after the other. What
# was stopped before its end is done after the next menu, also when that is the
# one after the next start (after_game_keep).
AFTER_GAME=
AFTER_KEPT=${BIRD_AFTER_KEPT:-/storage/.config/bird-after-game}
AFTER_LOADED=
AFTER_PID=
AFTER_GAME_DELAY=${BIRD_AFTER_GAME_DELAY:-5}
AFTER_GROUP=/sys/fs/cgroup/system.slice/bird-hook-after-game.scope
AFTER_HOMES=${BIRD_APP_HOMES:-/storage/.config/bird-apps}
# Ends with 20 and the number of games that are done. Any other end, by a signal
# or a fault, says that none is.
after_games() {
	# $! names the last child from the moment it exists. Before the first it is
	# the supervisor's, such as the menu.
	local address finished=0 dark= before=${!:-}
	trap '[ "${!:-}" = "$before" ] || kill "$!" 2>/dev/null || :; wait; exit "$((finished + 20))"' TERM
	sleep "$AFTER_GAME_DELAY" &
	wait "$!"
	# Its last save may still be on its way.
	while [ -e "$CLOSING" ]; do
		sleep 1 &
		wait "$!"
	done
	[ ! -e "$AFTER_KEPT" ] || rm -f "$AFTER_KEPT"
	while IFS= read -r address; do
		# Standby came first, and it ends only what already runs.
		{ IFS= read -r dark <"$BACKLIGHT_POWER"; } 2>/dev/null || :
		[ "$dark" != 4 ] && [ "$finished" -lt 99 ] || break
		"$CONTENT_CLIENT" hook after-game "$address" </dev/null &
		# 75: standby ended it.
		wait "$!" || [ "$?" -ne 75 ] || break
		finished=$((finished + 1))
	done <<<"$1"
	exit "$((finished + 20))"
}
# What a switch-off left, once: behind the first menu, or before a switch-off that
# comes sooner writes the file again. One failed open without it.
after_game_load() {
	local kept=
	[ -z "$AFTER_LOADED" ] || return 0
	AFTER_LOADED=1
	{ IFS= read -r -d '' kept <"$AFTER_KEPT"; } 2>/dev/null || :
	[ -n "$kept" ] || return 0
	AFTER_GAME=${kept%$'\n'}${AFTER_GAME:+$'\n'$AFTER_GAME}
	read_apps
}
after_game_start() {
	after_game_load
	[ -n "$AFTER_GAME" ] || return 0
	case "$APPS_TEXT" in
		*$'\tafter-game\t'*) ;;
		*) AFTER_GAME=; return 0 ;;
	esac
	[ -x "$CONTENT_CLIENT" ] || return 0
	after_games "$AFTER_GAME" >/dev/null 2>&1 &
	AFTER_PID=$!
}
after_game_stop() {
	[ -n "$AFTER_PID" ] || return 0
	# The starter first, so it can't start anything behind the stop.
	after_game_end
	[ ! -e "$AFTER_GROUP" ] || "$CONTENT_CLIENT" hook stop after-game || :
}
after_game_end() {
	local finished=0
	[ -n "$AFTER_PID" ] || return 0
	kill "$AFTER_PID" 2>/dev/null || :
	wait "$AFTER_PID" 2>/dev/null || finished=$?
	AFTER_PID=
	[ "$finished" -ge 20 ] && [ "$finished" -lt 120 ] || finished=20
	finished=$((finished - 20))
	while [ "$finished" -gt 0 ] && [ -n "$AFTER_GAME" ]; do
		case "$AFTER_GAME" in
			*$'\n'*) AFTER_GAME=${AFTER_GAME#*$'\n'} ;;
			*) AFTER_GAME= ;;
		esac
		finished=$((finished - 1))
	done
}
# Switching off: what is still to do goes on the card, if an app is set up for
# it. The programs themselves are PID 1's to end, so nothing waits for them.
after_game_keep() {
	local key id event flag program
	after_game_end
	[ -n "$AFTER_GAME" ] || return 0
	after_game_load
	case "$APPS_TEXT" in *$'\tafter-game\t'*) ;; *) return 0 ;; esac
	while IFS=$'\t' read -r key id event flag program; do
		[ "$key:$event" = on:after-game ] && [ -n "$program" ] && [ -e "$AFTER_HOMES/$id/$flag" ] || continue
		{ printf '%s\n' "$AFTER_GAME" >"$AFTER_KEPT"; } 2>/dev/null || :
		return 0
	done <<<"$APPS_TEXT"
}

# Box art by itself (docs/SCRAPER.md#by-itself). Without the app both are one
# missing file.
ART_ASK=${BIRD_ART_ASK:-/run/bird/art-ask}
ART_GROUP=${BIRD_ART_GROUP:-/sys/fs/cgroup/system.slice/bird-hook-fetch.scope}
# Before a game: what fetches pictures is killed, and nothing waits for it to
# die. One write, no program, and one failed open when nothing fetched. What it
# keeps on the card is safe against a cut at any point (apps/scraper/store.h).
art_stop() {
	[ ! -e "$ART_GROUP" ] || { echo 1 >"$ART_GROUP/cgroup.kill"; } 2>/dev/null || :
	jobs_stop
}

# Long jobs behind the menu (docs/BACKGROUND_JOBS.md). One glob without any.
# Stopped like the above, and started again with the next menu.
JOBS_DIR=${BIRD_JOBS_DIR:-/storage/.config/bird-jobs}
JOBS_GROUP=${BIRD_JOBS_GROUP:-/sys/fs/cgroup/system.slice/bird-hook-jobs.scope}
JOBS_DELAY=${BIRD_JOBS_DELAY:-5}
# Empty: no. The runner starts beside us, so a game chosen before the menu was
# up can come before its group is there to kill. It looks here once it is in it.
# What stands there is the release, for a page of the menu that had the runner rest.
JOBS_MAY=${BIRD_JOBS_MAY:-/run/bird/jobs-may}
# While a page rests the runner, its release stands here and jobs_again would put it
# back: a stop empties this too, and first. The other way round a jobs_again between
# the two would leave its release in JOBS_MAY.
JOBS_REST=${BIRD_JOBS_REST:-/run/bird/jobs-rest}
jobs_stop() {
	[ ! -s "${JOBS_REST-}" ] || { : >"$JOBS_REST"; } 2>/dev/null || :
	[ ! -s "${JOBS_MAY-}" ] || { : >"$JOBS_MAY"; } 2>/dev/null || :
	[ ! -e "${JOBS_GROUP-}" ] || { echo 1 >"$JOBS_GROUP/cgroup.kill"; } 2>/dev/null || :
}
# The word that they may run is written before the menu starts: a page that comes
# back with it asks for a rest at once, and there has to be something to rest.
JOBS_ALLOWED=
jobs_allow() {
	local job
	JOBS_ALLOWED=
	for job in "$JOBS_DIR"/*; do
		[ -e "$job" ] || return 0
		break
	done
	[ -x "$CONTENT_CLIENT" ] || return 0
	{ echo "/flash/bird-releases/$RELEASE_ID" >"$JOBS_MAY"; } 2>/dev/null || :
	JOBS_ALLOWED=1
}
jobs_start() {
	[ -n "${JOBS_ALLOWED-}" ] || jobs_allow
	[ -n "${JOBS_ALLOWED-}" ] || return 0
	JOBS_ALLOWED=
	"$CONTENT_CLIENT" jobs run "/flash/bird-releases/$RELEASE_ID" "$JOBS_DELAY" </dev/null >/dev/null 2>&1 &
}
# Between a screen that had Wi-Fi and the menu, once: by itself or not?
art_ask() {
	[ -e "$ART_ASK" ] || return 0
	rm -f "$ART_ASK"
	"$CONTENT_CLIENT" hook ask </dev/null || :
}

# A game that just closed may still be writing its state behind the menu. The
# screen is already dark. A save that failed keeps its claim, so the second
# check refuses and lights the panel again.
WRITE_LIMIT=${BIRD_WRITE_LIMIT:-100}
finish_saves() {
	local job waiting=0
	for job in "$CONTENT_STATE_DIR"/unsaved-*/job; do
		[ ! -f "$job" ] || waiting=$((waiting + 1))
	done
	# With nobody's folders in place a save would go to the first person's. It is
	# kept beside the saves instead (docs/PLAYERS.md).
	if [ "$waiting" -gt 0 ] && [ -z "$PLAYER_LOST" ] && [ "$PLAYER" != - ]; then
		# The writer gives up on a save after two tries of 45 s.
		card_work "$((WRITE_LIMIT * waiting))" "$CONTENT_CLIENT" save
		uptime_now 'bird background saves finished uptime='
	fi
	select_shutdown_mode
}

backlight_power() {
	# FB_BLANK_POWERDOWN (4) turns the panel light off at once without
	# touching the saved brightness level; 0 (unblank) restores it.
	[ -w "$BACKLIGHT_POWER" ] || return 0
	printf '%s\n' "$1" >"$BACKLIGHT_POWER" 2>/dev/null || :
}

# The panel sleeps 120 ms before its power may go, and the kernel waits for that
# last of all. Asked for at the press, the wait runs beside everything else.
# Off until a unit has shown it: the file turns it on until the next start
# (docs/POWER_OFF.md).
PANEL_BLANK=${BIRD_PANEL_BLANK:-/sys/class/graphics/fb0/blank}
PANEL_EARLY=${BIRD_PANEL_EARLY:-/run/bird/panel-early}
PANEL_PID=
panel_sleep() {
	[ -e "$PANEL_EARLY" ] && [ -w "$PANEL_BLANK" ] || return 0
	{ printf '4\n' >"$PANEL_BLANK"; } 2>/dev/null &
	PANEL_PID=$!
}
# After a refusal: the picture first, then the light.
panel_wake() {
	if [ -n "$PANEL_PID" ]; then
		wait "$PANEL_PID" || :
		PANEL_PID=
		{ printf '0\n' >"$PANEL_BLANK"; } 2>/dev/null || :
	fi
	backlight_power 0
}

# The usual case, settings the same as their copy, without starting a program.
# Zero bytes, an empty file or any difference are the script's.
CONFIG_SOURCE=${BIRD_CONFIG_SOURCE:-/storage/.config/system/configs/system.cfg}
checkpoint_unchanged() {
	local LC_ALL=C source= copy=
	IFS= read -r -d '' source <"$CONFIG_SOURCE" && return 1
	IFS= read -r -d '' copy <"$CONFIG_SOURCE.backup" && return 1
	[ -n "$source" ] && [ "$source" = "$copy" ]
} 2>/dev/null

fast_checkpoint() {
	if checkpoint_unchanged; then
		{
			uptime_now 'Bird fixed shutdown save start uptime='
			uptime_now $'config stage=compare result=unchanged\nBird fixed shutdown save ready uptime='
		} >>"$SHUTDOWN_LOG"
		return 0
	fi
	# The script logs its own stages to the shutdown log. Its failure must not
	# keep the device on: the previous checkpoint stays intact by design.
	[ -x "$SAVE_CONFIG_PROGRAM" ] || return 0
	/usr/bin/timeout --signal=TERM --kill-after=1s 15s \
		"$SAVE_CONFIG_PROGRAM" || :
}

# bird-init's own client gives up after two seconds each way.
fast_poweroff_client() {
	fast_checkpoint
	systemctl --force poweroff
}

fast_reboot_client() {
	fast_checkpoint
	systemctl --force reboot
}

# Transition boost (Stage 12): every launch and return runs at full CPU speed
# and the configured governor (system.cpugovernor, ondemand by default) comes
# back only after the replacement launcher's first interactive frame, in the
# background. Idle menu and in-game power policy are unchanged.
CPU_GOVERNOR=${BIRD_CPU_GOVERNOR_PATH:-/sys/devices/system/cpu/cpufreq/policy0/scaling_governor}
PERFORMANCE_PROGRAM=${BIRD_PERFORMANCE_PROGRAM:-/flash/bird/bird-fixed-performance.sh}
TRANSITION_BOOSTED=0

transition_boost() {
	[ -w "$CPU_GOVERNOR" ] || return 0
	printf 'performance\n' >"$CPU_GOVERNOR" 2>/dev/null || return 0
	TRANSITION_BOOSTED=1
}

transition_settle() {
	[ "$TRANSITION_BOOSTED" -eq 1 ] || return 0
	TRANSITION_BOOSTED=0
	"$PERFORMANCE_PROGRAM" governor </dev/null >/dev/null 2>&1 &
}

# A port that was left may still close behind the menu (tools/system/bird-behind.h).
# Everything else that waits for a game's end finds its file among the runners'.
# Only the menu comes beside it, and the menu waits by itself with what is chosen
# there. This asks once more before anything begins, for what the menu can't know:
# one that crashed, a battery that is empty. It costs one look for a file, takes
# over from an owner that died, and fails when the port is still there after 27 s.
CLOSING=${BIRD_CLOSING:-$CONTENT_STATE_DIR/content-runner-closing.state}
closing_wait() {
	local result=0
	[ -e "$CLOSING" ] || [ -L "$CLOSING" ] || return 0
	/usr/bin/timeout --signal=TERM --kill-after=1s 30s "$CONTENT_CLIENT" closed || result=$?
	uptime_now "bird waited for a closing game result=$result uptime="
	return "$result"
}

# The menu only waits for the file to go, and who removes it may die like any program.
# So this stands by beside each menu that comes while a port closes, takes over then,
# and ends after 27 s.
closing_watch() {
	[ -e "$CLOSING" ] || return 0
	"$CONTENT_CLIENT" closed </dev/null >/dev/null 2>&1 &
}

# A game still open: end it as its exit buttons do, before anything else. PID 1's
# TERM would reach it and its owner, which sends its own, and a second one ends
# RetroArch in the middle of its save (docs/POWER_OFF.md). The menu has no game
# open, so this costs it one look. Only a game that is there and got no clear
# answer refuses, never a record that was left behind, and only once per start:
# otherwise nothing but holding the power button would help.
SESSION_RECORD=${BIRD_SESSION_PID:-/run/bird/content-session.pid}
EXIT_PROGRAM=${BIRD_EXIT_PROGRAM:-/flash/bird/bird-fixed-control-exit.sh}
SWITCH_STOP=${BIRD_SWITCH_STOP:-/run/bird/switch-stop}
close_game() {
	local result
	# No other game may follow one that ends from here on.
	: >"$SWITCH_STOP" || :
	if [ -e "$CLOSING" ]; then
		closing_wait
		result=$?
	else
		[ -e "$SESSION_RECORD" ] || return 0
		/usr/bin/timeout --signal=TERM --kill-after=1s 27s "$EXIT_PROGRAM"
		result=$?
		uptime_now "bird shutdown closed the open game result=$result uptime="
	fi
	# 1: killed, and only a card that does not answer holds it. PID 1 has its own
	# limits for that, and refusing would save nothing.
	[ "$result" -ne 1 ] || : >"$GAME_REFUSED"
	case "$result" in 0|1) return 0 ;; esac
	if game_refused_once; then
		rm -f "$SWITCH_STOP"
		return 74
	elif [ -e "$GAME_REFUSED" ] && content_running; then
		printf 'bird shutdown goes on, refused once open game=%s\n' "$RUNNING_GROUP"
	fi
	return 0
}

# The look chosen on the page starts from the second start on (docs/CHOICES.md):
# it is put in place at a power off or restart, so no start waits for it. The
# file is there until then; after that this is one failed open. Never on a card
# that stopped answering: whoever waits for that one is stuck too.
THEMES=${BIRD_THEMES:-/flash/bird-releases/$RELEASE_ID/update/themes.py}
START_LOOK=${BIRD_START_LOOK:-/storage/bird-data/Bird/state/start-look}
# The launcher says that this start began with the welcome's program.
WELCOME_STARTED=${BIRD_WELCOME_STARTED:-/run/bird/welcome-start}
HOME_RETRY=${BIRD_HOME_RETRY:-/storage/bird-data/Bird/state/home-retry}
HOME_QUIET=${BIRD_HOME_QUIET:-/storage/bird-data/Bird/state/home-quiet}
HOME_SEEN=${BIRD_HOME_SEEN:-/run/bird/home-quiet}
# The start is given a changed Home beside the menu (docs/MENU.md). Nothing
# else locks the start files, so whatever comes next waits for it, except a
# game: that writes none of them, and the writing goes on beside it. A card that
# stopped answering is not waited for, and one that stops meanwhile holds
# nothing up for longer than the limit (KILL first, as in card_work).
HOME_WRITER=
HOME_LATER=1
HOME_TURN=
HOME_TURNS=${BIRD_HOME_TURNS:-/run/bird/home-turn}
HOME_DELAY=${BIRD_HOME_DELAY:-10}
START_WORDS=${BIRD_START_WORDS:-/proc/cmdline}
# THEME_WRITING names the theme being written. 3: a game ran beside it and the
# card could not be judged, so it is written again (themes.py write).
home_write_wait() {
	[ -n "$HOME_WRITER" ] || return 0
	local result=0
	if [ -n "${HOME_TURN:-}" ]; then
		# home_watch has not begun: its turn is taken from it, and nothing waits.
		set -C
		if { : >"$HOME_TURN"; } 2>/dev/null; then HOME_WRITER=; else HOME_LATER=; fi
		set +C
		HOME_TURN=
		[ -n "$HOME_WRITER" ] || return 0
	fi
	[ -e "$CARD_SILENT" ] || wait "$HOME_WRITER" 2>/dev/null || result=$?
	if [ -n "${THEME_WRITING:-}" ]; then
		case "$result" in
			0) ;;
			# A choice made since comes first.
			3) [ -n "${THEME_WRITE:-}" ] || { THEME_WRITE=$THEME_WRITING THEME_AGAIN=1; } ;;
			*) THEME_FAILED=1 ;;
		esac
	fi
	HOME_WRITER= THEME_WRITING=
}
# Before switching off: what a game put off is written now that it is closed.
theme_write_again() {
	[ -n "${THEME_AGAIN:-}" ] || return 0
	theme_write_start
	home_write_wait
}
# The start's menu left word that its first picture had other roots than the card,
# and the card has not been told yet. Without that this is one failed test.
home_is_new() {
	local seen had=-
	[ -e "$HOME_SEEN" ] || return 1
	{ read -r seen <"$HOME_SEEN"; } 2>/dev/null || return 1
	{ read -r had <"$HOME_QUIET"; } 2>/dev/null || :
	[ "$seen" != "$had" ]
}
home_write_start() {
	home_write_wait
	nice -n 19 /usr/bin/timeout --signal=KILL 120s python3 -B "$THEMES" home </dev/null &
	HOME_WRITER=$!
}
# Once a start, behind the first menu that stays up this long: by then it has read
# the card and said whether its first picture was right. Most first menus stay
# until the power goes, so waiting for the next one would never write anything.
# Whoever makes the turn's file first has it: this, or the menu's next action,
# which then waits for nothing. A trial from memory writes no start files.
home_watch() {
	[ -n "$HOME_LATER" ] && [ -z "$HOME_WRITER" ] || return 0
	HOME_TURN=$HOME_TURNS.$$.$SECONDS.$RANDOM
	(
		trap - TERM HUP INT
		sleep "$HOME_DELAY"
		set -C
		{ : >"$HOME_TURN"; } 2>/dev/null || { rm -f "$HOME_TURN"; exit 0; }
		{ read -r words <"$START_WORDS"; } 2>/dev/null || words=
		case " $words " in *' bird.trial=1 '*) exit 0 ;; esac
		[ -e "$HOME_RETRY" ] || home_is_new || exit 0
		exec nice -n 19 /usr/bin/timeout --signal=KILL 120s python3 -B "$THEMES" home again
	) </dev/null &
	HOME_WRITER=$!
}
use_start_look() {
	local look=
	[ -z "$CARD_GIVEN_UP" ] && [ ! -e "$CARD_SILENT" ] || return 0
	{ read -r look <"$START_LOOK"; } 2>/dev/null || :
	[ -n "$look" ] || [ -e "$WELCOME_STARTED" ] || return 0
	card_work 120 python3 -B "$THEMES" start || :
}

# Tells PID 1 that a power off (50) or a restart (51) begins, or that it was refused
# (52). It watches the card meanwhile: pulled while the last things are written, there
# is no program left to ask with, and the menu came back from memory (bird-init.c). A
# signal needs no program and nobody waits for it.
INIT_PID=${BIRD_INIT_PID:-1}
leaving() { kill "-$1" "$INIT_PID" 2>/dev/null || :; }

# After an ask that failed. 126 and more: the program itself could not run, as from a
# card that was pulled. Linux may see that only a moment later, and PID 1 then switches
# off. The light stays out until then, so the menu doesn't show once more.
not_leaving() {
	leaving 52
	[ "$1" -lt 126 ] || read -rt "${BIRD_CARD_GONE_WAIT:-3}" _ <> <(:) || :
	panel_wake
}

request_reboot() {
	local result
	CARD_GIVEN_UP=
	close_game || return $?
	select_shutdown_mode writing || return $?
	leaving 51
	uptime_now "bird reboot requested mode=$SHUTDOWN_MODE uptime="
	if [ "$SHUTDOWN_MODE" = fast ]; then
		backlight_power 4
		panel_sleep
		transition_boost
	fi
	settle_logs
	read_apps
	play_note q
	finish_saves || { result=$?; leaving 52; return "$result"; }
	after_game_keep
	home_write_wait
	theme_write_again
	use_start_look
	if [ "$SHUTDOWN_MODE" = fast ]; then
		fast_reboot_client
	else
		reboot_client
	fi
	result=$?
	if [ "$result" -eq 0 ]; then
		uptime_now 'bird reboot dispatch ready uptime='
		exit 0
	fi
	not_leaving "$result"
	uptime_now "bird reboot dispatch failed result=$result; resuming launcher uptime="
	return "$result"
}

# The plain goodbye's program (launcher/bird-goodbye.h). No build ships it yet.
GOODBYE=${BIRD_GOODBYE:-/flash/bird/bird-goodbye}

# The picture for the time switching off takes anyway (bird-goodbye.h): the
# look's own program beside its menu, or the plain one. It is never waited for.
# Fails when there is none, as in every build so far, or none is ready.
goodbye_start() {
	local own=${LAUNCHER%/*}/goodbye
	# A theme chosen in the early menu may not be known yet: then the plain one.
	# Its folder is not waited for, and settle_launcher's line stays unread.
	[ "$LAUNCHER" != "$OUR_LAUNCHER" ] && [ -x "$own" ] || own=$GOODBYE
	[ -x "$own" ] || return 1
	"$own" </dev/null >/dev/null 2>&1 &
}
request_poweroff() {
	local result
	CARD_GIVEN_UP=
	close_game || return $?
	select_shutdown_mode writing || return $?
	leaving 50
	# Perceived shutdown ends when the light goes out: do it before any I/O.
	[ "$SHUTDOWN_MODE" = ordered ] || { [ "${1:-}" = menu ] && goodbye_start; } ||
		{ backlight_power 4; panel_sleep; }
	settle_logs
	uptime_now "Bird shutdown requested boot_id=$BOOT_ID mode=$SHUTDOWN_MODE uptime=" \
		>"$SHUTDOWN_LOG"
	[ "$SHUTDOWN_MODE" = ordered ] || transition_boost
	read_apps
	play_note q
	finish_saves || { result=$?; leaving 52; return "$result"; }
	after_game_keep
	home_write_wait
	theme_write_again
	use_start_look
	if [ "$SHUTDOWN_MODE" = fast ]; then
		fast_poweroff_client
	else
		poweroff_client
	fi
	result=$?
	if [ "$result" -eq 0 ]; then
		uptime_now "Bird shutdown dispatch ready boot_id=$BOOT_ID uptime=" \
			>>"$SHUTDOWN_LOG"
		exit 0
	fi
	not_leaving "$result"
	uptime_now "Bird shutdown dispatch failed boot_id=$BOOT_ID exit=$result uptime=" \
		>>"$SHUTDOWN_LOG"
	uptime_now "bird shutdown dispatch failed result=$result; resuming launcher uptime="
	return "$result"
}

if [ -n "$REQUEST_MODE" ]; then
	exec 2>&1
	uptime_now "bird dev request=$REQUEST_MODE uptime="
	player_known
	if [ "$REQUEST_MODE" = keep ]; then
		keep_saves
	elif [ "$REQUEST_MODE" = poweroff ]; then
		request_poweroff
	else
		request_reboot
	fi
	exit "$?"
fi

content_process_identity_status() {
	local pid=$1 expected_start=$2 record tail state
	if [ ! -e "$PROCESS_PROC_ROOT/$pid/stat" ]; then
		return 1
	fi
	[ -r "$PROCESS_PROC_ROOT/$pid/stat" ] || return 2
	if ! IFS= read -r record <"$PROCESS_PROC_ROOT/$pid/stat"; then
		[ ! -e "$PROCESS_PROC_ROOT/$pid/stat" ] && return 1
		return 2
	fi
	case "$record" in
		*") "*) tail=${record##*) } ;;
		*) return 2 ;;
	esac
	state=${tail%% *}
	set -- $tail
	[ "$#" -ge 20 ] || return 2
	[ "${20}" = "$expected_start" ] || return 1
	[ -n "$state" ] || return 2
	[ "$state" != Z ] || return 1
	return 0
}

content_cleanup_guard_active() {
	local unit=$1 active
	active=$("$CONTENT_TIMEOUT_PROGRAM" --signal=TERM --kill-after=0.5s 1s \
		"$CONTENT_SYSTEMCTL_PROGRAM" show --property=ActiveState --value \
		"$unit" 2>/dev/null) || return 1
	case "$active" in
		active|activating) return 0 ;;
	esac
	return 1
}

content_network_owner_matches() {
	local expected=$1 owner= trailing=
	[ -f "$NETWORK_OWNER" ] && [ ! -L "$NETWORK_OWNER" ] || return 1
	{
		IFS= read -r owner || return 1
		if IFS= read -r trailing || [ -n "$trailing" ]; then
			return 1
		fi
	} <"$NETWORK_OWNER"
	[ "$owner" = "$expected" ]
}

content_cleanup_is_background_network() {
	local state=$1 line runner_pid runner_start token guard_unit session_log
	local identity_status=0
	local -a fields=()
	[ -f "$state" ] && [ ! -L "$state" ] || return 1
	while :; do
		line=
		if IFS= read -r line; then
			fields+=("$line")
		elif [ -n "$line" ]; then
			return 1
		else
			break
		fi
	done <"$state"
	[ "${#fields[@]}" -eq 16 ] || return 1
	runner_pid=${fields[4]#runner_pid=}
	runner_start=${fields[5]#runner_start_ticks=}
	token=$BOOT_ID-$runner_pid-$runner_start
	guard_unit=bird-content-guard-$BOOT_ID-$runner_pid-$runner_start.service
	session_log=${fields[15]#session_log=}
	case "$runner_pid:$runner_start" in
		*[!0-9:]*|*:|:*) return 1 ;;
	esac
	[ "${fields[0]}" = version=2 ] &&
		[ "${fields[1]}" = armed=1 ] &&
		[ "${fields[2]}" = "session_token=$token" ] &&
		[ "${fields[3]}" = "boot_id=$BOOT_ID_FULL" ] &&
		[ "${fields[4]}" = "runner_pid=$runner_pid" ] &&
		[ "${fields[5]}" = "runner_start_ticks=$runner_start" ] &&
		[ "${fields[6]}" = scope_expected=0 ] &&
		[ "${fields[7]}" = scope_unit= ] &&
		[ "${fields[8]}" = scope_invocation=none ] &&
		[ "${fields[9]}" = scope_runner_pid= ] &&
		[ "${fields[10]}" = scope_runner_start_ticks= ] &&
		[ "${fields[11]}" = sway_owned=0 ] &&
		[ "${fields[12]}" = network_owned=1 ] &&
		[ "${fields[13]}" = cleanup_mode=background-network-active ] &&
		[ "${fields[14]}" = "guard_unit=$guard_unit" ] &&
		[ "${fields[15]}" = "session_log=$session_log" ] &&
		[ "$state" = "$CONTENT_STATE_DIR/content-runner-$token.state" ] &&
		content_network_owner_matches "$token" || return 1
	case "$session_log" in
		/storage/bird-data/Bird/log/stock-root-content-"$BOOT_ID"-*-portmaster.log) ;;
		*) return 1 ;;
	esac
	case "$session_log" in
		*..*|*[[:cntrl:]]*) return 1 ;;
	esac
	content_process_identity_status "$runner_pid" "$runner_start" ||
		identity_status=$?
	[ "$identity_status" -eq 1 ] || return 1
	content_cleanup_guard_active "$guard_unit" || return 1
	BACKGROUND_NETWORK_CLEANUP_TOKEN=$token
	BACKGROUND_NETWORK_CLEANUP_GUARD=$guard_unit
	BACKGROUND_NETWORK_CLEANUP_LOG=$session_log
	return 0
}

content_cleanup_pending() {
	local state
	BACKGROUND_NETWORK_CLEANUP_STATE=
	BACKGROUND_NETWORK_CLEANUP_TOKEN=
	BACKGROUND_NETWORK_CLEANUP_GUARD=
	BACKGROUND_NETWORK_CLEANUP_LOG=
	for state in "$CONTENT_STATE_DIR"/content-runner-*.state; do
		[ "$state" != "$CLOSING" ] || continue
		# A malformed dangling symlink is still an unresolved lease. Only absence
		# of every matching directory entry permits foreground handoff. The sole
		# exception is a strictly validated network-only lease: its exact scope and
		# Sway are already gone, so it cannot overlap launcher display or input.
		if [ -e "$state" ] || [ -L "$state" ]; then
			if content_cleanup_is_background_network "$state"; then
				BACKGROUND_NETWORK_CLEANUP_STATE=$state
				continue
			fi
			return 0
		fi
	done
	return 1
}

wait_content_cleanup() {
	local warned=0
	# A first game that we still have to answer for is waited for there.
	while ! { [ -s "$FIRST_GAME" ] && [ -e "$HANDOFF_ACTION" ]; } &&
		content_cleanup_pending; do
		# The native owner has no guard service. Finish for one that died.
		# A live owner and a guarded script session are left alone.
		[ ! -x "$CONTENT_CLIENT" ] || "$CONTENT_CLIENT" recover
		if [ "$warned" -eq 0 ]; then
			printf 'bird waiting for foreground content cleanup uptime='
			uptime_now
			warned=1
		fi
		usleep 20000
	done
	[ "$warned" -eq 0 ] || {
		printf 'bird foreground content cleanup complete uptime='
		uptime_now
	}
	if [ -n "$BACKGROUND_NETWORK_CLEANUP_STATE" ]; then
		printf 'bird background network cleanup accepted token=%s state=%s guard=%s log=%s uptime=' \
			"$BACKGROUND_NETWORK_CLEANUP_TOKEN" \
			"$BACKGROUND_NETWORK_CLEANUP_STATE" \
			"$BACKGROUND_NETWORK_CLEANUP_GUARD" \
			"$BACKGROUND_NETWORK_CLEANUP_LOG"
		uptime_now
	fi
}

# Say on the screen why a port did not run (bird-port-notice.py): it closed at
# once without its game files, its runtime is missing, or prepare-ports.sh left
# word. A port that ran, or that the player left, returns straight to the menu.
PORT_NOTICE=${BIRD_PORT_NOTICE:-/run/bird/port-notice}
PORT_NOTICE_PROGRAM=${BIRD_PORT_NOTICE_PROGRAM:-/flash/bird/bird-port-notice.py}
port_notice() { # port started result
	local port=$1 started=$2 now elapsed
	if [ ! -s "$PORT_NOTICE" ]; then
		# bird-scope has said why (TOLD in bird-run.h).
		[ "${3-}" != 76 ] || return 0
		[ -n "$port" ] && [ -n "$started" ] || return 0
		now=$(uptime_now)
		case "$now$started" in *[!0-9.]*) return 0 ;; esac
		elapsed=$((${now%.*} - ${started%.*}))
		# PortMaster's own attempt to fetch a runtime can take a while.
		[ "$elapsed" -le 10 ] || {
			[ "$elapsed" -le 60 ] && grep -qs runtime_check "$port"
		} || return 0
	fi
	python3 -B "$PORT_NOTICE_PROGRAM" "$port" "$started" ||
		printf 'bird port notice failed; returning to launcher\n'
	rm -f "$PORT_NOTICE"
}

# A game that fails as it starts leaves only the menu, with no word why. Say so.
# RetroArch exits 1 when it can't load a file, and 132 to 139 are crashes. A
# game that played longer than this, or that was stopped, returns as before, and
# so does 76: a card or part is missing and bird-scope has said it (bird-run.h).
GAME_NOTICE_PROGRAM=${BIRD_GAME_NOTICE_PROGRAM:-/usr/bin/bird-ask}
GAME_NOTICE_CARD=${BIRD_GAME_NOTICE_CARD:-/storage/bird-data}
game_notice() { # result kind seconds
	case "$2:$1" in [1245]:1|[1245]:13[24569]) ;; *) return 0 ;; esac
	[ "$3" -le 10 ] && [ ! -s "$PORT_NOTICE" ] && [ -x "$GAME_NOTICE_PROGRAM" ] || return 0
	local why='Its file may be damaged, or be of a kind this system cannot read.' free=
	# A new game makes its save folders first, and a full card has no room for them.
	free=$(stat -f -c %a "$GAME_NOTICE_CARD" 2>/dev/null) || free=
	[ "${free:-9}" -gt 8 ] || why='The card is full. Delete something you no longer need and try again.'
	/usr/bin/timeout 60s "$GAME_NOTICE_PROGRAM" message 'GAME DID NOT START' "$why" >/dev/null || :
}

# A game chosen before this shell was there may run already, owned by
# `bird-scope first` (tools/system/bird-first.h). One file name decides: we
# open it with O_EXCL, the other links its record there. So a record means
# that the game is not ours to start, only to wait for.
first_game() {
	set -C
	{ : >"$FIRST_GAME"; } 2>/dev/null
	set +C
	if [ -s "$FIRST_GAME" ]; then
		run_games first
	else
		run_games
	fi
}

# The result of that game. Without one its owner died, which counts as killed.
join_first_game() {
	local pid= start= began= result= ignored
	IFS=' ' read -r pid start began result <"$FIRST_GAME" || return 137
	if [ -z "$result" ]; then
		printf 'bird first game owner=%s began=%s joined uptime=' "$pid" "$began"
		uptime_now
		"$PIDWAIT" --wait-exact "$pid" "$start" ||
			while content_process_identity_status "$pid" "$start"; do usleep 20000; done
		[ ! -s "$FIRST_GAME_LOG" ] || printf '%s\n' "$(<"$FIRST_GAME_LOG")"
		IFS=' ' read -r ignored ignored ignored result <"$FIRST_GAME" || :
	fi
	case "$result" in ''|*[!0-9]*) return 137 ;; esac
	return "$result"
}

# A game may have left the D-pad as the left stick, also one that was killed
# with its owner. Our menu reads no stick, so the D-pad is a D-pad again before
# whatever follows a game, and before every menu (docs/DPAD_STICK.md).
DPAD_STICK=${BIRD_DPAD_STICK:-/sys/devices/platform/rocknix-singleadc-joypad/dpad_stick}
dpad_reset() {
	[ ! -e "$DPAD_STICK" ] || echo 0 >"$DPAD_STICK" || :
}

run_content() {
	local result kind= port= started= ignored address= first=${2-} chosen=$SECONDS unended=
	if [ "$1" = "$REQUEST" ]; then
		{
			IFS= read -r kind
			IFS= read -r ignored
			IFS= read -r ignored
			IFS= read -r port
		} 2>/dev/null <"$REQUEST"
		address=$port
		if [ "$kind" = 3 ]; then started=$(uptime_now); else port=; fi
	fi
	[ "$1" != --portmaster ] || address=app:portmaster
	# Whatever may refuse a game or needs a part in it stands from here to its
	# start. bird-first.h leaves the game to us when one of them has a say, so
	# none is asked about a game that already runs. A new one belongs there too.
	[ -n "$first" ] || [ -z "$PLAYER$PLAYER_LOST" ] || player_may_start "${kind:-$1}" || return 0
	[ -n "$first" ] || [ ! -e "${BATTERY_EMPTY:-/run/bird/battery-empty}" ] || battery_may_start "${kind:-$1}" || return 0
	[ -n "$first" ] || [ ! -e "${CARD_REFUSES:-/run/bird/card-refuses}" ] || card_may_start "${kind:-$1}" || return 0
	read_apps
	if [ -n "$address" ] && [ -z "$first" ]; then
		play_limit_begin || return 0
		play_note g "$address"
	fi
	art_stop
	# Not in the middle of a game that chose its own.
	[ -n "$first" ] || transition_boost
	# The source system starts games and ports in one process. It
	# declines anything else before changing it.
	result=$CONTENT_DECLINED
	# Tools > PortMaster runs the script alone, so its part is mounted here.
	if [ "$1" = --portmaster ] && [ -x "$CONTENT_CLIENT" ]; then
		"$CONTENT_CLIENT" part ports
		# 1 means it cannot start, and the screen has said why.
		[ "$?" -ne 1 ] || return 0
	fi
	# A link whose supervisor died belongs to nobody. A guest's game would
	# start with its saves off.
	if [ -z "$first" ] && [ -e "${NETPLAY_DIR:-/run/bird/netplay}" ] && [ -z "${LINKED:-}" ]; then
		"${LINK:-/usr/bin/bird-link}" stop || printf 'bird together link stop unresolved\n'
	fi
	if [ -n "$first" ]; then
		join_first_game
		result=$?
		# Nobody ended the line bird-scope first began: it declined, or was killed.
		case "$result" in 75|137) unended=1 ;; esac
	# A linked game goes to the runner, which knows the link.
	elif [ "$1" = "$REQUEST" ] && [ -x "$CONTENT_CLIENT" ] && [ ! -e "${NETPLAY_DIR:-/run/bird/netplay}/args" ]; then
		"$CONTENT_CLIENT" run "$REQUEST"
		result=$?
	fi
	if [ "$result" -eq "$CONTENT_DECLINED" ]; then
		"$RUNNER" "$1"
		result=$?
	fi
	# The game may have restored its own governor on the way out.
	transition_boost
	# A SIGKILLed runner returns to this shell before its detached guard can
	# reconcile the exact scope and display resources.  Its atomic state file is
	# the foreground lease and the guard removes it only after cleanup completes.
	wait_content_cleanup
	dpad_reset
	if [ -n "$address" ] && [ -z "$first" ]; then
		play_note e "$result"
		play_limit_end
	fi
	# The game's address left with the request; an end needs none.
	[ -z "$unended" ] || play_note e "$result"
	# A game or a port that ended by itself. 129, 130 and 143: something ended
	# the session, such as a shutdown.
	case "$result:$address" in
		129:*|130:*|143:*) ;;
		*:/storage/roms/*)
			case $'\n'$AFTER_GAME$'\n' in
				*$'\n'"$address"$'\n'*) ;;
				*) AFTER_GAME=${AFTER_GAME:+$AFTER_GAME$'\n'}$address ;;
			esac
			;;
	esac
	classify_exit_status "$result"
	printf 'bird content result=%s class=%s uptime=' \
		"$result" "$CONTENT_EXIT_CLASS"
	uptime_now
	[ ! -e "$LIBRARY_CHANGED" ] || renew_library app
	# A clip saved while playing (docs/CLIPS.md): Watch gets it behind the menu.
	if [ -e "$CLIP_SAVED" ]; then
		rm -f "$CLIP_SAVED"
		start_library_index
	fi
	# 129, 130 and 143: something ended the session, such as a shutdown.
	case "$result" in
		129|130|143) ;;
		*)
			# A first game's request is gone by now: it is always a game.
			save_notice
			game_notice "$result" "${kind:-${first:+1}}" "$((SECONDS - chosen))"
			port_notice "$port" "$started" "$result"
			;;
	esac
	return "$result"
}

# From one game straight to the next (docs/GAME_SWITCH.md). The owner of a game
# leaves the next request here, and only when that game ended well. Reading it
# and emptying the file start no program. A menu of ours then opens on the row
# of the game that was played last.
SWITCH_NEXT=${BIRD_SWITCH_NEXT:-/run/bird/switch-next}
RECENT_LOG=${BIRD_RECENT_LOG:-/storage/bird-data/Bird/state/recent.txt}
SWITCHED=
take_switch() {
	local text= path= log=$RECENT_LOG
	IFS= read -r -d '' text <"$SWITCH_NEXT" || :
	: >"$SWITCH_NEXT" || return 1
	# A power off that was asked for from outside comes first.
	[ ! -e "$SWITCH_STOP" ] || return 1
	path=${text%$'\n'}
	path=${path##*$'\n'}
	case "$path" in /storage/roms/*) ;; *) return 1 ;; esac
	printf '%s' "$text" >"$REQUEST" || return 1
	# As the menu does at a start: one write, no sync.
	[ -z "$PLAYER" ] || log=${PLAYER_CHOICE%/state/*}/players/$PLAYER/recent.txt
	{ printf '\n%s\n' "$path" >>"$log"; } 2>/dev/null || :
	[ "$LAUNCHER" != "$OUR_LAUNCHER" ] || SWITCHED=$path
	printf 'bird switch to=%s uptime=' "$path"
	uptime_now
}
run_games() {
	local result=0
	# What a supervisor that died, or a refused power off, left behind. A first
	# game that runs already may have asked for the next one by now.
	if [ -z "${1-}" ]; then
		[ ! -s "$SWITCH_NEXT" ] || : >"$SWITCH_NEXT"
		[ ! -e "$SWITCH_STOP" ] || rm -f "$SWITCH_STOP"
	fi
	run_content "$REQUEST" "$@" || result=$?
	while [ -s "$SWITCH_NEXT" ] && take_switch; do
		result=0
		run_content "$REQUEST" || result=$?
	done
	return "$result"
}

run_input_tester() {
	local result
	printf 'bird input tester start uptime='
	uptime_now
	if "$INPUT_TESTER"; then
		result=0
	else
		result=$?
	fi
	classify_exit_status "$result"
	printf 'bird input tester result=%s class=%s uptime=' \
		"$result" "$CONTENT_EXIT_CLASS"
	uptime_now
	# A diagnostic-app failure must return to the menu. It is not launcher
	# ownership loss and does not authorize a supervisor restart loop.
	return 0
}

run_battery_settings() {
	if ! "$INPUT_TESTER" --battery-settings; then
		printf 'bird battery settings failed; returning to launcher\n'
	fi
}

# A menu introduction is a read-only screen. Its status is the program's, and only
# 1 is Back: a screen that can't open (no program, 2, 3, a crash, a signal) never
# keeps anyone from the updater, which is the way back to the build before.
preview_open() {
	local helper=${BIRD_PREVIEW_PROGRAM:-/usr/bin/bird-ask}
	[ -x "$helper" ] || return 127
	"$helper" preview "$1" >/dev/null
}

# Tools > Update (docs/ONE_BUILD_UPDATE.md). Exit 10: a build changed.
run_update() {
	local result=0 shown=0
	preview_open update || shown=$?
	[ "$shown" -ne 1 ] || return 0
	jobs_stop
	python3 -B "/flash/bird-releases/$RELEASE_ID/update/handheld.py" || result=$?
	printf 'bird update result=%s uptime=' "$result"
	uptime_now
	[ "$result" -ne 10 ] || request_reboot || :
	return 0
}

# Settings > Applications > Downloads (docs/BACKGROUND_JOBS.md). The row is there
# only while the runner lists a job. The screen starts the runner itself.
run_downloads() {
	python3 -B "/flash/bird-releases/$RELEASE_ID/update/handheld.py" downloads "$CONTENT_CLIENT" ||
		printf 'bird downloads screen failed; returning to launcher\n'
	return 0
}

# Settings > Applications > Emulators (docs/CHOICES.md). Its screen runs the updater
# for the ones that are parts.
run_emulators() {
	if [ ! -x /usr/bin/bird-emulators ]; then
		printf 'bird emulators not on this card\n'
	elif ! python3 -B /usr/bin/bird-emulators "/flash/bird-releases/$RELEASE_ID"; then
		printf 'bird emulators screen failed; returning to launcher\n'
	fi
	return 0
}

# Settings > Games > Unknown folders (docs/LIBRARY_INDEX.md). The screen says
# that a choice changed, and the list is rebuilt before the menu is back.
run_folders() {
	if ! "$APP_STORE" folders; then
		printf 'bird folders screen failed; returning to launcher\n'
	fi
	[ ! -e "$LIBRARY_CHANGED" ] || renew_library folders
	return 0
}

# Tools > Bluetooth (docs/BLUETOOTH.md#the-screen). A card without Bluetooth
# has no program, and the menu comes straight back.
run_bluetooth() {
	if [ ! -x "$BLUETOOTH" ]; then
		printf 'bird bluetooth not on this card\n'
	elif ! "$BLUETOOTH" screen; then
		printf 'bird bluetooth screen failed; returning to launcher\n'
	fi
	return 0
}

# Tools > Import saves (docs/DATA_V1.md#saves-from-muos-knulli-or-rocknix).
# A card made without that choice has no program, and the menu comes back.
run_import_saves() {
	if [ -x "$CONTENT_CLIENT" ] && ! "$CONTENT_CLIENT" part save-import; then
		printf 'bird import saves part unavailable\n'
	elif [ ! -r "$IMPORT_SAVES" ]; then
		printf 'bird import saves not on this card\n'
	elif ! python3 -B "$IMPORT_SAVES"; then
		printf 'bird import saves failed; returning to launcher\n'
	fi
	return 0
}

# Tools > Problem report (docs/CRASH_LOG.md#problem-report). The menu's last
# frame stays up while the report is written; the screen then says where it
# is and what it begins with, or that the card could not take it, until A or B.
run_problem_report() {
	local text
	settle_logs
	if text=$("$CRASHLOG" report); then
		printf 'bird problem report saved=%s\n' "${text%%
*}"
		"$INPUT_TESTER" --notice 'REPORT SAVED' "SAVED TO THE BIRD-DATA DRIVE AS
$text

IT HAS NO GAME OR NETWORK NAMES
ALSO IN IT: SETTINGS, SYSTEM LOGS" || :
	else
		printf 'bird problem report failed\n'
		"$INPUT_TESTER" --problem-report || :
	fi
	return 0
}

# Settings > Profiles (docs/PLAYERS.md). Bringing over older saves works by path and
# only for the first person, so it stops before the paths become someone else's.
run_players() {
	if [ ! -x "$PLAYERS" ]; then
		printf 'bird players not on this card\n'
		return 0
	fi
	stop_save_adoption
	"$PLAYERS" || printf 'bird players screen failed; returning to launcher\n'
	player_enter
	tidy_link # what was put aside for whoever plays now
	start_save_adoption
	return 0
}

# Settings > System > About: what this device is, read when the screen opens.
run_about() {
	"$LICENSES" --about || printf 'device information screen failed; returning to launcher\n'
	return 0
}

# About > Licenses: the notices of what the image holds.
run_licenses() {
	"$LICENSES" || printf 'bird licenses screen failed; returning to launcher\n'
	return 0
}

# Tools > Wi-Fi (docs/WIFI.md). The screen starts the network itself; the
# radio goes off again behind the menu. A card without Wi-Fi has no
# NetworkManager, and the menu comes straight back.
#
# The pages of the menu that use the radio hold this file's lock until they have
# stopped it (launcher/bird-page-radio.h), behind a menu that has moved on. So does our
# own stop, as a page can open before it is done. Whoever wants the radio next waits,
# but not for ever: a lock goes with its program, and one that hangs gets 20 s.
PAGE_RADIO=${BIRD_PAGE_RADIO:-/run/bird/page-radio}
radio_free() {
	[ ! -e "$PAGE_RADIO" ] || flock -w 20 "$PAGE_RADIO" true ||
		printf 'bird radio still held by a page\n'
}
wifi_page_stop() {
	local turn
	exec {turn}>"$PAGE_RADIO" || exec {turn}>/dev/null
	# The menu is next and never waits for a page that hangs.
	flock -n "$turn" || :
	# What the stop itself leaves running must not keep the lock.
	{ /flash/bird/bird-network.sh stop page {turn}>&- ||
		printf 'bird wifi network stop unresolved status=%s\n' "$?"; } &
	exec {turn}>&-
}
run_wifi() {
	jobs_stop
	if [ ! -x /usr/sbin/NetworkManager ]; then
		printf 'bird wifi not on this card\n'
		return 0
	fi
	# The last stop must not switch off the radio this screen switches on.
	radio_free
	"$INPUT_TESTER" --wifi || printf 'bird wifi screen failed; returning to launcher\n'
	wifi_page_stop
	return 0
}

# Play > Collections (docs/COLLECTIONS.md): the menu asks for a name, a new one
# or another one, and this screen takes it.
run_collection_name() {
	"$INPUT_TESTER" --collection || printf 'bird collection screen failed; returning to launcher\n'
	return 0
}

# Play > Multiplayer (docs/NETPLAY.md). The screen opens the link and leaves with
# 23 to have its game started; the link and the radio go after the game.
TOGETHER=${BIRD_TOGETHER:-/usr/bin/bird-together}
LINK=${BIRD_LINK:-/usr/bin/bird-link}
NETPLAY_DIR=${BIRD_NETPLAY_DIR:-/run/bird/netplay}
run_together() {
	local result=0
	jobs_stop
	if [ ! -x "$TOGETHER" ] || [ ! -x /usr/libexec/iwd ]; then
		printf 'bird together not on this card\n'
		return 0
	fi
	radio_free
	"$TOGETHER" || result=$?
	printf 'bird together screen result=%s uptime=' "$result"
	uptime_now
	[ "$result" -ne 23 ] || LINKED=1 run_content "$REQUEST" || :
	[ ! -e "$NETPLAY_DIR" ] || "$LINK" stop || printf 'bird together link stop unresolved\n'
	return 0
}

# What Play > Multiplayer had changed when the power went: a resume point put
# aside, Bluetooth switched on, PPSSPP's network lines.
tidy_link() {
	local state=${PLAYER_CHOICE%/*} own
	[ -z "$PLAYER_LOST" ] || return 0
	own=$state
	[ -z "$PLAYER" ] || own=${state%/*}/players/$PLAYER
	if [ -e "$own/link-resume" ] || [ -e "$state/link-bt-was-off" ] || 
		[ -e /storage/.config/ppsspp/PSP/SYSTEM/ppsspp.ini.bird-link ]; then
		"$LINK" tidy </dev/null &
	fi
}

# Quit > Sleep: the same standby as the power button. It returns once the button
# or the lid has woken the handheld, or at once where standby is off, and the
# menu comes back on the same row.
run_sleep() {
	"$SUSPEND" power || printf 'bird sleep failed; returning to launcher\n'
	return 0
}

# A theme's row (docs/FRONTENDS.md), or Menu background (docs/START_PICTURE.md).
# It asks, and 11 says that there is another menu or picture to show: no restart.
run_theme() {
	local result=0 shown=0
	if [ "$1" = picture ]; then
		preview_open background || shown=$?
		[ "$shown" -ne 1 ] || return 0
	fi
	python3 -B "$THEMES" "$1" || result=$?
	printf 'bird theme=%s result=%s uptime=' "$1" "$result"
	uptime_now
	[ "$result" -ne 11 ] || switch_menu
	# A theme that was refused may have left its colors for our own screens.
	[ "$result" -ne 1 ] || own_look
	return 0
}

# The welcome (apps/welcome/README.md). The menu of a new card asks for it once,
# having taken the card's mark, and Settings > System > Welcome asks for it
# again. It writes each answer itself as it is given, and draws the rest.
WELCOME=${BIRD_WELCOME:-/usr/bin/bird-welcome}
WELCOME_STATE=${BIRD_WELCOME_STATE:-/storage/bird-data/Bird/state}
# There when the program a new card starts with flew him in already
# (launcher/bird-welcome-first.h).
WELCOME_LANDED=${BIRD_WELCOME_LANDED:-/run/bird/welcome-landed}
# There once the Wi-Fi screen was opened from it.
WELCOME_WIFI=${BIRD_WELCOME_WIFI:-/run/bird/welcome-wifi}
run_welcome() {
	local result=0 has= word= ask=()
	[ -x "$WELCOME" ] || return 0
	# A card that has a language keeps it without being asked. Played again,
	# Language has a row of its own.
	[ ! -s "$WELCOME_STATE/language" ] || IFS=' ' read -r word <"$WELCOME_STATE/language" || :
	[ -n "$word" ] || [ "$1" = welcome-again ] ||
		ask+=(--language --language-file "$WELCOME_STATE/language")
	if [ -x /usr/sbin/NetworkManager ]; then
		has=wifi
		# As run_wifi does it: the welcome may open the Wi-Fi screen.
		jobs_stop
		radio_free
		rm -f "$WELCOME_WIFI"
		ask+=(--wifi-screen ": >'$WELCOME_WIFI'; '$INPUT_TESTER' --wifi >&2; nmcli -t -f STATE general | grep -q '^connected'")
		# Box art by itself is the scraper's own setting, in its home.
		if grep -q $'^row\tscraper\t' "$APPS_LIST" 2>/dev/null && mkdir -p "$AFTER_HOMES/scraper"; then
			has=$has,scraper
			ask+=(--pictures-file "$AFTER_HOMES/scraper/auto")
		fi
	fi
	[ ! -x "$BLUETOOTH" ] || has=$has,bluetooth
	if [ -e "$WELCOME_LANDED" ]; then
		rm -f "$WELCOME_LANDED"
		ask+=(--landed)
	fi
	"$WELCOME" "${ask[@]}" --has "$has" || result=$?
	# 1: the handheld took the screen away, so it comes again. A screen or
	# buttons that would not open is 3, and does not.
	[ "$result" -ne 1 ] || [ "$1" = welcome-again ] || printf '1\n' >"$WELCOME_STATE/welcome"
	if [ -e "$WELCOME_WIFI" ]; then
		rm -f "$WELCOME_WIFI"
		wifi_page_stop
	fi
	printf 'bird welcome result=%s uptime=' "$result"
	uptime_now
	return 0
}

# A menu or picture chosen on the handheld is shown at once. themes.py left "menu
# pick back wall was" ("-": ours, or our own picture). The start is given `pick`
# behind the menu, and only once that has drawn. THEME_BACK stays set while this
# boot lasts: should a chosen menu stop, the one before comes back, with the
# picture `was`, and the start gets `back` again.
THEME_SWITCH=${BIRD_THEME_SWITCH:-/run/bird/theme-switch}
THEME_WHY=${BIRD_THEME_WHY:-/run/bird/theme-why}
THEME_WRITE= THEME_WRITING= THEME_FAILED= THEME_BACK= THEME_BACK_NAME= THEME_AGAIN=
# The theme that is up, as `pick`, once one was chosen. The start may not show it
# yet, so this, not the start's, is what a new choice goes back to.
THEME_UP=
# The picture up behind our menu, in the same way.
THEME_PICK= THEME_WAS=- THEME_WALL=
# There once a game started while the theme was being written.
THEME_PLAYED=${BIRD_THEME_PLAYED:-/run/bird/theme-played}

# The menu called $1 comes next, "-" or nothing for ours. Fails, changing
# nothing, when the theme has no program.
use_menu() {
	local program=
	if [ -z "$1" ] || [ "$1" = - ]; then
		MENU_NAME=
		LAUNCHER=$OUR_LAUNCHER
		rm -f /run/bird/look
		return 0
	fi
	program=$("$CONTENT_CLIENT" menu "$1" 2>/dev/null </dev/null) && [ -x "$program" ] || return 1
	MENU_NAME=$1
	LAUNCHER=$program
}
# Our mount off the menu's background, if there is one: the built-in one shows.
drop_wall() {
	[ -e "$WALL_OURS" ] || return 0
	umount "$START_WALL" 2>/dev/null && rm -f "$WALL_OURS" || :
}
# The kept picture $1 behind our menu, or "-" for the built-in one.
show_wall() {
	drop_wall
	[ "$1" != - ] || return 0
	mount --bind "$START_STATE/start-picture-$1.xrgb" "$START_WALL" && : >"$WALL_OURS" || :
}
# The colors of the menu that is up, for birdOS's own screens (bird-scope.c).
own_look() {
	if [ "$LAUNCHER" = "$OUR_LAUNCHER" ]; then
		rm -f /run/bird/look
	else
		"$CONTENT_CLIENT" menu "$MENU_NAME" >/dev/null 2>&1 </dev/null || :
	fi
}
switch_menu() {
	local menu= pick= back= wall= was= before=${MENU_NAME:-}
	# The early menu's theme may not have been settled yet: it is still the one up.
	[ "$LAUNCHER" != "$OUR_LAUNCHER" ] || [ -n "${MENU_PROGRAM:-}" ] || before=
	read -r menu pick back wall was 2>/dev/null <"$THEME_SWITCH" || :
	rm -f "$THEME_SWITCH" "$THEME_WHY"
	case "$menu:$pick:$back:$wall:$was" in *[!a-z0-9:-]*|:*|*::*|*:) return 0 ;; esac
	# And its program is not the next one any more.
	if [ -n "${MENU_PROGRAM:-}" ]; then
		exec {MENU_PROGRAM}<&-
		MENU_PROGRAM=
	fi
	[ -z "$THEME_UP" ] || back=$THEME_UP
	[ -z "$THEME_WALL" ] || was=$THEME_WALL
	if ! use_menu "$menu"; then
		own_look
		/usr/bin/timeout 60s "$INPUT_TESTER" --notice 'THE THEME CAN NOT BE USED' \
			'ITS MENU DOES NOT OPEN.' || :
		return 0
	fi
	# Only our menu shows a picture behind it.
	if [ "$menu" = - ]; then
		show_wall "$wall"
		THEME_WALL=$wall
	fi
	THEME_WRITE=$pick THEME_BACK=$back THEME_BACK_NAME=$before THEME_FAILED= THEME_AGAIN=
	THEME_UP=$pick
	THEME_PICK=$pick THEME_WAS=$was
}
theme_write_start() {
	home_write_wait
	rm -f "$THEME_PLAYED"
	nice -n 19 /usr/bin/timeout --signal=KILL 120s python3 -B "$THEMES" write "$THEME_WRITE" </dev/null &
	HOME_WRITER=$! THEME_WRITING=$THEME_WRITE THEME_WRITE= THEME_AGAIN=
}
# The start could not be given the new menu: the one before is up again, so that
# the screen and the next start agree. Said once, before what was chosen.
theme_refused() { # action
	local why= what='THE NEW MENU' one='THE MENU'
	THEME_FAILED=
	[ -n "$THEME_BACK" ] || return 0
	use_menu "$THEME_BACK_NAME" || use_menu -
	# The menu that ran is replaced: had it just stopped, this one is not to blame.
	# By name it can't be told, as two choices may share a program. A picture
	# that changed behind our menu replaced none.
	case "$THEME_PICK:$THEME_BACK" in
		start-picture:start-picture|start-picture:-|-:start-picture) ;;
		*) STOPPED= ;;
	esac
	[ "$LAUNCHER" != "$OUR_LAUNCHER" ] || show_wall "$THEME_WAS"
	case "$THEME_PICK:$THEME_BACK" in
		start-picture:*|-:start-picture) what='THE PICTURE' one='THE ONE' ;;
	esac
	# The start is asked for it too: an earlier choice may never have got there.
	THEME_UP=$THEME_BACK THEME_WRITE=$THEME_BACK THEME_WALL=$THEME_WAS
	THEME_BACK=
	{ IFS= read -r why <"$THEME_WHY"; } 2>/dev/null || :
	case "${1:-}" in 11|14) return 0 ;; esac
	/usr/bin/timeout 60s "$INPUT_TESTER" --notice "$what WAS NOT KEPT" \
		"${why:-IT COULD NOT BE WRITTEN.}
$one BEFORE IT IS BACK." || :
}

# A row of an installed app, or the store itself (docs/APPS.md). The request is
# the address the menu wrote.
APP_STORE=${BIRD_APP_STORE:-/usr/bin/bird-store}
run_app() {
	local address= result=0
	IFS= read -r address 2>/dev/null <"$REQUEST" || :
	if [ "$address" = welcome ] || [ "$address" = welcome-again ]; then
		rm -f "$REQUEST"
		run_welcome "$address"
		settle_launcher
		return 0
	fi
	# The screen behind Settings > System > Language is in the same program.
	if [ "$address" = store ] || [ "$address" = languages ]; then
		rm -f "$REQUEST"
		if [ "$address" = store ]; then "$APP_STORE" || result=$?; else "$APP_STORE" languages || result=$?; fi
		# What it added may have something to wait for.
		"$CONTENT_CLIENT" hook waiting </dev/null &
		settle_launcher
		# 23: open the app whose address it left.
		if [ "$result" -ne 23 ]; then
			printf 'bird app store result=%s\n' "$result"
			return 0
		fi
		result=0
		IFS= read -r address 2>/dev/null <"$REQUEST" || :
	fi
	# Home's style or tiles changed: the start archive is rewritten to match
	# (docs/MENU.md, Home). It asks nothing and wants no restart.
	if [ "$address" = home-style ]; then
		rm -f "$REQUEST"
		home_write_start
		return 0
	fi
	# An app that plays games is refused like a game once the time is up. The
	# others, such as the clock and the calculator, stay open.
	local limited=
	case "$address" in moonlight|moonlight/*)
		read_apps
		play_limit_begin || { rm -f "$REQUEST"; return 0; }
		limited=1 ;;
	esac
	transition_boost
	"$CONTENT_CLIENT" app "$REQUEST" || result=$?
	if [ "$result" -eq 24 ]; then
		run_theme "$address"
		return 0
	fi
	transition_boost
	wait_content_cleanup
	[ -z "$limited" ] || play_limit_end
	printf 'bird app result=%s uptime=' "$result"
	uptime_now
	[ ! -e "$LIBRARY_CHANGED" ] || renew_library app
	art_ask
	return 0
}

consume_handoff_action() {
	if rm -f "$HANDOFF_ACTION"; then
		return 0
	fi
	printf 'bird initramfs handoff consume failed path=%s uptime=' \
		"$HANDOFF_ACTION"
	uptime_now
	return 1
}

dispatch_handoff_action() {
	[ -e "$HANDOFF_ACTION" ] || return 0
	if ! read_completed_handoff_action; then
		rm -f "$HANDOFF_ACTION"
		return 0
	fi
	printf 'bird initramfs handoff action=%s uptime=' "$ACTION"
	uptime_now
	case "$ACTION" in
		10) consume_handoff_action && first_game ;;
		11) consume_handoff_action && request_poweroff menu ;;
		12) consume_handoff_action && run_portmaster ;;
		13) consume_handoff_action ;;
		14) consume_handoff_action && request_reboot ;;
		15) consume_handoff_action && run_input_tester ;;
		16) consume_handoff_action && run_battery_settings ;;
		17) consume_handoff_action && run_update ;;
		18) consume_handoff_action && run_bluetooth ;;
		19) consume_handoff_action && run_import_saves ;;
		20) consume_handoff_action && run_problem_report ;;
		21) consume_handoff_action && run_wifi ;;
		22) consume_handoff_action && run_sleep ;;
		23) consume_handoff_action && run_app ;;
		24) consume_handoff_action && run_licenses ;;
		25) consume_handoff_action && run_together ;;
		26) consume_handoff_action && run_collection_name ;;
		27) consume_handoff_action && run_players ;;
		28) consume_handoff_action && run_theme picture ;;
		29) consume_handoff_action && run_emulators ;;
		30) consume_handoff_action && run_downloads ;;
		31) consume_handoff_action && run_folders ;;
		32) consume_handoff_action && run_about ;;
		*) rm -f "$HANDOFF_ACTION" ;;
	esac
}

read_completed_handoff_action() {
	ACTION=
	read_single_line_file "$HANDOFF_ACTION" || return 1
	ACTION=$SINGLE_LINE_VALUE
	# The early launcher publishes exactly two digits and one newline with an
	# atomic rename. The shared reader rejects partial and multi-line files; the
	# exact enum below rejects extended single-line prefixes.
	case "$ACTION" in
		10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32) return 0 ;;
		*) return 1 ;;
	esac
}

accept_completed_early_action() {
	# A fast user action can make the initramfs launcher exit before this
	# supervisor is started. In that case process adoption is impossible, but
	# the interactive marker plus the launcher's atomically published action is
	# durable proof that the boot reached a usable frame. Neither file alone is
	# sufficient: a stale marker cannot forgive a crash and a partial handoff
	# cannot forgive an unready boot.
	[ "$EARLY_HEALTH_COMMITTED" -eq 0 ] || return 0
	[ -e "$FIRST_FRAME" ] || return 0
	read_completed_handoff_action || return 0
	printf 'bird accepted completed initramfs action=%s uptime=' "$ACTION"
	uptime_now
	return 0
}

service_handoff_action() {
	accept_completed_early_action
	# A first menu that was left before we could adopt it, for a game or a tool:
	# settled before that runs. One that stopped without a choice is not.
	[ ! -e "$FIRST_FRAME" ] || [ ! -e "$HANDOFF_ACTION" ] ||
		! read_completed_handoff_action ||
		{ settle_selectors; update_note "$ACTION" || { consume_handoff_action || :; return 0; }; }
	[ ! -e "$HANDOFF_ACTION" ] || closing_wait || :
	dispatch_handoff_action
	# Preserve the existing behavior for a runner or poweroff-client failure:
	# those results resume the launcher rather than becoming health failures.
	return 0
}

# Another menu than ours (docs/FRONTENDS.md) writes its name into the marker of
# its first frame. If it left with an action, its own program for later follows.
# After a crash, or without that program, it is ours. Ours writes no name.
OUR_LAUNCHER=$LAUNCHER
MENU_NAME=
MENU_PROGRAM=
choose_launcher() {
	[ -s "$FIRST_FRAME" ] && read_completed_handoff_action &&
		read_single_line_file "$FIRST_FRAME" || return 0
	case "$SINGLE_LINE_VALUE" in *[!a-z0-9-]*) return 0 ;; esac
	MENU_NAME=$SINGLE_LINE_VALUE
	printf 'bird menu=%s\n' "$MENU_NAME"
	# An added theme. Its package is mounted beside what was just opened.
	exec {MENU_PROGRAM}< <("$CONTENT_CLIENT" menu "$MENU_NAME" 2>/dev/null </dev/null)
}

# Before a menu starts again: the theme's own program, or ours when the theme
# was updated or removed since the start. Then the next start is put right too.
settle_launcher() {
	local program=
	if [ -n "$MENU_PROGRAM" ]; then
		IFS= read -r program <&"$MENU_PROGRAM" || :
		exec {MENU_PROGRAM}<&-
		MENU_PROGRAM=
		LAUNCHER=$program
	fi
	[ "$LAUNCHER" != "$OUR_LAUNCHER" ] && [ ! -x "$LAUNCHER" ] || return 0
	home_write_wait
	python3 -B "$THEMES" renew || :
	LAUNCHER=$("$CONTENT_CLIENT" menu "$MENU_NAME" 2>/dev/null </dev/null) || LAUNCHER=
	[ -x "$LAUNCHER" ] || LAUNCHER=$OUR_LAUNCHER
	printf 'bird menu=%s next=%s\n' "$MENU_NAME" "$LAUNCHER"
}

# It has ended. What it chose comes first, its log when a menu is up again.
# A theme file the person converted has no signature (docs/ES_THEMES.md). When
# the menu that draws it stops, the start gets our menu for good. The person can
# choose the theme again. Fails when another menu was chosen, or could not go.
START_SELECTOR=${BIRD_START_SELECTOR:-/flash/extlinux/extlinux.conf}
leave_own_theme() {
	local selector=
	{ IFS= read -r -d '' selector <"$START_SELECTOR"; } 2>/dev/null || :
	case "$selector" in */bird-menu/*) ;; *) return 1 ;; esac
	# 3: only the start's note of Home was taken out (docs/MENU.md).
	home_write_wait
	python3 -B "$THEMES" failed || return 1
	/usr/bin/timeout 60s "$INPUT_TESTER" --notice 'YOUR THEME STOPPED' \
		'THE BUILT-IN MENU IS BACK.
YOU CAN CHOOSE THE THEME AGAIN.' || :
}

# The menu of the start ended without saying what comes next: it crashed, or it
# never drew and was stopped. A supervisor that started again finds no action
# either, because the first one used it, so it is judged once. The boot in the log
# can't tell: it is not on the card before a menu is up, and a first game is not one.
EARLY_JUDGED=${BIRD_EARLY_JUDGED:-/run/bird/early-menu-judged}
early_menu_stopped() {
	[ ! -e "$EARLY_JUDGED" ] || return 0
	: >"$EARLY_JUDGED"
	read_completed_handoff_action || leave_own_theme || :
}

archive_early_launcher() {
	EARLY_DUE=ended
}

early_launcher_adoptable() {
	local pid=$1 exe
	[ -x "$PIDWAIT" ] || return 1
	if launcher_exited "$pid"; then
		printf 'bird ignored exited early pid=%s\n' "$pid"
		return 1
	fi
	# A program's own file is its first mapping, and the shell can read that itself.
	# readlink would be the start's first use of coreutils, three times before the
	# take-over, and has to come from the card. It decides when the mapping is unclear.
	{ IFS= read -r exe <"/proc/$pid/maps"; } 2>/dev/null || exe=
	case "$exe" in
		*' /opt/bird/bird-launcher'|*' /opt/bird/bird-launcher (deleted)') ;;
		*)
			exe=$(readlink "/proc/$pid/exe" 2>/dev/null || :)
			if [ "$exe" != /opt/bird/bird-launcher ] && \
				[ "$exe" != '/opt/bird/bird-launcher (deleted)' ]; then
				printf 'bird ignored stale early pid=%s exe=%s\n' "$pid" "$exe"
				return 1
			fi
			;;
	esac
	# The process may have exited or execed between the stat and exe reads.
	launcher_exited "$pid" && return 1
	return 0
}

load_early_launcher() {
	local pid
	EARLY_LAUNCHER_PID=
	read_single_line_file "$EARLY_PID" || return 1
	pid=$SINGLE_LINE_VALUE
	case "$pid" in *[!0-9]*|'') return 1 ;; esac
	early_launcher_adoptable "$pid" || return 1
	EARLY_LAUNCHER_PID=$pid
	return 0
}

accept_early_frame() {
	local pid=$1 check
	EARLY_ACCEPT_REASON=

	# The marker can legitimately arrive after switch_root. Race that event
	# against the exact retained process instead of entering indefinite adoption
	# with a still-charged boot attempt. The marker already requires this bounded
	# 20-ms poll; checking /proc in the same wakeup avoids a cancellable pre-exec
	# pidwait child and its signal race.
	for ((check = 0; check < 1000; check++)); do
		if launcher_exited "$pid"; then
			EARLY_ACCEPT_REASON=owner-exit
			return 2
		fi
		if [ -e "$FIRST_FRAME" ]; then
			# Revalidate executable identity and liveness after observing the
			# marker. Exit or exec therefore wins before persistent state changes.
			if ! early_launcher_adoptable "$pid"; then
				EARLY_ACCEPT_REASON=owner-invalid
				return 2
			fi
			EARLY_ACCEPT_REASON=first-frame
			printf 'bird accepted initramfs first frame pid=%s uptime=' "$pid"
			uptime_now
			return 0
		fi
		usleep 20000
	done
	EARLY_ACCEPT_REASON=first-frame-timeout
	printf 'bird initramfs first-frame timeout pid=%s uptime=' "$pid"
	uptime_now
	return 2
}

retire_early_launcher() {
	local pid=$1 check
	# Timeout is the only live-owner failure that reaches here. Revalidate the
	# exact mapped executable immediately before each signal so a stale PID can
	# never target an unrelated process.
	early_launcher_adoptable "$pid" || return 0
	printf 'bird retiring unready initramfs launcher pid=%s uptime=' "$pid"
	uptime_now
	kill -TERM "$pid" 2>/dev/null || return 0
	for ((check = 0; check < 50; check++)); do
		launcher_exited "$pid" && return 0
		usleep 20000
	done
	early_launcher_adoptable "$pid" || return 0
	kill -KILL "$pid" 2>/dev/null || :
}

# A new build's one try (docs/LOADER_SAFETY.md). Settled once, as soon as a menu
# has drawn: the watchdog gives the build 90 s to get here, and a person may stay
# in that menu or in a game for far longer. In the foreground, so Updates can't
# open meanwhile. On every other start the two selectors say the same, and a card
# without the second has neither.
EXTLINUX=${BIRD_EXTLINUX:-/flash/extlinux}
TRIAL_DUE=1
settle_selectors() {
	local one= two=
	[ -n "$TRIAL_DUE" ] || return 0
	TRIAL_DUE=
	[ -e "$EXTLINUX/trial.conf" ] || return 0
	{ IFS= read -r -d '' one <"$EXTLINUX/extlinux.conf"; } 2>/dev/null || :
	{ IFS= read -r -d '' two <"$EXTLINUX/trial.conf"; } 2>/dev/null || :
	# Alike and about this build: nothing happened. Alike about another: the
	# loader started its spare.
	[ "$one" != "$two" ] || case "$one" in *"bird_release=$RELEASE_ID"[[:space:]]*) return 0 ;; esac
	python3 -B "/flash/bird-releases/$RELEASE_ID/update/handheld.py" trial ||
		printf 'bird update trial failed\n'
}

# "The other version did not start", once, when the menu hands the screen over
# for what a person chose: it owns the screen until then. Power off and restart
# don't wait. The note is written by the step above. 1: a restart was asked for.
NOTE_DUE=1
NOT_STARTED=${BIRD_NOT_STARTED:-/storage/bird-data/Bird/state/update-not-started}
update_note() { # action
	local result=0
	case "$1" in 11|14) return 0 ;; esac
	[ -n "$NOTE_DUE" ] || return 0
	NOTE_DUE= # Looked for once a start, there or not.
	[ -e "$NOT_STARTED" ] || return 0
	python3 -B "/flash/bird-releases/$RELEASE_ID/update/handheld.py" note || result=$?
	[ "$result" -ne 10 ] || { request_reboot || :; return 1; }
}

adopt_early_launcher() {
	local pid=$1
	early_launcher_adoptable "$pid" || return 1

	printf 'bird adopted persistent initramfs launcher pid=%s uptime=' "$pid"
	uptime_now
	EARLY_DUE=open
	settle_logs
	jobs_start
	settle_selectors
	home_watch
	# pidfd_open + ppoll sleeps inside the kernel. The supervisor does no
	# periodic kill(2), /proc scan or timer wakeup while Bird owns the menu.
	if ! "$PIDWAIT" "$pid"; then
		printf 'bird persistent-owner pidfd fallback pid=%s uptime=' "$pid"
		uptime_now
		while ! launcher_exited "$pid"; do usleep 20000; done
	fi
	printf 'bird persistent initramfs launcher exited pid=%s uptime=' "$pid"
	uptime_now
	home_write_wait
	archive_early_launcher
	return 0
}

launcher_exited() {
	# kill -0 remains true for an unreaped child. Read the process state as the
	# fallback for kernels without pidfd_open so a zombie is still an exit edge.
	local pid=$1 stat rest state
	[ -r "/proc/$pid/stat" ] || return 0
	IFS= read -r stat <"/proc/$pid/stat" || return 0
	rest=${stat##*) }
	state=${rest%% *}
	case "$state" in
		Z|X|x) return 0 ;;
	esac
	return 1
}

mark_healthy() {
	local pid=$1 check
	HEALTH_REASON=

	# The final-root launcher intentionally races the remaining service graph.
	# Allow the fixed H700 input node its full 20-second launcher deadline, but
	# stop waiting as soon as that launcher can no longer publish a frame. The
	# marker poll also checks /proc, avoiding a cancellable background pidwait.
	for ((check = 0; check < 1000; check++)); do
		if launcher_exited "$pid"; then
			HEALTH_REASON=child-exit
			printf 'bird stock-root launcher exited before first frame uptime='
			uptime_now
			return 1
		fi
		if [ -e "$FIRST_FRAME" ]; then
			# Re-check the child after observing the marker. This makes a marker
			# left by a process that already died lose the race.
			if launcher_exited "$pid"; then
				HEALTH_REASON=child-exit
				printf 'bird stock-root stale first frame after exit uptime='
				uptime_now
				return 1
			fi
			printf 'bird stock-root first frame uptime='
			uptime_now
			return 0
		fi
		usleep 20000
	done
	HEALTH_REASON=first-frame-timeout
	printf 'bird stock-root first-frame timeout uptime='
	uptime_now
	return 1
}

reap_launcher() {
	local pid=$1
	if wait "$pid"; then
		LAUNCHER_RESULT=0
	else
		LAUNCHER_RESULT=$?
	fi
}

stop_and_reap_launcher() {
	local pid=$1 check
	if ! launcher_exited "$pid"; then
		kill -TERM "$pid" 2>/dev/null || :
		for ((check = 0; check < 50; check++)); do
			launcher_exited "$pid" && break
			usleep 20000
		done
	fi
	if ! launcher_exited "$pid"; then
		kill -KILL "$pid" 2>/dev/null || :
	fi
	reap_launcher "$pid"
}

# Keep the card's library catalogue current without touching boot or menu
# latency: once per boot, well after first frame, only while no game or app is
# running, at the lowest CPU priority. An unchanged library costs one stat
# per folder; changes reach the menu at the next launcher start (after content,
# a B reload on the main page, or the next boot).
LIBRARY_INDEX=${BIRD_LIBRARY_INDEX_PROGRAM:-/flash/bird/bird-library-index.py}
LIBRARY_INDEX_LOG=$LOG_DIR/library-index.log
LIBRARY_INDEX_DELAY=${BIRD_LIBRARY_INDEX_DELAY:-8}
CARD_MAP=${BIRD_CARD_MAP:-/flash/bird-releases/$RELEASE_ID/update/card_map.py}
LIBRARY_INDEX_DISABLE=/storage/bird-data/Bird/dev/no-library-index
PORTS_FOLDER=${BIRD_PORTS_FOLDER:-/storage/roms/Ports}

library_index_content_running() {
	local state
	for state in "$CONTENT_STATE_DIR"/content-runner-*.state; do
		[ -e "$state" ] || [ -L "$state" ] && return 0
	done
	return 1
}

# After an update, bring over saves that an older build kept under the name of
# its core files (docs/DATA_V1.md). It steps aside for a game, and a finished
# card costs one name lookup.
ADOPTION_PID=
start_save_adoption() {
	[ -z "$PLAYER$PLAYER_LOST" ] && [ ! -e /storage/bird-data/Bird/state/saves-p2 ] || return 0
	(
		trap - TERM HUP INT
		sleep "$LIBRARY_INDEX_DELAY"
		# Not sooner: the start's first write to the card holds up its reads.
		exec >"$LOG_DIR/save-adoption.log" 2>&1 || exit 0
		exec nice -n 19 "$CONTENT_CLIENT" adopt
	) >/dev/null 2>&1 </dev/null &
	ADOPTION_PID=$!
}
# A copy that is cut off is made again by the next pass.
stop_save_adoption() {
	[ -n "$ADOPTION_PID" ] || return 0
	kill -KILL "$ADOPTION_PID" 2>/dev/null || :
	wait "$ADOPTION_PID" 2>/dev/null || :
	ADOPTION_PID=
}

start_library_index() {
	[ -r "$LIBRARY_INDEX" ] || return 0
	[ ! -e "$LIBRARY_INDEX_DISABLE" ] || return 0
	(
		trap - TERM HUP INT
		sleep "$LIBRARY_INDEX_DELAY"
		while library_index_content_running; do sleep 5; done
		exec >"$LIBRARY_INDEX_LOG" 2>&1 || exit 0
		nice -n 19 python3 "$LIBRARY_INDEX" \
			--pause-while "$CONTENT_STATE_DIR/content-runner-*.state" \
			/storage/bird-data
		# One attempt only. Leave a busy or late boot for the next pass.
		[ -f "$CONTENT_STATE_DIR/application-contract-ready" ] || exit 0
		library_index_content_running && exit 0
		# Deleting a log whose block another file uses too would free it under
		# that file (docs/ONE_BUILD_UPDATE.md). A fault leaves every log.
		nice -n 19 python3 -B "$CARD_MAP" /dev/mmcblk0p2 heal /storage/bird-data \
			>"$LOG_DIR/card-check.log" 2>&1 || exit 0
		library_index_content_running && exit 0
		# It runs as SCHED_IDLE, which also makes its card access idle.
		exec nice -n 19 python3 /flash/bird/bird-log-prune.py
	) >/dev/null 2>&1 </dev/null &
}

# An installed app's own work: an alarm to set again, a timer to wait for. A
# card without apps pays one lookup. It runs at idle priority, so it does not
# wait for a game to end.
INSTALLED_APPS=${BIRD_INSTALLED_APPS:-/storage/bird-data/Bird/apps/installed.tsv}
start_app_hooks() {
	[ -s "$INSTALLED_APPS" ] || return 0
	(
		trap - TERM HUP INT
		sleep "$LIBRARY_INDEX_DELAY"
		exec "$CONTENT_CLIENT" hook start
	) >/dev/null 2>&1 </dev/null &
}

# A start picture the person chose (themes.py picture). The start file holds it
# for the first menu. The menu after a game takes its wallpaper from the build's
# folder, so the chosen one goes over that. The selector says which one the
# start shows, so both always agree. Behind the menu; a card that never chose a
# picture or a theme pays one lookup.
START_MENUS=${BIRD_START_MENUS:-/flash/bird-menu}
START_WALL=${BIRD_START_WALL:-/flash/bird/launcher-base.xrgb}
START_STATE=${BIRD_START_STATE:-/storage/bird-data/Bird/state}
# There while the top mount on START_WALL is ours. Under it can be the start's
# own: with bird.sqfs the built-in picture is mounted there too, and stays.
WALL_OURS=${BIRD_WALL_OURS:-/run/bird/wall-ours}
show_start_picture() {
	[ -d "$START_MENUS" ] || return 0
	(
		trap - TERM HUP INT
		selector= number= trial=
		{ IFS= read -r -d '' selector <"$START_SELECTOR"; } 2>/dev/null || :
		# During a new build's try the start came from the second selector.
		{ IFS= read -r -d '' trial <"${START_SELECTOR%/*}/trial.conf"; } 2>/dev/null || :
		[ -z "$trial" ] || case "$trial" in *"bird_release=$RELEASE_ID "*) selector=$trial ;; esac
		case "$selector" in */bird-menu/*/start-picture-*) ;; *) exit 0 ;; esac
		# A supervisor that started again has it already.
		[ ! -e "$WALL_OURS" ] || exit 0
		number=${selector##*/start-picture-}
		number=${number%%.cpio.gz*}
		mount --bind "$START_STATE/start-picture-$number.xrgb" "$START_WALL" && : >"$WALL_OURS"
	) </dev/null &
}

# The menu reads the catalogue as it starts, so this comes before it (0.54 s
# on C) and only when something changed. An app says so with one file.
LIBRARY_CHANGED=${BIRD_LIBRARY_CHANGED:-/run/bird/library-changed}
CLIP_SAVED=${BIRD_CLIP_SAVED:-/run/bird/clip/saved}
renew_library() {
	rm -f "$LIBRARY_CHANGED"
	[ -r "$LIBRARY_INDEX" ] && [ ! -e "$LIBRARY_INDEX_DISABLE" ] || return 0
	timeout 10 python3 "$LIBRARY_INDEX" /storage/bird-data \
		>"$LIBRARY_INDEX_LOG" 2>&1 </dev/null
	printf 'bird library index after=%s result=%s uptime=' "$1" "$?"
	uptime_now
}

# PortMaster adds and removes ports. When the folder's names changed, bring the
# catalogue up to date first. Otherwise the menu waits for nothing.
run_portmaster() {
	local before after result=0
	before=$(ls -A "$PORTS_FOLDER" 2>/dev/null)
	radio_free
	run_content --portmaster || result=$?
	after=$(ls -A "$PORTS_FOLDER" 2>/dev/null)
	[ "$before" = "$after" ] || renew_library portmaster
	return "$result"
}

# A restarted supervisor must honor an armed crash guard from its predecessor
# before adopting or starting any launcher process. A first game that this
# predecessor waited for is ours to wait for again, now without its result.
[ ! -s "$FIRST_GAME" ] || [ -e "$HANDOFF_ACTION" ] || join_first_game || :
wait_content_cleanup
player_enter
tidy_link
start_save_adoption
start_library_index
start_app_hooks
show_start_picture

if load_early_launcher; then
	if accept_early_frame "$EARLY_LAUNCHER_PID"; then
		EARLY_HEALTH_COMMITTED=1
		if ! adopt_early_launcher "$EARLY_LAUNCHER_PID"; then
			archive_early_launcher
		fi
	else
		EARLY_ACCEPT_RESULT=$?
		if [ "$EARLY_ACCEPT_RESULT" -eq 1 ] && \
			early_launcher_adoptable "$EARLY_LAUNCHER_PID"; then
			# Keep the already-visible initramfs launcher alive. systemd can
			# restart this supervisor and retry the persistence transaction.
			printf 'bird early frame not accepted; supervisor retry required uptime='
			uptime_now
			exit 1
		fi
		if [ "$EARLY_ACCEPT_REASON" = first-frame-timeout ]; then
			retire_early_launcher "$EARLY_LAUNCHER_PID"
		fi
		archive_early_launcher
	fi
else
	archive_early_launcher
fi
early_menu_stopped
choose_launcher
service_handoff_action
settle_launcher

# A menu that crashed or never drew starts again. The third time in a row ends
# in a message and a power off, never in a loop. A minute of use or a normal
# choice starts the count again.
MENU_CRASHES=0
MENU_CRASHED_AT=0
menu_crashed() {
	local now
	# Something ended it on purpose, such as a shutdown. A menu that never
	# drew got its signal from here.
	case "$HEALTH_REASON:$LAUNCHER_RESULT" in
		first-frame-timeout:*) ;;
		*:129|*:130|*:143) exit 1 ;;
	esac
	# A menu chosen on the handheld that stops gives way to the one before it,
	# and so does the start. A picture alone is not what stops a menu: the three
	# cases where only it changed (theme_refused) are left out.
	local alone=
	case "${THEME_PICK:-}:${THEME_BACK:-}" in
		start-picture:start-picture|start-picture:-|-:start-picture) alone=1 ;;
	esac
	if [ -n "${THEME_BACK:-}" ] && [ -z "$alone" ]; then
		printf 'bird menu=%s stopped, back to the one before\n' "${MENU_NAME:--}"
		THEME_UP=$THEME_BACK THEME_WRITE=$THEME_BACK THEME_BACK= THEME_WALL=${THEME_WAS:--}
		use_menu "$THEME_BACK_NAME" || use_menu -
		[ "$LAUNCHER" != "$OUR_LAUNCHER" ] || show_wall "${THEME_WAS:--}"
		/usr/bin/timeout 60s "$INPUT_TESTER" --notice 'THE MENU STOPPED' \
			'THE MENU BEFORE IT IS BACK.' || :
		return 0
	fi
	# Another menu gets one crash. Ours stays until the next start.
	if [ "$LAUNCHER" != "$OUR_LAUNCHER" ]; then
		printf 'bird menu=%s stopped, back to ours\n' "${MENU_NAME:-}"
		LAUNCHER=$OUR_LAUNCHER
		rm -f /run/bird/look
		# Ours, with its own picture, is what is up now: the next choice goes back
		# to that, and a choice the start has yet to get is it too.
		drop_wall
		THEME_UP=- THEME_WALL=-
		home_write_wait
		[ -z "${THEME_WRITE:-}" ] || THEME_WRITE=-
		leave_own_theme ||
			/usr/bin/timeout 60s "$INPUT_TESTER" --notice 'THE MENU STOPPED' \
				'YOU GET THE BUILT-IN MENU UNTIL THE NEXT START.' || :
		return 0
	fi
	now=$(uptime_now)
	now=${now%%.*}
	case "$now" in *[!0-9]*|'') now=$MENU_CRASHED_AT ;; esac
	# HEALTH_REASON is empty once a menu has drawn. Waiting for one that never
	# does is no time without a crash.
	[ -n "$HEALTH_REASON" ] || [ $((now - MENU_CRASHED_AT)) -le 60 ] ||
		MENU_CRASHES=0
	MENU_CRASHED_AT=$now
	MENU_CRASHES=$((MENU_CRASHES + 1))
	printf 'bird menu crash=%s uptime=%s\n' "$MENU_CRASHES" "$now"
	[ "$MENU_CRASHES" -ge 3 ] || return 0
	/usr/bin/timeout 60s "$INPUT_TESTER" --notice 'THE MENU KEEPS STOPPING' \
		"$MENU_CRASH_TEXT" || :
	# Refused while a save is unfinished: then the menu gets another try.
	request_poweroff || :
}
MENU_CRASH_TEXT='THE HANDHELD WILL SWITCH OFF NOW.
TURN IT ON TO TRY AGAIN.

IF THIS COMES BACK HOLD L2 AND R2
WHILE YOU TURN IT ON TO REPAIR IT.'

while :; do
	jobs_allow
	# A launcher that left for a game has removed its own marker. A crash, the
	# early launcher and the slot launcher leave one behind.
	[ ! -e "$FIRST_FRAME" ] || rm -f "$FIRST_FRAME"
	dpad_reset
	"$LAUNCHER" ${SWITCHED:+"$SWITCHED"} &
	LAUNCHER_PID=$!
	closing_watch
	SWITCHED=
	if ! mark_healthy "$LAUNCHER_PID"; then
		if launcher_exited "$LAUNCHER_PID"; then
			reap_launcher "$LAUNCHER_PID"
		else
			stop_and_reap_launcher "$LAUNCHER_PID"
		fi
		printf 'bird launcher startup failure reason=%s result=%s uptime=' \
			"$HEALTH_REASON" "$LAUNCHER_RESULT"
		uptime_now
		menu_crashed
		continue
	fi
	settle_logs
	after_game_start
	jobs_start
	settle_selectors
	# A menu chosen on the handheld has drawn: now the start may show it too.
	# Then the start could not be given a changed Home last time (docs/MENU.md).
	# Looked at once a start. Both wait for a new build's one try, settled above:
	# all of them write the start files. A write that ended during a game is
	# looked at here, so that one it put off starts again behind this menu.
	[ ! -e "${THEME_PLAYED:-}" ] || [ -z "$HOME_WRITER" ] ||
		kill -0 "$HOME_WRITER" 2>/dev/null || home_write_wait
	if [ -n "${THEME_WRITE:-}" ]; then
		theme_write_start
	else
		home_watch
	fi
	transition_settle
	reap_launcher "$LAUNCHER_PID"
	RESULT=$LAUNCHER_RESULT
	STOPPED=$LAUNCHER
	# A game starts at once (above) beside a theme being written. The next action,
	# or switching off from the game, waits for it, and hears then how it went.
	if [ "$RESULT" = 10 ] && [ -n "${THEME_WRITING:-}" ]; then
		: >"$THEME_PLAYED"
	else
		home_write_wait
		[ -z "${THEME_FAILED:-}" ] || theme_refused "$RESULT"
	fi
	case "$RESULT" in 1[0-9]|2[0-9]|3[0-2]) MENU_CRASHES=0 ;; esac
	after_game_stop
	printf 'bird launcher result=%s uptime=' "$RESULT"
	uptime_now
	case "$RESULT" in 1[0-9]|2[0-9]|3[0-2]) update_note "$RESULT" || RESULT=13 ;; esac
	# A reload and sleep don't wait for a port that still closes, and switching off
	# has its own word when one doesn't end. The menu has asked before all others.
	case "$RESULT" in
		11|13|14|22) ;;
		1[0-9]|2[0-9]|3[0-2])
			closing_wait || {
				rm -f "$REQUEST"
				continue
			}
			;;
	esac
	case "$RESULT" in
		10) run_games ;;
		11) request_poweroff menu ;;
		12) run_portmaster ;;
		13)
			printf 'bird launcher user-requested reload\n'
			;;
		14) request_reboot ;;
		15) run_input_tester ;;
		16) run_battery_settings ;;
		17) run_update ;;
		18) run_bluetooth ;;
		19) run_import_saves ;;
		20) run_problem_report ;;
		21) run_wifi ;;
		22) run_sleep ;;
		23) run_app ;;
		24) run_licenses ;;
		25) run_together ;;
		26) run_collection_name ;;
		27) run_players ;;
		28) run_theme picture ;;
		29) run_emulators ;;
		30) run_downloads ;;
		31) run_folders ;;
		32) run_about ;;
		*)
			printf 'bird launcher unexpected post-frame exit=%s\n' "$RESULT"
			# A refused theme may have replaced the menu that stopped already: the
			# one brought back is not to blame.
			case "$RESULT:$STOPPED" in 129:*|130:*|143:*|*:?*) menu_crashed ;; esac
			;;
	esac
done
