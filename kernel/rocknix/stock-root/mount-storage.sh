#!/bin/sh
# Called by the stock ROCKNIX initramfs after SYSTEM is mounted at /sysroot.
# Present its exact writable ext4 reference image at /storage, then expose the
# existing large exFAT library below it without changing either filesystem.
# Mounts only: bird-ready compares the settings on /storage behind the menu,
# and bird-storage-policy.sh repairs them when one differs. Nothing here reads
# the release's bird/ folder.

printf 'bird-init step=storage_image\n' >/dev/kmsg || :
STORAGE_IMAGE=/birddata/MUOS/runtime/ROCKNIX-STORAGE
mount_part "$STORAGE_IMAGE" /storage "loop,rw,noatime" ext4 || {
	error bird-storage-loop "Could not mount exact ROCKNIX storage image"
	return 1
}
# Ask for bird-ready's small files and the menu's shell beside the rest. A hint: nothing
# waits for it, it changes nothing, and a start without it is only slower (early-warm.c).
[ ! -x /usr/sbin/bird-warm ] || /usr/sbin/bird-warm /storage /birddata /sysroot /flash/bird &

printf 'bird-init step=storage_namespace\n' >/dev/kmsg || :
# Keep the owning p6 mount outside the loop filesystem that its image backs.
# Only a bind alias lives below /storage, so shutdown can unmount the aliases,
# then the loop, then p6 without a mount/backing-filesystem dependency cycle.
NAMESPACE_RECORD=/birddata/Bird/namespace-v1.tsv
NAMESPACE_REVISION=
NAMESPACE_STATE=
NAMESPACE_LINE_COUNT=0
if [ -r "$NAMESPACE_RECORD" ]; then
	# This file is sourced by the upstream BusyBox init. Use the same redirected
	# read loop already exercised above instead of borrowing any caller FD.
	while IFS= read -r NAMESPACE_LINE; do
		NAMESPACE_LINE_COUNT=$((NAMESPACE_LINE_COUNT + 1))
		case "$NAMESPACE_LINE_COUNT" in
			1) NAMESPACE_REVISION=$NAMESPACE_LINE ;;
			2) NAMESPACE_STATE=$NAMESPACE_LINE ;;
		esac
	done <"$NAMESPACE_RECORD"
fi
[ "$NAMESPACE_LINE_COUNT" -eq 2 ] &&
	[ "$NAMESPACE_REVISION" = 'revision	bird-canonical-namespace-v1' ] &&
	[ "$NAMESPACE_STATE" = 'state	committed' ] || {
	error bird-namespace "Canonical namespace transaction is absent or ambiguous"
	return 1
}
mkdir -p /run/bird-data /storage/bird-data /storage/roms /storage/media
mount --move /birddata /run/bird-data || {
	error bird-data-move "Could not move large Bird data volume to its final mount"
	return 1
}
mount --bind /run/bird-data /storage/bird-data || {
	error bird-data-bind "Could not publish the large Bird data volume"
	return 1
}
mount --bind /storage/bird-data/ROMS /storage/roms || {
	error bird-rom-bind "Could not publish the Bird ROM library"
	return 1
}
mount --bind /storage/bird-data/MEDIA /storage/media || {
	error bird-media-bind "Could not publish the Bird media library"
	return 1
}

printf 'bird-init step=storage_done\n' >/dev/kmsg || :
