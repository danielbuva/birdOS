#!/bin/sh
# Fast, manifest-preserving deployment of mutable birdOS-owned development
# bytes. Production releases remain immutable; build-and-deploy.sh remains the
# only promotion path.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
BIRD=${BIRD:-/Volumes/BIRD}
DATA=${DATA:-/Volumes/BIRD-DATA}
HOST_TEST_MODE=${BIRD_DEV_HOST_TEST_MODE:-0}
MODE=
PROFILE=0
DRY_RUN=0
DEVICE=0
REBOOT=0

fail() {
	printf 'error: %s\n' "$*" >&2
	exit 1
}

usage() {
	cat <<'EOF'
Usage: ./dev-build-and-deploy.sh MODE [--profile] [--dry-run]

Exactly one MODE is required:
  --changed     Build only component groups changed since dev activation
  --all-local   Rebuild every supported birdOS-owned local component
  --status      Show production/dev selection and source differences
  --rollback    Restore the exact saved production selector
  --recover-production
                Restore verified production even when dev state is damaged
  --clean-recovered
                Remove damaged dev state after verified production recovery
  --rebase      Recreate dev-current from the selected production release
  --clean       Roll back, then remove only dev-current and its metadata

Modifiers:
  --profile     Build or preview profiled variants (changed/all-local/status/rebase)
  --dry-run     Validate and print the intended operation without writing
  --device      Have the plugged-in device write its own card over USB SSH:
                no card mode, no BIRD mount on this Mac, no sudo
  --reboot      With --device, reboot into the result after writing
  --help        Show this help

With BIRD_CART_THEME=<id>[-<variant>] (e.g. cart-bird-gb), a dev deploy installs
the shared BIRD-DATA pack. A canonical deploy only enables the launcher.
Use a dev deploy or the configurator to install the pack. Rollback and cleanup
leave it in place. Set 1 for launcher support alone or 0 (default) for lists.
EOF
}

set_mode() {
	[ -z "$MODE" ] || fail 'choose exactly one primary mode'
	MODE=$1
}

while [ "$#" -gt 0 ]; do
	case "$1" in
		--changed) set_mode changed ;;
		--all-local) set_mode all-local ;;
		--status) set_mode status ;;
		--rollback) set_mode rollback ;;
		--recover-production) set_mode recover-production ;;
		--clean-recovered) set_mode clean-recovered ;;
		--rebase) set_mode rebase ;;
		--clean) set_mode clean ;;
		--profile) PROFILE=1 ;;
		--dry-run) DRY_RUN=1 ;;
		--device) DEVICE=1 ;;
		--reboot) REBOOT=1 ;;
		--help) usage; exit 0 ;;
		*) fail "unknown argument: $1" ;;
	esac
	shift
done

[ -n "$MODE" ] || fail 'choose exactly one primary mode'
[ "$REBOOT" -eq 0 ] || [ "$DEVICE" -eq 1 ] || fail '--reboot requires --device'
if [ "$DEVICE" -eq 1 ]; then
	[ "$HOST_TEST_MODE" = 0 ] || fail '--device is not available in host-test mode'
	MIRROR=${BIRD_CARD_MIRROR_DIR:-$HOME/.cache/birdos/card-mirror}
	BIRD=$MIRROR/bird
	DATA=$MIRROR/data
	export BIRD_CARD_SSH="${BIRD_CARD_SSH:-'$ROOT/bird-usb.sh' run}"
fi
case "$MODE:$PROFILE" in
	rollback:1|recover-production:1|clean-recovered:1|clean:1) fail "--profile is not valid with --$MODE" ;;
esac

