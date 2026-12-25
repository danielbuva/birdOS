#!/bin/bash
# Prepare ROCKNIX's native PortMaster provider only when a Port is selected.
# Bird's boot and launcher never wait for this compatibility work.

set -u

PORT_ROOT=/storage/roms/ports
PORTMASTER=$PORT_ROOT/PortMaster
CONFIG=/storage/.config/PortMaster
LEGACY=/storage/bird-data/MUOS/PortMaster
MARKER=/run/bird/ports-ready
PROVIDER_MARKER=$PORTMASTER/.bird-release-complete
FIXED_PORT_ROOT=/storage/roms/Ports
FIXED_STORAGE=/flash/bird/fixed-storage.sh
PROVIDER_MANIFEST=/flash/bird/portmaster-provider.manifest.tsv
PROVIDER_VERIFIER=/flash/bird/verify-portmaster-provider.sh
PROVIDER_READY_CHECKPOINT=
# What the player reads once the menu could return (bird-port-notice.py).
NOTICE=/run/bird/port-notice

checkpoint_file_matches() {
	local FILE=$1 EXPECTED=$2 VALUE BYTES
	[ -f "$FILE" ] && [ ! -L "$FILE" ] || return 1
	VALUE=$(cat "$FILE") || return 1
	BYTES=$(wc -c <"$FILE" | tr -d '[:space:]') || return 1
	[ "$BYTES" = "$((${#EXPECTED} + 1))" ] || return 1
	[ "$VALUE" = "$EXPECTED" ]
}

ready_marker_valid() {
	provider_install_checkpoint_valid || return 1
	checkpoint_file_matches "$MARKER" "$PROVIDER_READY_CHECKPOINT"
}

provider_checkpoint() {
	# All three consumers establish the fixed /run PYTHONPYCACHEPREFIX in
	# run-content.sh before reaching this preparation boundary.
	"$PROVIDER_VERIFIER" --allow-isolated-python-cache \
		"$PROVIDER_MANIFEST" "$1"
}

# Any birdOS build's mark will do: it was written after a verified copy, and
# PortMaster updates itself in that folder from then on. A new build's manifest
# differs, so asking for this build's own mark stopped every port after an update.
provider_install_checkpoint_valid() {
	local MARK=
	[ -d "$PORTMASTER" ] && [ ! -L "$PORTMASTER" ] || return 1
	[ -f "$PROVIDER_MARKER" ] && [ ! -L "$PROVIDER_MARKER" ] || return 1
	IFS= read -r MARK <"$PROVIDER_MARKER" || return 1
	[[ $MARK =~ ^bird-portmaster-v3:[0-9]{4}\.[0-9]{2}\.[0-9]{2}-[0-9]{4}:[0-9a-f]{64}$ ]] || return 1
	checkpoint_file_matches "$PROVIDER_MARKER" "$MARK" || return 1
	PROVIDER_READY_CHECKPOINT=$MARK
}

provider_absent_or_empty() {
	if [ ! -e "$PORTMASTER" ] && [ ! -L "$PORTMASTER" ]; then
		return 0
	fi
	[ -d "$PORTMASTER" ] && [ ! -L "$PORTMASTER" ] || return 1
	! find "$PORTMASTER" -mindepth 1 -maxdepth 1 -print -quit | grep -q .
}

# A plain folder without birdOS's mark came from another system or by hand.
# Only such a folder may be set aside.
provider_foreign() {
	[ -d "$PORTMASTER" ] && [ ! -L "$PORTMASTER" ] || return 1
	[ ! -e "$PROVIDER_MARKER" ] && [ ! -L "$PROVIDER_MARKER" ] || return 1
	! mountpoint -q "$PORTMASTER" && ! mountpoint -q "$PORTMASTER/libs"
}

# One rename beside it, so nothing is copied or deleted.
set_provider_aside() {
	local ASIDE N=
	provider_foreign || return 1
	while ASIDE=$PORTMASTER-old$N; [ -e "$ASIDE" ] || [ -L "$ASIDE" ]; do
		N=$((${N:-1} + 1))
		[ "$N" -le 99 ] || return 1
	done
	mv "$PORTMASTER" "$ASIDE" || return 1
	printf 'Bird Ports set another PortMaster aside: %s\n' "$ASIDE"
	printf 'replaced %s\n' "${ASIDE##*/}" >"$NOTICE"
}

# Ports look for their runtimes (Godot, Mono) only in the current folder. Move
# the ones a set-aside PortMaster had downloaded. A stop halfway loses nothing:
# the next start moves the rest.
adopt_runtimes() {
	local FILE
	[ ! -d "$LEGACY/libs" ] || return 0
	for FILE in "$PORTMASTER"-old*/libs/*.squashfs "$PORTMASTER"-old*/libs/*.squashfs.md5; do
		[ -f "$FILE" ] && [ ! -L "$FILE" ] && [ ! -e "$PORTMASTER/libs/${FILE##*/}" ] || continue
		mkdir -p "$PORTMASTER/libs" && mv "$FILE" "$PORTMASTER/libs/" ||
			printf 'Bird Ports could not move a runtime: %s\n' "$FILE" >&2
	done
}

