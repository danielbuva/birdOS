#!/bin/bash
# Host-only proof that boot verification failures persist evidence and stop
# without changing the selected release or invoking an alternate boot path.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
LOADER=$ROOT/kernel/rocknix/stock-root/bird-release-loader.sh
POST_FLASH=$ROOT/kernel/rocknix/stock-root/post-flash.sh
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-boot-failure.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

FLASH=$TMP/flash
CMDLINE=$TMP/cmdline
mkdir -p "$FLASH/extlinux" "$FLASH/bird-releases"
printf '%s\n' 'production-selector' >"$FLASH/extlinux/extlinux.conf"
SELECTOR_BEFORE=$(shasum -a 256 "$FLASH/extlinux/extlinux.conf" | awk '{print $1}')

# Run the exact batch dispatcher with a stand-in for the ARM binary.
(
	BIRD_HOST_TEST_MODE=0
	BIRD_LOADER_BUSYBOX=
	sed -n '/^bird_loader_sha256() {/,/^}/p' "$LOADER" |
		sed 's|/opt/bird/bird-sha256|hash_stub|' >"$TMP/hash.sh"
	. "$TMP/hash.sh"
	hash_stub() { return "$status"; }
	sha256sum() { printf 'first  %s\nsecond  %s\n' "$1" "$2"; }
	status=77
	[ "$(bird_loader_sha256 a b)" = "$(printf 'first\nsecond')" ]
	for status in 1 126 127; do
		if bird_loader_sha256 a b; then
			echo 'runtime hashing failed open' >&2
			exit 1
		fi
	done
)

run_loader_failure() (
	BIRD_HOST_TEST_MODE=1
	BIRD_LOADER_FLASH=$FLASH
	BIRD_LOADER_CMDLINE=$CMDLINE
	BIRD_LOADER_RELEASE=dev-current
	BIRD_LOADER_BUSYBOX=
	export BIRD_HOST_TEST_MODE BIRD_LOADER_FLASH BIRD_LOADER_CMDLINE \
		BIRD_LOADER_RELEASE BIRD_LOADER_BUSYBOX
	mount() { return 0; }
	error() { printf 'error-called\t%s\t%s\n' "$1" "$2" >>"$TMP/error.log"; return 1; }
	export -f mount error
	# shellcheck source=/dev/null
	. "$LOADER"
)

printf '%s\n' 'quiet bird_release=wrong' >"$CMDLINE"
if run_loader_failure; then
	printf '%s\n' 'malformed selector unexpectedly passed release loader' >&2
	exit 1
fi
[ "$(shasum -a 256 "$FLASH/extlinux/extlinux.conf" | awk '{print $1}')" = \
	"$SELECTOR_BEFORE" ]
grep -Fqx 'release=wrong' "$FLASH/bird-loader-failure.txt"
grep -Fqx 'reason=unexpected release selector: wrong' \
	"$FLASH/bird-loader-failure.txt"
grep -Fq 'error-called' "$TMP/error.log"

rm -f "$FLASH/bird-loader-failure.txt" "$TMP/error.log"
printf 'bird_release=dev-current\nbird_release=dev-current' >"$CMDLINE"
if run_loader_failure; then
	printf '%s\n' 'duplicate selector unexpectedly passed release loader' >&2
	exit 1
fi
grep -Fqx 'selector_count=2' "$FLASH/bird-loader-failure.txt"
printf '%s\n' 'quiet bird_release=dev-current' >"$CMDLINE"
if run_loader_failure; then
	printf '%s\n' 'incomplete release unexpectedly passed release loader' >&2
	exit 1
fi
[ "$(shasum -a 256 "$FLASH/extlinux/extlinux.conf" | awk '{print $1}')" = \
	"$SELECTOR_BEFORE" ]
grep -Fqx 'release=dev-current' "$FLASH/bird-loader-failure.txt"
grep -Fqx 'reason=selected release is incomplete' \
	"$FLASH/bird-loader-failure.txt"

if grep -Eq 'KERNEL\.fallback|extlinux\.fallback|reboot -f|write_attempts|fallback_boot' \
		"$LOADER" "$POST_FLASH"; then
	printf '%s\n' 'alternate-boot or retry machinery remains in active hooks' >&2
	exit 1
