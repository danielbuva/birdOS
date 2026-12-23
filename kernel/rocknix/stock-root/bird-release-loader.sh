#!/bin/sh
# Immutable initramfs-side selector for the versioned Bird boot hook.  The
# active extlinux entry selects this loader and a matching release directory;
# the preserved legacy initramfs continues to source /flash/post-flash.sh.

BIRD_HOST_TEST_MODE=${BIRD_HOST_TEST_MODE:-0}
case "$BIRD_HOST_TEST_MODE" in
	0)
		BIRD_LOADER_FLASH=/flash
		BIRD_LOADER_CMDLINE=/proc/cmdline
		BIRD_LOADER_BUSYBOX=/usr/bin/busybox
		BIRD_LOADER_RELEASE=v0.0.0-unbuilt
		BIRD_LOADER_VERIFY=/opt/bird/bird-release-verify
		;;
	1)
		BIRD_LOADER_FLASH=${BIRD_LOADER_FLASH:?}
		BIRD_LOADER_CMDLINE=${BIRD_LOADER_CMDLINE:?}
		BIRD_LOADER_BUSYBOX=${BIRD_LOADER_BUSYBOX:-}
		BIRD_LOADER_RELEASE=${BIRD_LOADER_RELEASE:-v0.0.0-unbuilt}
		BIRD_LOADER_VERIFY=${BIRD_LOADER_VERIFY:-}
		case "$BIRD_LOADER_FLASH:$BIRD_LOADER_CMDLINE" in
			/var/folders/*:/var/folders/*|/private/tmp/*:/private/tmp/*|/tmp/*:/tmp/*) ;;
			*) printf '%s\n' 'unsafe Bird release-loader test paths' >&2; return 1 ;;
		esac
		;;
	*) return 1 ;;
esac

# Both helpers run inside command substitutions. Keep pipefail local to
# those subshells so a failed batch cannot hide behind a successful awk.
bird_loader_sha256() {
	# The manifest and hook each need one field. Avoid an awk pipeline
	# for these calls and check the applet status before using its output.
	if [ "$#" -eq 1 ]; then
		BIRD_SUM=$(${BIRD_LOADER_BUSYBOX:+"$BIRD_LOADER_BUSYBOX"} sha256sum "$1") || return 1
		printf '%s\n' "${BIRD_SUM%% *}"
		return
	fi
	# The immutable overlay supplies this helper before /flash/bird is
	# trusted. Only unavailable kernel hash sockets permit a BusyBox retry.
	if [ "$BIRD_HOST_TEST_MODE" = 0 ]; then
		/opt/bird/bird-sha256 "$@" && return 0
		[ "$?" -eq 77 ] || return 1
	fi
	set -o pipefail
	if [ -n "$BIRD_LOADER_BUSYBOX" ]; then
		"$BIRD_LOADER_BUSYBOX" sha256sum "$@" |
			"$BIRD_LOADER_BUSYBOX" awk '{print $1}'
	else
		sha256sum "$@" | awk '{print $1}'
	fi
}

bird_loader_bytes() {
	if [ -n "$BIRD_LOADER_BUSYBOX" ]; then
		# This exact ROCKNIX BusyBox build exposes the traditional -t output
		# consumed by its own /init; it does not accept GNU stat's -c format.
		if [ "$#" -eq 1 ]; then
			BIRD_STAT=$("$BIRD_LOADER_BUSYBOX" stat -Lt "$1") || return 1
			BIRD_STAT=${BIRD_STAT#* }
			printf '%s\n' "${BIRD_STAT%% *}"
			return
		fi
		set -o pipefail
		"$BIRD_LOADER_BUSYBOX" stat -Lt "$@" |
			"$BIRD_LOADER_BUSYBOX" awk '{print $2}'
	else
		stat -c '%s' "$@" 2>/dev/null || stat -f '%z' "$@"
	fi
}

bird_loader_record_failure() {
	FAILURE_REASON=$1
	DIAGNOSTIC=$BIRD_LOADER_FLASH/bird-loader-failure.txt
	mount -o remount,rw "$BIRD_LOADER_FLASH" || return 1
	# Persist the exact fail-closed branch without changing any selector. A
	# failed release remains failed until the card returns to the host.
	{
		printf 'release=%s\n' "$BIRD_LOADER_SELECTED"
		printf 'reason=%s\n' "$FAILURE_REASON"
		printf 'selector_count=%s\n' "$BIRD_LOADER_SELECTOR_COUNT"
		printf 'cmdline='
		cat "$BIRD_LOADER_CMDLINE"
		printf '\n'
	} >"$DIAGNOSTIC" 2>/dev/null || return 1
	sync || {
		mount -o remount,ro "$BIRD_LOADER_FLASH" || :
		return 1
	}
	mount -o remount,ro "$BIRD_LOADER_FLASH" || return 1
}

bird_loader_fail() {
	{ printf 'bird release-loader: %s\n' "$1" >/dev/kmsg; } 2>/dev/null || :
	if ! bird_loader_record_failure "$1"; then
		{ printf 'bird release-loader: could not persist failure record\n' \
			>/dev/kmsg; } 2>/dev/null || :
	fi
	error bird-release-loader "$1" || :
	return 1
}

BIRD_LOADER_SELECTED=
BIRD_LOADER_SELECTOR_COUNT=0
while IFS= read -r BIRD_CMDLINE || [ -n "$BIRD_CMDLINE" ]; do
	for BIRD_LOADER_ARG in $BIRD_CMDLINE; do
		case "$BIRD_LOADER_ARG" in
			bird_release=*)
				BIRD_LOADER_SELECTOR_COUNT=$((BIRD_LOADER_SELECTOR_COUNT + 1))
				BIRD_LOADER_SELECTED=${BIRD_LOADER_ARG#bird_release=}
				;;
		esac
	done
done <"$BIRD_LOADER_CMDLINE"
[ "$BIRD_LOADER_SELECTOR_COUNT" -eq 1 ] &&
[ "$BIRD_LOADER_SELECTED" = "$BIRD_LOADER_RELEASE" ] || {
	bird_loader_fail "unexpected release selector: $BIRD_LOADER_SELECTED"
	return 1
}

BIRD_LOADER_ROOT=$BIRD_LOADER_FLASH/bird-releases/$BIRD_LOADER_SELECTED
BIRD_LOADER_MANIFEST=$BIRD_LOADER_ROOT/deploy-manifest.tsv
BIRD_LOADER_COMPLETE=$BIRD_LOADER_ROOT/.complete
BIRD_LOADER_HOOK=$BIRD_LOADER_ROOT/post-flash.sh
[ -f "$BIRD_LOADER_MANIFEST" ] && [ -s "$BIRD_LOADER_COMPLETE" ] &&
[ -f "$BIRD_LOADER_HOOK" ] || {
	bird_loader_fail 'selected release is incomplete'
	return 1
}

# One native process makes the checks of this block when it can, and prints
# the hook's size and digest. Any other result leaves them to the shell
# below, which also names the failure.
if [ -x "$BIRD_LOADER_VERIFY" ] &&
	BIRD_LOADER_HOOK_RECORD=$("$BIRD_LOADER_VERIFY" hook "$BIRD_LOADER_ROOT" "$BIRD_LOADER_SELECTED" 2>/dev/null) &&
	[ "${#BIRD_LOADER_HOOK_RECORD}" -gt 65 ]; then
	BIRD_LOADER_HOOK_ACTUAL_BYTES=${BIRD_LOADER_HOOK_RECORD%% *}
	BIRD_LOADER_HOOK_ACTUAL_SHA=${BIRD_LOADER_HOOK_RECORD#* }
else
	BIRD_LOADER_MANIFEST_SHA=$(cat "$BIRD_LOADER_COMPLETE" 2>/dev/null) || BIRD_LOADER_MANIFEST_SHA=
	case "$BIRD_LOADER_MANIFEST_SHA" in *[!0-9a-f]*|'')
		bird_loader_fail 'invalid release completion marker'
		return 1
		;;
	esac
	[ "${#BIRD_LOADER_MANIFEST_SHA}" -eq 64 ] &&
	[ "$(bird_loader_sha256 "$BIRD_LOADER_MANIFEST")" = "$BIRD_LOADER_MANIFEST_SHA" ] || {
		bird_loader_fail 'release manifest does not match completion marker'
		return 1
	}

	BIRD_LOADER_HOOK_RECORD=$(
		awk -F '\t' -v release="$BIRD_LOADER_SELECTED" '
			$1 == "schema" { if (NF != 2 || $2 != "bird-deploy-v1" || schema++) exit 1; next }
			$1 == "release" { if (NF != 2 || $2 != release || selected++) exit 1; next }
			$1 == "file" && $2 == "post-flash.sh" {
				if (NF != 5 || $4 !~ /^[0-9]+$/ || length($5) != 64 ||
				    $5 ~ /[^0-9a-f]/ || hook++) exit 1
				print $4 " " $5
			}
			END { if (schema != 1 || selected != 1 || hook != 1) exit 1 }
		' "$BIRD_LOADER_MANIFEST"
	) || {
		bird_loader_fail 'release manifest has no unique boot-hook record'
		return 1
	}
	BIRD_LOADER_HOOK_BYTES=${BIRD_LOADER_HOOK_RECORD%% *}
	BIRD_LOADER_HOOK_SHA=${BIRD_LOADER_HOOK_RECORD#* }
	BIRD_LOADER_HOOK_ACTUAL_BYTES=$(bird_loader_bytes "$BIRD_LOADER_HOOK" 2>/dev/null ||
		printf invalid)
	[ "$BIRD_LOADER_HOOK_ACTUAL_BYTES" = "$BIRD_LOADER_HOOK_BYTES" ] || {
		bird_loader_fail "versioned boot hook size mismatch: expected=$BIRD_LOADER_HOOK_BYTES actual=$BIRD_LOADER_HOOK_ACTUAL_BYTES"
		return 1
	}
	BIRD_LOADER_HOOK_ACTUAL_SHA=$(bird_loader_sha256 "$BIRD_LOADER_HOOK" 2>/dev/null ||
		printf invalid)
	[ "$BIRD_LOADER_HOOK_ACTUAL_SHA" = "$BIRD_LOADER_HOOK_SHA" ] || {
		bird_loader_fail "versioned boot hook digest mismatch: expected=$BIRD_LOADER_HOOK_SHA actual=$BIRD_LOADER_HOOK_ACTUAL_SHA"
		return 1
	}
fi

. "$BIRD_LOADER_HOOK"
