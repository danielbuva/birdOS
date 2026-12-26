#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# check-name.sh PROGRAM CODE: the window of a program with a code in its name starts with that code.
set -eu
WORK=$(mktemp -d); trap 'kill $PID 2>/dev/null || true; rm -rf "$WORK"' EXIT
export BIRD_NO_BROWSER=1 BIRD_DETACHED=1 HOME="$WORK" XDG_CACHE_HOME="$WORK" LOCALAPPDATA="$WORK" USERPROFILE="$WORK"
"$1" >"$WORK/out" 2>&1 & PID=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do
	LINK=$(find "$WORK" -name window -exec cat {} + 2>/dev/null || true)
	[ -z "$LINK" ] || break
	sleep 1
done
curl -fsS -X POST -H "X-Secret: ${LINK#*#}" -d '{}' "${LINK%%#*}begin" | grep -q "\"code\":\"$2\""
echo "ok - the name says $2"
