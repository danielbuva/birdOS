#!/bin/sh
# tools/device/extras.sh: what it writes, what the start hook does, how it ends.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
x=$ROOT/tools/device/extras.sh
. "$ROOT/kernel/rocknix/tests/host_wait.sh"
r=$(mktemp -d)
trap 'rm -rf "$r"' EXIT
export EXTRAS_ROOT="$r"
mkdir -p "$r/storage/bird-data/Bird/state" "$r/storage/bird-data/Bird/dev"
hook=$r/storage/.config/bird-screen-off-charge/activate.sh
ready=$r/run/bird/application-contract-ready
fail() { echo "FAIL: $*" >&2; exit 1; }

sh "$x" on menu switch song film >/dev/null
for w in keep-song last-time; do [ "$(cat "$r/storage/bird-data/Bird/state/$w")" = on ] || fail "$w"; done

# Nothing is made before apps are ready, both switches after, and no failure.
rm "$r/run/bird/"*
sh "$hook" activate & pid=$!
sleep 1
[ ! -e "$r/run/bird/game-menu" ] || fail 'switched on before apps were ready'
: >"$ready"
host_wait_pid "$pid" 20 "extras activation after application readiness" || fail 'hook failed'
[ -e "$r/run/bird/game-menu" ] && [ -e "$r/run/bird/game-switch" ] || fail 'not switched on'

# Power off during the wait: TERM to the hook and its sleep ends both at once.
rm "$r/run/bird/"*
setsid sh "$hook" activate & pid=$!
sleep 1
start=$(date +%s%N)
env kill -TERM -- "-$pid"  # the whole group, as bird-init signals the cgroup
wait "$pid" 2>/dev/null || :
[ $(( ($(date +%s%N) - start) / 1000000 )) -lt 500 ] || fail 'TERM was waited for'
sleep 2
[ ! -e "$r/run/bird/game-menu" ] || fail 'went on after TERM'

# The card file that keeps it off, and another verb.
: >"$ready"
: >"$r/storage/bird-data/Bird/dev/no-extras"
sh "$hook" activate || fail 'no-extras failed'
[ ! -e "$r/run/bird/game-menu" ] || fail 'no-extras ignored'
rm "$r/storage/bird-data/Bird/dev/no-extras"
sh "$hook" deactivate || fail 'other verb failed'
[ ! -e "$r/run/bird/game-menu" ] || fail 'other verb switched on'

sh "$x" off >/dev/null
[ ! -e "$hook" ] && [ ! -e "$r/storage/bird-data/Bird/state/last-time" ] || fail 'off left files'

# Someone else's file at that path stays.
mkdir -p "${hook%/*}"
echo 'echo other' >"$hook"
if sh "$x" on menu >/dev/null 2>&1; then fail 'overwrote a foreign file'; fi
sh "$x" off >/dev/null
[ "$(cat "$hook")" = 'echo other' ] || fail 'foreign file changed'
# Screen-off charging, as bird-usb.sh installs it, runs first and comes back whole.
# Here it only says that it was run, and ends as told.
python3 -B - "${x%/tools/*}/kernel/rocknix/usb-screen-off-charge.py" "$r" >"$hook" <<'EOF'
import runpy, sys
text = runpy.run_path(sys.argv[1])["ACTIVATOR"].decode()
assert text.count("set -eu\n") == 1
print(text.replace("set -eu\n", f'set -eu\necho "charging $1" >>"{sys.argv[2]}/said"\n. "{sys.argv[2]}/end"\n'), end="")
EOF
echo 'exit 0' >"$r/end"
cp "$hook" "$r/before"
sh "$x" on menu >/dev/null || fail 'refused screen-off charging'
sh "$x" on menu switch >/dev/null || fail 'a second on'
rm -f "$r/run/bird/game-menu"
sh "$hook" activate || fail 'both together'
[ -e "$r/run/bird/game-menu" ] || fail 'not switched on beside charging'
sh "$hook" deactivate || fail 'both together, at the end'
[ "$(cat "$r/said")" = 'charging activate
charging deactivate' ] || fail 'charging was not run'
sh "$x" status | grep -q '^screen-off charging: kept' || fail 'status is silent about charging'
rm -f "$r/run/bird/game-menu"
echo 'exit 3' >"$r/end"
code=0; sh "$hook" activate || code=$?
[ "$code" = 3 ] || fail "charging's own failure is hidden"
[ -e "$r/run/bird/game-menu" ] || fail "charging's failure kept the extras off"
sh "$x" off >/dev/null
cmp "$hook" "$r/before" || fail 'charging came back changed'
[ ! -e "${hook%/*}/charging.sh" ] || fail 'a copy was left'
# Words only: no start hook of ours, so charging stays where it is.
sh "$x" on menu >/dev/null; sh "$x" on film >/dev/null
cmp "$hook" "$r/before" || fail 'only words, and charging is not back'
sh "$x" off >/dev/null
cmp "$hook" "$r/before" || fail 'off took the charging away'
echo 'ok - extras'
