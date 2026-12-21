#!/bin/bash
# Host test for bird-dim: light a dimmed or sleeping console and keep the
# user's choice. The launcher's side is in test-launcher-runtime-c.sh.
set -euo pipefail
here=$(cd "$(dirname "$0")/../../.." && pwd)
CC=${CC:-cc}
command -v "$CC" >/dev/null || { echo "SKIP: no $CC"; exit 77; }
tmp=$(mktemp -d "${TMPDIR:-/tmp}/bird-dim.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
root=$tmp/root
"$CC" -std=gnu11 -Os -Wall -Wextra -Werror -DROOT="\"$root\"" -I "$here/launcher" \
    -o "$tmp/bird-dim" "$here/tools/system/bird-dim.c"
light=$root/sys/class/backlight/backlight/brightness
record=$root/run/bird/menu-dim
setting=$root/storage/bird-data/Bird/state/menu-dim
mkdir -p "$(dirname "$light")" "$(dirname "$record")" "$(dirname "$setting")" "$root/usr/bin"
is() { # VERB OUTPUT LEVEL
    local got
    got=$("$tmp/bird-dim" "$1")
    [ "$got" = "$2" ] && [ "$(cat "$light")" = "$3" ] ||
        { echo "bird-dim $1: got '$got' at $(cat "$light"), want '$2' at $3" >&2; exit 1; }
}
dim() { echo 25 >"$light"; echo 250 >"$record"; }

echo 250 >"$light"
is status "on lit" 250
is wake "on lit" 250
dim
is status "on dimmed" 25
is wake "on lit" 250
[ ! -e "$record" ]
dim
is off "off lit" 250
[ "$(cat "$setting")" = D10 ]
dim
is on "on dimmed" 25
[ "$(cat "$setting")" = D11 ]
echo damaged >"$setting"
is status "on dimmed" 25
rm "$record"

# Standby: only the owner restores the panel, and nothing can start one.
cat >"$root/usr/bin/bird-standby" <<STUB
#!/bin/sh
echo "\$*" >>"$tmp/calls"
rm "$root/run/bird/standby.state"
echo 250 >"$light"
STUB
chmod 755 "$root/usr/bin/bird-standby"
touch "$root/run/bird/standby.state"
is status "on standby" 25
is wake "on lit" 250
[ "$(cat "$tmp/calls")" = "stock lid open" ]
is wake "on lit" 250
[ "$(wc -l <"$tmp/calls")" -eq 1 ]

if "$tmp/bird-dim" 2>/dev/null; then exit 1; fi
# A card without the folder cannot keep a choice. Say so.
rm -r "$(dirname "$setting")"
if "$tmp/bird-dim" off >/dev/null 2>&1; then exit 1; fi
echo "ok - bird-dim lights, sleeps and remembers"
