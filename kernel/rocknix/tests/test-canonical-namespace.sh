#!/bin/bash
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
VALIDATOR=$ROOT/kernel/rocknix/validate-canonical-namespace.py
MIGRATOR=$ROOT/firmware/migrate-bird-namespace.py
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-namespace.XXXXXX")
TMP=$(CDPATH= cd -- "$TMP" && pwd -P)
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
BIRD=$TMP/BIRD
DATA=$TMP/BIRD-DATA
INFO=$TMP/device-info.tsv
CONTROL=$DATA/.bird-namespace-v1
FAVORITES=$DATA/.config/bird/favorites.txt
MARKER=$DATA/Bird/namespace-v1.tsv
mkdir -p "$BIRD" "$DATA/MUOS/Bird/log" "$DATA/MUOS/bios/sub" "$DATA/ROMS/bios" "$DATA/.config/bird"
printf 'bios-a\n' >"$DATA/MUOS/bios/a.bin"
printf 'bios-b\n' >"$DATA/MUOS/bios/sub/b.bin"
printf 'host metadata must not become a device file\n' \
	>"$DATA/MUOS/bios/._host-only"
printf 'fav\n' >"$DATA/.config/bird/favorites.txt"
printf 'recent\n' >"$DATA/.config/bird/recent.txt"
printf 'legacy-log\n' >"$DATA/MUOS/Bird/log/keep.log"
printf '%s\t%s\t%s\n' \
	"$BIRD" 'Part of Whole' testdisk \
	"$DATA" 'Part of Whole' testdisk \
	'/dev/testdisk' 'Device Location' External \
	'/dev/testdisk' 'Protocol' 'Secure Digital' \
	'/dev/testdisk' 'Removable Media' Removable \
	"$BIRD" 'Device Identifier' testdisks1 \
	"$DATA" 'Device Identifier' testdisks6 \
	"$BIRD" 'Volume Read-Only' No \
	"$DATA" 'Volume Read-Only' No >"$INFO"

run() {
	python3 "$MIGRATOR" "$1" --bird "$BIRD" --data "$DATA" --device-info "$INFO"
}

reject() {
	if run "$1" >"$TMP/rejected.out" 2>"$TMP/rejected.err"; then
		echo "unexpected success: $1 ($2)" >&2
		exit 1
	fi
	grep -Fq "$2" "$TMP/rejected.err" || { cat "$TMP/rejected.err" >&2; exit 1; }
}

# Exit a real CLI process at a filesystem boundary. No recovery hooks or
# simulated device paths in production. The next CLI also recovers the lock.
interrupt() {
	if python3 - "$MIGRATOR" "$BIRD" "$DATA" "$INFO" "$1" <<'PY'
import os, pathlib, runpy, sys
script, bird, data, fixture, cut = sys.argv[1:]
control = pathlib.Path(data) / ".bird-namespace-v1"
marker = pathlib.Path(data) / "Bird/namespace-v1.tsv"
rmdir, replace, scandir = pathlib.Path.rmdir, os.replace, os.scandir

def scan(path):
    if cut == "unreadable" and path == control / "prepare/Bird/apps":
        raise PermissionError("injected unreadable directory")
    return scandir(path)

def remove(path):
    rmdir(path)
    if cut == "after-rmdir" and path == control / "prepare":
        os._exit(73)

def publish(source, target):
    target = pathlib.Path(target)
    if cut == "before-archive" and target.parent.parent == control / "rollback" and target.name == "inventory.tsv":
        os._exit(73)
    if (cut == "before-marker" and target == marker) or (cut == "before-seal" and target == control / "inventory.tsv"):
        os._exit(73)
    replace(source, target)
    if (cut == "after-marker" and target == marker) or (cut == "after-seal" and target == control / "inventory.tsv"):
        os._exit(73)
    if cut == "after-intent" and target == control / "state.tsv":
        os._exit(73)
    if target.parent.parent == control / "rollback":
        if cut == "after-Bird" and target.name == "Bird":
            os._exit(73)
        if cut == "archive-edit" and target.name == "bios":
            (target / "late.txt").write_bytes(b"new owner file")
    if cut == "late-source" and target == marker.parent:
        (pathlib.Path(data) / ".config/bird/favorites.txt").write_bytes(b"late")

pathlib.Path.rmdir, os.replace, os.scandir = remove, publish, scan
action = "commit"
if cut in ("before-archive", "after-intent", "after-Bird", "archive-edit"):
    action = "rollback"
elif cut in ("before-seal", "after-seal"):
    action = "prepare"
sys.argv = [script, action, "--bird", bird, "--data", data, "--device-info", fixture]
try:
    runpy.run_path(script, run_name="__main__")
except PermissionError as error:
    if cut != "unreadable" or "injected" not in str(error):
        raise
    os._exit(73)
except SystemExit as error:
    failures = {"late-source": "legacy persistence or BIOS changed", "archive-edit": "rollback data changed"}
    if cut not in failures or failures[cut] not in str(error):
        raise
    os._exit(73)
PY
	then
		echo "missed interruption: $1" >&2
		exit 1
	else
		[ "$?" -eq 73 ]
	fi
}