# The independent root contains the verified bootstrap tree. The two
# largest directories are independent of each other and of the remaining
# files. Join all writers before checking, discarding or publishing the copy.
copy_provider() (
	local SOURCE=$1 STAGE=$2 ITEM LIBS ASSETS FAILED=0
	mkdir "$STAGE" || exit 1
	shopt -s dotglob nullglob
	set --
	for ITEM in "$SOURCE"/*; do
		case "${ITEM##*/}" in pylibs|resources) continue ;; esac
		set -- "$@" "$ITEM"
	done
	[ "$#" -gt 0 ] || exit 1
	trap 'wait; exit 1' INT TERM HUP
	cp -R "$SOURCE/pylibs" "$STAGE/" & LIBS=$!
	cp -R "$SOURCE/resources" "$STAGE/" & ASSETS=$!
	cp -R "$@" "$STAGE/" || FAILED=1
	wait "$LIBS" || FAILED=1
	wait "$ASSETS" || FAILED=1
	exit "$FAILED"
)

bootstrap_provider() {
	local ARCHIVE TEMP REQUIRED CHECKPOINT
	ARCHIVE=/usr/config/PortMaster/release/PortMaster.zip
	TEMP=$PORT_ROOT/.PortMaster.bird-new
	if [ -e "$TEMP" ] || [ -L "$TEMP" ]; then
		[ -d "$TEMP" ] && [ ! -L "$TEMP" ] || {
			printf 'Bird Ports bootstrap staging path is unsafe: %s\n' \
				"$TEMP" >&2
			return 1
		}
		rm -rf "$TEMP" || return 1
	fi
	if [ -d "${ARCHIVE%.zip}" ] && [ ! -L "${ARCHIVE%.zip}" ]; then
		mkdir -p "$TEMP" || return 1
		copy_provider "${ARCHIVE%.zip}" "$TEMP/PortMaster" || return 1
	else
		unzip -tq "$ARCHIVE" >/dev/null || return 1
		mkdir -p "$TEMP" || return 1
		unzip -q "$ARCHIVE" -d "$TEMP" || return 1
	fi
	for REQUIRED in pugwash PortMaster.sh control.txt mod_ROCKNIX.txt \
		funcs.txt oga_controls harbourmaster; do
		[ -f "$TEMP/PortMaster/$REQUIRED" ] || return 1
	done
	CHECKPOINT=$(provider_checkpoint "$TEMP/PortMaster") || {
		printf 'Bird Ports bootstrap archive does not match the exact provider manifest; provider remains unselected.\n' >&2
		rm -rf "$TEMP"
		return 1
	}
	(umask 077; printf '%s\n' "$CHECKPOINT" \
		>"$TEMP/PortMaster/.bird-release-complete") || return 1
	# The mark vouches for the whole tree from the rename on, and is all a later
	# start reads. syncfs writes the tree out; only an fsync then empties the
	# card's own cache (exFAT). First use only.
	sync -f "$TEMP" && sync "$TEMP/PortMaster/.bird-release-complete" || return 1
	if [ -d "$PORTMASTER" ]; then
		rmdir "$PORTMASTER" 2>/dev/null || set_provider_aside || return 1
	fi
	mv "$TEMP/PortMaster" "$PORTMASTER" || return 1
	rmdir "$TEMP" || return 1
	PROVIDER_READY_CHECKPOINT=$CHECKPOINT
}

# A restarted compatibility service must never be allowed to leave Ports on a
# generic ROCKNIX storage view. Repair the fixed namespace before honoring the
# per-boot provider marker.
if [ ! "$PORT_ROOT" -ef "$FIXED_PORT_ROOT" ]; then
	"$FIXED_STORAGE" || exit 1
fi
[ "$PORT_ROOT" -ef "$FIXED_PORT_ROOT" ] || exit 1

mkdir -p "$PORT_ROOT" /run/bird || exit 1

[ -x "$PROVIDER_VERIFIER" ] && [ ! -L "$PROVIDER_VERIFIER" ] || {
	printf 'Bird Ports exact provider verifier is missing or unsafe: %s\n' \
		"$PROVIDER_VERIFIER" >&2
	exit 1
}
[ -f "$PROVIDER_MANIFEST" ] && [ ! -L "$PROVIDER_MANIFEST" ] || {
	printf 'Bird Ports exact provider manifest is missing or unsafe: %s\n' \
		"$PROVIDER_MANIFEST" >&2
	exit 1
}

# /run is fresh each boot. Full provider-tree verification belongs only to
# transactional installation/replacement. Normal launches trust the immutable
# completion checkpoint written after that transaction and never hash the
# 445 MB tree. The per-boot checkpoint makes the lightweight setup run once.
if ready_marker_valid; then
	printf 'Bird Ports cached ready uptime='
	cut -d ' ' -f 1 /proc/uptime
	exit 0
