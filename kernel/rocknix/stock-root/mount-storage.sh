#!/bin/sh
# Called by the stock ROCKNIX initramfs after SYSTEM is mounted at /sysroot.
# Present its exact writable ext4 reference image at /storage, then expose the
# existing large exFAT library below it without changing either filesystem.

printf 'bird-init step=storage_image\n' >/dev/kmsg || :
STORAGE_IMAGE=/birddata/MUOS/runtime/ROCKNIX-STORAGE
mount_part "$STORAGE_IMAGE" /storage "loop,rw,noatime" ext4 || {
	error bird-storage-loop "Could not mount exact ROCKNIX storage image"
	return 1
}

printf 'bird-init step=storage_policy\n' >/dev/kmsg || :
# The H700's retained policy is fake suspend: CPU0 keeps running Bird while the
# provider parks CPU1--CPU3. Establish that authority before final-root systemd
# can consume power/lid events. The late generic 009-sleepmode job has been
# observed rewriting this card back to unsupported real `mem` suspend after the
# H700 policy ran. The generic writers are suppressed below; common/009 becomes
# a fixed post-recovery verifier because retained common/001 may restore defaults.
SUSPEND_CONFIG=/storage/.config/system/configs/system.cfg
SUSPEND_SLEEP_CONFIG=/storage/.config/sleep.conf.d/sleep.conf
FIXED_SLEEP_CONFIG=/flash/bird/bird-sleep.conf
FIXED_SUSPEND_POLICY=/flash/bird/bird-suspend-policy.generated.sh
# This binary needs libm even for chmod. Before switch_root
# the loader still searches the smaller initramfs. Use the matching
# SYSTEM libraries for this child only, leaving PID 1's environment alone.
SYSTEM_BUSYBOX=/sysroot/usr/bin/busybox
system_busybox() {
	LD_LIBRARY_PATH=/sysroot/usr/lib "$SYSTEM_BUSYBOX" "$@"
}
RETROARCH_CONFIG_DIR=/storage/.config/retroarch
FIXED_RETROARCH_CONFIG_DIR=/sysroot/usr/config/retroarch
PARK_CORES_SETTING=
SUSPEND_MODE_SETTING=
FAKE_SUSPEND_SETTING=
TIMED_SHUTDOWN_SETTING=
PARK_CORES_COUNT=0
SUSPEND_MODE_COUNT=0
FAKE_SUSPEND_COUNT=0
TIMED_SHUTDOWN_COUNT=0
SUSPEND_CONFIG_REPAIR=0

# This generated fixed-device subset is verified by the release manifest and
# by the host build before it is copied to /flash. Keep the runtime shell free
# of a TSV parser while making the shipped policy derive from one authority.
[ -r "$FIXED_SUSPEND_POLICY" ] && . "$FIXED_SUSPEND_POLICY" || {
	error bird-suspend-policy "Generated fixed suspend policy is missing"
	return 1
}

if [ ! -r "$SUSPEND_CONFIG" ]; then
	error bird-suspend-policy "Fixed suspend configuration is missing"
	return 1
