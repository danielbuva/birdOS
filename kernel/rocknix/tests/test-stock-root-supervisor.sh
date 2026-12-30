#!/bin/bash
# Host-only regression coverage for the final-root supervisor's fail-stopped
# launcher ownership and request-dispatch contracts.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
SUPERVISOR=$ROOT/kernel/rocknix/stock-root/supervisor.sh
SERVICE=$ROOT/kernel/rocknix/stock-root/essway.service
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-supervisor.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

grep -Fq 'LAUNCHER=/flash/bird/bird-launcher' "$SUPERVISOR"
# No process runs between a game and the menu to clear the frame marker, but
# a stale one can never vouch for the next launcher.
grep -A2 -Fx '	[ ! -e "$FIRST_FRAME" ] || rm -f "$FIRST_FRAME"' "$SUPERVISOR" | \
	grep -Fqx '	"$LAUNCHER" ${SWITCHED:+"$SWITCHED"} &'
grep -Fq 'RUNNER=/flash/bird/run-content.sh' "$SUPERVISOR"
grep -Fq 'INPUT_TESTER=/flash/bird/bird-input-tester' "$SUPERVISOR"
grep -Fq 'PIDWAIT=/flash/bird/bird-pidwait' "$SUPERVISOR"
grep -Fq 'bird launcher startup failure reason=%s result=%s uptime=' \
	"$SUPERVISOR"
grep -Fq 'bird launcher unexpected post-frame exit=%s' "$SUPERVISOR"
grep -Fqx 'Restart=no' "$SERVICE"

if grep -Eq 'KERNEL\.fallback|extlinux\.fallback|ATTEMPTS|boot-attempt|reset_boot_attempts|systemctl reboot --force|startup_backoff|runtime_backoff' \
		"$SUPERVISOR" "$SERVICE"; then
	printf '%s\n' 'automatic launcher recovery remains in final-root supervisor' >&2
	exit 1
fi

# Preserve the small pure helpers used by content diagnostics and atomic
# handoff parsing, including their strict terminating-newline contract.
FUNCTIONS=$TMP/functions.sh
awk '
	/^classify_exit_status\(\) \{/,/^}/ {print; next}
	/^read_single_line_file\(\) \{/,/^}/ {print; next}
	/^content_process_identity_status\(\) \{/,/^}/ {print; next}
	/^content_cleanup_guard_active\(\) \{/,/^}/ {print; next}
	/^content_network_owner_matches\(\) \{/,/^}/ {print; next}
	/^content_cleanup_is_background_network\(\) \{/,/^}/ {print; next}
	/^content_cleanup_pending\(\) \{/,/^}/ {print; next}
' "$SUPERVISOR" >"$FUNCTIONS"
# shellcheck source=/dev/null
. "$FUNCTIONS"

classify_exit_status 0
[ "$CONTENT_EXIT_CLASS" = success ]
classify_exit_status 7
[ "$CONTENT_EXIT_CLASS" = exit-7 ]
classify_exit_status 137
[ "$CONTENT_EXIT_CLASS" = sigkill ]
classify_exit_status 143
[ "$CONTENT_EXIT_CLASS" = sigterm ]

LINE=$TMP/line
printf '10\n' >"$LINE"
read_single_line_file "$LINE"
[ "$SINGLE_LINE_VALUE" = 10 ]
printf '10' >"$LINE"
! read_single_line_file "$LINE" || false
printf '10\n11\n' >"$LINE"
! read_single_line_file "$LINE" || false

cat >"$TMP/fake-timeout" <<'EOF'
#!/bin/sh
while [ "$#" -gt 0 ]; do
	case "$1" in
		--signal=*|--kill-after=*|1s) shift ;;
		*) break ;;
	esac
done
exec "$@"
EOF
cat >"$TMP/fake-systemctl" <<'EOF'
#!/bin/sh
cat "$BIRD_TEST_GUARD_ACTIVE"
EOF
chmod 0755 "$TMP/fake-timeout" "$TMP/fake-systemctl"
CONTENT_STATE_DIR=$TMP/content-state
CLOSING=$CONTENT_STATE_DIR/content-runner-closing.state
NETWORK_OWNER=$TMP/network-owner
PROCESS_PROC_ROOT=$TMP/proc
CONTENT_TIMEOUT_PROGRAM=$TMP/fake-timeout
CONTENT_SYSTEMCTL_PROGRAM=$TMP/fake-systemctl
BIRD_TEST_GUARD_ACTIVE=$TMP/guard-active
export BIRD_TEST_GUARD_ACTIVE
BOOT_ID_FULL=12345678-aaaa-bbbb-cccc-123456789abc
BOOT_ID=12345678
RUNNER_PID=4242
RUNNER_START=777
TOKEN=$BOOT_ID-$RUNNER_PID-$RUNNER_START
STATE=$CONTENT_STATE_DIR/content-runner-$TOKEN.state
mkdir -p "$CONTENT_STATE_DIR" "$PROCESS_PROC_ROOT"
printf '%s\n' active >"$BIRD_TEST_GUARD_ACTIVE"
printf '%s\n' "$TOKEN" >"$NETWORK_OWNER"
write_background_state() {
	printf '%s\n' \
		version=2 \
		armed=1 \
		"session_token=$TOKEN" \
		"boot_id=$BOOT_ID_FULL" \
		"runner_pid=$RUNNER_PID" \
		"runner_start_ticks=$RUNNER_START" \
		scope_expected=0 \
		scope_unit= \
		scope_invocation=none \
		scope_runner_pid= \
		scope_runner_start_ticks= \
		sway_owned=0 \
		network_owned=1 \
		cleanup_mode=background-network-active \
		"guard_unit=bird-content-guard-$TOKEN.service" \
		"session_log=/storage/bird-data/Bird/log/stock-root-content-$BOOT_ID-12345-portmaster.log" \
		>"$STATE"
}

write_background_state
! content_cleanup_pending || false

sed 's/cleanup_mode=background-network-active/cleanup_mode=background-network-pending/' \
	"$STATE" >"$STATE.next"
mv -f "$STATE.next" "$STATE"
content_cleanup_pending

write_background_state
mkdir -p "$PROCESS_PROC_ROOT/$RUNNER_PID"
printf '%s\n' \
	"$RUNNER_PID (bird runner) S 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 $RUNNER_START 20" \
	>"$PROCESS_PROC_ROOT/$RUNNER_PID/stat"
content_cleanup_pending
printf '%s\n' malformed >"$PROCESS_PROC_ROOT/$RUNNER_PID/stat"
content_cleanup_pending
printf '%s\n' \
	"$RUNNER_PID (replacement) S 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 778 20" \
	>"$PROCESS_PROC_ROOT/$RUNNER_PID/stat"
! content_cleanup_pending || false
rm -rf "$PROCESS_PROC_ROOT/$RUNNER_PID"

sed 's/cleanup_mode=background-network-active/cleanup_mode=foreground/' "$STATE" \
	>"$STATE.next"
mv -f "$STATE.next" "$STATE"
content_cleanup_pending

write_background_state
sed 's/scope_expected=0/scope_expected=1/' "$STATE" >"$STATE.next"
mv -f "$STATE.next" "$STATE"
content_cleanup_pending

write_background_state
sed 's/^armed=1$/armed=0/' "$STATE" >"$STATE.next"
mv -f "$STATE.next" "$STATE"
content_cleanup_pending

write_background_state
sed 's/^scope_unit=$/scope_unit=bird-content-stale.scope/' "$STATE" \
	>"$STATE.next"
mv -f "$STATE.next" "$STATE"
content_cleanup_pending

write_background_state
sed 's/^scope_invocation=none$/scope_invocation=stale/' "$STATE" \
	>"$STATE.next"
mv -f "$STATE.next" "$STATE"
content_cleanup_pending

write_background_state
sed 's/^sway_owned=0$/sway_owned=1/' "$STATE" >"$STATE.next"
mv -f "$STATE.next" "$STATE"
content_cleanup_pending

write_background_state
sed 's/^network_owned=1$/network_owned=0/' "$STATE" >"$STATE.next"
mv -f "$STATE.next" "$STATE"
content_cleanup_pending

write_background_state
sed 's/^version=2$/version=1/' "$STATE" >"$STATE.next"
mv -f "$STATE.next" "$STATE"
content_cleanup_pending

write_background_state
sed 's/^boot_id=.*/boot_id=wrong-boot/' "$STATE" >"$STATE.next"
mv -f "$STATE.next" "$STATE"
content_cleanup_pending

write_background_state
sed 's/^guard_unit=.*/guard_unit=wrong.service/' "$STATE" >"$STATE.next"
mv -f "$STATE.next" "$STATE"
content_cleanup_pending

write_background_state
sed 's#^session_log=.*#session_log=/storage/bird-data/Bird/log/wrong.log#' \
	"$STATE" >"$STATE.next"
mv -f "$STATE.next" "$STATE"
content_cleanup_pending

write_background_state
awk 'NR == 1 { first = $0; next } NR == 2 { print; print first; next } { print }' \
	"$STATE" >"$STATE.next"
mv -f "$STATE.next" "$STATE"
content_cleanup_pending

write_background_state
WRONG_STATE=$CONTENT_STATE_DIR/content-runner-wrong.state
mv "$STATE" "$WRONG_STATE"
content_cleanup_pending
mv "$WRONG_STATE" "$STATE"

write_background_state
printf '%s' "$(cat "$STATE")" >"$STATE"
content_cleanup_pending

write_background_state
printf '%s\n' unexpected=field >>"$STATE"
content_cleanup_pending

write_background_state
printf '%s\n' replacement-owner >"$NETWORK_OWNER"
content_cleanup_pending

write_background_state
: >"$NETWORK_OWNER"
content_cleanup_pending

printf '%s' "$TOKEN" >"$NETWORK_OWNER"
content_cleanup_pending

printf '%s\n%s\n' "$TOKEN" extra >"$NETWORK_OWNER"
content_cleanup_pending

printf '%s\n' "$TOKEN" >"$TMP/network-owner-target"
rm -f "$NETWORK_OWNER"
ln -s "$TMP/network-owner-target" "$NETWORK_OWNER"
content_cleanup_pending
rm -f "$NETWORK_OWNER"

write_background_state
printf '%s\n' "$TOKEN" >"$NETWORK_OWNER"
printf '%s\n' malformed >"$CONTENT_STATE_DIR/content-runner-invalid.state"
content_cleanup_pending
rm -f "$CONTENT_STATE_DIR/content-runner-invalid.state"
! content_cleanup_pending || false

printf '%s\n' "$TOKEN" >"$NETWORK_OWNER"
printf '%s\n' inactive >"$BIRD_TEST_GUARD_ACTIVE"
content_cleanup_pending

printf '%s\n' active >"$BIRD_TEST_GUARD_ACTIVE"
rm -f "$STATE"
ln -s "$TMP/missing-state" "$STATE"
content_cleanup_pending
rm -f "$STATE"
! content_cleanup_pending || false

# The native owner comes first for a library request only. A decline goes to
# the script once. Any other status is final. A dead owner's lease calls
# recovery until it is gone.
eval "$(sed -n '/^dpad_reset() {$/,/^}$/p;/^run_content() {$/,/^}$/p;/^classify_exit_status() {$/,/^}$/p;/^wait_content_cleanup() {$/,/^}$/p;/^play_note() {$/,/^}$/p;/^play_enabled() {$/,/^}$/p;/^read_apps() {$/,/^}$/p;/^play_limit_begin() {$/,/^}$/p;/^play_limit_end() {$/,/^}$/p;/^after_game_start() {$/,/^}$/p;/^after_game_stop() {$/,/^}$/p;/^after_game_end() {$/,/^}$/p;/^after_game_load() {$/,/^}$/p;/^after_game_keep() {$/,/^}$/p;/^after_games() {$/,/^}$/p;/^take_switch() {$/,/^}$/p;/^run_games() {$/,/^}$/p;/^player_enter() {$/,/^}$/p;/^player_known() {$/,/^}$/p;/^player_may_start() {$/,/^}$/p;/^battery_may_start() {$/,/^}$/p;/^card_may_start() {$/,/^}$/p;/^run_players() {$/,/^}$/p;/^stop_save_adoption() {$/,/^}$/p' "$SUPERVISOR")"
PLAYER= PLAYER_LOST= PLAYERS=$TMP/players PLAYER_CHOICE=$TMP/Bird/state/player PLAYER_NOW=$TMP/player ADOPTION_PID=
APPS_LIST=$TMP/installed.tsv PLAY_LOG=$TMP/play-log PLAYING=$TMP/playing BOOT_ID=0a1b2c3d
PLAY_LIMIT=$TMP/play-limit PLAY_LIMITER=$TMP/limiter PLAY_WATCH=
AFTER_GAME= AFTER_PID= AFTER_LOADED=1 AFTER_KEPT=$TMP/after-kept
BIRD_UPTIME_PATH=$TMP/play-uptime
printf '23.75 1.00\n' >"$BIRD_UPTIME_PATH"
uptime_now() { echo 1.00; }
art_stop() { :; }  # The art worker has its own checks below.
transition_boost() { :; }
LIBRARY_CHANGED=$TMP/changed
CLIP_SAVED=$TMP/clip-saved
port_notice() { echo "$1:$2${3:+:$3}" >>"$TMP/noticed"; }
save_notice() { :; }
game_notice() { echo "$1:$2:$3" >>"$TMP/game-noticed"; }
usleep() { :; }
CONTENT_DECLINED=75 REQUEST=$TMP/request
FIRST_GAME=$TMP/first-game HANDOFF_ACTION=$TMP/no-action
DPAD_STICK=$TMP/no-dpad-stick
CONTENT_CLIENT=$TMP/client RUNNER=$TMP/runner CALLS=$TMP/calls CONTENT_LEASE=$CONTENT_STATE_DIR/content-runner-native.state
export CALLS CONTENT_LEASE
cat >"$CONTENT_CLIENT" <<'EOF'
#!/bin/sh
echo "client $*" >>"$CALLS"
[ "$1" != recover ] || { rm -f "$CONTENT_LEASE"; exit 0; }
[ ! -e "$CALLS.lease" ] || echo lease >"$CONTENT_LEASE"
exit "$(cat "$CALLS.status")"
EOF
cat >"$RUNNER" <<'EOF'
#!/bin/sh
echo "runner $*" >>"$CALLS"
exit 5
EOF
chmod 0755 "$CONTENT_CLIENT" "$RUNNER"
dispatch() {
	EXPECTED_STATUS=$1 EXPECTED_CALLS=$2
	shift 2
	: >"$CALLS"
	STATUS=0
	run_content "$@" >/dev/null || STATUS=$?
	[ "$STATUS" -eq "$EXPECTED_STATUS" ]
	[ "$(cat "$CALLS")" = "$EXPECTED_CALLS" ]
}
echo 0 >"$CALLS.status"
dispatch 0 "client run $REQUEST" "$REQUEST"
echo 3 >"$CALLS.status"
dispatch 3 "client run $REQUEST" "$REQUEST"
echo 75 >"$CALLS.status"
dispatch 5 "client run $REQUEST
runner $REQUEST" "$REQUEST"
dispatch 5 'client part ports
runner --portmaster' --portmaster
# A part that cannot start has said so on the screen; the script stays off.
echo 1 >"$CALLS.status"
dispatch 0 'client part ports' --portmaster
echo 137 >"$CALLS.status"
: >"$CALLS.lease"
dispatch 137 "client run $REQUEST
client recover" "$REQUEST"
rm "$CONTENT_CLIENT"
dispatch 5 "runner $REQUEST" "$REQUEST"
# Only a port hands its script and start time to the notice, and an ended
# session shows none.
noticed() {
	rm -f "$TMP/noticed"
	run_content "$REQUEST" >/dev/null || :
	[ "$(cat "$TMP/noticed" 2>/dev/null)" = "$1" ]
}
printf '3\n-\nTower\n/storage/roms/Ports/Tower.sh\n' >"$REQUEST"
noticed '/storage/roms/Ports/Tower.sh:1.00:5'
printf '1\ngambatte\nGame\n/storage/roms/GB/Game.gb\n' >"$REQUEST"
noticed '::5'
rm "$REQUEST"
noticed '::5'
sed -i.bak 's/exit 5/exit 143/' "$RUNNER"
noticed ''
sed -i.bak 's/exit 143/exit 5/' "$RUNNER"
# Bash before 4.2 lacks printf's clock conversion. Supply the same epoch
# seconds for its "now" argument, leaving the journal and its checks intact.
if ! printf '%(%s)T' -1 >/dev/null 2>&1; then
	eval "$(sed -n '/^play_note() {$/,/^}$/ { /%(%s)T/ { s/%(%s)T/%s/; s/ -1 / "$(date +%s)" /; }; p; }' "$SUPERVISOR")"
fi
# The playtime journal is written only while an installed app asks for it.
printf '1\ngambatte\nGame\n/storage/roms/GB/A Game.gb\n' >"$REQUEST"
rm -f "$APPS_LIST" "$PLAY_LOG" "$PLAYING"
run_content "$REQUEST" >/dev/null || :
printf 'bird-apps 1\napp\tclock\t1\t1.0\t1\tCLOCK\nend\t1\n' >"$APPS_LIST"
run_content "$REQUEST" >/dev/null || :
[ ! -e "$PLAY_LOG" ] && [ ! -e "$PLAYING" ] || false
printf 'bird-apps 1\nuse\tplaytime\tplay-log\nend\t1\n' >"$APPS_LIST"
run_content "$REQUEST" >/dev/null || :
run_content --portmaster >/dev/null || :
awk 'NF && $2 == "0a1b2c3d" && $3 == "23" && $4 > 1700000000 {
	rest = $0; sub(/^[^ ]+ [^ ]+ [^ ]+ [^ ]+ ?/, "", rest); print $1 ":" rest }' "$PLAY_LOG" >"$TMP/marks"