fi
grep -Fq 'bird_loader_record_failure "$1"' "$LOADER"
grep -Fq 'stop_boot bird-release "Release verification failed: $BIRD_RELEASE; $BIRD_VERIFY_FAILURE"' \
	"$POST_FLASH"
grep -Fq 'BIRD_SYSTEM_RELEASE=$BIRD_RELEASE' "$POST_FLASH"
grep -Fq 'BIRD_SYSTEM_REL=Bird/runtime/$BIRD_SYSTEM_RELEASE/ROCKNIX-SYSTEM' \
	"$POST_FLASH"

# Exercise the initramfs verifier against both canonical manifest authorities.
# Source parity adds one provenance input; it must not weaken the exact stock
# input set or permit arbitrary/duplicate records.
host_sha256() { shasum -a 256 "$@" | awk '{print $1}'; }
host_bytes() { stat -c '%s' "$@" 2>/dev/null || stat -f '%z' "$@"; }

write_runtime_manifest() {
	MODE=$1
	RELEASE_ROOT=$FLASH/bird-releases/dev-current
	rm -rf "$RELEASE_ROOT" "$TMP/data" "$TMP/mounted-data"
	mkdir -p "$RELEASE_ROOT/bird" \
		"$TMP/data/Bird/runtime/dev-current" "$TMP/data/MUOS/runtime" \
		"$TMP/mounted-data" "$FLASH/bird"
	ln -s "$TMP/data/Bird" "$TMP/mounted-data/Bird"
	ln -s "$TMP/data/MUOS" "$TMP/mounted-data/MUOS"
	cp "$POST_FLASH" "$RELEASE_ROOT/post-flash.sh"
	printf '%s\n' '#!/bin/sh' ':' >"$RELEASE_ROOT/mount-storage.sh"
	printf '%s\n' '#!/bin/sh' ':' >"$FLASH/mount-storage.sh"
	printf '%s\n' 'contract-fixture' >"$RELEASE_ROOT/bird/bird-device-contract.tsv"
	: >"$TMP/data/Bird/runtime/dev-current/ROCKNIX-SYSTEM"
	: >"$TMP/data/MUOS/runtime/ROCKNIX-STORAGE"
	CONTRACT_SHA=$(host_sha256 "$RELEASE_ROOT/bird/bird-device-contract.tsv")
	MANIFEST=$RELEASE_ROOT/deploy-manifest.tsv
	{
		printf '%b\n' \
			'schema\tbird-deploy-v1' \
			'release\tdev-current' \
			'target-mode-policy\tfat-capability' \
			'source-commit\t0000000000000000000000000000000000000000\tclean'
		printf 'artifact\tdevice-contract\tbird/bird-device-contract.tsv\t%s\n' \
			"$CONTRACT_SHA"
		printf 'artifact\tcatalog\tlauncher/catalog.generated.h\t%s\n' \
			'0000000000000000000000000000000000000000000000000000000000000000'
		for INPUT in \
			KERNEL dtb.img ROCKNIX-SYSTEM ROCKNIX-STORAGE \
			usr/bin/autostart initramfs/init rocknix-singleadc-joypad.ko \
			initramfs/busybox PortMaster.zip PortMaster/pugwash \
			PortMaster/PortMaster.sh PortMaster/mod_ROCKNIX.txt \
			PortMaster/funcs.txt PortMaster/harbourmaster; do
			if [ "$MODE" = missing ] && [ "$INPUT" = KERNEL ]; then
				continue
			fi
			printf 'input\t%s\t644\t1\t%s\tfixture\n' "$INPUT" \
				'0000000000000000000000000000000000000000000000000000000000000000'
		done
		case "$MODE" in
			source|duplicate)
				printf 'input\tsource-kernel-parity.tsv\t644\t1\t%s\tfixture\n' \
					'0000000000000000000000000000000000000000000000000000000000000000'
				;;
			builtin|mixed)
				printf 'input\tsource-kernel-builtin-input.tsv\t644\t1\t%s\tfixture\n' \
					'0000000000000000000000000000000000000000000000000000000000000000'
				;;
			single)
				printf 'input\tsource-kernel-single-gpio-read.tsv\t644\t1\t%s\tfixture\n' \
					'0000000000000000000000000000000000000000000000000000000000000000'
				;;
			sync)
				printf 'input\tsource-kernel-single-input-sync.tsv\t644\t1\t%s\tfixture\n' \
					'0000000000000000000000000000000000000000000000000000000000000000'
				;;
			changed)
				printf 'input\tsource-kernel-changed-input-sync.tsv\t644\t1\t%s\tfixture\n' \
					'0000000000000000000000000000000000000000000000000000000000000000'
				;;
			fixed)
				printf 'input\tsource-kernel-fixed-gpio-fastpath.tsv\t644\t1\t%s\tfixture\n' \
					'0000000000000000000000000000000000000000000000000000000000000000'
				;;
			irq)
				printf 'input\tsource-kernel-irq-buttons.tsv\t644\t1\t%s\tfixture\n' \
					'0000000000000000000000000000000000000000000000000000000000000000'
				;;
			irqlz4)
				printf 'input\tsource-kernel-irq-buttons-lz4.tsv\t644\t1\t%s\tfixture\n' \
					'0000000000000000000000000000000000000000000000000000000000000000'
				;;
			noraid6)
				printf 'input\tsource-kernel-irq-buttons-no-raid6-benchmark-lz4.tsv\t644\t1\t%s\tfixture\n' \
					'0000000000000000000000000000000000000000000000000000000000000000'
				;;
			deferredwifi)
				printf 'input\tsource-kernel-irq-buttons-no-raid6-deferred-wifi-lz4.tsv\t644\t1\t%s\tfixture\n' \
					'0000000000000000000000000000000000000000000000000000000000000000'
				;;
			fixedxor)
				printf 'input\tsource-kernel-fixed-xor-lz4.tsv\t644\t1\t%s\tfixture\n' \
					'0000000000000000000000000000000000000000000000000000000000000000'
				;;
			unknown)
				printf 'input\tunknown-authority.tsv\t644\t1\t%s\tfixture\n' \
					'0000000000000000000000000000000000000000000000000000000000000000'
				;;
		esac
		if [ "$MODE" = duplicate ]; then
			printf 'input\tsource-kernel-parity.tsv\t644\t1\t%s\tfixture\n' \
				'0000000000000000000000000000000000000000000000000000000000000000'
		fi
		if [ "$MODE" = mixed ]; then
			printf 'input\tsource-kernel-parity.tsv\t644\t1\t%s\tfixture\n' \
				'0000000000000000000000000000000000000000000000000000000000000000'
		fi
		for SPEC in \
			'post-flash.sh:755' 'mount-storage.sh:755' \
			'bird/bird-device-contract.tsv:644'; do
			REL=${SPEC%:*}
			FILE_MODE=${SPEC#*:}
			printf 'file\t%s\t%s\t%s\t%s\n' "$REL" "$FILE_MODE" \
				"$(host_bytes "$RELEASE_ROOT/$REL")" \
				"$(host_sha256 "$RELEASE_ROOT/$REL")"
		done
	} >"$MANIFEST"
	host_sha256 "$MANIFEST" >"$RELEASE_ROOT/.complete"
}

