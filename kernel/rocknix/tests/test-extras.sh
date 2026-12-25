#!/bin/sh
# tools/device/extras.sh: what it writes, what the start hook does, how it ends.
set -eu
x=$(cd "$(dirname "$0")/../../.." && pwd)/tools/device/extras.sh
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
wait "$pid" || fail 'hook failed'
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
echo 'ok - extras'