cp -R "$DATA" "$TMP/original"
python3 "$VALIDATOR"
run status | grep -Fxq $'state\tnone'
mkdir "$CONTROL"
printf 'owner' >"$CONTROL/inventory.tsv"
reject prepare 'unrecognized namespace inventory'
[ "$(cat "$CONTROL/inventory.tsv")" = owner ]
mv "$CONTROL/inventory.tsv" "$TMP/orphan"
interrupt before-seal
[ ! -e "$CONTROL/prepare" ]
interrupt after-seal
[ ! -e "$CONTROL/prepare" ]
run prepare | grep -q 'Prepared and verified 2 BIOS files'
[ ! -e "$DATA/.bird-namespace-v1/prepare/bios/._host-only" ]
[ ! -e "$DATA/Bird" ]
[ "$(cat "$DATA/MUOS/Bird/log/keep.log")" = legacy-log ]
run prepare | grep -q 'already prepared and verified'
printf 'unsealed' >"$CONTROL/prepare/Bird/apps/unknown.txt"
interrupt unreadable
[ ! -e "$DATA/Bird" ]
mv "$CONTROL/prepare/Bird/apps/unknown.txt" "$TMP/unknown"
# Changes to the actual copy sources must not quietly activate stale data.
printf 'new\n' >"$FAVORITES"
reject prepare 'legacy persistence or BIOS changed'
reject commit 'legacy persistence or BIOS changed'
[ "$(cat "$FAVORITES")" = new ]
[ "$(cat "$CONTROL/prepare/Bird/state/favorites.txt")" = fav ]
cp "$TMP/original/.config/bird/favorites.txt" "$FAVORITES"
mv "$DATA/.config/bird/recent.txt" "$TMP/recent"
reject commit 'legacy persistence or BIOS changed'
mv "$TMP/recent" "$DATA/.config/bird/recent.txt"
mkdir "$DATA/MUOS/bios/new"
reject commit 'legacy persistence or BIOS changed'
rmdir "$DATA/MUOS/bios/new"
printf 'keep\n' >"$DATA/ROMS/bios/owner.bin"
reject commit 'mixed state'
[ ! -e "$DATA/Bird" ]
mv "$DATA/ROMS/bios/owner.bin" "$DATA/.config/bird/unknown"
mv "$CONTROL/prepare/Bird" "$DATA/Bird"
run status | grep -Fxq $'partial-commit\t1'
run commit | grep -q 'committed'
cmp "$DATA/MUOS/bios/a.bin" "$DATA/ROMS/bios/a.bin"
cmp "$DATA/.config/bird/favorites.txt" "$DATA/Bird/state/favorites.txt"
[ "$(cat "$DATA/MUOS/Bird/log/keep.log")" = legacy-log ]
# Legitimate post-activation changes belong in the rollback archive. A
# malformed marker or unarchivable entry must not strand either tree.
printf 'active\n' >"$DATA/Bird/state/favorites.txt"
run commit | grep -q 'already committed'
mv "$MARKER" "$TMP/marker"
reject rollback 'committed marker disagrees'
mv "$TMP/marker" "$MARKER"
ln -s favorites.txt "$DATA/Bird/state/link"
reject rollback 'symlink rejected'
[ -d "$DATA/ROMS/bios" ]
mv "$DATA/Bird/state/link" "$TMP/unused-link"
run rollback | grep -q 'legacy fallback is unchanged'
[ "$(cat "$CONTROL"/rollback/*/Bird/state/favorites.txt)" = active ]
[ "$(cat "$FAVORITES")" = fav ]
[ "$(cat "$DATA/.config/bird/unknown")" = keep ]
grep -q 'Bird/state/favorites.txt' "$CONTROL"/rollback/*/inventory.tsv
[ ! -e "$DATA/Bird" ]
[ ! -e "$DATA/ROMS/bios" ]
[ "$(cat "$DATA/MUOS/Bird/log/keep.log")" = legacy-log ]
mkdir "$DATA/Bird"
reject prepare 'mixed state'

for cut in after-rmdir before-marker late-source after-marker; do
	mv "$DATA" "$TMP/prior-$cut"
	cp -R "$TMP/original" "$DATA"
	run prepare >/dev/null
	interrupt "$cut"
	[ ! -e "$CONTROL/prepare" ]
	run status | grep -Fxq $'partial-commit\t1'
	if [ "$cut" = after-rmdir ]; then
		[ ! -e "$MARKER" ]
		mv "$CONTROL/inventory.tsv" "$TMP/seal"
		reject commit 'differs from its sealed inventory'
		mv "$TMP/seal" "$CONTROL/inventory.tsv"
		printf 'active\n' >"$DATA/Bird/state/other"
		reject commit 'differs from its sealed inventory'
		mv "$DATA/Bird/state/other" "$TMP/other"
	elif [ "$cut" = before-marker ]; then
		[ ! -e "$MARKER" ]
	elif [ "$cut" = late-source ]; then
		[ ! -e "$MARKER" ] && [ "$(cat "$FAVORITES")" = late ]
		reject commit 'legacy persistence or BIOS changed'
		cp "$TMP/original/.config/bird/favorites.txt" "$FAVORITES"
	else
		cp "$MARKER" "$TMP/marker"
		printf 'extra\n' >>"$MARKER"
		reject commit 'unexpected canonical namespace marker'
		grep -Fxq extra "$MARKER"
		mv "$TMP/marker" "$MARKER"
		mv "$CONTROL/state.tsv" "$TMP/state"
		reject commit 'no verified prepared transaction'
		mv "$TMP/state" "$CONTROL/state.tsv"
		printf 'bios-c\n' >"$DATA/MUOS/bios/sub/b.bin"
		reject commit 'legacy persistence or BIOS changed'
		cp "$TMP/original/MUOS/bios/sub/b.bin" "$DATA/MUOS/bios/sub/b.bin"
	fi
	run commit | grep -q 'legacy fallback data retained'
	run commit | grep -q 'already committed'
	run status | grep -Fxq $'partial-commit\t0'
	cmp "$FAVORITES" "$DATA/Bird/state/favorites.txt"
	cmp "$DATA/MUOS/bios/sub/b.bin" "$DATA/ROMS/bios/sub/b.bin"
done

interrupt before-archive
run commit | grep -q 'already committed'
cmp "$FAVORITES" "$DATA/Bird/state/favorites.txt"
cmp "$DATA/MUOS/bios/a.bin" "$DATA/ROMS/bios/a.bin"

# One identified rollback, interrupted twice. A newer-looking directory
# must never be selected, and an old split without intent cannot be inferred.
mv "$DATA" "$TMP/prior-rollback"
cp -R "$TMP/original" "$DATA"
run prepare >/dev/null
run commit >/dev/null
printf 'mine' >"$DATA/Bird/state/favorites.txt"
printf 'custom' >"$DATA/ROMS/bios/owner.bin"
DECOY=$CONTROL/rollback/9999999999999999999
mkdir -p "$DECOY"
printf 'keep' >"$DECOY/notes"
interrupt after-intent
run status | grep -q $'^state\trolling-back-'
STATE=$CONTROL/state.tsv
ARCHIVE=$CONTROL/rollback/$(awk -F- '/^state/ { print $3 }' "$STATE")
cp "$STATE" "$TMP/intent"
printf 'revision\tbird-canonical-namespace-v1\nstate\trolling-back-../other\n' >"$STATE"
reject rollback 'invalid namespace transaction state'
cp "$TMP/intent" "$STATE"
cp "$ARCHIVE/inventory.tsv" "$TMP/archive-seal"
printf 'changed' >>"$ARCHIVE/inventory.tsv"
reject rollback 'inventory disagrees with transaction'
mv "$TMP/archive-seal" "$ARCHIVE/inventory.tsv"
[ -e "$MARKER" ]
interrupt after-Bird
[ ! -e "$DATA/Bird" ]
[ "$(cat "$ARCHIVE/Bird/state/favorites.txt")" = mine ]
[ "$(cat "$DATA/ROMS/bios/owner.bin")" = custom ]
cp "$ARCHIVE/Bird/namespace-v1.tsv" "$STATE"
reject rollback 'committed marker disagrees'
mv "$TMP/intent" "$STATE"
mkdir "$DATA/Bird"
reject rollback 'ambiguous or missing rollback tree'
rmdir "$DATA/Bird"
printf 'edit' >"$DATA/ROMS/bios/owner.bin"
reject rollback 'rollback data changed'
printf 'custom' >"$DATA/ROMS/bios/owner.bin"
printf 'edit' >"$ARCHIVE/Bird/state/favorites.txt"
reject rollback 'rollback data changed'
printf 'mine' >"$ARCHIVE/Bird/state/favorites.txt"
interrupt archive-edit
[ ! -e "$DATA/ROMS/bios" ]
[ "$(cat "$ARCHIVE/bios/late.txt")" = 'new owner file' ]
reject prepare 'rollback in progress'
reject commit 'rollback in progress'
reject rollback 'rollback data changed'
mv "$ARCHIVE/bios/late.txt" "$TMP/owner-reconciled"
run rollback | grep -q 'legacy fallback is unchanged'
run status | grep -Fxq $'state\trolled-back'
reject rollback 'not committed'
[ "$(cat "$ARCHIVE/Bird/state/favorites.txt")" = mine ]
[ "$(cat "$ARCHIVE/bios/owner.bin")" = custom ]
[ "$(cat "$DECOY/notes")" = keep ]
[ "$(cat "$FAVORITES")" = fav ]
cmp "$DATA/MUOS/bios/a.bin" "$ARCHIVE/bios/a.bin"
set -- "$CONTROL"/rollback/*
[ "$#" -eq 2 ]

printf '%s\n' 'canonical namespace tests passed'