run_runtime_verifier() (
	BIRD_HOST_TEST_MODE=1
	BIRD_FLASH_ROOT=$FLASH
	BIRD_DATA_DEVICE=/dev/bird-test
	BIRD_DATA_MOUNT=$TMP/mounted-data
	BIRD_SYSTEM_REL=Bird/runtime/dev-current/ROCKNIX-SYSTEM
	BIRD_STORAGE_REL=MUOS/runtime/ROCKNIX-STORAGE
	BIRD_LOADER_FLASH=$FLASH
	BIRD_LOADER_CMDLINE=$CMDLINE
	BIRD_LOADER_RELEASE=dev-current
	BIRD_LOADER_BUSYBOX=
	mount() {
		printf 'mount %s\n' "$*" >>"$TMP/mount.log"
		if [ "$1" = -t ]; then
			case "${MOUNT_TEST:-}" in
				fail) return 1 ;;
				interrupted) exit 71 ;;
				late)
					# A serial implementation cannot reach the batch.
					for i in {1..100}; do
						[ ! -e "$TMP/batch" ] || break
						sleep 0.02
					done
					[ -e "$TMP/batch" ] || return 1
					sleep 0.05
					echo mounted >>"$TMP/mount.log"
					;;
			esac
		fi
	}
	umount() { printf 'umount %s\n' "$*" >>"$TMP/mount.log"; }
	sync() { return 0; }
	error() { printf '%s\n' "$2" >"$TMP/runtime-failure.log"; return 1; }
	sha256sum() {
		printf 'sha %s\n' "$#" >>"$TMP/hash.log"
		if [ "${MOUNT_TEST:-}" = late ] && [ "$#" -gt 1 ]; then : >"$TMP/batch"; fi
		if [ "${DROP_BATCH:-0}" = 1 ] && [ "$#" -gt 1 ]; then return 1; fi
		shasum -a 256 "$@" || return 1
		# A failed read must not pass even if the tool produced a digest.
		if [ "$#" -gt 1 ]; then
			[ "${FAIL_AFTER_HASH:-}" != batch ]
		else
			[ "${1##*/}" != "${FAIL_AFTER_HASH:-}" ]
		fi
	}
	set -- init 'two words'
	ORIGINAL_IFS=$IFS
	. "$LOADER" || return 1
	[ "$IFS" = "$ORIGINAL_IFS" ] && [ "$#" -eq 2 ] &&
		[ "$1" = init ] && [ "$2" = 'two words' ]
)