case "$HOST_TEST_MODE" in
	0)
		case "$MODE" in
			changed|all-local|rebase)
				[ "${CLANG+x}" != x ] ||
					fail 'CLANG override is not permitted for the canonical development toolchain'
				[ "${LLD+x}" != x ] ||
					fail 'LLD override is not permitted for the canonical development toolchain'
				[ "${READELF+x}" != x ] ||
					fail 'READELF override is not permitted for the canonical development toolchain'
				;;
		esac
		[ -z "${BIRD_DEVICE_INFO:-}" ] ||
			fail 'device metadata override requires host-test mode'
		[ -z "${BIRD_DEV_TEST_FAILPOINT:-}" ] ||
			fail 'failure injection requires host-test mode'
		[ -z "${BIRD_DEV_TEST_BUILD_FIXTURE:-}" ] ||
			fail 'build fixture override requires host-test mode'
		;;
	1)
		[ -n "${BIRD_DEVICE_INFO:-}" ] ||
			fail 'host-test device metadata is required'
		case "$BIRD:$DATA:$BIRD_DEVICE_INFO" in
			/var/folders/*:/var/folders/*:/var/folders/*|\
			/private/tmp/*:/private/tmp/*:/private/tmp/*|\
			/tmp/*:/tmp/*:/tmp/*) ;;
			*) fail 'host-test card paths must be temporary fixtures' ;;
		esac
		;;
	*) fail 'invalid Bird dev host-test mode' ;;
esac

# shellcheck source=firmware/mac-bird-card-lock.sh
. "$ROOT/firmware/mac-bird-card-lock.sh"

if [ "$DEVICE" -eq 1 ]; then
	# The device's kernel writes BIRD; this Mac only edits a local mirror.
	# One lock serializes every mirror user (status, builds, releases).
	BIRD_CARD_LOCK_OWNED=0
	WHOLE=birdos-usb
	trap 'bird_card_lock_release' EXIT
	trap 'exit 1' HUP INT TERM
	bird_card_lock_acquire
	export BIRD_DEV_WHOLE=$WHOLE
	set -- --data
	case "$MODE:${BIRD_CART_THEME:-0}" in
		*:0|*:1) ;;
		changed:*|all-local:*|rebase:*|status:*)
			python3 -B "$ROOT/firmware/cart_deploy.py" check
			set -- "$@" --cart-theme ;;
	esac
	python3 "$ROOT/bird-card-sync.py" pull --mirror "$MIRROR" "$@"
	BIRD_CARD_MIRROR=1 python3 "$ROOT/kernel/rocknix/dev-release-tool.py" \
		--root "$ROOT" --bird "$BIRD" --data "$DATA" --mode "$MODE" \
		--profile "$PROFILE" --dry-run "$DRY_RUN"
	[ "$MODE" != status ] && [ "$DRY_RUN" -eq 0 ] || exit 0
	python3 "$ROOT/bird-card-sync.py" push --mirror "$MIRROR"
	if [ "$REBOOT" -eq 1 ]; then
		"$ROOT/bird-usb.sh" reboot
	else
		printf '%s\n' 'Run ./bird-usb.sh reboot to boot it.'
	fi
	exit 0
fi

# shellcheck source=firmware/mac-stock-root-card-identity.sh
. "$ROOT/firmware/mac-stock-root-card-identity.sh"
validate_stock_root_card_identity
export BIRD_DEV_WHOLE=$WHOLE

run_tool() {
	python3 "$ROOT/kernel/rocknix/dev-release-tool.py" \
		--root "$ROOT" --bird "$BIRD" --data "$DATA" --mode "$MODE" \
		--profile "$PROFILE" --dry-run "$DRY_RUN"
}

# Status and every dry run are strictly read-only. All real mutating modes use
# the same whole-card lifetime lock as production deployment and migration.
if [ "$MODE" = status ] || [ "$DRY_RUN" -eq 1 ]; then
	run_tool
	exit $?
fi

BIRD_CARD_LOCK_OWNED=0
cleanup() {
	bird_card_lock_release
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
BIRD_DEV_LOCKED_WHOLE=$WHOLE
bird_card_lock_acquire
validate_stock_root_card_identity
[ "$WHOLE" = "$BIRD_DEV_LOCKED_WHOLE" ] || \
	fail 'card identity changed after acquiring its transaction lock'
export BIRD_DEV_WHOLE=$WHOLE
run_tool