else
	while IFS= read -r CONFIG_LINE; do
		case "$CONFIG_LINE" in
			system.suspendmode=*)
				SUSPEND_MODE_COUNT=$((SUSPEND_MODE_COUNT + 1))
				SUSPEND_MODE_SETTING=${CONFIG_LINE#*=}
				;;
			system.suspend.enable=*)
				FAKE_SUSPEND_COUNT=$((FAKE_SUSPEND_COUNT + 1))
				FAKE_SUSPEND_SETTING=${CONFIG_LINE#*=}
				;;
			system.suspend.enable_timed_shutdown=*)
				TIMED_SHUTDOWN_COUNT=$((TIMED_SHUTDOWN_COUNT + 1))
				TIMED_SHUTDOWN_SETTING=${CONFIG_LINE#*=}
				;;
			system.suspend.park_cores=*)
				PARK_CORES_COUNT=$((PARK_CORES_COUNT + 1))
				PARK_CORES_SETTING=${CONFIG_LINE#*=}
				;;
		esac
	done <"$SUSPEND_CONFIG"
	[ "$SUSPEND_MODE_COUNT" -eq 1 ] &&
		[ "$SUSPEND_MODE_SETTING" = "$BIRD_SUSPEND_PROVIDER_MODE" ] ||
		SUSPEND_CONFIG_REPAIR=1
	[ "$FAKE_SUSPEND_COUNT" -eq 1 ] &&
		[ "$FAKE_SUSPEND_SETTING" = "$BIRD_SUSPEND_FAKE_ENABLED" ] ||
		SUSPEND_CONFIG_REPAIR=1
	[ "$TIMED_SHUTDOWN_COUNT" -eq 1 ] &&
		[ "$TIMED_SHUTDOWN_SETTING" = "$BIRD_SUSPEND_TIMED_SHUTDOWN_ENABLED" ] ||
		SUSPEND_CONFIG_REPAIR=1
	[ "$PARK_CORES_COUNT" -eq 1 ] &&
		[ "$PARK_CORES_SETTING" = "$BIRD_SUSPEND_CORE_PARKING_REQUIRED" ] ||
		SUSPEND_CONFIG_REPAIR=1
	if [ "$SUSPEND_CONFIG_REPAIR" -eq 1 ]; then
		SUSPEND_CONFIG_TEMP=$SUSPEND_CONFIG.bird-new
		system_busybox rm -f "$SUSPEND_CONFIG_TEMP"
		if system_busybox awk \
			-v mode="$BIRD_SUSPEND_PROVIDER_MODE" \
			-v fake="$BIRD_SUSPEND_FAKE_ENABLED" \
			-v timed="$BIRD_SUSPEND_TIMED_SHUTDOWN_ENABLED" \
			-v park="$BIRD_SUSPEND_CORE_PARKING_REQUIRED" '
			/^system\.suspendmode=/ { next }
			/^system\.suspend\.enable=/ { next }
			/^system\.suspend\.enable_timed_shutdown=/ { next }
			/^system\.suspend\.park_cores=/ { next }
			{ print }
			END {
				print "system.suspendmode=" mode
				print "system.suspend.enable=" fake
				print "system.suspend.enable_timed_shutdown=" timed
				print "system.suspend.park_cores=" park
			}' "$SUSPEND_CONFIG" >"$SUSPEND_CONFIG_TEMP" &&
			system_busybox chmod 0644 "$SUSPEND_CONFIG_TEMP" &&
			system_busybox mv -f "$SUSPEND_CONFIG_TEMP" "$SUSPEND_CONFIG"; then
			:
		else
			system_busybox rm -f "$SUSPEND_CONFIG_TEMP"
			return 1
		fi
	fi
fi

# A configured card should never need to load SYSTEM BusyBox or dirty the
# storage image for these two files. Repair with the original SYSTEM tools
# when the static comparison fails, including on the first boot.
ensure_policy() {
	/flash/bird/bird-policy-check "$1" "$2" && return 0
	[ ! -d "$2" ] || return 1
	system_busybox rm -f "$2.bird-new" || return 1
	system_busybox cp -f "$1" "$2.bird-new" &&
		system_busybox chmod 0644 "$2.bird-new" &&
		system_busybox mv -f "$2.bird-new" "$2" || {
			system_busybox rm -f "$2.bird-new"
			return 1
		}
}

[ -d "${SUSPEND_SLEEP_CONFIG%/*}" ] || \
	mkdir -p "${SUSPEND_SLEEP_CONFIG%/*}"
ensure_policy "$FIXED_SLEEP_CONFIG" "$SUSPEND_SLEEP_CONFIG" || return 1

# common/001-setup invokes a broad stock-config recovery when either of these
# application prerequisites is absent. Seed only the missing file now, after
# Bird is already usable but before systemd, so that recovery cannot overwrite
# Bird-owned system or sleep policy during the interactive session.
[ -d "$RETROARCH_CONFIG_DIR" ] || mkdir -p "$RETROARCH_CONFIG_DIR"
for RETROARCH_CONFIG in retroarch-core-options.cfg retroarch.cfg; do
	RETROARCH_SOURCE=$FIXED_RETROARCH_CONFIG_DIR/$RETROARCH_CONFIG
	RETROARCH_TARGET=$RETROARCH_CONFIG_DIR/$RETROARCH_CONFIG
	if [ ! -s "$RETROARCH_TARGET" ]; then
		RETROARCH_TEMP=$RETROARCH_TARGET.bird-new
		[ -s "$RETROARCH_SOURCE" ] || return 1
		system_busybox rm -f "$RETROARCH_TEMP" || return 1
		system_busybox cp -f "$RETROARCH_SOURCE" "$RETROARCH_TEMP" &&
			system_busybox chmod 0644 "$RETROARCH_TEMP" &&
			system_busybox mv -f "$RETROARCH_TEMP" "$RETROARCH_TARGET" || {
				system_busybox rm -f "$RETROARCH_TEMP"
				return 1
			}
	fi
done

# systemd merges every direct *.conf child in these persistent drop-in
# directories. Close the fixed-device policy boundary before PID 1 starts:
# keeping a second drop-in would let lexicographic ordering silently restore
# real suspend even though Bird's canonical file is correct. Logind is masked,
# so its old writable policy is inert and is not compared, copied or cleaned.
# Remove only competing sleep *.conf entries; README and other non-policy
# artifacts remain untouched. A directory or otherwise unremovable entry fails
# the boot transaction instead of allowing ambiguous policy.
for FIXED_POLICY in \
	"${SUSPEND_SLEEP_CONFIG%/*}:$SUSPEND_SLEEP_CONFIG"; do
	POLICY_DIRECTORY=${FIXED_POLICY%%:*}
	POLICY_TARGET=${FIXED_POLICY#*:}
	for POLICY_ENTRY in "$POLICY_DIRECTORY"/*.conf; do
		[ "$POLICY_ENTRY" = "$POLICY_TARGET" ] && continue
		if [ -e "$POLICY_ENTRY" ] || [ -L "$POLICY_ENTRY" ]; then
			system_busybox rm -f "$POLICY_ENTRY" || return 1
		fi
	done
done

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

printf 'bird-init step=storage_services\n' >/dev/kmsg || :
# The selected release is verified before /flash/bird is published and remains
# mounted for the complete final-root session. Immutable Bird executables and
# provider data run directly from that release. Keep only ROCKNIX's writable
# memory-manager policy in its established storage namespace.
ensure_policy /flash/bird/bird-swap.conf /storage/.config/swap.conf || return 1

# Verify the remaining mutable capability after the mode transaction.
[ -f /storage/.config/swap.conf ] && \
	[ -r /storage/.config/swap.conf ] || return 1

# The manifest-bound hermetic SYSTEM now contains the fourteen accepted fixed
# service/config replacements byte-for-byte. They preserve the existing
# storage, autostart, controls, power, shutdown, network, diagnostics, journal,
# UI and target contracts without creating fourteen pre-systemd bind mounts.
# Their release payload copies remain temporarily for manifest/source parity,
# but this early path no longer consumes them.

# Sixteen fixed-device masks are now immutable `/dev/null` symlinks in the
# manifest-bound hermetic SYSTEM. HDMI and Bluetooth-adjacent policy remains a
# reversible runtime decision until its separate product gate.
for UNIT in hdmi-hotplug.path video.service sixaxis@.service \
	systemd-rfkill.socket; do
	mount --bind /dev/null "/sysroot/usr/lib/systemd/system/$UNIT" || {
		error bird-deferred-hardware-mask "Could not mask $UNIT"
		return 1
	}
done

# Preserve the stock hwdb unit's dependencies and ordering. /run moves with
# switch_root, so this override only lives for the verified release's boot.
# Leave user units alone. Failed staging keeps the stock compiler in place.
HWDB_UNIT=systemd-hwdb-update.service
HWDB_USER=/storage/.config/system.d/$HWDB_UNIT
HWDB_DIR=/run/systemd/system/$HWDB_UNIT.d
IWD_USER=/storage/.config/system.d/iwd.service
IWD_DIR=/run/systemd/system/iwd.service.d
PREP_UNIT=bird-prepare-profiles.service
PREP_DIR=/run/systemd/system/rocknix-autostart.service.d
PANEL_DIR=/run/systemd/system/essway.service.d
PANEL_STOCK=1
if [ -e "$PANEL_DIR" ] || [ -e /run/systemd/system/essway.service ] ||
	[ -e /run/systemd/system/service.d ]; then
	PANEL_STOCK=0
fi
mkdir -p "$HWDB_DIR" "$IWD_DIR" "$PREP_DIR" "$PANEL_DIR" || :
# The fixed SYSTEM uses a separate ExecStartPre just to observe brightness.
# Fold it into the supervisor on stock cards. Never clear a user pre-start
# command. Publish both directives together or leave the original intact.
PANEL_USER=/storage/.config/system.d
if [ "$PANEL_STOCK" = 1 ] &&
	[ -r /flash/bird/first-frame-prep.sh ] && [ -x /flash/bird/supervisor.sh ] &&
	[ ! -e "$PANEL_USER/essway.service" ] && [ ! -L "$PANEL_USER/essway.service" ] &&
	[ ! -e "$PANEL_USER/essway.service.d" ] && [ ! -e "$PANEL_USER/service.d" ] &&
	[ ! -e /storage/bird-data/Bird/dev/serial-panel ]; then
	printf '%s\n' '[Service]' 'Environment=BIRD_INLINE_PANEL=1' 'ExecStartPre=' \
		>"$PANEL_DIR/bird.tmp" &&
		mv -f "$PANEL_DIR/bird.tmp" "$PANEL_DIR/10-bird.conf" || :
fi
# The vendor MMC rule restarts rocknix-automount for every unmounted
# filesystem, including the unused ROOTFS partition. That also stops
# essway during launcher handoff. The fixed service already verifies
# the bind mounts above. Shadow just this rule for the current boot.
AUTOMOUNT_USER=/storage/.config/system.d/rocknix-automount.service
AUTOMOUNT_RULE=/run/udev/rules.d/99-automount.rules
if [ ! -e "$AUTOMOUNT_USER" ] && [ ! -e "$AUTOMOUNT_USER.d" ] &&
	[ ! -e /storage/.config/udev.rules.d/99-automount.rules ] &&
	[ ! -e "$AUTOMOUNT_RULE" ] && [ ! -L "$AUTOMOUNT_RULE" ]; then
	mkdir -p /run/udev/rules.d &&
		printf '# birdOS uses fixed-storage.sh\n' >"$AUTOMOUNT_RULE" || :
fi
# Start the independent profile writers at basic.target, alongside D-Bus.
# systemd joins them before the original graphical job sources /etc/profile.
# Only a complete run can skip synchronous setup. Keep user units untouched.
if [ -f /storage/.configured ] && [ -x /flash/bird/bird-autostart ] &&
	[ ! -e /storage/bird-data/Bird/dev/serial-autostart ] &&
	[ ! -e /storage/.config/system.d/rocknix-autostart.service ] &&
	[ ! -e /storage/.config/system.d/rocknix-autostart.service.d ] &&
	[ ! -e "/storage/.config/system.d/$PREP_UNIT" ] &&
	[ ! -e "/storage/.config/system.d/$PREP_UNIT.d" ]; then
	printf '%s\n' '[Unit]' 'Description=Prepare Bird application profiles' \
		'After=userconfig.service powerstate.service' 'Before=rocknix-autostart.service' \
		'[Service]' 'Type=oneshot' 'RemainAfterExit=yes' 'Environment=HOME=/storage' \
		'PrivateMounts=yes' 'BindPaths=/dev/null:/dev/console' \
		'ExecStart=/flash/bird/bird-autostart --prepare' \
		>"/run/systemd/system/$PREP_UNIT" &&
		printf '%s\n' '[Unit]' "Wants=$PREP_UNIT" \
			>"$PREP_DIR/10-bird.conf" || :
fi
# The codec's first playback setup can block for the driver's speaker
# power-up delay. Open the fixed PCM with empty input alongside local
# services. Release it before WirePlumber probes the card. RemainAfterExit
# prevents a later session-manager restart from reopening the device.
# Do not set a route, volume or ready marker here. Stock setup still owns
# all three and can run unchanged if the optional open fails.
CODEC_UNIT=bird-codec.service
CODEC_DIR=/run/systemd/system/wireplumber.service.d
CODEC_USER=/storage/.config/system.d
if [ -f /storage/.configured ] && [ -x /sysroot/usr/bin/aplay ] &&
	[ ! -e /storage/bird-data/Bird/dev/serial-audio ] &&
	[ ! -e "$CODEC_USER/$CODEC_UNIT" ] && [ ! -e "$CODEC_USER/$CODEC_UNIT.d" ] &&
	[ ! -e "$CODEC_USER/wireplumber.service" ] && [ ! -e "$CODEC_USER/wireplumber.service.d" ]; then
	# Initramfs already mounted the system, storage and device files.
	# If the playback node has appeared, aplay needs no other local mounts.
	# Keep the original ordering for a codec that is still probing.
	CODEC_AFTER=After=local-fs.target
	if [ -c /dev/snd/pcmC0D0p ]; then CODEC_AFTER=; fi
	mkdir -p "$CODEC_DIR" &&
		printf '%s\n' '[Unit]' 'Description=Prepare the RG34XX-SP codec behind the menu' \
			'DefaultDependencies=no' "$CODEC_AFTER" \
			'Before=wireplumber.service shutdown.target' 'Conflicts=shutdown.target' \
			'ConditionPathExists=/dev/snd/pcmC0D0p' \
			'[Service]' 'Type=oneshot' \
			'ExecStart=-/usr/bin/aplay -N -q -D hw:Codec,0 -t raw -c 2 -f S16_LE -r 48000 -B 20000 -F 5000 /dev/null' \
			'RemainAfterExit=yes' 'TimeoutStartSec=2s' \
			>"/run/systemd/system/$CODEC_UNIT" &&
		printf '%s\n' '[Unit]' "Wants=$CODEC_UNIT" >"$CODEC_DIR/10-bird-codec.conf" || :
fi
# The pinned SYSTEM gives IWD 1 s. Measured normal shutdown took 1.02 s,
# leaving a failed unit after returning from PortMaster. Set only the limit
# before systemd starts. No radio activation or daemon reload is needed.
if [ ! -e "$IWD_USER" ] && [ ! -e "$IWD_USER.d" ]; then
	printf '%s\n' '[Service]' 'TimeoutStopSec=2s' >"$IWD_DIR/10-bird.conf" || :
fi
if [ -x /flash/bird/bird-hwdb.sh ] && [ ! -e "$HWDB_USER" ] &&
	[ ! -e "$HWDB_USER.d" ]; then
	# switch_root discards /opt. Carry just the verified overlay's tiny
	# AF_ALG worker through /run on potential hits. Never stage from DATA.
	if [ -f /storage/.cache/bird-hwdb.sha256 ] && [ -x /opt/bird/bird-sha256 ]; then
		/usr/bin/busybox cp /opt/bird/bird-sha256 /run/bird/hwdb-sha256.tmp &&
			mv -f /run/bird/hwdb-sha256.tmp /run/bird/hwdb-sha256 || :
	fi
	printf '%s\n' '[Service]' 'ExecStart=' \
		"ExecStart=/flash/bird/bird-hwdb.sh update /flash/bird-releases/$BIRD_RELEASE/deploy-manifest.tsv" \
		>"$HWDB_DIR/bird.tmp" &&
		mv -f "$HWDB_DIR/bird.tmp" "$HWDB_DIR/10-bird.conf" || :
fi
printf 'bird-init step=storage_done\n' >/dev/kmsg || :