for CASE in late late-failure fail interrupted system storage; do
	write_runtime_manifest stock
	MOUNT_TEST=$CASE
	DROP_BATCH=0
	rm -f "$TMP/batch"
	: >"$TMP/mount.log"
	: >"$TMP/runtime-failure.log"
	case "$CASE" in
		late) ;;
		late-failure) MOUNT_TEST=late; DROP_BATCH=1; EXPECTED='runtime batch verification failed' ;;
		fail) EXPECTED='Could not mount /dev/bird-test' ;;
		interrupted) EXPECTED='Image lookup failed: 71' ;;
		system) rm "$TMP/data/Bird/runtime/dev-current/ROCKNIX-SYSTEM"; EXPECTED='bird-system: Missing' ;;
		storage) rm "$TMP/data/MUOS/runtime/ROCKNIX-STORAGE"; EXPECTED='bird-storage: Missing' ;;
	esac
	if [ "$CASE" = late ]; then
		run_runtime_verifier
		[ "$(sed -n '2p' "$TMP/mount.log")" = mounted ]
		[ "$(grep -c '^mount --bind ' "$TMP/mount.log")" = 3 ]
		continue
	fi
	if run_runtime_verifier || grep -q '^mount --bind ' "$TMP/mount.log"; then
		echo "unsafe bind or success on $CASE" >&2
		exit 1
	fi
	grep -Fq "$EXPECTED" "$TMP/runtime-failure.log"
	# Wait for the mount, unwind if necessary, then persist the failure.
	{
		if [ "$CASE" = late-failure ]; then echo mounted; fi
		if [ "$CASE" != fail ]; then echo "umount $TMP/mounted-data"; fi
		echo "mount -o remount,rw $FLASH"
		echo "mount -o remount,ro $FLASH"
	} >"$TMP/expected"
	tail -n +2 "$TMP/mount.log" | diff -u "$TMP/expected" -
done
unset MOUNT_TEST DROP_BATCH

for MODE in stock source builtin single sync changed fixed irq irqlz4 noraid6 deferredwifi fixedxor; do
	write_runtime_manifest "$MODE"
	: >"$TMP/hash.log"
	run_runtime_verifier || {
		printf 'valid %s manifest failed initramfs runtime verification\n' "$MODE" >&2
		exit 1
	}
	# Manifest and hook once each, then one batch for all other files.
	[ "$(cat "$TMP/hash.log")" = "$(printf 'sha 1\nsha 1\nsha 2')" ] || {
		printf 'valid %s release was not verified in one pass\n' "$MODE" >&2
		exit 1
	}
done

# Exercise a full-length batch and the last hash, beyond one pipe buffer.
write_runtime_manifest stock
for index in {1..68}; do
	EXTRA=bird/extra-runtime-file-$index
	printf '%04d' "$index" >"$RELEASE_ROOT/$EXTRA"
	printf 'file\t%s\t644\t4\t%s\n' "$EXTRA" "$(host_sha256 "$RELEASE_ROOT/$EXTRA")" >>"$MANIFEST"