fi
if [ -e "$MARKER" ] || [ -L "$MARKER" ]; then
	[ -f "$MARKER" ] && [ ! -L "$MARKER" ] || {
		printf 'Bird Ports per-boot marker is unsafe: %s\n' "$MARKER" >&2
		exit 1
	}
	rm -f "$MARKER" || exit 1
fi

if provider_install_checkpoint_valid; then
	:
else
	if ! provider_absent_or_empty && ! provider_foreign; then
		printf 'kept\n' >"$NOTICE"
		printf 'Bird Ports provider has no mark that birdOS knows; preserving it without replacement: %s\n' \
			"$PORTMASTER" >&2
		exit 1
	fi
	printf 'Bird Ports provider is absent, empty or from another system; attempting the pinned bootstrap.\n'
	bootstrap_provider || {
		printf 'failed\n' >"$NOTICE"
		exit 1
	}
fi
checkpoint_file_matches "$PROVIDER_MARKER" "$PROVIDER_READY_CHECKPOINT" || {
	printf 'Bird Ports provider did not satisfy its installation checkpoint after bootstrap: %s\n' \
		"$PORTMASTER" >&2
	exit 1
}
adopt_runtimes
printf 'Bird Ports prepare start uptime='
cut -d ' ' -f 1 /proc/uptime

# The bootstrap lives in /usr/config. Keep only the adapters in settings.
[ -d "$CONFIG" ] || mkdir -p "$CONFIG" || exit 1
cp -f /usr/config/PortMaster/control.txt "$CONFIG/control.txt" || exit 1
cp -f /usr/config/PortMaster/mapper.txt "$CONFIG/mapper.txt" || exit 1
chmod 0755 "$CONFIG/control.txt" "$CONFIG/mapper.txt" || exit 1
rm -f "$CONFIG/gamecontrollerdb.txt"
ln -s /usr/config/SDL-GameControllerDB/gamecontrollerdb.txt \
	"$CONFIG/gamecontrollerdb.txt" || exit 1

chmod 0755 "$PORTMASTER/PortMaster.sh" || exit 1
rm -f "$PORTMASTER/tasksetter"
rm -f "$CONFIG/gptokeyb"
cp -f "$PORTMASTER/gptokeyb" "$CONFIG/gptokeyb" || exit 1
chmod 0755 "$CONFIG/gptokeyb" || exit 1
cp -f "$CONFIG/control.txt" "$PORTMASTER/control.txt" || exit 1
cp -f "$CONFIG/mapper.txt" "$PORTMASTER/mapper.txt" || exit 1
cp -f "$CONFIG/gamecontrollerdb.txt" \
	"$PORTMASTER/gamecontrollerdb.txt" || exit 1
cp -f /usr/bin/oga_controls* "$PORTMASTER/" || exit 1

# Exact PortMaster.sh repairs its archive modes before entering the UI. Do the
# same only when needed before Bird launches a game directly.
if [ ! -x "$PORTMASTER/gptokeyb" ] || \
	[ ! -x "$PORTMASTER/runtimes/love_11.5/love.aarch64" ]; then
	chmod -R a+x "$PORTMASTER" || exit 1
fi

checkpoint_file_matches "$PROVIDER_MARKER" "$PROVIDER_READY_CHECKPOINT" || {
	printf 'Bird Ports provider changed before readiness publication; refusing the per-boot marker: %s\n' \
		"$PORTMASTER" >&2
	exit 1
}

# Keep already-downloaded large PortMaster runtimes available without copying
# them or replacing ROCKNIX's provider. This bind is created after menu
# interaction and lives only for the running boot. `exlibs` deliberately stays
# native: exact pugwash/harbourmaster replaces it from the bundled pylibs.zip.
if [ -d "$LEGACY/libs" ]; then
	mkdir -p "$PORTMASTER/libs" || exit 1
	if ! mountpoint -q "$PORTMASTER/libs"; then
		mount --bind "$LEGACY/libs" "$PORTMASTER/libs" || exit 1
	fi
fi

printf '%s\n' 'Bird Ports executable mount state:'
grep -E ' /storage/(bird-data|roms) ' /proc/mounts || :
if [ ! -x "$PORTMASTER/gptokeyb" ]; then
	printf 'Bird Ports provider is not executable: %s\n' \
		"$PORTMASTER/gptokeyb"
	exit 126
fi
MARKER_TEMP=$MARKER.tmp.$$
(umask 077; printf '%s\n' "$PROVIDER_READY_CHECKPOINT" >"$MARKER_TEMP") || exit 1
mv -f "$MARKER_TEMP" "$MARKER" || { rm -f "$MARKER_TEMP"; exit 1; }
printf 'Bird Ports prepare ready uptime='
cut -d ' ' -f 1 /proc/uptime
