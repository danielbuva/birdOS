#!/bin/sh
# tools/device/extras.sh: what it writes, what the start hook does, how it ends.
set -eu
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
x=$ROOT/tools/device/extras.sh
r=$(mktemp -d)
trap 'rm -rf "$r"' EXIT
export EXTRAS_ROOT="$r"
mkdir -p "$r/storage/bird-data/Bird/state" "$r/storage/bird-data/Bird/dev"
hook=$r/storage/.config/bird-screen-off-charge/activate.sh
ready=$r/run/bird/application-contract-ready
fail() { echo "FAIL: $*" >&2; exit 1; }

sh "$x" on menu switch song film >/dev/null
for w in keep-song last-time; do [ "$(cat "$r/storage/bird-data/Bird/state/$w")" = on ] || fail "$w"; done

# Have the child tell us when the hook is waiting. Let it finish when apps
# are ready, or send TERM to the hook and its sleep together as at power off.
rm "$r/run/bird/"*
cat >"$r/wait" <<'EOF'
printf .
if [ "$1" = ready ]; then
    read -r line
else
    shift
    exec "$@"
fi
EOF
python3 -B - "$hook" "$ready" <<'EOF'
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import time

hook, ready = map(Path, sys.argv[1:])
switches = [ready.parent / name for name in ("game-menu", "game-switch")]
script = hook.read_text()
assert script.count("$bb sleep 1") == 1
for action in ("ready", "cancel"):
    code = script.replace("$bb sleep 1", f'sh "$EXTRAS_ROOT/wait" {action} $bb sleep 1')
    with subprocess.Popen(["sh", "-c", code, str(hook), "activate"], start_new_session=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        try:
            if not select.select([child.stdout], [], [], 20)[0] or child.stdout.read(1) != b".":
                raise AssertionError("hook did not wait")
            assert not any(p.exists() for p in switches), "switched on before apps were ready"
            if action == "ready":
                ready.touch()
                child.communicate(b"\n", timeout=20)
                assert child.returncode == 0, "hook failed"
                assert all(p.exists() for p in switches), "not switched on"
                for path in [ready, *switches]:
                    path.unlink()
            else:
                start = time.monotonic()
                os.killpg(child.pid, signal.SIGTERM)
                # The sleep inherits stdout. EOF means it has also stopped.
                try:
                    child.communicate(timeout=.5)
                except subprocess.TimeoutExpired as error:
                    raise AssertionError("TERM took too long") from error
                assert time.monotonic() - start < .5, "TERM took too long"
                assert not any(p.exists() for p in switches), "went on after TERM"
        finally:
            if child.returncode is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
EOF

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