done
host_sha256 "$MANIFEST" >"$RELEASE_ROOT/.complete"
: >"$TMP/hash.log"
run_runtime_verifier
grep -Fxq 'sha 70' "$TMP/hash.log"
printf 'xxxx' >"$RELEASE_ROOT/$EXTRA"
if run_runtime_verifier; then
	printf 'last hash in the release batch was ignored\n' >&2
	exit 1
fi
grep -Fq "runtime checksum mismatch: $EXTRA" "$TMP/runtime-failure.log"

for MODE in unknown duplicate mixed missing; do
	write_runtime_manifest "$MODE"
	if run_runtime_verifier; then
		printf 'invalid %s input manifest passed runtime verification\n' "$MODE" >&2
		exit 1
	fi
done

for DAMAGE in manifest hook manifest-read hook-read duplicate-file batch batch-read; do
	write_runtime_manifest stock
	DROP_BATCH=0
	FAIL_AFTER_HASH=
	case "$DAMAGE" in
		manifest-read) FAIL_AFTER_HASH=deploy-manifest.tsv; EXPECTED='release manifest does not match' ;;
		hook-read) FAIL_AFTER_HASH=post-flash.sh; EXPECTED='versioned boot hook digest mismatch' ;;
		manifest) printf '\n' >>"$MANIFEST"; EXPECTED='release manifest does not match' ;;
		hook) printf '# damaged\n' >>"$RELEASE_ROOT/post-flash.sh"; EXPECTED='versioned boot hook size mismatch' ;;
		duplicate-file)
			cp "$RELEASE_ROOT/mount-storage.sh" "$RELEASE_ROOT/bird/extra"
			for index in 1 2; do
				printf 'file\tbird/extra\t755\t%s\t%s\n' "$(host_bytes "$RELEASE_ROOT/bird/extra")" \
					"$(host_sha256 "$RELEASE_ROOT/bird/extra")" >>"$MANIFEST"
			done
			host_sha256 "$MANIFEST" >"$RELEASE_ROOT/.complete"
			EXPECTED='manifest or required release structure invalid' ;;
		batch-read) FAIL_AFTER_HASH=batch; EXPECTED='runtime batch verification failed' ;;
		batch) DROP_BATCH=1; EXPECTED='runtime batch verification failed' ;;
	esac
	: >"$TMP/mount.log"
	: >"$TMP/runtime-failure.log"
	if run_runtime_verifier; then
		printf 'unexpectedly accepted %s damage\n' "$DAMAGE" >&2
		exit 1
	fi
	grep -Fq "$EXPECTED" "$TMP/runtime-failure.log"
	if grep -Fq 'mount --bind' "$TMP/mount.log"; then
		printf 'exposed release after %s damage\n' "$DAMAGE" >&2
		exit 1
	fi
done
DROP_BATCH=0
FAIL_AFTER_HASH=

# A sealed manifest can outlive a lost or damaged card file. Preserve the
# exact failing path in the persistent loader reason, and unwind storage
# before exposing any release binds. Exercise all three file checks.
for DAMAGE in missing size checksum; do
	write_runtime_manifest deferredwifi
	TARGET=$RELEASE_ROOT/bird/bird-device-contract.tsv
	case "$DAMAGE" in
		missing) rm "$TARGET"; EXPECTED='missing runtime file: bird/bird-device-contract.tsv' ;;
		size) printf 'extra\n' >>"$TARGET"; EXPECTED='runtime size mismatch: bird/bird-device-contract.tsv expected=' ;;
		checksum) printf '%s\n' 'contract-fixturE' >"$TARGET"; EXPECTED='runtime checksum mismatch: bird/bird-device-contract.tsv' ;;
	esac
	: >"$TMP/mount.log"
	if run_runtime_verifier; then
		printf '%s runtime file unexpectedly passed verification\n' "$DAMAGE" >&2
		exit 1
	fi
	grep -Fq "Release verification failed: dev-current; $EXPECTED" "$TMP/runtime-failure.log"
	grep -Fqx "umount $TMP/mounted-data" "$TMP/mount.log"
	if grep -Fq 'mount --bind' "$TMP/mount.log"; then
		printf '%s runtime file was exposed through a release bind\n' "$DAMAGE" >&2
		exit 1
	fi
done

printf '%s\n' 'boot failure persistence tests passed'