printf '%s\n' 'g:/storage/roms/GB/A Game.gb' 'e:5' 'g:app:portmaster' 'e:5' | cmp - "$TMP/marks"
[ -f "$PLAYING" ] && [ ! -s "$PLAYING" ] || false
# Someone other than the first person (docs/PLAYERS.md). Without a choice on the
# card no program runs. A failure starts nothing at all, not even PortMaster.
mkdir -p "$TMP/Bird/state" "$TMP/Bird/players/2"
INPUT_TESTER=$TMP/notice
cat >"$PLAYERS" <<'EOF'
#!/bin/sh
echo "players $*" >>"$CALLS"
exit "$(cat "$CALLS.players")"
EOF
cat >"$INPUT_TESTER" <<'EOF'
#!/bin/sh
echo "notice $2" >>"$CALLS"
EOF
chmod 0755 "$PLAYERS" "$INPUT_TESTER"
start_save_adoption() { echo adoption >>"$CALLS"; }
: >"$CALLS"
player_enter
[ ! -s "$CALLS" ] && [ -z "$PLAYER$PLAYER_LOST" ] || false
echo 2 >"$PLAYER_CHOICE"
echo 2 >"$PLAYER_NOW"
echo 0 >"$CALLS.players"
player_enter >/dev/null
[ "$(cat "$CALLS")" = 'players enter' ] && [ "$PLAYER" = 2 ] || false
rm -f "$PLAY_LOG"
run_content "$REQUEST" >/dev/null || :
awk 'NF { rest = $0; sub(/^[^ ]+ [^ ]+ [^ ]+ [^ ]+ ?/, "", rest); print $1 ":" rest }' "$PLAY_LOG" >"$TMP/marks"
printf '%s\n' 'u:2' 'g:/storage/roms/GB/A Game.gb' 'e:5' | cmp - "$TMP/marks"
awk 'NF && ($2 != "0a1b2c3d" || $3 !~ /^[0-9]+$/ || $4 <= 1700000000) { exit 1 }' "$PLAY_LOG"
# A switch to another game goes into that person's list.
SWITCH_NEXT=$TMP/next SWITCH_STOP=$TMP/stop RECENT_LOG=$TMP/Bird/state/recent.txt LAUNCHER=x OUR_LAUNCHER=y
printf '1\ngambatte\nB\n/storage/roms/GB/B.gb\n' >"$SWITCH_NEXT"
take_switch >/dev/null
[ ! -e "$RECENT_LOG" ] && grep -qx '/storage/roms/GB/B.gb' "$TMP/Bird/players/2/recent.txt" || false
# Ports keep one set of saves, so a guest starts none.
PLAYER=guest
printf '3\n-\nTower\n/storage/roms/Ports/Tower.sh\n' >"$REQUEST"
: >"$CALLS"
run_content "$REQUEST" >/dev/null
run_content --portmaster >/dev/null
[ "$(cat "$CALLS")" = 'notice NOT FOR GUESTS
notice NOT FOR GUESTS' ]
printf '1\ngambatte\nGame\n/storage/roms/GB/A Game.gb\n' >"$REQUEST"
: >"$CALLS"
run_content "$REQUEST" >/dev/null || :
grep -q '^runner ' "$CALLS"
# An empty battery starts no game, a guest's or anybody's; a film still plays.
BATTERY_EMPTY=$TMP/battery-empty
: >"$BATTERY_EMPTY"
: >"$CALLS"
run_content "$REQUEST" >/dev/null
[ "$(cat "$CALLS")" = 'notice BATTERY EMPTY' ]
printf '6\n-\nSong\n/storage/media/LISTEN/a.song\n' >"$REQUEST"
: >"$CALLS"
run_content "$REQUEST" >/dev/null || :
grep -q '^runner ' "$CALLS"
rm "$BATTERY_EMPTY"
printf '1\ngambatte\nGame\n/storage/roms/GB/A Game.gb\n' >"$REQUEST"
# A card that failed to store something asks before a game until the person plays anyway,
# and never before a song. A question that can't be drawn stops nobody.
ask_with() { printf '#!/bin/sh\nprintf "ask %%s\\n" "$2" >>%s\nexit %s\n' "$CALLS" "$1" >"$TMP/ask"; chmod +x "$TMP/ask"; : >"$CALLS"; }
CARD_REFUSES=$TMP/card-refuses CARD_ASKED= GAME_NOTICE_PROGRAM=$TMP/ask
run_content "$REQUEST" >/dev/null || :
: >"$CARD_REFUSES"
ask_with 1
run_content "$REQUEST" >/dev/null
run_content "$REQUEST" >/dev/null
[ "$(cat "$CALLS")" = "ask SAVES MAY BE LOST
ask SAVES MAY BE LOST" ]
# A good card with damaged files needs a repair, not a new card.
printf '#!/bin/sh\nprintf "%%s\\n" "$3" >>%s\nexit 1\n' "$CALLS" >"$TMP/ask"
: >"$CALLS"
run_content "$REQUEST" >/dev/null
echo files >"$CARD_REFUSES"
run_content "$REQUEST" >/dev/null
[ "$(sed 's/.*, then/then/; s/.*computer and/and/' "$CALLS")" = "then use a new card.
and repair the card there. If this happens again, use a new card." ]
ask_with 1
printf '6\n-\nSong\n/storage/media/LISTEN/a.song\n' >"$REQUEST"
: >"$CALLS"
run_content "$REQUEST" >/dev/null || :
! grep -q '^ask ' "$CALLS" || false
grep -q '^runner ' "$CALLS"
printf '1\ngambatte\nGame\n/storage/roms/GB/A Game.gb\n' >"$REQUEST"
ask_with 0
run_content "$REQUEST" >/dev/null || :
run_content "$REQUEST" >/dev/null || :
[ "$(grep -c '^ask ' "$CALLS")" = 1 ]
[ "$(grep -c '^runner ' "$CALLS")" = 2 ]
CARD_ASKED= GAME_NOTICE_PROGRAM=$TMP/no-such-program
: >"$CALLS"
# Use the supervisor's shell options. With errexit, Bash 3.2 returns 1
# (the Back button) for a missing program instead of 127.
(set +e; run_content "$REQUEST") >/dev/null 2>&1 || :
grep -q '^runner ' "$CALLS"
rm "$CARD_REFUSES"
echo 1 >"$CALLS.players"
: >"$CALLS"
player_enter >/dev/null
[ -z "$PLAYER" ] && [ "$PLAYER_LOST" = 1 ] || false
run_content "$REQUEST" >/dev/null
run_content --portmaster >/dev/null
[ "$(cat "$CALLS")" = 'players enter
notice WHO IS PLAYING?
notice WHO IS PLAYING?' ]
# The screen puts it right. The copy of older saves ends before it and goes on after.
echo 0 >"$CALLS.players"
# A request over USB runs beside the supervisor and has to look for itself.
player_known; [ "$PLAYER" = 2 ]
rm "$PLAYER_NOW"; player_known; [ "$PLAYER" = - ]
rm "$PLAYER_CHOICE"; player_known; [ -z "$PLAYER" ]
sleep 30 &
ADOPTION_PID=$!
WAS=$ADOPTION_PID
: >"$CALLS"
tidy_link() { echo 'tidy link' >>"$CALLS"; }
run_players >/dev/null
[ "$(cat "$CALLS")" = 'players 
tidy link
adoption' ] && [ -z "$PLAYER$PLAYER_LOST$ADOPTION_PID" ] && ! kill -0 "$WAS" 2>/dev/null
rm -f "$PLAY_LOG"
# The menu's row reaches it by both ways.
[ "$(grep -c 'run_players ;;' "$SUPERVISOR")" = 2 ]
grep -Eq '^		10\|.*\|27\|28\|29\|30\|31\|32\) return 0 ;;' "$SUPERVISOR"

# A link belongs to the game that Play > Multiplayer starts. One left by a supervisor
# that died is ended before any other game, whose saves it would switch off.
(
	eval "$(sed -n '/^run_together() {$/,/^}$/p;/^tidy_link() {$/,/^}$/p;/^jobs_stop() {$/,/^}$/p;/^radio_free() {$/,/^}$/p' "$SUPERVISOR" | sed 's# || \[ ! -x /usr/libexec/iwd \]##')"
	mkdir -p "$TMP/link/state"
	printf '#!/bin/sh\necho "link $*" >>"%s"\n[ "$1" = tidy ] || rm -rf "%s"\n' "$CALLS" "$TMP/link/run" >"$TMP/link/program"
	printf '#!/bin/sh\nmkdir -p "%s" && : >"%s/args"\nexit 23\n' "$TMP/link/run" "$TMP/link/run" >"$TMP/link/screen"
	chmod +x "$TMP/link/program" "$TMP/link/screen"
	PAGE_RADIO=$TMP/link/no-page LINK=$TMP/link/program TOGETHER=$TMP/link/screen NETPLAY_DIR=$TMP/link/run PLAYER= PLAYER_LOST=
	printf '1\ngambatte\nGame\n/storage/roms/GB/A Game.gb\n' >"$REQUEST"
	: >"$CALLS"
	run_together >/dev/null
	[ "$(sed 's/ .*//' "$CALLS" | tr '\n' ' ')" = 'runner link ' ]
	"$TOGETHER" || :
	: >"$CALLS"
	run_content "$REQUEST" >/dev/null || :
	[ "$(head -n 2 "$CALLS" | sed 's/ .*//' | tr '\n' ' ')" = 'link runner ' ]
	PLAYER_CHOICE=$TMP/link/state/player
	: >"$CALLS"
	tidy_link; wait
	[ ! -s "$CALLS" ]
	: >"$TMP/link/state/link-resume"
	tidy_link; wait
	[ "$(cat "$CALLS")" = 'link tidy' ]
	# The first person's record is not another player's.
	: >"$CALLS"
	PLAYER=2
	tidy_link; wait
	[ ! -s "$CALLS" ]
	mkdir -p "$TMP/link/players/2" && : >"$TMP/link/players/2/link-resume"
	tidy_link; wait
	[ "$(cat "$CALLS")" = 'link tidy' ]
)

# The radio's turn among the pages of the menu. The last stop holds it from before the
# menu is back until it is done, and what it leaves running doesn't.
(
	if ! command -v flock >/dev/null || ! (exec {fd}>/dev/null) 2>/dev/null; then
		echo 'skip - radio handoff needs flock and Bash descriptor allocation'
		exit 0
	fi
	eval "$(sed -n '/^radio_free() {$/,/^}$/p;/^wifi_page_stop() {$/,/^}$/p' "$SUPERVISOR" | sed "s#/flash/bird/bird-network.sh#$TMP/page-stop#;s/-w 20/-w 1/")"
	PAGE_RADIO=$TMP/page-radio
	printf '#!/bin/sh\nsleep 5 &\nsleep .5\necho "$*" >>"%s"\n' "$CALLS" >"$TMP/page-stop"
	chmod +x "$TMP/page-stop"
	: >"$CALLS"
	radio_free
	[ ! -e "$PAGE_RADIO" ]
	wifi_page_stop
	! flock -n "$PAGE_RADIO" true || false
	[ ! -s "$CALLS" ]
	radio_free
	[ "$(cat "$CALLS")" = 'stop page' ] && flock -n "$PAGE_RADIO" true
	# A page's program that hangs holds nobody for ever. One that is killed, no one.
	flock -o "$PAGE_RADIO" sleep 3 &
	sleep .2
	[ "$(radio_free)" = 'bird radio still held by a page' ]
	kill -9 $!
	[ -z "$(radio_free)" ]
)

# Bash runs our EXIT trap in a background part that is ended before it has traps
# of its own, which would remove the folder here.
trap - EXIT INT TERM HUP
# A limit runs the gate, a watcher that is stopped again, and the fold. A
# refusal starts nothing and notes nothing.
cat >"$PLAY_LIMITER" <<'EOF'
#!/bin/sh
echo "limiter $1" >>"$CALLS"
[ "$1" != gate ] || exit "$(cat "$CALLS.gate")"
[ "$1" != watch ] || exec sleep 30
EOF
chmod 0755 "$PLAY_LIMITER"
: >"$PLAY_LIMIT"
echo 0 >"$CALLS.gate"
: >"$CALLS"
run_content "$REQUEST" >/dev/null || :
[ -z "$PLAY_WATCH" ]
for attempt in 1 2 3 4 5 6 7 8 9 10; do
	! grep -q 'limiter fold' "$CALLS" || break
	sleep 0.1
done
grep -q 'limiter gate' "$CALLS" && grep -q '^runner ' "$CALLS" && grep -q 'limiter fold' "$CALLS" || false
echo 10 >"$CALLS.gate"
: >"$CALLS"
rm "$PLAY_LOG"
run_content "$REQUEST" >/dev/null
[ "$(cat "$CALLS")" = 'limiter gate' ] && [ ! -e "$PLAY_LOG" ] || false
# Without the app the limit is nobody's: nothing runs.
rm "$APPS_LIST"
: >"$CALLS"
run_content "$REQUEST" >/dev/null || :
! grep -q limiter "$CALLS" || false
rm -f "$APPS_LIST" "$REQUEST" "$PLAY_LIMIT"
# After a game, apps that asked get its address, once the menu has been up for a
# while, and are stopped before anything else runs. Without one nothing is started.
cat >"$TMP/after" <<'EOF'
#!/bin/sh
[ "$1 $2" != 'hook after-game' ] || : >"$AFTER_GROUP"
echo "client $*" >>"$CALLS"
[ "$1 $2" != 'hook after-game' ] || exec sleep 30
EOF
chmod 0755 "$TMP/after"
CONTENT_CLIENT=$TMP/after
export AFTER_GROUP=$TMP/after-group
BACKLIGHT_POWER=$TMP/bl_power
echo 0 >"$BACKLIGHT_POWER"
AFTER_GAME_DELAY=0.3
AFTER_KEPT=$TMP/after-kept
AFTER_HOMES=$TMP/after-homes
after_wait() {
	for attempt in $(seq 50); do
		! grep -q "$1" "$CALLS" || return 0
		sleep 0.1
	done
	return 1
}
: >"$CALLS"
AFTER_GAME='/storage/roms/GB/A Game.gb'
read_apps
after_game_start
[ -z "$AFTER_PID$AFTER_GAME" ] && [ ! -s "$CALLS" ] || false
printf 'bird-apps 1\non\tsync\tafter-game\tauto\tbin/sync\nend\t1\n' >"$APPS_LIST"
AFTER_GAME='/storage/roms/GB/A Game.gb'
read_apps
# Gone before the wait is over: no program ran, not even one to stop it, and the
# game is not forgotten.
after_game_start
sleep 0.1
[ ! -s "$CALLS" ]
after_game_stop
[ -z "$AFTER_PID" ] && [ ! -s "$CALLS" ] || false
[ "$AFTER_GAME" = '/storage/roms/GB/A Game.gb' ]
# In standby nothing begins either.
echo 4 >"$BACKLIGHT_POWER"
after_game_start
sleep 0.6
after_game_stop
[ ! -s "$CALLS" ] && [ "$AFTER_GAME" = '/storage/roms/GB/A Game.gb' ] || false
echo 0 >"$BACKLIGHT_POWER"
after_game_start
after_wait hook
after_game_stop
[ -z "$AFTER_PID" ]
[ "$(cat "$CALLS")" = 'client hook after-game /storage/roms/GB/A Game.gb
client hook stop after-game' ]
[ "$AFTER_GAME" = '/storage/roms/GB/A Game.gb' ]
# After a switch each game gets its turn, a stop leaves none running, and the
# next menu goes on with the one that was stopped.
cat >"$TMP/after" <<'EOF'
#!/bin/sh
echo "client $*" >>"$CALLS"
[ "$3" != /storage/roms/GB/Long.gb ] || exec sleep 30
EOF
: >"$CALLS"
AFTER_GAME=$'/storage/roms/GB/A Game.gb\n/storage/roms/GB/Long.gb\n/storage/roms/GB/Later.gb'
after_game_start
after_wait Long
after_game_stop
[ "$(cat "$CALLS")" = 'client hook after-game /storage/roms/GB/A Game.gb
client hook after-game /storage/roms/GB/Long.gb
client hook stop after-game' ]
[ "$AFTER_GAME" = $'/storage/roms/GB/Long.gb\n/storage/roms/GB/Later.gb' ]
# All done by itself: nothing is left, and nothing is asked to stop.
rm -f "$AFTER_GROUP"
printf '#!/bin/sh\necho "client $*" >>"$CALLS"\n' >"$TMP/after"
: >"$CALLS"
after_game_start
after_wait Later
sleep 0.2
after_game_stop
[ -z "$AFTER_GAME$AFTER_PID" ]
[ "$(cat "$CALLS")" = 'client hook after-game /storage/roms/GB/Long.gb
client hook after-game /storage/roms/GB/Later.gb' ]
# Standby ended one: it and those behind it wait for the next menu.
printf '#!/bin/sh\necho "client $*" >>"$CALLS"\nexit 75\n' >"$TMP/after"
: >"$CALLS"
AFTER_GAME=$'/storage/roms/GB/A.gb\n/storage/roms/GB/B.gb'
after_game_start
after_wait A.gb
sleep 0.2
after_game_stop
[ "$(wc -l <"$CALLS")" -eq 1 ] && [ "$AFTER_GAME" = $'/storage/roms/GB/A.gb\n/storage/roms/GB/B.gb' ] || false
# Switched off before its turn: on the card only for an app that is set up, and
# done once after the next start, before what was played since.
after_game_start
after_game_keep
[ ! -e "$AFTER_KEPT" ]
mkdir -p "$AFTER_HOMES/sync"
: >"$AFTER_HOMES/sync/auto"
after_game_start
after_game_keep
[ -z "$AFTER_PID" ] && [ "$(cat "$AFTER_KEPT")" = $'/storage/roms/GB/A.gb\n/storage/roms/GB/B.gb' ] || false
printf '#!/bin/sh\necho "client $*" >>"$CALLS"\n' >"$TMP/after"
: >"$CALLS"
AFTER_GAME=/storage/roms/GB/C.gb AFTER_LOADED= APPS_TEXT=
after_game_start
[ -e "$AFTER_KEPT" ]
after_wait C.gb
sleep 0.2
[ ! -e "$AFTER_KEPT" ]
[ "$(sed 's/.*GB.//' "$CALLS" | tr '\n' ' ')" = 'A.gb B.gb C.gb ' ]
# Everything is done, so switching off leaves nothing.
after_game_keep
[ ! -e "$AFTER_KEPT" ] && [ -z "$AFTER_GAME" ] || false
# A game from the early menu, and off before the next one: the older game stays.
echo /storage/roms/GB/A.gb >"$AFTER_KEPT"
AFTER_GAME=/storage/roms/GB/B.gb AFTER_LOADED=
after_game_keep
[ "$(cat "$AFTER_KEPT")" = $'/storage/roms/GB/A.gb\n/storage/roms/GB/B.gb' ]
rm -f "$AFTER_KEPT"
AFTER_GAME=
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

# From game to game (docs/GAME_SWITCH.md): what the owner left is started
# without a menu, noted as opened, and the next menu learns the last one.
cat >"$TMP/switching" <<'EOF'
#!/bin/sh
[ "$1" = run ] || exit 0
sed -n 4p "$2" >>"$CALLS"
[ ! -e "$CALLS.off" ] || : >"$SWITCH_STOP"
[ ! -s "$CALLS.next" ] || { head -n 4 "$CALLS.next" >"$SWITCH_NEXT"; sed -i.bak 1,4d "$CALLS.next"; }
rm -f "$2"
exit "$(cat "$CALLS.status")"
EOF
chmod 0755 "$TMP/switching"
CONTENT_CLIENT=$TMP/switching SWITCH_NEXT=$TMP/switch-next SWITCH_STOP=$TMP/switch-stop
RECENT_LOG=$TMP/recent.txt LAUNCHER=$TMP/ours OUR_LAUNCHER=$TMP/ours
export SWITCH_NEXT SWITCH_STOP
rm -f "$CALLS.lease" "$SWITCH_NEXT" "$SWITCH_STOP"
switching() {
	STATUS=0 SWITCHED= AFTER_GAME=
	: >"$CALLS"
	printf '\n/storage/roms/GB/One.gb\n' >"$RECENT_LOG"
	printf '1\ngambatte\nONE\n/storage/roms/GB/One.gb\n' >"$REQUEST"
	# shellcheck disable=SC2059
	printf "$1" >"$CALLS.next"
	run_games >"$TMP/switch.log" || STATUS=$?
	PLAYED=$(tr '\n' ';' <"$CALLS") RECENT=$(tr '\n' ';' <"$RECENT_LOG")
}
echo 0 >"$CALLS.status"
switching ''
[ "$STATUS:$PLAYED:$SWITCHED" = '0:/storage/roms/GB/One.gb;:' ] && [ ! -e "$SWITCH_NEXT" ] || false
[ "$RECENT" = ';/storage/roms/GB/One.gb;' ]
switching '1\nsnes9x\nTWO %%s\n/storage/roms/SFC/Two $(x) %%s.sfc\n3\n-\nTHREE\n/storage/roms/ports/Three.sh\n'
[ "$STATUS:$PLAYED" = '0:/storage/roms/GB/One.gb;/storage/roms/SFC/Two $(x) %s.sfc;/storage/roms/ports/Three.sh;' ]
[ "$SWITCHED" = /storage/roms/ports/Three.sh ] && [ ! -s "$SWITCH_NEXT" ] || false
[ "$RECENT" = ';/storage/roms/GB/One.gb;;/storage/roms/SFC/Two $(x) %s.sfc;;/storage/roms/ports/Three.sh;' ]
[ "$AFTER_GAME" = $'/storage/roms/GB/One.gb\n/storage/roms/SFC/Two $(x) %s.sfc\n/storage/roms/ports/Three.sh' ]
grep -q '^bird switch to=/storage/roms/ports/Three.sh uptime=' "$TMP/switch.log"
# There and back: each game is synced once. The last status is the one kept.
echo 3 >"$CALLS.status"
switching '1\ng\nTWO\n/storage/roms/GB/Two.gb\n1\ng\nONE\n/storage/roms/GB/One.gb\n'
[ "$STATUS:$PLAYED" = '3:/storage/roms/GB/One.gb;/storage/roms/GB/Two.gb;/storage/roms/GB/One.gb;' ]
[ "$AFTER_GAME" = $'/storage/roms/GB/One.gb\n/storage/roms/GB/Two.gb' ]
echo 0 >"$CALLS.status"
# A power off asked for from outside, or a cut file: no game follows.
: >"$CALLS.off"
switching '1\ng\nTWO\n/storage/roms/GB/Two.gb\n'
[ -e "$SWITCH_STOP" ] && [ -e "$SWITCH_NEXT" ] && [ ! -s "$CALLS.next" ] || false
[ "$PLAYED:$SWITCHED" = '/storage/roms/GB/One.gb;:' ] && [ ! -s "$SWITCH_NEXT" ] || false
rm "$CALLS.off"
# That power off was refused, or an earlier supervisor left its choice behind.
printf '1\ng\nOLD\n/storage/roms/GB/Old.gb\n' >"$SWITCH_NEXT"
switching ''
[ "$PLAYED:$SWITCHED" = '/storage/roms/GB/One.gb;:' ] && [ ! -e "$SWITCH_STOP" ] || false
switching '1\ng\nTWO\n\n'
[ "$PLAYED:$SWITCHED" = '/storage/roms/GB/One.gb;:' ] && [ ! -s "$SWITCH_NEXT" ] || false
# A theme gets no argument that it doesn't know.
LAUNCHER=$TMP/theme
switching '1\ng\nTWO\n/storage/roms/GB/Two.gb\n'
[ "$PLAYED:$SWITCHED" = '/storage/roms/GB/One.gb;/storage/roms/GB/Two.gb;:' ]
rm "$APPS_LIST"
CONTENT_CLIENT=$TMP/client
# A crashed menu starts again. The third crash, each within a minute of the
# last, shows the message and switches off. check-menu-crash-guest.sh runs it.
START_SELECTOR=$TMP/selector
HOME_WRITER=
WALL_OURS=$TMP/no-wall
eval "$(sed -n '/^menu_crashed() {$/,/^}$/p;/^leave_own_theme() {$/,/^}$/p;/^home_write_wait() {$/,/^}$/p;/^drop_wall() {$/,/^}$/p' "$SUPERVISOR" | sed 's#/usr/bin/timeout 60s#timeout 60s#')"
MENU_CRASH_TEXT=text INPUT_TESTER=screen LAUNCHER=/ours OUR_LAUNCHER=/ours
timeout() { echo "screen $1 $3" >>"$CALLS"; }
request_poweroff() { echo off >>"$CALLS"; return 74; }
crashes() {
	WANT=$1 MENU_CRASHES=0 MENU_CRASHED_AT=0
	shift
	: >"$CALLS"
	for AT in "$@"; do
		uptime_now() { echo "$AT.50"; }
		menu_crashed >/dev/null
	done
	[ "$(tr '\n' ';' <"$CALLS")" = "$WANT" ]
}
HEALTH_REASON= LAUNCHER_RESULT=139
crashes '' 100 101
crashes 'screen 60s --notice;off;' 100 101 102
crashes 'screen 60s --notice;off;' 100 160 220
crashes '' 100 101 162 163
# Waiting for a menu that never draws is not a minute without a crash.
for HEALTH_REASON in first-frame-timeout child-exit; do
	crashes 'screen 60s --notice;off;' 100 170 240
done
HEALTH_REASON=
# A normal choice between them starts the count again.
eval "chosen() { $(grep -F 'MENU_CRASHES=0 ;; esac' "$SUPERVISOR"); }"
for RESULT in 10 13 23 24; do
	crashes '' 100 101
	chosen
	HEALTH_REASON=child-exit
	menu_crashed >/dev/null
	[ "$MENU_CRASHES" -eq 1 ] && [ ! -s "$CALLS" ] || false
	HEALTH_REASON=
done
crashes '' 100 101
for RESULT in 0 1 9 33 139; do chosen; done
[ "$MENU_CRASHES" -eq 2 ]
# Every action the loop knows is a normal choice in each of its three lists, and
# nothing else is: 29 and 30 came later and were left out.
actions=$(sed -n '/^while :; do$/,$p' "$SUPERVISOR" | sed -n 's/^\t\t\([0-9][0-9]\)) .*/\1/p;s/^\t\t\([0-9][0-9]\))$/\1/p' | sort -u)
[ "$(echo "$actions" | head -1)" = 10 ] && [ "$(echo "$actions" | wc -l)" -ge 21 ] || false
eval "listed() { case \"\$1\" in $(sed -n 's/^\t\t\(1\[0-9\].*\))$/\1/p' "$SUPERVISOR")) return 0 ;; esac; return 1; }"
eval "noted() { $(grep -F 'update_note "$RESULT" || RESULT=13' "$SUPERVISOR"); }"
update_note() { NOTED=1; }
RESULT=0
while [ "$RESULT" -lt 100 ]; do
	known=1
	echo "$actions" | grep -qx "$RESULT" || known=
	MENU_CRASHES=2 NOTED= waits=
	chosen
	noted
	! listed "$RESULT" || waits=1
	case "$known:$MENU_CRASHES:$NOTED:$waits" in 1:0:1:1|:2::) ;; *)
		echo "action $RESULT: known=$known crashes=$MENU_CRASHES note=$NOTED waits=$waits" >&2
		exit 1 ;;
	esac
	RESULT=$((RESULT + 1))
done
unset -f update_note
# Refused, with a save unfinished: the menu came back and crashed again.
crashes 'screen 60s --notice;off;screen 60s --notice;off;' 1 2 3 4
for LAUNCHER_RESULT in 129 130 143; do
	for HEALTH_REASON in '' child-exit; do ! (menu_crashed) || exit 1; done
	HEALTH_REASON=first-frame-timeout
	crashes '' 100
done
# Another menu gets one crash, then ours comes, with a fresh count.
HEALTH_REASON= LAUNCHER_RESULT=139 LAUNCHER=/other/shelf
crashes 'screen 60s --notice;' 100 101 102
[ "$LAUNCHER" = /ours ]
LAUNCHER=/other/shelf
crashes 'screen 60s --notice;screen 60s --notice;off;' 100 101 102 103
LAUNCHER=/other/shelf LAUNCHER_RESULT=143
! (menu_crashed) || exit 1
# With a theme file the person converted, the start gets ours for good.
eval "$(sed -n '/^early_menu_stopped() {$/,/^}$/p;/^read_completed_handoff_action() {$/,/^}$/p;/^read_single_line_file() {$/,/^}$/p' "$SUPERVISOR")"
THEMES=$TMP/left.py EARLY_JUDGED=$TMP/judged HANDOFF_ACTION=$TMP/early-action
printf '%s\n' 'import sys; open(__file__ + ".ran", "a").write(sys.argv[1] + "\n")' \
	'sys.exit(open(__file__ + ".code").read() == "1")' >"$THEMES"
starts_with() { printf 'LABEL BIRD\n  LINUX /a\n  INITRD /%s\n  FDT /b\n' "$1" >"$START_SELECTOR"; }
# left WANT: which notices came, and whether the start was changed.
left() {
	local ran=
	[ ! -e "$THEMES.ran" ] || ran=$(tr '\n' ';' <"$THEMES.ran")
	[ "$(tr '\n' ';' <"$CALLS")$ran" = "$1" ]
	: >"$CALLS"
	rm -f "$THEMES.ran"
}
printf 0 >"$THEMES.code"
LAUNCHER_RESULT=139
starts_with bird-menu/v1/own-theme-77.cpio.gz
: >"$CALLS"; LAUNCHER=/other/shelf; menu_crashed >/dev/null; left 'screen 60s --notice;failed;'
[ "$LAUNCHER" = /ours ]
printf 1 >"$THEMES.code"
LAUNCHER=/other/shelf; menu_crashed >/dev/null; left 'screen 60s --notice;failed;'
printf 0 >"$THEMES.code"
# The menu of the start: stopped is one that left no action.
stopped() { rm -f "$EARLY_JUDGED"; early_menu_stopped; }
# Every action the menu can leave is one, and is acted on.
for NUMBER in $(sed -n 's/^#define ACTION_[A-Z_]* //p' "$ROOT/launcher/menu.generated.h"); do
	printf '%s\n' "$NUMBER" >"$HANDOFF_ACTION"; read_completed_handoff_action
	sed -n '/^dispatch_handoff_action() {$/,/^}$/p' "$SUPERVISOR" | grep -q "^[[:space:]]*$NUMBER) consume_handoff_action"
done
rm "$HANDOFF_ACTION"
stopped; left 'screen 60s --notice;failed;'
printf 10 >"$HANDOFF_ACTION"; stopped; left 'screen 60s --notice;failed;'
printf '10\n' >"$HANDOFF_ACTION"; stopped; left ''
# Its game was chosen and runs. A supervisor that comes back now finds no action.
rm "$HANDOFF_ACTION"
early_menu_stopped; left ''
# Another start of ours under bird-menu is asked about too: it may carry a note of
# Home (docs/MENU.md). 1: nothing to leave. 3: the note is out, no theme to name.
for CODE in 1 3; do
	printf 'import sys; open(__file__ + ".ran", "a").write(sys.argv[1] + "\\n")\nsys.exit(%s)\n' $CODE >"$THEMES"
	for NAME in bird-menu/v1/plain-1.cpio.gz bird-menu/v1/home-style-7.cpio.gz; do
		starts_with "$NAME"
		stopped; left 'failed;'
		LAUNCHER=/other/shelf; menu_crashed >/dev/null; left 'screen 60s --notice;failed;'
	done
done
starts_with bird-releases/v1/bird-initramfs.cpio.gz
stopped; left ''
LAUNCHER=/other/shelf; menu_crashed >/dev/null; left 'screen 60s --notice;'
rm "$START_SELECTOR"
stopped; left ''
LAUNCHER=/other/shelf
unset -f timeout
uptime_now() { echo 1.00; }

# Bash 3.2 supports the pipe but needs a fixed descriptor. Reserve 9 in
# this fixture for the menu program, including the two handoffs below.
if ! (exec {fd}>/dev/null) 2>/dev/null; then
	sed 's/exec {MENU_PROGRAM}< </MENU_PROGRAM=9; exec 9< </; s/exec {MENU_PROGRAM}/exec 9/' "$SUPERVISOR" >"$TMP/supervisor.sh"
	SUPERVISOR=$TMP/supervisor.sh
fi
# Its own later program follows a menu that wrote its name and left properly.
# choose NAME ACTION: what starts next.
eval "$(sed -n '/^choose_launcher() {$/,/^}$/p;/^settle_launcher() {$/,/^}$/p;/^home_write_wait() {$/,/^}$/p;/^read_completed_handoff_action() {$/,/^}$/p;/^read_single_line_file() {$/,/^}$/p' "$SUPERVISOR")"
choose() {
	(
		FIRST_FRAME=$TMP/frame HANDOFF_ACTION=$TMP/frame-action LAUNCHER=/ours
		OUR_LAUNCHER=/ours MENU_NAME= MENU_PROGRAM= CONTENT_CLIENT=$TMP/menus THEMES=$TMP/themes.py HOME_WRITER=
		rm -f "$FIRST_FRAME" "$HANDOFF_ACTION"
		[ "$1" = none ] || printf "$1" >"$FIRST_FRAME"
		[ "$2" = none ] || printf "$2" >"$HANDOFF_ACTION"
		choose_launcher >/dev/null
		settle_launcher >/dev/null
		printf '%s\n' "$LAUNCHER"
	)
}
# An added theme's program comes from its mounted package. Without it the next
# start is put right, and then there may be one.
printf '%s\n' '#!/bin/sh' '[ "$1" = menu ] && [ -s "$TMP/theme-$2" ] && cat "$TMP/theme-$2"' >"$TMP/menus"
printf '%s\n' 'import sys; open(__file__ + ".ran", "a").write(sys.argv[1] + "\n")' >"$TMP/themes.py"
chmod 0755 "$TMP/menus"
export TMP
printf '#!/bin/sh\n' >"$TMP/outside"
printf 'not a program\n' >"$TMP/notes"
chmod 0755 "$TMP/outside"
for NAME in outside shelf; do echo "$TMP/outside" >"$TMP/theme-$NAME"; done
echo "$TMP/notes" >"$TMP/theme-notes"
[ "$(choose 'shelf\n' '10\n')" = "$TMP/outside" ]
for NAME in none '' 'shelf' 'gone\n' 'notes\n' '../outside\n' '/outside\n' '.\n' 'shelf\nshelf\n' 'SHELF\n'; do
	[ "$(choose "$NAME" '10\n')" = /ours ]
done
# It crashed, or its action is not whole.
for ACTION in none '' '10' '99\n'; do
	[ "$(choose 'shelf\n' "$ACTION")" = /ours ]
done
[ "$(sort -u "$TMP/themes.py.ran")" = renew ]
rm "$TMP/themes.py.ran"
echo "$TMP/outside" >"$TMP/theme-added"
[ "$(choose 'added\n' '10\n')" = "$TMP/outside" ]
[ ! -e "$TMP/themes.py.ran" ]
# A changed Home is written beside the menu, and what comes next waits for it.
(
	eval "$(sed -n '/^home_write_wait() {$/,/^}$/p;/^home_write_start() {$/,/^}$/p' "$SUPERVISOR")"
	HOME_WRITER= CARD_SILENT=$TMP/no-silent THEMES=$TMP/slow.py
	printf '%s\n' 'import sys, time; time.sleep(1); open(__file__ + ".ran", "a").write(" ".join(sys.argv[1:]) + "\n")' >"$THEMES"
	home_write_start
	[ -n "$HOME_WRITER" ] && [ ! -e "$THEMES.ran" ] || false
	home_write_wait
	[ -z "$HOME_WRITER" ] && [ "$(cat "$THEMES.ran")" = home ] || false
	home_write_wait
	# Stuck in a card that died meanwhile: it can't be ended, and isn't waited for.
	eval "$(sed -n '/^home_write_start() {$/,/^}$/p' "$SUPERVISOR" | sed 's# 120s # 1s #')"
	printf '%s\n' 'import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(15)' >"$THEMES"
	BEGAN=$SECONDS
	home_write_start
	home_write_wait
	[ "$((SECONDS - BEGAN))" -lt 10 ]
)
# A game starts while a theme is still written. Anything else waits for it, and
# so does a game beside the writing of Home.
(
	eval "gate() { $(sed -n '/^while :; do$/,$p' "$SUPERVISOR" | sed -n '/^	if \[ "$RESULT" = 10 \] && /,/^	fi$/p'); }"
	home_write_wait() { echo wait >>"$TMP/gate"; }
	theme_refused() { echo "refused $1" >>"$TMP/gate"; }
	: >"$TMP/gate"
	THEME_PLAYED=$TMP/gate-played
	rm -f "$THEME_PLAYED"
	THEME_WRITING=shelf THEME_FAILED=1
	RESULT=10; gate
	[ ! -s "$TMP/gate" ] && [ -e "$THEME_PLAYED" ] || false
	RESULT=11; gate
	[ "$(tr '\n' ';' <"$TMP/gate")" = 'wait;refused 11;' ]
	: >"$TMP/gate"
	THEME_WRITING= THEME_FAILED=
	RESULT=10; gate
	[ "$(cat "$TMP/gate")" = wait ]
)
# A later try and a new build's one try both write the start files: the build is
# settled first. Then one look a start, behind the first menu that stays up, at
# whether its first picture had other roots than the card.
(
	eval "later() { $(sed -n '/^while :; do$/,$p' "$SUPERVISOR" | sed -n '/^	settle_selectors$/,/^	transition_settle$/p' | sed '$d'); }"
	eval "$(sed -n '/^home_is_new() {$/,/^}$/p;/^home_watch() {$/,/^}$/p;/^home_write_wait() {$/,/^}$/p' "$SUPERVISOR" | sed 's#/usr/bin/timeout --signal=KILL 120s ##')"
	HOME_RETRY=$TMP/due-retry HOME_SEEN=$TMP/seen-quiet HOME_QUIET=$TMP/card-quiet HOME_TURNS=$TMP/turn
	HOME_WRITER= HOME_TURN= CARD_SILENT=$TMP/no-silent START_WORDS=$TMP/words THEMES=$TMP/watch.py
	echo 'quiet bird_release=v2' >"$START_WORDS"
	printf '%s\n' 'import sys; open(sys.argv[0] + ".ran", "a").write(" ".join(sys.argv[1:]) + "\n")' >"$THEMES"
	: >"$TMP/due"
	settle_selectors() { echo settle >>"$TMP/due"; }
	# The menu stays: the look has its turn.
	stays() { wait "$HOME_WRITER"; home_write_wait; }
	ran() { [ "$(cat "$THEMES.ran" 2>/dev/null)" = "$1" ] || return 1; rm -f "$THEMES.ran"; }
	again() { HOME_LATER=1 HOME_DELAY=0; later; stays; [ -z "$HOME_WRITER$HOME_LATER$HOME_TURN" ]; }
	: >"$HOME_RETRY"
	again; ran 'home again'
	later # Once a start.
	[ -z "$HOME_WRITER" ]
	[ "$(tr '\n' ';' <"$TMP/due")" = 'settle;settle;' ]
	rm "$HOME_RETRY"
	again; ran ''
	echo recent >"$HOME_SEEN"
	# The word comes after the first frame, and is not missed.
	rm "$HOME_SEEN"
	HOME_LATER=1 HOME_DELAY=1; later
	echo recent >"$HOME_SEEN"
	stays; ran 'home again'
	# A trial from memory leaves the card's start as it is.
	echo 'quiet bird.trial=1 more' >"$START_WORDS"
	again; ran ''
	echo quiet >"$START_WORDS"
	# Left before that: nothing waits, nothing is written, and the next menu looks.
	HOME_LATER=1 HOME_DELAY=2; later
	OLD=$HOME_WRITER BEGAN=$SECONDS
	home_write_wait
	[ "$((SECONDS - BEGAN))" -lt 2 ] && [ -z "$HOME_WRITER" ] && [ "$HOME_LATER" = 1 ] || false
	wait "$OLD"
	ran ''
	again; ran 'home again'
	echo recent >"$HOME_QUIET"
	again; ran ''
	echo >"$HOME_SEEN"
	again; ran 'home again'
	echo >"$HOME_QUIET"
	again; ran ''
	case $- in *C*) false ;; esac
)
[ "$(grep -c '^		home_watch$' "$SUPERVISOR")" = 1 ]
grep -Fqx 'HOME_LATER=1' "$SUPERVISOR"
[ "$(grep -c '^	home_write_wait$' "$SUPERVISOR")" = 8 ]
# Removed while the handheld runs, with the page it opened.
echo "$TMP/no-more" >"$TMP/theme-added"
[ "$(choose 'added\n' '10\n')" = /ours ]
[ "$(cat "$TMP/themes.py.ran")" = renew ]
rm "$TMP/themes.py.ran"
grep -A3 -Fx 'early_menu_stopped' "$SUPERVISOR" | tr '\n' ' ' | grep -Fqx 'early_menu_stopped choose_launcher service_handoff_action settle_launcher '
# A new build's one try is settled once, as soon as a menu has drawn
# (docs/LOADER_SAFETY.md): not after that menu or its game ends.
(
	eval "$(sed -n '/^settle_selectors() {$/,/^}$/p;/^update_note() {/,/^}$/p;/^adopt_early_launcher() {$/,/^}$/p;/^service_handoff_action() {$/,/^}$/p;/^accept_completed_early_action() {$/,/^}$/p;/^read_completed_handoff_action() {$/,/^}$/p;/^read_single_line_file() {$/,/^}$/p' "$SUPERVISOR")"
	EXTLINUX=$TMP/extlinux RELEASE_ID=v2 FIRST_FRAME=$TMP/drawn HANDOFF_ACTION=$TMP/try-action
	CLOSING=$TMP/no-game-closing
	eval "$(sed -n '/^closing_wait() {$/,/^}$/p' "$SUPERVISOR")"
	mkdir -p "$EXTLINUX"
	echo old >"$EXTLINUX/extlinux.conf"
	echo new >"$EXTLINUX/trial.conf"
	python3() { echo "settle ${*: -1}" >>"$CALLS"; }
	NOT_STARTED=$TMP/not-started NOTE_DUE=1
	request_reboot() { echo reboot >>"$CALLS"; }
	consume_handoff_action() { rm -f "$HANDOFF_ACTION"; }
	dispatch_handoff_action() { [ ! -e "$HANDOFF_ACTION" ] || echo "dispatch $(cat "$HANDOFF_ACTION")" >>"$CALLS"; }
	early_launcher_adoptable() { :; }
	jobs_allow() { :; }
	jobs_start() { :; }
	settle_logs() { :; }
	home_watch() { echo watch >>"$CALLS"; }
	home_write_wait() { echo settled >>"$CALLS"; }
	archive_early_launcher() { :; }
	uptime_now() { echo 1.00; }
	# Waiting for the menu to end is where a person can stay for hours.
	menu_stays() { echo waiting >>"$CALLS"; }
	PIDWAIT=menu_stays
	said() { [ "$(tr '\n' ';' <"$CALLS")" = "$1" ]; : >"$CALLS"; }
	: >"$CALLS"
	TRIAL_DUE=1 EARLY_HEALTH_COMMITTED=1
	adopt_early_launcher 7 >/dev/null
	said 'settle trial;watch;waiting;settled;'
	: >"$FIRST_FRAME"
	service_handoff_action >/dev/null
	said '' # Once.
	# The first menu had already left for a game: settled before the game.
	TRIAL_DUE=1 EARLY_HEALTH_COMMITTED=0
	printf '10\n' >"$HANDOFF_ACTION"
	service_handoff_action >/dev/null
	said 'settle trial;dispatch 10;'
	# It stopped without a choice, or never drew: the next menu settles.
	for left in none 10 '99\n'; do
		TRIAL_DUE=1
		rm -f "$HANDOFF_ACTION"
		[ "$left" = none ] || printf "$left" >"$HANDOFF_ACTION"
		service_handoff_action >/dev/null
		! grep -q settle "$CALLS" || false
		: >"$CALLS"
		[ "$TRIAL_DUE" = 1 ]
	done
	rm -f "$FIRST_FRAME"
	printf '10\n' >"$HANDOFF_ACTION"
	service_handoff_action >/dev/null
	said 'dispatch 10;'
	# Alike on every other start: nothing runs.
	cp "$EXTLINUX/extlinux.conf" "$EXTLINUX/trial.conf"
	TRIAL_DUE=1
	echo 'APPEND bird_release=v2 quiet' | tee "$EXTLINUX/trial.conf" >"$EXTLINUX/extlinux.conf"
	settle_selectors
	said ''
	# Alike about another build than the one that runs: the loader's spare.
	TRIAL_DUE=1
	echo 'APPEND bird_release=v3 quiet' | tee "$EXTLINUX/trial.conf" >"$EXTLINUX/extlinux.conf"
	settle_selectors
	said 'settle trial;'
	# What it left to say is said once, before what was chosen, not before power off.
	update_note 10
	said ''
	# Looked for once: a note that turns up later waits for Updates or the next start.
	: >"$NOT_STARTED"
	update_note 10
	said ''
	NOTE_DUE=1
	update_note 11
	update_note 14
	said ''
	update_note 10
	update_note 10
	said 'settle note;'
	# The answer asks for a restart: what was chosen does not run.
	python3() { echo "settle ${*: -1}" >>"$CALLS"; return 10; }
	NOTE_DUE=1 TRIAL_DUE=1
	: >"$FIRST_FRAME"
	printf '10\n' >"$HANDOFF_ACTION"
	service_handoff_action >/dev/null
	said 'settle trial;settle note;reboot;'
)
# The menus after it: only after one has drawn, before its action is waited for.
[ "$(sed -n '/^while :; do$/,$p' "$SUPERVISOR" | grep -n -e 'mark_healthy' -e '^	settle_selectors$' -e 'reap_launcher "$LAUNCHER_PID"$' |
	tail -n 2 | sed 's/.*://' | tr -d '\t' | tr '\n' ';')" = 'settle_selectors;reap_launcher "$LAUNCHER_PID";' ]
[ "$(grep -c '^settle_selectors$' "$SUPERVISOR")" = 0 ]

# A killed game leaves the D-pad as the left stick. It is a D-pad again before
# anything of ours reads it (docs/DPAD_STICK.md).
(
	eval "$(sed -n '/^dpad_reset() {$/,/^}$/p' "$SUPERVISOR")"
	DPAD_STICK=$TMP/dpad-stick
	dpad_reset
	[ ! -e "$DPAD_STICK" ]
	echo 1 >"$DPAD_STICK"
	dpad_reset
	[ "$(cat "$DPAD_STICK")" = 0 ]
)
[ "$(sed -n '/^while :; do$/,$p' "$SUPERVISOR" | grep -e '^	dpad_reset$' -e '^	"$LAUNCHER" ' | tr -d '\t' | head -n 1)" = dpad_reset ]
[ "$(sed -n '/^run_content() {$/,/^}$/p' "$SUPERVISOR" | grep -A1 -x '	wait_content_cleanup' | tail -n 1)" = '	dpad_reset' ]

# The menu's list is renewed after PortMaster only when Ports changed.
eval "$(sed -n '/^run_portmaster() {$/,/^}$/p;/^renew_library() {$/,/^}$/p;/^run_app() {$/,/^}$/p;/^run_theme() {$/,/^}$/p;/^preview_open() {$/,/^}$/p;/^own_look() {$/,/^}$/p;/^switch_menu() {$/,/^}$/p;/^use_menu() {$/,/^}$/p;/^settle_launcher() {$/,/^}$/p;/^art_stop() {$/,/^}$/p;/^jobs_stop() {$/,/^}$/p;/^home_write_wait() {$/,/^}$/p;/^home_write_start() {$/,/^}$/p;/^art_ask() {$/,/^}$/p' "$SUPERVISOR")"
PAGE_RADIO=$TMP/no-page-radio
eval "$(sed -n '/^radio_free() {$/,/^}$/p' "$SUPERVISOR")"
ART_ASK=$TMP/art-ask ART_GROUP=$TMP/art-group
LAUNCHER=/ours OUR_LAUNCHER=/ours MENU_PROGRAM= THEMES=$TMP/choose.py HOME_WRITER=
LIBRARY_CHANGED=$TMP/changed
CLIP_SAVED=$TMP/clip-saved
PORTS_FOLDER=$TMP/Ports LIBRARY_INDEX=$TMP/index.py LIBRARY_INDEX_LOG=$TMP/index.log LIBRARY_INDEX_DISABLE=$TMP/no-index
mkdir "$PORTS_FOLDER"
: >"$LIBRARY_INDEX"
timeout() { echo "index ${*: -1}" >>"$CALLS"; }
portmaster() {
	: >"$CALLS"
	STATUS=0
	run_portmaster >/dev/null || STATUS=$?
	[ "$STATUS:$(tr '\n' ';' <"$CALLS")" = "$1" ]
}
portmaster '5:runner --portmaster;'
printf '%s\n' '#!/bin/sh' 'echo "runner $*" >>"$CALLS"' ': >"$PORTS_FOLDER/New Port.sh"' >"$RUNNER"
export PORTS_FOLDER
portmaster '0:runner --portmaster;index /storage/bird-data;'
portmaster '0:runner --portmaster;'
# A clip saved in a game: Watch is brought up to date behind the menu, once.
start_library_index() { echo "index later" >>"$CALLS"; }
: >"$CLIP_SAVED"
portmaster '0:runner --portmaster;index later;'
[ ! -e "$CLIP_SAVED" ]
portmaster '0:runner --portmaster;'
# An installed app: the list is renewed only when the app says so.
CONTENT_CLIENT=$TMP/client APP_STORE=$TMP/store APP_REQUEST=$REQUEST REQUEST=$TMP/app-request
printf '%s\n' '#!/bin/sh' 'echo "client $*" >>"$CALLS"' '[ ! -e "$ADDS" ] || : >"$CHANGED"' \
	'[ "$1" != app ] || exit 3' >"$CONTENT_CLIENT"
printf '%s\n' '#!/bin/sh' 'echo store >>"$CALLS"' 'exit 1' >"$APP_STORE"
chmod 0755 "$CONTENT_CLIENT" "$APP_STORE"
export CHANGED=$LIBRARY_CHANGED ADDS=$TMP/adds
app() {
	: >"$CALLS"
	echo "$1" >"$REQUEST"
	run_app >/dev/null
	wait
	[ "$(tr '\n' ';' <"$CALLS")" = "$2" ]
}
app clock/timer "client app $REQUEST;"
# Box art: the question comes once, after the screen that had Wi-Fi.
: >"$ART_ASK"
app file-transfer "client app $REQUEST;client hook ask;"
app file-transfer "client app $REQUEST;"
# Before a game, what still fetches is killed. No program runs for it.
: >"$CALLS"
art_stop
[ ! -e "$ART_GROUP" ]
mkdir "$ART_GROUP"
art_stop
[ "$(cat "$ART_GROUP/cgroup.kill")" = 1 ] && [ ! -s "$CALLS" ] || false
rm -r "$ART_GROUP"
# The long jobs go the same way, and start again only if the folder has one
# (docs/BACKGROUND_JOBS.md).
(
	eval "$(sed -n '/^jobs_stop() {$/,/^}$/p;/^jobs_allow() {$/,/^}$/p;/^jobs_start() {$/,/^}$/p' "$SUPERVISOR")"
	JOBS_REST=$TMP/jobs-rest JOBS_ALLOWED=
	JOBS_DIR=$TMP/jobs JOBS_GROUP=$TMP/jobs-group JOBS_MAY=$TMP/jobs-may JOBS_DELAY=5 RELEASE_ID=r
	printf '#!/bin/sh\necho "scope $*" >>"%s"\n' "$CALLS" >"$TMP/scope"
	chmod +x "$TMP/scope"
	CONTENT_CLIENT=$TMP/scope
	: >"$CALLS"
	jobs_start; mkdir "$JOBS_DIR"; jobs_start; wait
	[ ! -s "$CALLS" ]
	: >"$JOBS_DIR/update"
	jobs_start; wait
	[ "$(cat "$CALLS")" = 'scope jobs run /flash/bird-releases/r 5' ]
	# A game that comes before the runner has its group: the file says it.
	[ "$(cat "$JOBS_MAY")" = /flash/bird-releases/r ]
	jobs_stop
	[ -e "$JOBS_MAY" ] && [ ! -s "$JOBS_MAY" ] && [ ! -e "$JOBS_REST" ] || false
	# A page of the menu had the runner rest, and a game comes while its program
	# still ends: what it would put back is gone.
	echo /flash/bird-releases/r >"$JOBS_REST"
	jobs_stop
	[ -e "$JOBS_REST" ] && [ ! -s "$JOBS_REST" ] || false
	# The word is there before the menu starts. A page that takes it away with the
	# menu up keeps it away: the runner that starts afterwards looks and ends.
	: >"$CALLS"
	jobs_allow
	[ "$(cat "$JOBS_MAY")" = /flash/bird-releases/r ] && [ ! -s "$CALLS" ] || false
	: >"$JOBS_MAY"
	jobs_start; wait
	[ ! -s "$JOBS_MAY" ] && [ "$(cat "$CALLS")" = 'scope jobs run /flash/bird-releases/r 5' ] || false
	mkdir "$JOBS_GROUP"
	art_stop
	[ "$(cat "$JOBS_GROUP/cgroup.kill")" = 1 ]
	rm "$JOBS_GROUP/cgroup.kill"
	jobs_stop
	[ "$(cat "$JOBS_GROUP/cgroup.kill")" = 1 ]
)
[ "$(sed -n '/^run_content() {$/,/^}$/p' "$SUPERVISOR" | grep -n -e '^	art_stop$' -e '"$CONTENT_CLIENT" run "$REQUEST"' | sed 's/.*://' | tr -d '\t' | tr '\n' ';')" = 'art_stop;"$CONTENT_CLIENT" run "$REQUEST";' ]
# Moonlight is refused once the screen time is up. A tool is not asked about.
read_apps() { :; }
play_limit_begin() { echo gate >>"$CALLS"; [ ! -e "$TMP/time-up" ]; }
play_limit_end() { echo fold >>"$CALLS"; }
app moonlight "gate;client app $REQUEST;fold;"
: >"$TMP/time-up"
app moonlight 'gate;'
[ ! -e "$REQUEST" ]
app clock "client app $REQUEST;"
rm "$TMP/time-up"
: >"$ADDS"
app clock "client app $REQUEST;index /storage/bird-data;"
rm "$ADDS"
app clock "client app $REQUEST;"
app store 'store;client hook waiting;'
[ ! -e "$REQUEST" ]
printf '%s\n' '#!/bin/sh' "echo clock >$REQUEST" 'exit 23' >"$APP_STORE"
: >"$CALLS"
echo store >"$REQUEST"
run_app >/dev/null
wait
[ "$(sort "$CALLS" | tr '\n' ';')" = "client app $REQUEST;client hook waiting;" ]
# A theme's row asks about that theme, and only a yes restarts.
printf '%s\n' '#!/bin/sh' '[ "$1" != app ] || exit 24' >"$CONTENT_CLIENT"
printf '%s\n' 'import os, sys' 'open(os.environ["CALLS"], "a").write("themes " + sys.argv[1] + "\n")' \
	'sys.exit(int(open(__file__ + ".answer").read()))' >"$THEMES"
request_reboot() { echo reboot >>"$CALLS"; }
export CALLS
echo 0 >"$THEMES.answer"
app plain 'themes plain;'
# Another menu takes over at once: no restart. A refusal gives the screen's
# colors back to the menu that is up.
printf '%s\n' '#!/bin/sh' '[ "$1" != app ] || exit 24' '[ "$1" != menu ] || echo "client $*" >>"$CALLS"' >"$CONTENT_CLIENT"
THEME_SWITCH=$TMP/theme-switch THEME_WHY=$TMP/theme-why
echo 11 >"$THEMES.answer"
app plain 'themes plain;'
echo 1 >"$THEMES.answer"
MENU_NAME=shelf LAUNCHER=/other/shelf
app plain 'themes plain;client menu shelf;'
MENU_NAME= LAUNCHER=/ours
unset -f request_reboot
REQUEST=$APP_REQUEST
unset -f timeout app

# A menu chosen on the handheld (docs/FRONTENDS.md): it is the next one at once,
# the start is written behind it once it has drawn, and it gives way to the one
# before when it stops or the start can not take it.
(
	eval "$(sed -n '/^use_menu() {$/,/^}$/p;/^own_look() {$/,/^}$/p;/^switch_menu() {$/,/^}$/p;/^theme_write_start() {$/,/^}$/p;/^drop_wall() {$/,/^}$/p;/^show_wall() {$/,/^}$/p;/^theme_write_again() {$/,/^}$/p;/^theme_refused() {/,/^}$/p;/^home_write_wait() {$/,/^}$/p' "$SUPERVISOR" | sed 's#/usr/bin/timeout 60s#notice#')"
	eval "$(sed -n '/^menu_crashed() {$/,/^}$/p' "$SUPERVISOR" | sed 's#/usr/bin/timeout 60s#notice#')"
	CALLS=$TMP/switch-calls THEMES=$TMP/write.py CONTENT_CLIENT=$TMP/theme-client
	THEME_PLAYED=$TMP/theme-played THEME_SWITCH=$TMP/theme-switch THEME_WHY=$TMP/theme-why START_WALL=$TMP/wall CARD_SILENT=$TMP/no-silent WALL_OURS=$TMP/wall-ours
	OUR_LAUNCHER=/ours LAUNCHER=/ours MENU_NAME= MENU_PROGRAM= HOME_WRITER= THEME_WRITE= THEME_BACK= THEME_UP= THEME_WALL= INPUT_TESTER=screen
	HEALTH_REASON= LAUNCHER_RESULT=139 MENU_CRASHES=0 MENU_CRASHED_AT=0
	printf '#!/bin/sh\n[ -x "%s/menu-$2" ] && echo "%s/menu-$2"\n' "$TMP" "$TMP" >"$CONTENT_CLIENT"
	for name in shelf other; do printf '#!/bin/sh\n' >"$TMP/menu-$name"; done
	chmod 0755 "$CONTENT_CLIENT" "$TMP/menu-shelf" "$TMP/menu-other"
	printf '%s\n' 'import os, sys' 'open(os.environ["CALLS"], "a").write(" ".join(sys.argv[1:]) + ";")' \
		'why = os.path.exists(__file__ + ".why")' \
		'why and open(os.environ["WHY"], "w").write("NO ROOM ON THE BOOT DRIVE\n")' 'sys.exit(why)' >"$THEMES"
	export CALLS WHY=$THEME_WHY
	notice() { shift; printf 'notice %s;' "$3" >>"$CALLS"; }
	umount() { printf 'umount;' >>"$CALLS"; }
	chosen() { printf '%s\n' "$1" >"$THEME_SWITCH"; switch_menu; [ ! -e "$THEME_SWITCH" ]; }
	told() { [ "$(cat "$CALLS")" = "$1" ]; : >"$CALLS"; }
	: >"$CALLS"
	# To a theme: nothing is written until it has drawn.
	chosen 'shelf shelf - - -'
	[ "$LAUNCHER:$MENU_NAME:$THEME_WRITE:$THEME_BACK:$THEME_BACK_NAME" = "$TMP/menu-shelf:shelf:shelf:-:" ]
	told ''
	theme_write_start
	home_write_wait
	[ -z "$THEME_WRITE$HOME_WRITER$THEME_FAILED" ]
	told 'write shelf;'
	# A game ran beside it and the card could not be judged: written again.
	cp "$THEMES" "$THEMES.keep"
	printf '%s\n' 'import sys' 'sys.exit(3)' >"$THEMES"
	chosen 'shelf shelf - - -'
	theme_write_start
	[ "$THEME_WRITING" = shelf ]
	home_write_wait
	[ "$THEME_WRITE:$THEME_AGAIN:$THEME_FAILED" = shelf:1: ]
	mv "$THEMES.keep" "$THEMES"
	: >"$CALLS"
	theme_write_again
	told 'write shelf;'
	[ -z "$THEME_WRITE$THEME_AGAIN$THEME_FAILED" ]
	theme_write_again
	told ''
	# To ours, with nothing of ours over the background: the start's own mount stays.
	chosen '- - shelf - -'
	told ''
	chosen 'shelf shelf - - -'; theme_write_start; home_write_wait; : >"$CALLS"
	# To ours: a picture behind our menu goes with the start that held it.
	: >"$WALL_OURS"
	chosen '- - shelf - -'
	[ ! -e "$WALL_OURS" ]
	[ "$LAUNCHER:$MENU_NAME:$THEME_BACK_NAME" = /ours::shelf ]
	told 'umount;'
	# Ours stops: the theme comes back, and the start gets it again.
	menu_crashed >/dev/null
	[ "$LAUNCHER:$THEME_WRITE:$THEME_BACK" = "$TMP/menu-shelf:shelf:" ]
	told 'notice THE MENU BEFORE IT IS BACK.;'
	# It was put back once. From here the usual rules hold.
	menu_crashed >/dev/null
	[ "$LAUNCHER" = /ours ]
	: >"$CALLS"; THEME_WRITE=
	# The start can not take it: the one before is up again, told why, once.
	chosen 'other other - - -'
	: >"$THEMES.why"
	theme_write_start
	home_write_wait
	[ "$THEME_FAILED" = 1 ]
	: >"$CALLS"
	theme_refused 10
	[ "$LAUNCHER:$MENU_NAME:$THEME_FAILED$THEME_BACK" = /ours:: ]
	grep -Fq 'NO ROOM ON THE BOOT DRIVE' "$THEME_WHY"
	told 'notice NO ROOM ON THE BOOT DRIVE
THE MENU BEFORE IT IS BACK.;'
	# A power off is not held up by the message.
	chosen 'other other - - -'; theme_write_start; home_write_wait; : >"$CALLS"
	theme_refused 11
	[ "$LAUNCHER" = /ours ]
	told ''
	# The theme of the early menu, not yet settled, is the one before.
	MENU_NAME=shelf
	MENU_PROGRAM=9; exec 9< <(echo "$TMP/menu-shelf")
	chosen 'other other shelf - -'
	[ "$THEME_BACK_NAME:$MENU_PROGRAM:$LAUNCHER" = "shelf::$TMP/menu-other" ]
	# No program, or a note that is not one: nothing changes.
	THEME_WRITE= THEME_BACK=
	for note in 'gone gone - - -' '../x x - - -' 'shelf shelf - -' ''; do
		chosen "$note"
		[ "$LAUNCHER:$THEME_WRITE:$THEME_BACK" = "$TMP/menu-other::" ]
	done
	# A picture behind our menu: up at once, over our own mount only.
	rm -f "$THEMES.why" "$WALL_OURS"
	START_STATE=$TMP/pictures LAUNCHER=/ours MENU_NAME=
	mount() { printf 'mount %s;' "${2##*/}" >>"$CALLS"; }
	: >"$CALLS"
	chosen '- start-picture - 5 -'
	[ -e "$WALL_OURS" ]
	told 'mount start-picture-5.xrgb;'
	chosen '- start-picture start-picture 7 5'
	told 'umount;mount start-picture-7.xrgb;'
	# The start can not take it: the one before is behind the menu again.
	: >"$THEMES.why"
	theme_write_start; home_write_wait; : >"$CALLS"
	theme_refused 10
	told 'umount;mount start-picture-5.xrgb;notice NO ROOM ON THE BOOT DRIVE
THE ONE BEFORE IT IS BACK.;'
	rm -f "$THEMES.why"
	# A menu that stops is not put down to its picture.
	chosen '- start-picture start-picture 7 5'; : >"$CALLS"
	menu_crashed >/dev/null
	told ''
	[ "$THEME_WRITE" = start-picture ]
	# The built-in picture: only ours comes off.
	chosen '- - start-picture - 7'
	told 'umount;'
	[ ! -e "$WALL_OURS" ]
	# A menu that stops after it is not put down to the picture either.
	menu_crashed >/dev/null
	told ''
	[ "$THEME_WRITE:$THEME_BACK" = -:start-picture ]
	# What is on the screen is what comes back.
	rm -f "$THEMES.why"
	THEME_UP= THEME_WALL= MENU_NAME= LAUNCHER=$OUR_LAUNCHER THEME_WRITE= THEME_BACK=
	chosen 'shelf shelf - - -'
	chosen 'other other - - -'
	[ "$THEME_BACK:$THEME_UP" = shelf:other ]
	menu_crashed >/dev/null
	[ "$LAUNCHER:$THEME_WRITE:$THEME_UP" = "$TMP/menu-shelf:shelf:shelf" ]
	# A write put off for a game does not undo a choice made since.
	cp "$THEMES" "$THEMES.keep"
	printf '%s\n' 'import sys' 'sys.exit(3)' >"$THEMES"
	chosen 'other other - - -'
	theme_write_start
	THEME_WRITE=shelf
	home_write_wait
	[ "$THEME_WRITE:$THEME_AGAIN" = shelf: ]
	mv "$THEMES.keep" "$THEMES"
	# A second menu that stops goes to ours, and so does a write still due.
	THEME_WRITE=shelf THEME_BACK= LAUNCHER=$TMP/menu-shelf
	leave_own_theme() { return 0; }
	menu_crashed >/dev/null
	[ "$LAUNCHER:$THEME_WRITE:$THEME_UP" = /ours:-:- ]
	# The same with no write due: the menu that stopped is not gone back to.
	THEME_WRITE= THEME_BACK= THEME_UP=shelf THEME_WALL= MENU_NAME=shelf LAUNCHER=$TMP/menu-shelf
	: >"$WALL_OURS"
	: >"$CALLS"
	menu_crashed >/dev/null
	[ "$LAUNCHER:$THEME_WRITE:$THEME_UP:$THEME_WALL" = /ours::-:- ]
	[ ! -e "$WALL_OURS" ]
	MENU_NAME=
	chosen 'other other shelf - -'
	[ "$THEME_BACK" = - ]
)
# A refused write and a new menu that stops, at once: the menu brought back stays,
# also where both run the same program (a made theme and its package without one).
(
	eval "stopped() { $(grep -F 'case "$RESULT:$STOPPED" in' "$SUPERVISOR"); }"
	eval "$(sed -n '/^theme_refused() {/,/^}$/p' "$SUPERVISOR" | sed 's#/usr/bin/timeout 60s#notice#')"
	menu_crashed() { echo crashed >>"$TMP/stopped"; }
	use_menu() { LAUNCHER=/packages/wren; }
	notice() { :; }
	THEME_WHY=$TMP/no-why INPUT_TESTER=screen THEME_PICK=own-theme-made THEME_WAS=- OUR_LAUNCHER=/ours
	refused() { # result
		: >"$TMP/stopped"
		LAUNCHER=/packages/wren STOPPED=/packages/wren RESULT=$1 THEME_FAILED=1
		theme_refused "$RESULT"
		stopped
	}
	THEME_BACK=own-theme-made THEME_BACK_NAME=wren
	refused 139
	[ ! -s "$TMP/stopped" ]
	THEME_BACK=own-theme-made
	refused 143
	[ "$(cat "$TMP/stopped")" = crashed ]
	# Nothing to swap back to: the crash counts.
	THEME_BACK=
	refused 139
	[ "$(cat "$TMP/stopped")" = crashed ]
)
# It is written after the first frame and a new build's try, before Home's.
sed -n '/^while :; do$/,$p' "$SUPERVISOR" | grep -A20 -x '	settle_selectors' | grep -Fqx '		theme_write_start'

# The look chosen with the card is put in place at a power off or restart, and
# only while its file says one. A failure, one that never ends and a card that
# stopped answering never hold the power off back.
eval "$(sed -n '/^use_start_look() {$/,/^}$/p; /^card_work() {$/,/^}$/p' "$SUPERVISOR")"
START_LOOK=$TMP/start-look CARD_SILENT=$TMP/look-silent CARD_SILENT_LIMIT=1 CARD_GIVEN_UP=
WELCOME_STARTED=$TMP/welcome-start
for look in missing '' plain; do
	rm -f "$START_LOOK"; : >"$CALLS"
	[ "$look" = missing ] || printf '%-31s\n' "$look" >"$START_LOOK"
	echo 1 >"$THEMES.answer"
	use_start_look
	[ "$(cat "$CALLS")" = "$([ "$look" != plain ] || echo 'themes start')" ]
done
: >"$CALLS"; : >"$CARD_SILENT"
use_start_look
rm "$CARD_SILENT"; CARD_GIVEN_UP=1
use_start_look
[ ! -s "$CALLS" ]
CARD_GIVEN_UP=
# A start that began with the welcome's program is written anew also where no theme was chosen.
: >"$WELCOME_STARTED"; rm -f "$START_LOOK"; echo 1 >"$THEMES.answer"
use_start_look
[ "$(cat "$CALLS")" = 'themes start' ]
rm "$WELCOME_STARTED"; : >"$CALLS"
sed -n '/^use_start_look() {$/,/^}$/p' "$SUPERVISOR" | grep -Fqx '	card_work 120 python3 -B "$THEMES" start || :'
# `--request-reboot` leaves the script early: all it calls has to come before that.
[ "$(grep -n '^use_start_look() {$' "$SUPERVISOR" | cut -d: -f1)" -lt "$(grep -n '^if \[ -n "$REQUEST_MODE" \]' "$SUPERVISOR" | cut -d: -f1)" ]
[ "$(grep -n '^THEMES=' "$SUPERVISOR" | cut -d: -f1)" -lt "$(grep -n '^use_start_look() {$' "$SUPERVISOR" | cut -d: -f1)" ]
[ "$(grep -c '^	use_start_look$' "$SUPERVISOR")" = 2 ]
echo 0 >"$THEMES.answer"

grep -Fq '10) consume_handoff_action && first_game ;;' "$SUPERVISOR"
grep -Fq '10) run_games ;;' "$SUPERVISOR"
grep -Fq '11) consume_handoff_action && request_poweroff menu ;;' "$SUPERVISOR"
grep -Fq '12) consume_handoff_action && run_portmaster ;;' "$SUPERVISOR"
grep -Fq '14) consume_handoff_action && request_reboot ;;' "$SUPERVISOR"
grep -Fq '15) consume_handoff_action && run_input_tester ;;' "$SUPERVISOR"
grep -Fq '15) run_input_tester ;;' "$SUPERVISOR"
grep -Fq '16) consume_handoff_action && run_battery_settings ;;' "$SUPERVISOR"
grep -Fq '16) run_battery_settings ;;' "$SUPERVISOR"
grep -Fq '"$INPUT_TESTER" --battery-settings' "$SUPERVISOR"
grep -Fq '18) consume_handoff_action && run_bluetooth ;;' "$SUPERVISOR"
grep -Fq '18) run_bluetooth ;;' "$SUPERVISOR"
grep -Fq '24) consume_handoff_action && run_licenses ;;' "$SUPERVISOR"
grep -Fq '24) run_licenses ;;' "$SUPERVISOR"
grep -Fq '25) consume_handoff_action && run_together ;;' "$SUPERVISOR"
grep -Fq '25) run_together ;;' "$SUPERVISOR"
grep -Fq '26) consume_handoff_action && run_collection_name ;;' "$SUPERVISOR"
grep -Fq '26) run_collection_name ;;' "$SUPERVISOR"
grep -Fq '28) consume_handoff_action && run_theme picture ;;' "$SUPERVISOR"
grep -Fq '28) run_theme picture ;;' "$SUPERVISOR"
grep -Fq '10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32) return 0 ;;' "$SUPERVISOR"
grep -Fq '29) consume_handoff_action && run_emulators ;;' "$SUPERVISOR"
grep -Fq '29) run_emulators ;;' "$SUPERVISOR"
grep -Fq '21) consume_handoff_action && run_wifi ;;' "$SUPERVISOR"
grep -Fq '21) run_wifi ;;' "$SUPERVISOR"
grep -Fq '"$INPUT_TESTER" --wifi' "$SUPERVISOR"
grep -Fq '22) consume_handoff_action && run_sleep ;;' "$SUPERVISOR"
grep -Fq '22) run_sleep ;;' "$SUPERVISOR"
grep -Fq '23) consume_handoff_action && run_app ;;' "$SUPERVISOR"
grep -Fq '23) run_app ;;' "$SUPERVISOR"
# Quit > Sleep waits for the wake and always comes back to the menu.
awk '/^run_sleep\(\) \{/,/^}/' "$SUPERVISOR" >"$TMP/sleep.sh"
# shellcheck source=/dev/null
. "$TMP/sleep.sh"
printf '#!/bin/sh\necho "$@" >"%s"\n' "$TMP/sleep.args" >"$TMP/fake-suspend"
chmod 0755 "$TMP/fake-suspend"
SUSPEND=$TMP/fake-suspend
[ -z "$(run_sleep)" ]
[ "$(cat "$TMP/sleep.args")" = power ]
SUSPEND=$TMP/missing-suspend
[ "$(run_sleep 2>/dev/null)" = 'bird sleep failed; returning to launcher' ]
grep -Fq '20) consume_handoff_action && run_problem_report ;;' "$SUPERVISOR"
grep -Fq '20) run_problem_report ;;' "$SUPERVISOR"
grep -Fq '19) consume_handoff_action && run_import_saves ;;' "$SUPERVISOR"
grep -Fq '19) run_import_saves ;;' "$SUPERVISOR"
grep -Fq '"$BLUETOOTH" screen' "$SUPERVISOR"
# Tools > Bluetooth always comes back to the menu, with or without the program.
awk '/^run_bluetooth\(\) \{/,/^}/' "$SUPERVISOR" >"$TMP/bluetooth.sh"
# shellcheck source=/dev/null
. "$TMP/bluetooth.sh"
BLUETOOTH=$TMP/missing-bluetooth
[ "$(run_bluetooth)" = 'bird bluetooth not on this card' ]
printf '#!/bin/sh\necho "$@" >"%s"\nexit 3\n' "$TMP/bluetooth.args" >"$TMP/fake-bluetooth"
chmod 0755 "$TMP/fake-bluetooth"
BLUETOOTH=$TMP/fake-bluetooth
[ "$(run_bluetooth)" = 'bird bluetooth screen failed; returning to launcher' ]
[ "$(cat "$TMP/bluetooth.args")" = screen ]
# Tools > Import saves also always comes back, with or without the program.
awk '/^run_import_saves\(\) \{/,/^}/' "$SUPERVISOR" >"$TMP/import.sh"
# shellcheck source=/dev/null
. "$TMP/import.sh"
IMPORT_SAVES=$TMP/missing-import.py
[ "$(run_import_saves)" = 'bird import saves not on this card' ]
printf 'import sys\nsys.exit(1)\n' >"$TMP/import.py"
IMPORT_SAVES=$TMP/import.py
[ "$(run_import_saves)" = 'bird import saves failed; returning to launcher' ]
# Tools > Problem report: the saved name and first lines reach the screen, a failure
# shows the not-saved screen, and either way the menu comes back.
awk '/^run_problem_report\(\) \{/,/^}/' "$SUPERVISOR" >"$TMP/report.sh"
# shellcheck source=/dev/null
settle_logs() { :; }
. "$TMP/report.sh"
printf '#!/bin/sh\necho "$#:$*" >"%s"\nexit 1\n' "$TMP/report-tester.args" >"$TMP/fake-report-tester"
chmod 0755 "$TMP/fake-report-tester"
printf '#!/bin/sh\n[ "$1" = report ] && printf "Bird/reports/report-03.txt\\nVersion 1\\n"\n' >"$TMP/fake-crashlog"
chmod 0755 "$TMP/fake-crashlog"
INPUT_TESTER=$TMP/fake-report-tester CRASHLOG=$TMP/fake-crashlog
[ "$(run_problem_report)" = 'bird problem report saved=Bird/reports/report-03.txt' ]
[ "$(cat "$TMP/report-tester.args")" = '3:--notice REPORT SAVED SAVED TO THE BIRD-DATA DRIVE AS
Bird/reports/report-03.txt
Version 1

IT HAS NO GAME OR NETWORK NAMES
ALSO IN IT: SETTINGS, SYSTEM LOGS' ]
CRASHLOG=$TMP/missing-crashlog
[ "$(run_problem_report 2>/dev/null)" = 'bird problem report failed' ]
[ "$(cat "$TMP/report-tester.args")" = '1:--problem-report' ]
# A port that did not run is explained once. Everything else returns at once.
awk '/^port_notice\(\) \{/,/^}/; /^uptime_now\(\) \{/,/^}/' "$SUPERVISOR" >"$TMP/notice.sh"
(
	# shellcheck source=/dev/null
	. "$TMP/notice.sh"
	PORT_NOTICE=$TMP/port-notice PORT_NOTICE_PROGRAM=$TMP/notice.py
	BIRD_UPTIME_PATH=$TMP/notice-uptime
	printf 'import sys\nprint("shown", *sys.argv[1:])\n' >"$PORT_NOTICE_PROGRAM"
	echo plain >"$TMP/plain.sh"
	echo 'harbourmaster runtime_check x' >"$TMP/runtime.sh"
	echo '110.40 1.00' >"$BIRD_UPTIME_PATH"
	[ "$(port_notice "$TMP/plain.sh" 100.90)" = "shown $TMP/plain.sh 100.90" ]
	[ -n "$(port_notice "$TMP/plain.sh" 100.90 1)" ]
	[ -z "$(port_notice "$TMP/plain.sh" 100.90 76)" ]
	[ -z "$(port_notice "$TMP/plain.sh" 90.00)" ]
	[ -n "$(port_notice "$TMP/runtime.sh" 90.00)" ]
	[ -z "$(port_notice "$TMP/runtime.sh" 40.00)" ]
	[ -z "$(port_notice '' '')" ]
	echo 'replaced PortMaster-old' >"$PORT_NOTICE"
	[ -n "$(port_notice '' '')" ] && [ ! -e "$PORT_NOTICE" ] || false
	echo 'replaced PortMaster-old' >"$PORT_NOTICE"
	[ -n "$(port_notice "$TMP/plain.sh" 100.90 76)" ] && [ ! -e "$PORT_NOTICE" ] || false
)
# A game that failed as it started says so. One that was played, stopped, or
# that is not a game at all returns to the menu without a word.
awk '/^game_notice\(\) \{/,/^}/' "$SUPERVISOR" >"$TMP/game-notice.sh"
(
	# shellcheck source=/dev/null
	. "$TMP/game-notice.sh"
	PORT_NOTICE=$TMP/port-notice GAME_NOTICE_PROGRAM=$TMP/ask GAME_NOTICE_CARD=$TMP
	printf '#!/bin/sh\nprintf "%%s\\n" "$2" >>%s\n' "$TMP/asked" >"$GAME_NOTICE_PROGRAM"
	chmod 0755 "$GAME_NOTICE_PROGRAM"
	rm -f "$PORT_NOTICE"
	for failed in '1 1 0' '1 2 3' '1 4 10' '139 5 1' '134 1 0' '132 1 0'; do
		: >"$TMP/asked"
		game_notice $failed
		[ "$(cat "$TMP/asked")" = 'GAME DID NOT START' ]
	done
	# On a full card the reason is another one.
	printf '#!/bin/sh\nprintf "%%s\\n" "$3" >%s\n' "$TMP/asked" >"$GAME_NOTICE_PROGRAM"
	stat() { echo "$FREE"; }
	FREE=0 game_notice 1 1 0
	grep -q 'card is full' "$TMP/asked"
	FREE=9000 game_notice 1 1 0
	grep -q 'may be damaged' "$TMP/asked"
	unset -f stat
	: >"$TMP/asked"
	for quiet in '0 1 0' '143 1 0' '137 1 0' '130 1 0' '129 1 0' '1 1 11' '139 1 600' '1 3 0' '2 6 0' '1 7 0' '1 11 0' '76 1 0'; do
		game_notice $quiet
	done
	game_notice 1 '' 0
	echo unready >"$PORT_NOTICE"
	game_notice 1 1 0
	[ ! -s "$TMP/asked" ]
)
grep -Fq 'bird input tester result=%s class=%s uptime=' "$SUPERVISOR"
grep -Fq 'wait_content_cleanup' "$SUPERVISOR"
grep -Fq 'early_launcher_adoptable' "$SUPERVISOR"
# The early menu is told by its own file, without starting a program while the
# mapping is clear. Any other process is refused, and its name is logged.
if [ -r /proc/self/maps ]; then
	awk '/^launcher_exited\(\) \{/,/^}/ {print; next}
		/^early_launcher_adoptable\(\) \{/,/^}/ {print; next}' "$SUPERVISOR" |
		sed "s#/opt/bird/bird-launcher#$TMP/bird-menu#g" >"$TMP/adoptable.sh"
	cp "$(command -v sleep)" "$TMP/bird-menu"
	cp "$(command -v sleep)" "$TMP/other-menu"
	(
		. "$TMP/adoptable.sh"
		PIDWAIT=/bin/sh
		"$TMP/bird-menu" 60 & menu=$!
		"$TMP/other-menu" 60 & other=$!
		trap 'kill $menu $other 2>/dev/null' EXIT
		# Wait until both have become the program they start.
		for _ in $(seq 100); do
			grep -q bird-menu "/proc/$menu/maps" && grep -q other-menu "/proc/$other/maps" && break
			sleep 0.02
		done
		readlink() { echo used >>"$TMP/readlink-used"; command readlink "$@"; }
		early_launcher_adoptable "$menu"
		rm "$TMP/bird-menu"
		early_launcher_adoptable "$menu"
		[ ! -e "$TMP/readlink-used" ]
		[ "$(early_launcher_adoptable "$other"; echo $?)" = "bird ignored stale early pid=$other exe=$TMP/other-menu
1" ]
		[ -e "$TMP/readlink-used" ]
		kill "$menu"
		wait "$menu" 2>/dev/null || :
		! early_launcher_adoptable "$menu" >/dev/null || false
	)
else
	printf '%s\n' 'skip - the early menu by its mapping (no /proc)'
fi
grep -Fq 'retire_early_launcher' "$SUPERVISOR"

# Fast shutdown: backlight off first, the config checkpoint before the
# single-force request, ordered poweroff.target when the dev flag exists, and
# the light restored when the request fails so the launcher can resume.
SHUTDOWN_FUNCTIONS=$TMP/shutdown-functions.sh
awk '
	/^ORDERED_SHUTDOWN_FLAG=/ {print; next}
	/^SAVE_CONFIG_PROGRAM=/ {print; next}
	/^BACKLIGHT_POWER=/ {print; next}
	/^CPU_GOVERNOR=/ {print; next}
	/^APPS_LIST=/ {print; next}
	/^PLAY_LOG=/ {print; next}
	/^PLAYING=/ {print; next}
	/^play_note\(\) \{/,/^}/ {print; next}
	/^play_enabled\(\) \{/,/^}/ {print; next}
	/^APPS_TEXT=/ {print; next}
	/^read_apps\(\) \{/,/^}/ {print; next}
	/^PERFORMANCE_PROGRAM=/ {print; next}
	/^TRANSITION_BOOSTED=/ {print; next}
	/^transition_boost\(\) \{/,/^}/ {print; next}
	/^transition_settle\(\) \{/,/^}/ {print; next}
	/^uptime_now\(\) \{/,/^}/ {print; next}
	/^poweroff_client\(\) \{/,/^}/ {print; next}
	/^reboot_client\(\) \{/,/^}/ {print; next}
	/^select_shutdown_mode\(\) \{/,/^}/ {print; next}
	/^finish_saves\(\) \{/,/^}/ {print; next}
	/^backlight_power\(\) \{/,/^}/ {print; next}
	/^PANEL_(BLANK|EARLY|PID)=/ {print; next}
	/^panel_(sleep|wake)\(\) \{/,/^}/ {print; next}
	/^CONFIG_SOURCE=/ {print; next}
	/^checkpoint_unchanged\(\) \{/,/^}/ {print; next}
	/^fast_checkpoint\(\) \{/,/^}/ {print; next}
	/^fast_poweroff_client\(\) \{/,/^}/ {print; next}
	/^fast_reboot_client\(\) \{/,/^}/ {print; next}
	/^(CLOSING|SESSION_RECORD|EXIT_PROGRAM|CONTENT_GROUPS|RUNNING_GROUP|GAME_REFUSED|KEPT_SAVES|KEPT_LIMIT|SAVE_ROOM|WRITE_LIMIT|CARD_SILENT|CARD_SILENT_LIMIT|CARD_ASK_LIMIT|CARD_GIVEN_UP|SAVE_REFUSED|SAVE_TOLD|SAVE_WAITED|MENU_NOTICE|START_LOOK|WELCOME_STARTED)=/ {print; next}
	/^(content_running|claim_running|claim_settled|keep_saves|claim_name|battery_on_card|card_work|game_refused_once|tell_refused|save_notice|use_start_look|home_write_wait|theme_write_again)\(\) \{/,/^}/ {print; next}
	/^(closing_wait|close_game)\(\) \{/,/^}/ {print; next}
	/^request_reboot\(\) \{/,/^}/ {print; next}
	/^request_poweroff\(\) \{/,/^}/ {print; next}
	/^GOODBYE=/ {print; next}
	/^goodbye_start\(\) \{/,/^}/ {print; next}
	/^INIT_PID=/ {print; next}
	/^leaving\(\) \{/ {print; next}
	/^not_leaving\(\) \{/,/^}/ {print; next}
' "$SUPERVISOR" >"$SHUTDOWN_FUNCTIONS"
if ! ( : <> <(:) ) 2>/dev/null; then
	# Some hosts cannot open the read end of a pipe for writing through
	# /dev/fd. Use a named pipe to exercise the same timed read.
	mkfifo "$TMP/card-wait"
	sed 's|<> <(:)|<> "$TMP/card-wait"|' "$SHUTDOWN_FUNCTIONS" >"$TMP/mac-functions.sh"
	SHUTDOWN_FUNCTIONS=$TMP/mac-functions.sh
	echo 'skip - cannot open process substitution read/write, using a named pipe'
fi
FAKE_BIN=$TMP/fake-bin
EVENTS=$TMP/shutdown-events
mkdir -p "$FAKE_BIN"
cat >"$FAKE_BIN/systemctl" <<'FAKE'
#!/bin/sh
printf 'systemctl %s\n' "$*" >>"$BIRD_TEST_EVENTS"
exit "${BIRD_TEST_SYSTEMCTL_STATUS:-0}"
FAKE
cat >"$TMP/save-config" <<'FAKE'
#!/bin/sh
printf 'save bl_power=%s\n' "$(cat "$BIRD_TEST_BL_POWER")" >>"$BIRD_TEST_EVENTS"
exit "${BIRD_TEST_SAVE_STATUS:-0}"
FAKE
chmod +x "$FAKE_BIN/systemctl" "$TMP/save-config"
# The fixture and claim_running must see the same group inode.
if ! stat -c %i "$TMP" >/dev/null 2>&1; then
	stat() {
		[ "$1 $2" = "-c %i" ] || { command stat "$@"; return; }
		command stat -f %i "$3"
	}
fi
run_shutdown_case() (
	export PATH="$FAKE_BIN:$PATH" BIRD_TEST_EVENTS="$EVENTS" \
		BIRD_TEST_BL_POWER="$TMP/bl_power" \
		BIRD_ORDERED_SHUTDOWN_FLAG="$TMP/ordered-shutdown" \
		BIRD_SAVE_CONFIG_PROGRAM="$TMP/save-config" \
		BIRD_BACKLIGHT_POWER="$TMP/bl_power" \
		BIRD_PANEL_BLANK="$TMP/blank" BIRD_PANEL_EARLY="$TMP/panel-early" \
		BIRD_GOODBYE="$TMP/goodbye" \
		BIRD_CONFIG_SOURCE="$TMP/system.cfg" \
		BIRD_CPU_GOVERNOR_PATH="$TMP/governor" \
		BIRD_PERFORMANCE_PROGRAM="$TMP/performance" \
		BIRD_SESSION_PID="$TMP/session.pid" BIRD_EXIT_PROGRAM="$TMP/exit-game" \
		BIRD_CONTENT_GROUPS="$TMP/groups" BIRD_GAME_REFUSED="$TMP/refused-game" \
		BIRD_UPTIME_PATH="$TMP/uptime"
	BOOT_ID=deadbeef BIRD_START_LOOK=$TMP/no-look BIRD_WELCOME_STARTED=$TMP/no-welcome
	export BIRD_KEPT_SAVES="$TMP/kept" BIRD_SAVE_REFUSED="$TMP/refused-save" BIRD_SAVE_TOLD="$TMP/save-told" BIRD_SAVE_WAITED="$TMP/save-waited" BIRD_MENU_NOTICE="$TMP/menu-notice"
	export BIRD_CARD_SILENT="$TMP/silent" BIRD_CARD_SILENT_LIMIT="${BIRD_CARD_SILENT_LIMIT:-1}"
	CONTENT_STATE_DIR=$TMP
	SHUTDOWN_LOG=$TMP/shutdown.log
	REQUEST_MODE= INPUT_TESTER=$TMP/tester
	# shellcheck source=/dev/null
	. "$SHUTDOWN_FUNCTIONS"
	settle_logs() { :; }
	# PID 1 hears it by signal. Never the real one of the machine that runs this.
	kill() { printf '%s\n' "$*" >>"$TMP/init"; }
	BIRD_CARD_GONE_WAIT=1
	"$@"
)
printf '12.50 1.00\n' >"$TMP/uptime"
reset_shutdown_case() {
	: >"$EVENTS"
	printf 'ondemand\n' >"$TMP/governor"
	printf '0\n' >"$TMP/bl_power"
	: >"$TMP/init"
	rm -f "$TMP/ordered-shutdown" "$TMP/panel-early" "$TMP/goodbye" "$TMP/system.cfg" "$TMP/system.cfg.backup"
	printf 'untouched\n' >"$TMP/blank"
}

# What a game that has gone left behind. An empty folder is nothing. Anything in it
# is copied to the card first, once, whole. If the card won't take it the request is
# refused with a word, and the next one goes on.
cat >"$TMP/tester" <<'FAKE'
#!/bin/sh
printf 'notice bl_power=%s %s\n' "$(cat "$BIRD_TEST_BL_POWER")" "$2" >>"$BIRD_TEST_EVENTS"
printf '%s\n' "$3" >"$BIRD_TEST_EVENTS.text"
FAKE
chmod +x "$TMP/tester"
CLAIM=$TMP/unsaved-0123456789abcdef0123456789abcdef
KEPT=$TMP/kept/deadbeef-0123456789abcdef0123456789abcdef
# An empty battery (--keep-saves): every folder is copied and nothing refuses.
# A card that takes none of it says so, and the folders stay.
reset_shutdown_case
mkdir "$CLAIM" "$TMP/unsaved-1111"
printf 'progress' >"$CLAIM/0.data"; printf 'older' >"$TMP/unsaved-1111/0.data"
run_shutdown_case keep_saves >"$TMP/out"
[ ! -s "$EVENTS" ] && diff -r "$CLAIM" "$KEPT" && [ -e "$TMP/kept/deadbeef-1111/0.data" ] || exit 1
rm -rf "$TMP/kept"; : >"$TMP/kept"
! run_shutdown_case keep_saves >"$TMP/out" 2>&1 && [ -e "$CLAIM/0.data" ] && [ ! -s "$EVENTS" ] || exit 1
# A full card: the room held for saves (bird-room.h) goes, and the copy is whole. A card that
# takes it at once keeps its room.
rm -rf "$TMP/kept" "$TMP/unsaved-1111"
: >"$TMP/room-for-saves"
run_shutdown_case keep_saves >"$TMP/out"
diff -r "$CLAIM" "$KEPT" && [ -e "$TMP/room-for-saves" ] || exit 1
rm -r "$TMP/kept"
cat >"$FAKE_BIN/cp" <<FAKE
#!/bin/sh
/bin/cp "\$@"
[ ! -e "$TMP/room-for-saves" ]
FAKE
chmod +x "$FAKE_BIN/cp"
run_shutdown_case keep_saves >"$TMP/out"
diff -r "$CLAIM" "$KEPT" && [ "$(ls -A "$TMP/kept")" = "${KEPT##*/}" ] && [ ! -e "$TMP/room-for-saves" ] || exit 1
rm "$FAKE_BIN/cp"
rm -rf "$TMP/kept" "$CLAIM" "$TMP/unsaved-1111"
for action in request_reboot request_poweroff; do
	went="save bl_power=4
systemctl --force ${action#request_}"
	reset_shutdown_case
	mkdir "$CLAIM"
	run_shutdown_case "$action" >"$TMP/out"
	[ "$(cat "$EVENTS")" = "$went" ] && [ ! -e "$TMP/kept" ] || exit 1
	for part in 0.data .bird-save-Ab12Cd failed; do
		reset_shutdown_case
		rm -rf "$CLAIM" "$TMP/kept"; mkdir "$CLAIM"
		printf 'progress' >"$CLAIM/$part"; printf '/a/b.state' >"$CLAIM/0.path"
		run_shutdown_case "$action" >"$TMP/out"
		[ "$(cat "$EVENTS")" = "$went" ] && diff -r "$CLAIM" "$KEPT" || exit 1
		[ "$(ls -A "$TMP/kept")" = "${KEPT##*/}" ] && [ -e "$CLAIM/$part" ] || exit 1
	done
	# Whose it is (docs/PLAYERS.md). What the folder says itself comes first.
	reset_shutdown_case
	rm -r "$TMP/kept"
	PLAYER=2 run_shutdown_case "$action" >"$TMP/out"
	[ "$(cat "$KEPT/player")" = 2 ] || exit 1
	reset_shutdown_case
	rm -r "$TMP/kept"; echo 1 >"$CLAIM/player"
	PLAYER=2 run_shutdown_case "$action" >"$TMP/out"
	[ "$(cat "$KEPT/player")" = 1 ] || exit 1
	rm "$CLAIM/player" "$KEPT/player"
	reset_shutdown_case
	# The same ID from another start is another game's.
	reset_shutdown_case
	mv "$KEPT" "$TMP/kept/0badcafe-${KEPT##*-}"; printf 'newer' >"$CLAIM/0.data"
	run_shutdown_case "$action" >"$TMP/out"
	[ "$(cat "$EVENTS")" = "$went" ] && [ "$(cat "$KEPT/0.data")" = newer ] || exit 1
	[ "$(cat "$TMP/kept/0badcafe-${KEPT##*-}/failed")" = progress ]
	[ "$(ls -A "$TMP/kept" | wc -l)" -eq 2 ]
	reset_shutdown_case
	rm -rf "$TMP/kept"; : >"$TMP/kept"
	status=0
	run_shutdown_case "$action" >"$TMP/out" 2>/dev/null || status=$?
	[ "$status" -eq 74 ] && [ "$(cat "$TMP/bl_power")" = 0 ] || exit 1
	[ "$(cat "$EVENTS")" = 'notice bl_power=0 A SAVE IS NOT ON THE CARD' ]
	grep -q 'pending save recovery' "$TMP/out"
	: >"$EVENTS"
	run_shutdown_case "$action" >"$TMP/out" 2>/dev/null
	[ "$(cat "$EVENTS")" = "$went" ] && grep -q 'goes on without save' "$TMP/out" || exit 1
	rm -rf "$TMP"/refused-save-* "$TMP/kept" "$CLAIM"
	# A game that still runs without a record refuses once, with the right word.
	# Then its own folder is passed over, and another game's is kept.
	mkdir -p "$TMP/groups/bird-content-deadbeef-1-2.scope" "$CLAIM"
	printf 'populated 1\n' >"$TMP/groups/bird-content-deadbeef-1-2.scope/cgroup.events"
	inode=$(stat -c %i "$TMP/groups/bird-content-deadbeef-1-2.scope")
	own=$TMP/unsaved-$(printf '%016x%016x' "$inode" "$inode")
	mkdir "$own"; : >"$own/0.data"; printf 'progress' >"$CLAIM/0.data"
	reset_shutdown_case
	status=0
	run_shutdown_case "$action" >"$TMP/out" || status=$?
	[ "$status" -eq 74 ] && [ "$(cat "$EVENTS")" = 'notice bl_power=0 A GAME IS STILL OPEN' ] || exit 1
	: >"$EVENTS"
	run_shutdown_case "$action" >"$TMP/out"
	[ "$(cat "$EVENTS")" = "$went" ] && diff -r "$CLAIM" "$KEPT" || exit 1
	[ "$(ls -A "$TMP/kept")" = "${KEPT##*/}" ]
	# The same with a card that takes nothing: the other game's save is named.
	rm -r "$TMP/kept"; : >"$TMP/kept"
	printf '/a/States/Zelda.state.auto' >"$CLAIM/0.path"
	reset_shutdown_case
	status=0
	run_shutdown_case "$action" >"$TMP/out" 2>/dev/null || status=$?
	[ "$status" -eq 74 ] && [ "$(sed -n 1p "$EVENTS.text")" = Zelda ] || exit 1
	: >"$EVENTS"
	run_shutdown_case "$action" >"$TMP/out" 2>/dev/null
	[ "$(cat "$EVENTS")" = "$went" ]
	rm -r "$TMP"/refused-* "$TMP/groups" "$own" "$TMP/kept"
	# A card that doesn't answer: the wait ends, two saves are one refusal, and
	# the next request goes on after a short wait. A card that answers again keeps both.
	cat >"$FAKE_BIN/cp" <<'FAKE'
#!/bin/sh
exec sleep 30
FAKE
	chmod +x "$FAKE_BIN/cp"
	cp "$FAKE_BIN/cp" "$FAKE_BIN/sync"
	other=$TMP/unsaved-1123456789abcdef1123456789abcdef
	cp -r "$CLAIM" "$other"; printf '/a/Mario 3.srm' >"$other/0.path"
	reset_shutdown_case
	status=0; SECONDS=0
	BIRD_KEPT_LIMIT=1 run_shutdown_case "$action" >"$TMP/out" 2>/dev/null || status=$?
	[ "$status" -eq 74 ] && [ "$SECONDS" -lt 10 ] || exit 1
	[ "$(cat "$EVENTS")" = 'notice bl_power=0 A SAVE IS NOT ON THE CARD' ]
	[ "$(sed -n 1,4p "$EVENTS.text")" = 'Zelda
Mario 3

THE CARD DOES NOT ANSWER.' ]
	: >"$EVENTS"; SECONDS=0
	run_shutdown_case "$action" >"$TMP/out" 2>/dev/null
	[ "$(cat "$EVENTS")" = "$went" ] && [ "$SECONDS" -lt 10 ] || exit 1
	# One that answers again but is slow gets the full time, not the short one.
	rm "$FAKE_BIN/sync"
	printf '#!/bin/sh\nsleep 2\nexec /bin/cp "$@"\n' >"$FAKE_BIN/cp"
	reset_shutdown_case
	run_shutdown_case "$action" >"$TMP/out"
	rm "$FAKE_BIN/cp"
	[ "$(ls -A "$TMP/kept" | wc -l)" -eq 2 ] && [ ! -e "$TMP/silent" ] || exit 1
	[ "$(cat "$EVENTS")" = "$went" ] && [ ! -e "$TMP/.card-answers" ] || exit 1
	rm -r "$TMP"/refused-* "$TMP/kept" "$CLAIM" "$other"
done

# After a game, a save that is not on the card is named once. A claim the writer
# still has, one superseded by a later save and an empty one say nothing.
full=$TMP/unsaved-2123456789abcdef2123456789abcdef
mkdir -p "$full" "$TMP/unsaved-3123456789abcdef3123456789abcdef"
printf '/a/States/Zelda.state.auto' >"$full/0.path"
reset_shutdown_case
: >"$full/job"
run_shutdown_case save_notice >"$TMP/out"
[ ! -s "$EVENTS" ]
mv "$full/job" "$full/superseded"
run_shutdown_case save_notice >"$TMP/out"
[ ! -s "$EVENTS" ]
mv "$full/superseded" "$full/failed"
run_shutdown_case save_notice >"$TMP/out"
[ "$(cat "$EVENTS")" = 'notice bl_power=0 A SAVE IS NOT ON THE CARD' ]
[ "$(cat "$EVENTS.text")" = 'Zelda

THE CARD MAY BE FULL. MAKE ROOM.' ]
: >"$EVENTS"
run_shutdown_case save_notice >"$TMP/out"
[ ! -s "$EVENTS" ]
# The same game again, its later save still being written: the failure waits, once.
# That one fails too and a third is being written: now the game is named, once.
later=$TMP/unsaved-4123456789abcdef4123456789abcdef
third=$TMP/unsaved-5123456789abcdef5123456789abcdef
rm "$TMP"/save-told-*
mkdir "$later"; printf '/a/States/Zelda.state.auto' >"$later/0.path"; : >"$later/job"
: >"$EVENTS"
run_shutdown_case save_notice >"$TMP/out"
[ ! -s "$EVENTS" ] && [ -z "$(ls "$TMP" | grep save-told || :)" ]
mv "$later/job" "$later/failed"
mkdir "$third"; cp "$later/0.path" "$third/0.path"; : >"$third/job"
run_shutdown_case save_notice >"$TMP/out"
[ "$(cat "$EVENTS")" = 'notice bl_power=0 A SAVE IS NOT ON THE CARD' ]
[ "$(cat "$EVENTS.text")" = 'Zelda

THE CARD MAY BE FULL. MAKE ROOM.' ]
# The third one lands: the writer marks the others, and nothing more is said.
: >"$full/superseded"; : >"$later/superseded"; rm -r "$third"; : >"$EVENTS"
run_shutdown_case save_notice >"$TMP/out"
[ ! -s "$EVENTS" ]
rm "$full/superseded"
# A battery save alone has no 0.path, and still has its name and waits the same.
rm "$TMP"/save-told-* "$TMP"/save-waited-* "$full/0.path"; rm -r "$later"
printf '/a/Saves/Zelda.srm' >"$full/1.path"
mkdir "$later"; printf '/a/States/Zelda.state.auto' >"$later/0.path"; : >"$later/job"
run_shutdown_case save_notice >"$TMP/out"
[ ! -s "$EVENTS" ]
rm -r "$later"
# The same while the game itself still closes behind the menu, before its save has a `job`.
rm -f "$TMP"/save-waited-*
printf 'version=4\nstate=closing\npath=/storage/roms/gb/Zelda.gb\n' >"$TMP/content-runner-closing.state"
run_shutdown_case save_notice >"$TMP/out"
[ ! -s "$EVENTS" ]
rm -f "$TMP"/save-waited-*
printf 'version=4\nstate=closing\npath=/storage/roms/gb/Zelda 2.gb\n' >"$TMP/content-runner-closing.state"
run_shutdown_case save_notice >"$TMP/out"
[ "$(sed -n 1p "$EVENTS.text")" = Zelda ]
rm "$TMP/content-runner-closing.state" "$TMP"/save-told-*; : >"$EVENTS.text"
run_shutdown_case save_notice >"$TMP/out"
[ "$(sed -n 1p "$EVENTS.text")" = Zelda ]
# The card has a newer one: the menu says it in passing and isn't held up. An older one: named.
rm "$TMP"/save-told-*; : >"$EVENTS"
printf '%s' "$TMP/Zelda.srm" >"$full/1.path"; printf old >"$full/1.data"; printf new >"$TMP/Zelda.srm"
touch -d '2026-01-01 10:00:00' "$full/1.data"; touch -d '2026-01-01 10:00:01' "$TMP/Zelda.srm"
run_shutdown_case save_notice >"$TMP/out"
[ ! -s "$EVENTS" ] && [ ! -e "$full/superseded" ] || false
[ "$(cat "$TMP/menu-notice")" = 'warning 8000 save-not-on-card' ]
rm "$TMP/menu-notice"
run_shutdown_case save_notice >"$TMP/out"
[ ! -s "$EVENTS" ] && [ ! -e "$TMP/menu-notice" ] || false
rm "$TMP"/save-told-*; touch -d '2026-01-01 09:59:59' "$TMP/Zelda.srm"
run_shutdown_case save_notice >"$TMP/out"
[ "$(cat "$EVENTS")" = 'notice bl_power=0 A SAVE IS NOT ON THE CARD' ] && [ ! -e "$TMP/menu-notice" ] || false
# Dated later than now, by a clock that was ahead: nobody knows if it is newer.
rm "$TMP"/save-told-*; : >"$EVENTS"; python3 -c 'import os, sys, time; os.utime(sys.argv[1], (time.time()+86400,)*2)' "$TMP/Zelda.srm"
run_shutdown_case save_notice >"$TMP/out"
[ "$(cat "$EVENTS")" = 'notice bl_power=0 A SAVE IS NOT ON THE CARD' ] && [ ! -e "$TMP/menu-notice" ] || false
# A card that doesn't answer is given one moment, for two saves too. No CARD_SILENT stays from it.
# Whoever is stuck in it outlives the KILL with its files open, like the sleep out of its reach here.
cat >"$FAKE_BIN/cmp" <<'FAKE'
#!/bin/sh
python3 -c 'import os, time; os.setsid(); time.sleep(9)' &
exec sleep 30
FAKE
chmod +x "$FAKE_BIN/cmp"
touch -d '2026-01-01 10:00:01' "$TMP/Zelda.srm"; cp -r "$full" "$later"
rm "$TMP"/save-told-*; : >"$EVENTS"; SECONDS=0
BIRD_CARD_ASK_LIMIT=2 run_shutdown_case save_notice >"$TMP/out" 2>/dev/null
[ "$(cat "$EVENTS")" = 'notice bl_power=0 A SAVE IS NOT ON THE CARD' ] && [ ! -e "$TMP/silent" ] || false
[ "$SECONDS" -ge 1 ] && [ "$SECONDS" -lt 4 ] && [ "$(ls "$TMP" | grep -c save-told)" -eq 2 ] || false
rm -r "$FAKE_BIN/cmp" "$later"
# Two battery saves, only one of them on the card.
rm "$TMP"/save-told-*; : >"$EVENTS"
printf old >"$TMP/Zelda.srm"
printf '%s' "$TMP/Zelda.rtc" >"$full/2.path"; printf clock >"$full/2.data"
run_shutdown_case save_notice >"$TMP/out"
[ -s "$EVENTS" ] && [ ! -e "$full/superseded" ] || false
# Both are there, byte for byte: nothing is said. A power off still copies them, as any claim.
rm "$TMP"/save-told-*; : >"$EVENTS"
printf clock >"$TMP/Zelda.rtc"
run_shutdown_case save_notice >"$TMP/out"
[ ! -s "$EVENTS" ] && [ -e "$full/superseded" ] && [ ! -e "$TMP/menu-notice" ] || false
rm -rf "$full" "$TMP/unsaved-3123456789abcdef3123456789abcdef" "$TMP"/save-told-* "$TMP"/save-waited-* "$TMP"/Zelda.*

# A state still being written turns the screen off at once, then holds the
# power on until its writer is done. A failed one that can't be kept lights the
# panel again.
cat >"$FAKE_BIN/writer" <<'FAKE'
#!/bin/sh
printf 'write %s bl_power=%s\n' "$1" "$(cat "$BIRD_TEST_BL_POWER")" >>"$BIRD_TEST_EVENTS"
if [ "$BIRD_TEST_WRITE" = hangs ]; then exec sleep 30
elif [ "$BIRD_TEST_WRITE" = fails ]; then mv "$BIRD_TEST_CLAIM/job" "$BIRD_TEST_CLAIM/failed"
else rm -r "$BIRD_TEST_CLAIM"; fi
FAKE
chmod +x "$FAKE_BIN/writer"
for action in request_reboot request_poweroff; do
	reset_shutdown_case
	mkdir -p "$CLAIM"; : >"$CLAIM/job"
	(BIRD_TEST_CLAIM=$CLAIM BIRD_TEST_WRITE=works CONTENT_CLIENT=$FAKE_BIN/writer
	export BIRD_TEST_CLAIM BIRD_TEST_WRITE; run_shutdown_case "$action") >/dev/null
	[ "$(cat "$EVENTS")" = "write save bl_power=4
save bl_power=4
systemctl --force ${action#request_}" ]
	reset_shutdown_case
	mkdir "$CLAIM"; : >"$CLAIM/job"
	status=0
	: >"$TMP/kept"
	(BIRD_TEST_CLAIM=$CLAIM BIRD_TEST_WRITE=fails CONTENT_CLIENT=$FAKE_BIN/writer
	export BIRD_TEST_CLAIM BIRD_TEST_WRITE; run_shutdown_case "$action") >/dev/null 2>&1 || status=$?
	[ "$status" -eq 74 ]
	[ "$(cat "$EVENTS")" = 'write save bl_power=4
notice bl_power=0 A SAVE IS NOT ON THE CARD' ] && [ "$(cat "$TMP/bl_power")" = 0 ] || exit 1
	rm -r "$CLAIM" "$TMP"/refused-save-* "$TMP/kept"
	# A writer stuck in the card: its state is still in RAM, so it is kept instead.
	reset_shutdown_case
	mkdir "$CLAIM"; : >"$CLAIM/job"; SECONDS=0
	(BIRD_TEST_CLAIM=$CLAIM BIRD_TEST_WRITE=hangs CONTENT_CLIENT=$FAKE_BIN/writer
	export BIRD_TEST_CLAIM BIRD_TEST_WRITE BIRD_WRITE_LIMIT=1 BIRD_CARD_SILENT_LIMIT=10
	run_shutdown_case "$action") >/dev/null 2>&1
	[ "$SECONDS" -lt 10 ] && diff -r "$CLAIM" "$KEPT" || exit 1
	[ "$(sed -n '$p' "$EVENTS")" = "systemctl --force ${action#request_}" ]
	rm -r "$CLAIM" "$TMP/kept"
	# Nobody's folders are in place: no writer, and the kept save says so. The first
	# is the supervisor's own request, the second one over USB.
	for who in "1 " " -"; do
		reset_shutdown_case
		mkdir "$CLAIM"; : >"$CLAIM/job"
		(BIRD_TEST_CLAIM=$CLAIM BIRD_TEST_WRITE=works CONTENT_CLIENT=$FAKE_BIN/writer
		PLAYER_LOST=${who% *} PLAYER=${who#* }
		export BIRD_TEST_CLAIM BIRD_TEST_WRITE; run_shutdown_case "$action") >/dev/null
		! grep -q '^write' "$EVENTS" && [ -e "$CLAIM/job" ] && [ -e "$KEPT/job" ] || exit 1
		[ "$(ls -A "$TMP/kept")" = "${KEPT##*/}" ] && [ "$(cat "$KEPT/player")" = - ] || exit 1
		rm -r "$CLAIM" "$TMP/kept"
	done
	# Every waiting save adds its own time.
	reset_shutdown_case
	printf '#!/bin/sh\nsleep 2.5\nrm -r "$BIRD_TEST_CLAIM" "$BIRD_TEST_CLAIM"-*\n' >"$FAKE_BIN/slow-writer"
	chmod +x "$FAKE_BIN/slow-writer"
	mkdir "$CLAIM" "$CLAIM-2" "$CLAIM-3" "$CLAIM-4"
	: >"$CLAIM/job"; : >"$CLAIM-2/job"; : >"$CLAIM-3/job"; : >"$CLAIM-4/job"
	(BIRD_TEST_CLAIM=$CLAIM CONTENT_CLIENT=$FAKE_BIN/slow-writer
	export BIRD_TEST_CLAIM BIRD_WRITE_LIMIT=1; run_shutdown_case "$action") >/dev/null
	[ ! -e "$TMP/silent" ] && [ ! -e "$TMP/kept" ] && [ ! -e "$CLAIM" ] || exit 1
done
reset_shutdown_case
(run_shutdown_case request_poweroff) >/dev/null
[ "$(cat "$EVENTS")" = "save bl_power=4
systemctl --force poweroff" ]
grep -Fq 'Bird shutdown requested boot_id=deadbeef mode=fast uptime=12.50' \
	"$TMP/shutdown.log"
grep -Fq 'Bird shutdown dispatch ready boot_id=deadbeef' "$TMP/shutdown.log"
[ "$(cat "$TMP/governor")" = performance ]

[ "$(cat "$TMP/blank")" = untouched ]

# Settings equal to their copy start no program and leave the script's lines.
# A difference, a missing or empty copy and a zero byte are the script's.
printf 'a=1\nb=2' >"$TMP/system.cfg"
cp "$TMP/system.cfg" "$TMP/system.cfg.backup"
: >"$EVENTS"
(run_shutdown_case request_poweroff) >/dev/null
[ "$(cat "$EVENTS")" = 'systemctl --force poweroff' ]
[ "$(sed 1d "$TMP/shutdown.log")" = 'Bird fixed shutdown save start uptime=12.50
config stage=compare result=unchanged
Bird fixed shutdown save ready uptime=12.50
Bird shutdown dispatch ready boot_id=deadbeef uptime=12.50' ]
for copy in 'a=1\nb=2\n' 'a=1\nb=3' '' 'a=1\nb=2\0' 'a=1\0b=2'; do
	printf "$copy" >"$TMP/system.cfg.backup"
	case "$copy" in *'\0'*|'') cp "$TMP/system.cfg.backup" "$TMP/system.cfg" ;; esac
	: >"$EVENTS"
	(run_shutdown_case request_poweroff) >/dev/null
	[ "$(sed -n 1p "$EVENTS")" = 'save bl_power=4' ]
	printf 'a=1\nb=2' >"$TMP/system.cfg"
done
rm "$TMP/system.cfg.backup"
: >"$EVENTS"
(run_shutdown_case request_poweroff) >/dev/null
[ "$(sed -n 1p "$EVENTS")" = 'save bl_power=4' ]

# The panel's own sleep beside the rest, only when asked for. A refusal wakes it
# before the light comes back.
for action in request_reboot request_poweroff; do
	reset_shutdown_case
	: >"$TMP/panel-early"
	(run_shutdown_case "$action"; wait) >/dev/null
	wait
	for _ in 1 2 3 4 5 6 7 8 9 10; do [ "$(cat "$TMP/blank")" != 4 ] || break; sleep 0.1; done
	[ "$(cat "$TMP/blank")" = 4 ] && [ "$(cat "$TMP/bl_power")" = 4 ] || exit 1
	reset_shutdown_case
	: >"$TMP/panel-early"
	status=0
	BIRD_TEST_SYSTEMCTL_STATUS=5 run_shutdown_case "$action" >/dev/null || status=$?
	[ "$status" -eq 5 ] && [ "$(cat "$TMP/blank")" = 0 ] && [ "$(cat "$TMP/bl_power")" = 0 ] || exit 1
	reset_shutdown_case
	: >"$TMP/panel-early"; : >"$TMP/ordered-shutdown"
	(run_shutdown_case "$action") >/dev/null
	[ "$(cat "$TMP/blank")" = untouched ]
done

# The goodbye's program keeps the light and the panel for the menu's own
# Shutdown, and for nothing else.
goodbye_program() {
	printf '#!/bin/sh\necho drawn >>"%s"\n' "$TMP/drawn" >"$1"
	chmod +x "$1"
}
reset_shutdown_case
rm -f "$TMP/drawn"
: >"$TMP/panel-early"; goodbye_program "$TMP/goodbye"
(run_shutdown_case request_poweroff menu; wait) >/dev/null
[ "$(cat "$TMP/blank")" = untouched ] && [ "$(cat "$TMP/bl_power")" = 0 ] || false
for i in 1 2 3 4 5 6 7 8 9 10; do [ -s "$TMP/drawn" ] && break; sleep 0.1; done
[ -s "$TMP/drawn" ]
for action in request_poweroff request_reboot; do
	reset_shutdown_case
	rm -f "$TMP/drawn"; goodbye_program "$TMP/goodbye"
	(run_shutdown_case "$action"; wait) >/dev/null
	[ "$(cat "$TMP/bl_power")" = 4 ] && [ ! -e "$TMP/drawn" ] || false
done
# A look's own program beside its menu goes first. While the folder's name is
# still on its way from the early menu it is the plain one, and the line is left
# for settle_launcher.
mkdir -p "$TMP/theme"
printf '#!/bin/sh\necho own >>"%s"\n' "$TMP/drawn" >"$TMP/theme/goodbye"
chmod +x "$TMP/theme/goodbye"
for early in 0 1; do
	reset_shutdown_case
	rm -f "$TMP/drawn" "$TMP/unread"; goodbye_program "$TMP/goodbye"
	(
		if [ "$early" = 1 ]; then
			LAUNCHER=ours OUR_LAUNCHER=ours
			MENU_PROGRAM=9; exec 9< <(echo "$TMP/theme/menu"); sleep 0.1
		else
			LAUNCHER=$TMP/theme/menu OUR_LAUNCHER=ours
		fi
		run_shutdown_case request_poweroff menu; wait
		[ "$early" = 0 ] || { IFS= read -r line <&"$MENU_PROGRAM" && echo "$line" >"$TMP/unread"; }
	) >/dev/null
	for i in 1 2 3 4 5 6 7 8 9 10; do [ -s "$TMP/drawn" ] && break; sleep 0.1; done
	if [ "$early" = 1 ]; then
		[ "$(cat "$TMP/drawn")" = drawn ] && [ "$(cat "$TMP/unread")" = "$TMP/theme/menu" ] || false
	else
		[ "$(cat "$TMP/drawn")" = own ]
	fi
done

# A game still open is ended first, as its exit buttons do, and its save is waited
# for like any other. One that may still run refuses, the first time. A record left behind does not.
cat >"$TMP/exit-game" <<'FAKE'
#!/bin/sh
printf 'exit bl_power=%s\n' "$(cat "$BIRD_TEST_BL_POWER")" >>"$BIRD_TEST_EVENTS"
[ -z "${BIRD_TEST_CLAIM:-}" ] || { mkdir "$BIRD_TEST_CLAIM"; : >"$BIRD_TEST_CLAIM/job"; }
exit "$BIRD_TEST_EXIT"
FAKE
chmod +x "$TMP/exit-game"
GAME_GROUP=$TMP/groups/bird-content-deadbeef-1-2.scope
mkdir -p "$GAME_GROUP"
: >"$TMP/session.pid"
for action in request_reboot request_poweroff; do
	reset_shutdown_case
	(BIRD_TEST_EXIT=0 BIRD_TEST_CLAIM=$CLAIM BIRD_TEST_WRITE=works CONTENT_CLIENT=$FAKE_BIN/writer
	export BIRD_TEST_EXIT BIRD_TEST_CLAIM BIRD_TEST_WRITE; run_shutdown_case "$action") >/dev/null
	[ "$(cat "$EVENTS")" = "exit bl_power=0
write save bl_power=4
save bl_power=4
systemctl --force ${action#request_}" ]
	rm -f "$TMP/refused-game"
	for case in 0:1:0 2:0:0 2:1:74 2:1:0 1:1:0; do
		IFS=: read -r result populated expected <<<"$case"
		printf 'populated %s\nfrozen 0\n' "$populated" >"$GAME_GROUP/cgroup.events"
		reset_shutdown_case
		status=0
		(export BIRD_TEST_EXIT=$result; run_shutdown_case "$action") >/dev/null 2>&1 || status=$?
		[ "$status" -eq "$expected" ] || { echo "open game $action $case: $status" >&2; exit 1; }
		if [ "$expected" -eq 0 ]; then
			grep -Fqx "systemctl --force ${action#request_}" "$EVENTS"
		else
			[ "$(cat "$EVENTS")" = 'exit bl_power=0
notice bl_power=0 A GAME IS STILL OPEN' ] && [ "$(cat "$TMP/bl_power")" = 0 ]
		fi
	done
	rm "$GAME_GROUP/cgroup.events"
	# A port that already closes behind the menu was asked. It is only waited for, and
	# the same words follow when it doesn't end.
	: >"$TMP/content-runner-closing.state"
	cat >"$FAKE_BIN/closes" <<-'FAKE'
		#!/bin/sh
		[ "$*" = closed ] || exit 0
		echo waits >>"$BIRD_TEST_EVENTS"
		exit "$BIRD_TEST_EXIT"
	FAKE
	chmod +x "$FAKE_BIN/closes"
	reset_shutdown_case
	(export BIRD_TEST_EXIT=0; CONTENT_CLIENT=$FAKE_BIN/closes; run_shutdown_case "$action") >/dev/null 2>&1
	[ "$(cat "$EVENTS")" = "waits
save bl_power=4
systemctl --force ${action#request_}" ] || { cat "$EVENTS" >&2; exit 1; }
	rm "$TMP/content-runner-closing.state"
	reset_shutdown_case
	(export BIRD_TEST_EXIT=2; run_shutdown_case "$action") >/dev/null 2>&1
	grep -Fqx "systemctl --force ${action#request_}" "$EVENTS"
done
rm "$TMP/session.pid"

# A failed checkpoint still powers off; the previous checkpoint is intact.
reset_shutdown_case
(BIRD_TEST_SAVE_STATUS=1 run_shutdown_case request_poweroff) >/dev/null
grep -Fqx 'systemctl --force poweroff' "$EVENTS"

# A refused request lights the panel again and returns to the launcher.
reset_shutdown_case
status=0
BIRD_TEST_SYSTEMCTL_STATUS=5 run_shutdown_case request_poweroff \
	>"$TMP/out" || status=$?
[ "$status" -eq 5 ]
[ "$(cat "$TMP/bl_power")" = 0 ]
grep -Fq 'bird shutdown dispatch failed result=5; resuming launcher' "$TMP/out"
# PID 1 watches the card from the request on, and hears that it was refused.
[ "$(cat "$TMP/init")" = "-50 1
-52 1" ]
# A card that was pulled: the program can't even start. PID 1 gets time to see it
# and to switch off before the light comes back.
reset_shutdown_case
status=0 began=$SECONDS
BIRD_TEST_SYSTEMCTL_STATUS=126 run_shutdown_case request_poweroff \
	>"$TMP/out" || status=$?
[ "$status" -eq 126 ] && [ $((SECONDS - began)) -ge 1 ] && [ "$(cat "$TMP/bl_power")" = 0 ] || false
[ "$(cat "$TMP/init")" = "-50 1
-52 1" ]

reset_shutdown_case
: >"$TMP/ordered-shutdown"
(run_shutdown_case request_poweroff) >/dev/null
[ "$(cat "$EVENTS")" = 'systemctl --no-block start poweroff.target' ]
[ "$(cat "$TMP/bl_power")" = 0 ]
grep -Fq 'mode=ordered' "$TMP/shutdown.log"

reset_shutdown_case
(run_shutdown_case request_reboot) >"$TMP/out"
[ "$(cat "$EVENTS")" = "save bl_power=4
systemctl --force reboot" ]
grep -Fxq 'bird reboot requested mode=fast uptime=12.50' "$TMP/out"
grep -Fxq 'bird reboot dispatch ready uptime=12.50' "$TMP/out"
reset_shutdown_case
status=0
BIRD_TEST_SYSTEMCTL_STATUS=5 run_shutdown_case request_reboot \
	>"$TMP/out" || status=$?
[ "$status" -eq 5 ]
[ "$(cat "$TMP/bl_power")" = 0 ]
[ "$(cat "$TMP/init")" = "-51 1
-52 1" ]
grep -Fxq 'bird reboot dispatch failed result=5; resuming launcher uptime=12.50' "$TMP/out"
reset_shutdown_case
: >"$TMP/ordered-shutdown"
(run_shutdown_case request_reboot) >/dev/null
[ "$(cat "$EVENTS")" = 'systemctl --no-block start reboot.target' ]

# The shared reader still works without a prefix for non-shutdown callers.
[ "$(run_shutdown_case uptime_now)" = 12.50 ]
printf 'truncated' >"$TMP/uptime"
[ "$(run_shutdown_case uptime_now 'bird test uptime=')" = 'bird test uptime=unknown' ]
printf '12.50 1.00\n' >"$TMP/uptime"

# Both the benchmark request and the real menu start with these directories
# on an established card. Bootstrap them once and skip the utility after that.
sed -n '/^\[ -d \/run\/bird \]/p' "$SUPERVISOR" | \
	sed "s#/run/bird#$TMP/run#g" >"$TMP/ensure-dirs"
(
	LOG_DIR=$TMP/shutdown-log-dir
	mkdir() { printf 'mkdir\n' >>"$TMP/dir-events"; command mkdir "$@"; }
	. "$TMP/ensure-dirs"
	[ -d "$TMP/run" ] && [ -d "$LOG_DIR" ] || exit 1
	. "$TMP/ensure-dirs"
	[ "$(cat "$TMP/dir-events")" = mkdir ]
)

# Transition boost: full speed for the way in and out, and the configured
# governor back (in the background) only after a launcher frame.
cat >"$TMP/performance" <<'FAKE'
#!/bin/sh
printf 'restored-%s\n' "$1" >"$BIRD_TEST_BL_POWER.restored"
FAKE
chmod +x "$TMP/performance"
reset_shutdown_case
(
	export BIRD_CPU_GOVERNOR_PATH="$TMP/governor" \
		BIRD_PERFORMANCE_PROGRAM="$TMP/performance" BIRD_TEST_BL_POWER="$TMP/bl_power"
	# shellcheck source=/dev/null
	. "$SHUTDOWN_FUNCTIONS"
	transition_settle
	[ ! -e "$TMP/bl_power.restored" ]
	transition_boost
	[ "$(cat "$TMP/governor")" = performance ]
	transition_settle
	wait
	[ "$(cat "$TMP/bl_power.restored")" = restored-governor ]
	[ "$TRANSITION_BOOSTED" -eq 0 ]
)
grep -A1 -Fx '	transition_settle' "$SUPERVISOR" | grep -Fqx '	reap_launcher "$LAUNCHER_PID"'
[ "$(grep -c '^	transition_boost$' "$SUPERVISOR")" -eq 3 ]
grep -Fqx '	[ -n "$first" ] || transition_boost' "$SUPERVISOR"

# The last boot's logs are copied when a menu is up, not before a chosen game.
# logs OLD_ID: this boot's lines before and after, across a restarted shell.
sed -n '/^LOGS_DUE=$/,/^printf .bird supervisor boot_id/p' "$SUPERVISOR" | sed '$d' >"$TMP/logs.sh"
printf 'fi\n' >>"$TMP/logs.sh"
logs() (
	LOG_DIR=$TMP/logs FIRST_LOG=$TMP/first.log REQUEST_MODE= BOOT_ID=$1
	LOG=$LOG_DIR/stock-root-supervisor.log LOG_BOOT_ID=$LOG_DIR/id SHUTDOWN_LOG=$LOG_DIR/shutdown-latest.log
	EARLY_LATEST=$LOG_DIR/early-initramfs-latest.log EARLY_LOG=$TMP/early.log EARLY_PID=$TMP/early.pid
	. "$TMP/logs.sh"
	echo "one $2"
	[ "$2" != dies ] || exit 0
	# Nothing of the last boot has moved yet.
	[ "$2" != whole ] || [ "$(cat "$LOG")" = "last boot" ]
	[ "$2" != stopped ] || { leave_logs; exit 0; }
	EARLY_DUE=$3
	settle_logs
	echo "two $2"
	settle_logs
)
mkdir "$TMP/logs"
echo 'last boot' >"$TMP/logs/stock-root-supervisor.log"
echo 'last menu' >"$TMP/logs/early-initramfs-latest.log"
echo 'last end' >"$TMP/logs/shutdown-latest.log"
echo aaaaaaaa >"$TMP/logs/id"
echo 'this menu' >"$TMP/early.log"
echo 7 >"$TMP/early.pid"
logs bbbbbbbb dies ''
[ "$(cat "$TMP/logs/stock-root-supervisor.log" "$TMP/logs/id")" = 'last boot
aaaaaaaa' ]
# A power off in the first game: this boot's lines under its own name, no copies.
logs cccccccc stopped ''
[ "$(cat "$TMP/logs/stock-root-supervisor-cccccccc.log")" = 'one dies
one stopped' ]
[ "$(cat "$TMP/logs/stock-root-supervisor.log" "$TMP/logs/id")" = 'last boot
aaaaaaaa' ]
[ ! -e "$TMP/logs/stock-root-supervisor-aaaaaaaa.log" ]
echo 'one dies' >"$TMP/first.log"
logs bbbbbbbb whole open
[ "$(cat "$TMP/logs/stock-root-supervisor.log")" = 'one dies
one whole
two whole' ]
[ -e "$TMP/early.pid" ] && [ "$(cat "$TMP/logs/early-initramfs-latest.log")" = 'this menu' ] || exit 1
[ "$(cat "$TMP/logs/stock-root-supervisor-aaaaaaaa.log" "$TMP/logs/early-initramfs-aaaaaaaa.log" \
	"$TMP/logs/shutdown-aaaaaaaa.log")" = 'last boot
last menu
last end' ]
[ -f "$TMP/logs/shutdown-latest.log" ] && [ ! -s "$TMP/logs/shutdown-latest.log" ] || exit 1
logs bbbbbbbb again ended
[ "$(tail -n 2 "$TMP/logs/stock-root-supervisor.log")" = 'one again
two again' ]
[ ! -e "$TMP/early.pid" ] && [ ! -e "$TMP/logs/stock-root-supervisor-bbbbbbbb.log" ] || exit 1
# Both ways a menu gets there, and before anything writes to those logs.
grep -A2 -Fx '	EARLY_DUE=open' "$SUPERVISOR" | grep -Fqx '	settle_logs'
grep -B1 -Fx '	after_game_start' "$SUPERVISOR" | grep -Fqx '	settle_logs'
sed -n '/^supervisor_signal() {/,/^}/p' "$SUPERVISOR" | grep -Fqx '	leave_logs'
grep -A1 -Fx '		{ backlight_power 4; panel_sleep; }' "$SUPERVISOR" | grep -Fqx '	settle_logs'

# The development entry runs only the request and never rotates logs.
grep -Fq -- '--request-poweroff) REQUEST_MODE=poweroff ;;' "$SUPERVISOR"
grep -Fq -- '--request-reboot) REQUEST_MODE=reboot ;;' "$SUPERVISOR"
grep -Fqx 'if [ -z "$REQUEST_MODE" ]; then' "$SUPERVISOR"
sed -n '/^if \[ -n "$REQUEST_MODE" \]/,/^fi/p' "$SUPERVISOR" | grep -B9 request_poweroff | grep -Fqx '	player_known'

# Exercise the real dispatch prefix, stopping before boot log rotation.
sed -e '/^\[ -d \/run\/bird \]/,$d' \
	-e 's|/flash/bird/first-frame-prep.sh|./panel-observer|' \
	"$SUPERVISOR" >"$TMP/start"
[ "$(tail -n 2 "$TMP/start" | head -n 1)" = fi ]
(
	cd "$TMP"
	printf '%s\n' 'echo observed >>events' >panel-observer
	BIRD_INLINE_PANEL=0 bash start
	BIRD_INLINE_PANEL=1 bash start --request-reboot
	BIRD_INLINE_PANEL=1 bash start --request-poweroff
	[ ! -e events ]
	BIRD_INLINE_PANEL=1 bash start
	[ "$(cat events)" = observed ]
	printf '%s\n' 'false' >panel-observer
	if BIRD_INLINE_PANEL=1 bash start; then
		printf '%s\n' 'failed panel pre-start ignored' >&2
		exit 1
	fi
)

printf '%s\n' 'stock-root supervisor tests passed'
