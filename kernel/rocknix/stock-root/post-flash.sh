#!/bin/sh
# Keep ROCKNIX's initramfs contract. The small BIRD partition supplies this
# hook so the selected release's deterministic SYSTEM and writable storage
# image can live on the existing large data partition.

BIRD_HOST_TEST_MODE=${BIRD_HOST_TEST_MODE:-0}
case "$BIRD_HOST_TEST_MODE" in
	0)
		BIRD_FLASH_ROOT=/flash
		BIRD_DATA_DEVICE=/dev/mmcblk0p6
		BIRD_DATA_MOUNT=/birddata
		BIRD_STORAGE_REL=MUOS/runtime/ROCKNIX-STORAGE
		;;
	1)
		BIRD_FLASH_ROOT=${BIRD_FLASH_ROOT:-/flash}
		BIRD_DATA_DEVICE=${BIRD_DATA_DEVICE:-/dev/mmcblk0p6}
		BIRD_DATA_MOUNT=${BIRD_DATA_MOUNT:-/birddata}
		BIRD_STORAGE_REL=${BIRD_STORAGE_REL:-MUOS/runtime/ROCKNIX-STORAGE}
		case "$BIRD_FLASH_ROOT:$BIRD_DATA_MOUNT" in
			/var/folders/*:/var/folders/*|/private/tmp/*:/private/tmp/*|/tmp/*:/tmp/*) ;;
			*) printf '%s\n' 'unsafe Bird post-flash test paths' >&2; return 1 ;;
		esac
		case "$BIRD_DATA_DEVICE" in /dev/bird-test) ;; *) return 1 ;; esac
		;;
	*)
		printf '%s\n' 'invalid Bird host-test mode' >&2
		return 1
		;;
esac
[ -n "${BIRD_LOADER_SELECTED:-}" ] || return 1
BIRD_RELEASE=$BIRD_LOADER_SELECTED
BIRD_SYSTEM_RELEASE=$BIRD_RELEASE
if [ "$BIRD_HOST_TEST_MODE" = 1 ]; then
	BIRD_SYSTEM_REL=${BIRD_SYSTEM_REL:-Bird/runtime/$BIRD_SYSTEM_RELEASE/ROCKNIX-SYSTEM}
else
	BIRD_SYSTEM_REL=Bird/runtime/$BIRD_SYSTEM_RELEASE/ROCKNIX-SYSTEM
fi
BIRD_RELEASES_ROOT=$BIRD_FLASH_ROOT/bird-releases
BIRD_DATA_MOUNTED=0
BIRD_RUNTIME_BIND_MOUNTED=0
# bird.sqfs of a release that has its bird/ files in one (docs/BIRD_PACK.md).
RUNTIME_PACK=-
BIRD_STORAGE_BIND_MOUNTED=0
BIRD_SYSTEM_BIND_MOUNTED=0

sha256_file() {
	# The release loader owns the pinned initramfs BusyBox contract. Reuse its
	# implementation so the hook cannot drift to a second, host-only verifier.
	bird_loader_sha256 "$@"
}

bytes_file() {
	bird_loader_bytes "$@"
}

stop_boot() {
	FAILURE_TAG=$1
	FAILURE_MESSAGE=$2
	# Flush and unwind any mounts established before the failure, then persist
	# the reason on BIRD. Never select or boot a different release.
	BIRD_FAILURE_CLEAN=1
	sync || BIRD_FAILURE_CLEAN=0
	if [ "$BIRD_SYSTEM_BIND_MOUNTED" -eq 1 ]; then
		if umount "$BIRD_FLASH_ROOT/SYSTEM" 2>/dev/null; then
			BIRD_SYSTEM_BIND_MOUNTED=0
		else
			BIRD_FAILURE_CLEAN=0
		fi
	fi
	if [ "$BIRD_STORAGE_BIND_MOUNTED" -eq 1 ]; then
		if umount "$BIRD_FLASH_ROOT/mount-storage.sh" 2>/dev/null; then
			BIRD_STORAGE_BIND_MOUNTED=0
		else
			BIRD_FAILURE_CLEAN=0
		fi
	fi
	if [ "$BIRD_RUNTIME_BIND_MOUNTED" -eq 1 ]; then
		# The menu's background lies over its place in the pack.
		[ "$RUNTIME_PACK" = - ] || umount "$BIRD_FLASH_ROOT/bird/launcher-base.xrgb" 2>/dev/null || :
		if umount "$BIRD_FLASH_ROOT/bird" 2>/dev/null; then
			BIRD_RUNTIME_BIND_MOUNTED=0
		else
			BIRD_FAILURE_CLEAN=0
		fi
	fi
	if [ "$BIRD_DATA_MOUNTED" -eq 1 ]; then
		# bird-tables may still be reading there, for some hundredths of a second.
		if umount "$BIRD_DATA_MOUNT" 2>/dev/null ||
			{ usleep 200000 2>/dev/null && umount "$BIRD_DATA_MOUNT" 2>/dev/null; }; then
			BIRD_DATA_MOUNTED=0
		else
			BIRD_FAILURE_CLEAN=0
		fi
	fi
	sync || BIRD_FAILURE_CLEAN=0
	if [ "$BIRD_FAILURE_CLEAN" -ne 1 ]; then
		{ printf 'bird post-flash: %s: failure cleanup failed\n' \
			"$FAILURE_TAG" >/dev/kmsg; } 2>/dev/null || :
		FAILURE_MESSAGE="$FAILURE_MESSAGE; mount cleanup incomplete"
	fi
	bird_loader_fail "$FAILURE_TAG: $FAILURE_MESSAGE"
	return 1
}

# Keep the outer init step intact for comparisons with older releases.
bird_release_step() {
	if [ "$BIRD_HOST_TEST_MODE" = 0 ]; then
		printf 'bird-init release=%s\n' "$1" >/dev/kmsg || :
	fi
}

split_runtime_batch() {
	# The schema pass excludes pipes and glob characters from all three
	# lists, and a size or "-" follows them. Split once in ash instead of
	# pattern matching across ~10 KiB.
	# Keep IFS and positional parameters local to this call from PID 1.
	local IFS='|'
	set -- $RUNTIME_BATCH
	[ "$#" -eq 4 ] && [ -n "$1" ] && [ -n "$2" ] && [ -n "$3" ] && [ -n "$4" ] || return 1
	RUNTIME_FILES=$1
	RUNTIME_SIZES=$2
	RUNTIME_HASHES=$3
	RUNTIME_PICTURE=$4
}

verify_release_runtime() {
	BIRD_VERIFY_FAILURE='manifest or required release structure invalid'
	RELEASE_ROOT=$BIRD_RELEASES_ROOT/$BIRD_RELEASE
	RELEASE_MANIFEST=$RELEASE_ROOT/deploy-manifest.tsv
	RUNTIME_PACK=-
	# The loader checked .complete, the manifest digest and the hook before
	# sourcing us. /flash stays read-only through the binds. Require the same
	# release and hook record, then hash only the remaining runtime files.
	[ "${BIRD_LOADER_MANIFEST:-}" = "$RELEASE_MANIFEST" ] &&
	[ "${BIRD_LOADER_HOOK:-}" = "$RELEASE_ROOT/post-flash.sh" ] &&
	[ -f "$RELEASE_ROOT/mount-storage.sh" ] || return 1
	if [ -f "$RELEASE_ROOT/bird.sqfs" ]; then
		RUNTIME_PACK=$RELEASE_ROOT/bird.sqfs
	else
		[ -d "$RELEASE_ROOT/bird" ] || return 1
	fi

	# Build all three ordered lists during the schema pass. No temporary
	# inventory or additional awk processes on the successful path.
	# The same checks in one native process. Any other result leaves them
	# to the shell below, which also names the failure.
	# The menu's background is half of the bytes and nothing runs from it.
	# Only its size is checked here, its digest once applications are ready
	# (bird-ready picture).
	if [ -x "${BIRD_LOADER_VERIFY:-}" ] &&
		"$BIRD_LOADER_VERIFY" runtime "$RELEASE_ROOT" "$BIRD_RELEASE" \
			"$BIRD_LOADER_HOOK_ACTUAL_BYTES" "$BIRD_LOADER_HOOK_ACTUAL_SHA" \
			"$BIRD_FLASH_ROOT/bird" 2>/dev/null; then
		# It has mounted the pack as well.
		[ "$RUNTIME_PACK" = - ] || BIRD_RUNTIME_BIND_MOUNTED=1
		return 0
	fi

	RUNTIME_BATCH=$(awk -F '\t' -v expected="$BIRD_RELEASE" -v root="$RELEASE_ROOT" \
		-v pack="$RUNTIME_PACK" -v hook_bytes="$BIRD_LOADER_HOOK_ACTUAL_BYTES" -v hook_sha="$BIRD_LOADER_HOOK_ACTUAL_SHA" '
		BEGIN {
			required_input["KERNEL"] = 1
			required_input["dtb.img"] = 1
			required_input["ROCKNIX-SYSTEM"] = 1
			required_input["ROCKNIX-STORAGE"] = 1
			required_input["usr/bin/autostart"] = 1
			required_input["initramfs/init"] = 1
			required_input["rocknix-singleadc-joypad.ko"] = 1
			required_input["initramfs/busybox"] = 1
			required_input["PortMaster.zip"] = 1
			required_input["PortMaster/pugwash"] = 1
			required_input["PortMaster/PortMaster.sh"] = 1
			required_input["PortMaster/mod_ROCKNIX.txt"] = 1
			required_input["PortMaster/funcs.txt"] = 1
			required_input["PortMaster/harbourmaster"] = 1
			optional_input["source-kernel-parity.tsv"] = 1
			optional_input["source-kernel-builtin-input.tsv"] = 1
			optional_input["source-kernel-single-gpio-read.tsv"] = 1
			optional_input["source-kernel-single-input-sync.tsv"] = 1
			optional_input["source-kernel-changed-input-sync.tsv"] = 1
			optional_input["source-kernel-fixed-gpio-fastpath.tsv"] = 1
			optional_input["source-kernel-irq-buttons.tsv"] = 1
			optional_input["source-kernel-irq-buttons-lz4.tsv"] = 1
			optional_input["source-kernel-irq-buttons-no-raid6-benchmark-lz4.tsv"] = 1
			optional_input["source-kernel-irq-buttons-no-raid6-deferred-wifi-lz4.tsv"] = 1
			optional_input["source-kernel-fixed-xor-lz4.tsv"] = 1
			optional_input["source-kernel-trim1-lz4.tsv"] = 1
		}
		$1 == "schema" {
			if (NF != 2 || $2 != "bird-deploy-v1" || schema++) exit 1
			next
		}
		$1 == "release" {
			if (NF != 2 || $2 != expected || release++) exit 1
			next
		}
		$1 == "target-mode-policy" {
			if (NF != 2 || $2 != "fat-capability" || policy++) exit 1
			next
		}
		$1 == "source-commit" { if (NF != 3 || source++) exit 1; next }
		$1 == "artifact" {
			if (NF != 4 || ($2 != "device-contract" && $2 != "catalog") ||
			    $3 !~ /^[A-Za-z0-9._\/-]+$/ || $3 ~ /(^|\/)\.\.?($|\/)/ ||
			    length($4) != 64 || $4 ~ /[^0-9a-f]/) exit 1
			artifacts++
			if ($2 == "device-contract") {
				if (device_contract++) exit 1
				device_contract_path = $3
				device_contract_digest = $4
			} else {
				if (catalog++) exit 1
				catalog_path = $3
			}
			next
		}
		$1 == "input" {
			if (NF != 6 || $2 !~ /^[A-Za-z0-9._\/-]+$/ ||
			    $2 ~ /(^|\/)\.\.?($|\/)/ ||
			    $3 !~ /^[0-7][0-7][0-7]$/ || $4 !~ /^[0-9]+$/ ||
			    length($5) != 64 || $5 ~ /[^0-9a-f]/ || $6 == "") exit 1
			if (!($2 in required_input) && !($2 in optional_input))
				exit 1
			if (input_seen[$2]++) exit 1
			if ($2 in optional_input) optional_inputs++
			inputs++
			next
		}
		$1 == "dir" {
			if (NF != 3 || $2 !~ /^[A-Za-z0-9._\/-]+$/ ||
			    $2 ~ /(^|\/)\.\.?($|\/)/ ||
			    $3 !~ /^[0-7][0-7][0-7]$/) exit 1
			dirs++
			next
		}
		$1 == "file" || $1 == "packed" {
			if (NF != 5 || $2 !~ /^[A-Za-z0-9._\/-]+$/ ||
			    $2 ~ /(^|\/)\.\.?($|\/)/ || $3 !~ /^[0-7][0-7][0-7]$/ ||
			    $4 !~ /^[0-9]+$/ || length($5) != 64 || $5 ~ /[^0-9a-f]/)
				exit 1
			files++
			if ($2 == "bird/bird-device-contract.tsv") {
				if (device_contract_file++) exit 1
				device_contract_file_digest = $5
			}
			if (seen_file[$2]++) exit 1
			if ($1 == "packed") {
				# A file inside bird.sqfs. The digest of the pack stands for it.
				if (index($2, "bird/") != 1 || length($2) < 6 ||
				    $2 == "bird/launcher-base.xrgb") exit 1
				packed++
			} else if ($2 == "launcher-base.xrgb") {
				beside = $4
			} else if ($2 == "post-flash.sh") {
				if (("b" $4) != ("b" hook_bytes) || ("h" $5) != ("h" hook_sha)) exit 1
				hook++
			} else if ($2 == "bird/launcher-base.xrgb") {
				picture = $4
			} else if ($2 == "mount-storage.sh" || $2 == "bird.sqfs" || index($2, "bird/") == 1) {
				print root "/" $2
				sizes = sizes sep $4
				hashes = hashes sep $5
				sep = "\n"
				runtime++
				if ($2 == "mount-storage.sh") storage_hook++
				if ($2 == "bird.sqfs") pack_file++
				if (index($2, "bird/") == 1) bird++
			}
			next
		}
		{ exit 1 }
		END {
			for (input_name in required_input)
				if (input_seen[input_name] != 1) exit 1
			if (schema != 1 || release != 1 || policy != 1 || source != 1 ||
			    artifacts != 2 || device_contract != 1 || catalog != 1 ||
			    device_contract_path != "bird/bird-device-contract.tsv" ||
			    catalog_path != "launcher/catalog.generated.h" ||
			    device_contract_file != 1 ||
			    device_contract_digest != device_contract_file_digest ||
			    inputs != 14 + optional_inputs || optional_inputs > 1 ||
			    files < 1 || runtime < 1 || hook != 1 ||
			    storage_hook != 1) exit 1
			# One form or the other: a folder, or the pack with the background beside it.
			if ((pack != "-") != (pack_file == 1)) exit 1
			if (pack_file) {
				if (packed < 1 || beside == "" || bird || picture != "") exit 1
				picture = beside
			} else if (packed || beside != "" || bird < 1) exit 1
			printf "|%s|%s|%s\n", sizes, hashes, (picture == "" ? "-" : picture)
		}
	' "$RELEASE_MANIFEST") || return 1

	# Paths and digests cannot contain pipes, whitespace or glob characters.
	# Compare the complete ordered lists, including their line counts.
	split_runtime_batch || return 1
	bird_release_step sizes
	if [ "$RUNTIME_PICTURE" != - ]; then
		PICTURE=bird/launcher-base.xrgb
		[ "$RUNTIME_PACK" = - ] || PICTURE=launcher-base.xrgb
		BIRD_VERIFY_FAILURE="runtime size mismatch: $PICTURE"
		[ -f "$RELEASE_ROOT/$PICTURE" ] &&
		[ "$(bytes_file "$RELEASE_ROOT/$PICTURE" 2>/dev/null)" = "$RUNTIME_PICTURE" ] || return 1
	fi
	if ACTUAL_BYTES=$(bytes_file $RUNTIME_FILES 2>/dev/null) &&
		[ "$ACTUAL_BYTES" = "$RUNTIME_SIZES" ]; then
		bird_release_step hashes
		if ACTUAL_SHA=$(sha256_file $RUNTIME_FILES 2>/dev/null) &&
			[ "$ACTUAL_SHA" = "$RUNTIME_HASHES" ]; then
			return 0
		fi
	fi

	# A failed batch always stops boot. Re-read only for a precise diagnostic.
	BIRD_VERIFY_FAILURE='runtime batch verification failed'
	TAB=$(printf '\t')
	while IFS="$TAB" read -r KIND RELATIVE MODE BYTES HASH; do
		case "$KIND:$RELATIVE" in
			file:bird/launcher-base.xrgb) continue ;;
			file:mount-storage.sh|file:bird.sqfs|file:bird/*) ;;
			*) continue ;;
		esac
		TARGET=$RELEASE_ROOT/$RELATIVE
		[ -f "$TARGET" ] || {
			BIRD_VERIFY_FAILURE="missing runtime file: $RELATIVE"
			return 1
		}
		ACTUAL_BYTES=$(bytes_file "$TARGET" 2>/dev/null || printf invalid)
		[ "$ACTUAL_BYTES" = "$BYTES" ] || {
			BIRD_VERIFY_FAILURE="runtime size mismatch: $RELATIVE expected=$BYTES actual=$ACTUAL_BYTES"
			return 1
		}
		[ "$(sha256_file "$TARGET")" = "$HASH" ] || {
			BIRD_VERIFY_FAILURE="runtime checksum mismatch: $RELATIVE"
			return 1
		}
	done <"$RELEASE_MANIFEST"
	return 1
}

# The immutable release loader has already selected and verified this hook.
# Empty or malformed selection is never valid here.
case "$BIRD_RELEASE" in
	''|*[!A-Za-z0-9._-]*|.*|*..*)
	stop_boot bird-release "Invalid release selector: $BIRD_RELEASE"
	return 1
	;;
esac

bird_release_step mount_setup
mkdir -p "$BIRD_DATA_MOUNT" || {
	stop_boot bird-data "Could not create $BIRD_DATA_MOUNT"
	return 1
}
SYSTEM_SOURCE=$BIRD_DATA_MOUNT/$BIRD_SYSTEM_REL
STORAGE_SOURCE=$BIRD_DATA_MOUNT/$BIRD_STORAGE_REL
mount_data_images() {
	# ExFAT has no stored Unix mode bits. Keep PortMaster payloads executable.
	mount -t exfat -o rw,exec,noatime,fmask=0022,dmask=0022 \
		"$BIRD_DATA_DEVICE" "$BIRD_DATA_MOUNT" || return 1
	[ -f "$SYSTEM_SOURCE" ] || return 2
	# Ask for the part of SYSTEM's folder lists that a start reads. A hint: it waits
	# for nothing, keeps nothing open, and no start needs it (early_tables in early.sh).
	[ ! -x /usr/sbin/bird-tables ] || /usr/sbin/bird-tables "$SYSTEM_SOURCE" "$STORAGE_SOURCE" || :
	[ -f "$STORAGE_SOURCE" ] || return 3
}

# The verifier reads only the selected, read-only FAT release. The mount
# worker shares our namespace. Join it even on verification failure so
# cleanup can never race the mount and no bind can precede either check.
mount_data_images &
BIRD_MOUNT_PID=$!
bird_release_step inventory
BIRD_VERIFIED=0
verify_release_runtime && BIRD_VERIFIED=1
bird_release_step wait_images
BIRD_MOUNT_STATUS=0
wait "$BIRD_MOUNT_PID" || BIRD_MOUNT_STATUS=$?
if [ "$BIRD_MOUNT_STATUS" = 1 ]; then
	stop_boot bird-data "Could not mount $BIRD_DATA_DEVICE"
	return 1
fi
# On an interrupted worker conservatively unwind a possible mount.
BIRD_DATA_MOUNTED=1
case "$BIRD_MOUNT_STATUS" in
	0) ;;
	2) stop_boot bird-system "Missing $SYSTEM_SOURCE"; return 1 ;;
	3) stop_boot bird-storage "Missing $STORAGE_SOURCE"; return 1 ;;
	*) stop_boot bird-data "Image lookup failed: $BIRD_MOUNT_STATUS"; return 1 ;;
esac
[ "$BIRD_VERIFIED" = 1 ] || {
	stop_boot bird-release "Release verification failed: $BIRD_RELEASE; $BIRD_VERIFY_FAILURE"
	return 1
}
bird_release_step bind
[ "$BIRD_RUNTIME_BIND_MOUNTED" = 1 ] || [ -d "$BIRD_FLASH_ROOT/bird" ] &&
[ -f "$BIRD_FLASH_ROOT/mount-storage.sh" ] || {
	stop_boot bird-release 'Release bind targets are missing'
	return 1
}
if [ "$BIRD_RUNTIME_BIND_MOUNTED" = 0 ]; then
	if [ "$RUNTIME_PACK" = - ]; then
		mount --bind "$RELEASE_ROOT/bird" "$BIRD_FLASH_ROOT/bird"
	else
		# BIRD is read-only here, so the loop device is too.
		mount -t squashfs -o ro,loop,nosuid,nodev,noatime "$RUNTIME_PACK" "$BIRD_FLASH_ROOT/bird" &&
		{
			mount --bind "$RELEASE_ROOT/launcher-base.xrgb" "$BIRD_FLASH_ROOT/bird/launcher-base.xrgb" ||
			{ umount "$BIRD_FLASH_ROOT/bird"; false; }
		}
	fi || {
		stop_boot bird-release "Could not mount release runtime: $BIRD_RELEASE"
		return 1
	}
	BIRD_RUNTIME_BIND_MOUNTED=1
fi
mount --bind "$RELEASE_ROOT/mount-storage.sh" \
	"$BIRD_FLASH_ROOT/mount-storage.sh" || {
	stop_boot bird-release \
		"Could not bind release storage hook: $BIRD_RELEASE"
	return 1
}
BIRD_STORAGE_BIND_MOUNTED=1

# /flash/SYSTEM is an empty mount target on the small FAT partition. Bind the
# exact immutable image over it so the unmodified ROCKNIX mount_sysroot path is
# used without copying or repacking SYSTEM.
mount --bind "$SYSTEM_SOURCE" "$BIRD_FLASH_ROOT/SYSTEM" || {
	stop_boot bird-system-bind 'Could not bind exact ROCKNIX SYSTEM'
	return 1
}
BIRD_SYSTEM_BIND_MOUNTED=1

# Menu clicks before there is a sound service (docs/MENU.md, The first press).
# The file is there only while clicks are on; off, this test is all. Run from a
# copy, so that nothing on BIRD stays open, and waited for by nobody. Its pid
# is written here, before the copy can finish: the sound service must know the
# codec is spoken for however late the program starts. exec keeps the number.
[ ! -f "$BIRD_DATA_MOUNT/Bird/state/click-level" ] || (
	(cp "$BIRD_FLASH_ROOT/bird/bird-click" /run/bird-click &&
		exec /run/bird-click "$BIRD_DATA_MOUNT/Bird/state"
	rm -f /run/bird-click.pid) </dev/null >/dev/null 2>&1 &
	echo $! >/run/bird-click.pid
)

export BIRD_DATA_MOUNT BIRD_STORAGE_REL BIRD_RELEASE
