#!/bin/sh
# Run Bird beside the unchanged ROCKNIX initramfs and leave that exact process
# alive across switch_root. Its retained mount descriptors follow /dev, /sys,
# /run and storage; the systemd supervisor adopts its existing PID.

# Only PID 1 sources this file inside bird_start.
if [ "${1:-}" = init-start ]; then
	local BUSYBOX RUN PID_FILE LOG LAUNCHER BACKLIGHT
	local STORAGE_MARKER STORAGE_SIGNAL STORAGE_FIFO WATCHDOG_DISARM
	local BIRD_FRESH_FIFO="${BIRD_FRESH_FIFO:-}"
	local WATCHDOG_PID_FILE WATCHDOG_SECONDS BOOT_FAILED NOTICE NOTICE_SECONDS SYSRQ
fi

BUSYBOX=/usr/bin/busybox
RUN=/run/bird
PID_FILE=$RUN/initramfs-launcher.pid
LOG=$RUN/initramfs-launcher.log
LAUNCHER=/opt/bird/bird-launcher
BACKLIGHT=/sys/class/backlight/backlight
STORAGE_MARKER=$RUN/bird-storage-anchor-ready
STORAGE_SIGNAL=$RUN/bird-storage-ready
WATCHDOG_DISARM=$RUN/boot-watchdog-disarmed
WATCHDOG_PID_FILE=$RUN/boot-watchdog.pid
WATCHDOG_SECONDS=30
BOOT_FAILED=$RUN/boot-failed
NOTICE='/opt/bird/bird-card-keys --failed'
NOTICE_SECONDS=15
SYSRQ=/proc/sysrq-trigger

case "${1:-}" in
	start|init-start)
		# Only the first dispatch from init can inherit the fresh mount.
		# Standalone or repeated starts still clean up stale readiness.
		if [ "${BIRD_FRESH_FIFO:-}" = yes ] && [ -p "$STORAGE_SIGNAL" ]; then
			unset BIRD_FRESH_FIFO
			STORAGE_FIFO=ready
		else
			if [ -d "$RUN" ]; then
				$BUSYBOX rm -f "$STORAGE_MARKER" "$STORAGE_SIGNAL" \
					"$WATCHDOG_DISARM" "$WATCHDOG_PID_FILE"
			else
				$BUSYBOX mkdir -p "$RUN"
			fi
			if $BUSYBOX mknod -m 0600 "$STORAGE_SIGNAL" p; then
				STORAGE_FIFO=ready
			else
				STORAGE_FIFO=failed
			fi
		fi
		{
			if [ "$STORAGE_FIFO" != ready ]; then
				printf '%s\n' 'early_storage_fifo=failed'
			fi
			# The pad and the backlight are kernel built-ins of the one device,
			# probed before init runs. Linux takes over U-Boot's PWM blanked at
			# an unrelated level, so store ten percent of 2499 before
			# unblanking. Cold boot stays there and needs no second write.
			printf '%s\n' 250 >"$BACKLIGHT/brightness"
			printf '%s\n' 0 >"$BACKLIGHT/bl_power"
			# LED state is diagnostic-only. Inspect it only on later storage or
			# ownership failure, never between display preparation and launcher
			# dispatch.
		} >"$LOG" 2>&1
		# Why before: storage-failed waited for the launcher to exit, but a
		# pre-storage action can remain pending inside that launcher forever.
		# Why change: arm one initramfs-owned deadline before Bird. It is outside
		# launcher and systemd ownership and is disarmed only by the verified
		# storage-anchor acknowledgement below, once prepare_sysroot is done.
		/bird-early.sh watchdog >/dev/null 2>&1 &
		printf '%s\n' "$!" >"$WATCHDOG_PID_FILE"
		"$LAUNCHER" >>"$LOG" 2>&1 &
		printf '%s\n' "$!" >"$PID_FILE"
		if [ "$1" = init-start ]; then return; fi
		exit
		;;
esac

# Keep the launch case separate so ash can dispatch Bird before parsing
# diagnostics, watchdog capture and root handoff.
log_leds() {
	STAGE=$1
	for NAME in green:power red:status; do
		LED=/sys/class/leds/$NAME
		printf 'early_led stage=%s name=%s brightness=' "$STAGE" "$NAME"
		if [ -r "$LED/brightness" ]; then
			$BUSYBOX cat "$LED/brightness"
		else
			printf '%s\n' missing
		fi
	done
}

case "${1:-}" in
	watchdog)
		IFS= read -r WATCHDOG_BOOT_ID 2>/dev/null </proc/sys/kernel/random/boot_id ||
			WATCHDOG_BOOT_ID=unknown
		case "$WATCHDOG_BOOT_ID" in
			*[!0-9a-f-]*|'') WATCHDOG_BOOT_ID=unknown ;;
		esac
		WATCHDOG_NAME=boot-watchdog-$WATCHDOG_BOOT_ID.log
		WATCHDOG_TMP=$RUN/$WATCHDOG_NAME
		{
			printf '%s\n' 'schema=bird-early-storage-watchdog-v1'
			printf 'boot_id=%s\n' "$WATCHDOG_BOOT_ID"
			printf 'deadline_s=%s\n' "$WATCHDOG_SECONDS"
		} >"$WATCHDOG_TMP"

		watchdog_capture() {
			printf '%s\n' 'section=kernel'
			$BUSYBOX dmesg || :
			printf '%s\n' 'section=uptime'
			$BUSYBOX cat /proc/uptime || :
			printf '%s\n' 'section=cmdline'
			$BUSYBOX cat /proc/cmdline || :
			printf '%s\n' 'section=mounts'
			$BUSYBOX cat /proc/mounts || :
			printf '%s\n' 'section=partitions'
			$BUSYBOX cat /proc/partitions || :
			printf '%s\n' 'section=modules'
			$BUSYBOX cat /proc/modules || :
			printf '%s\n' 'section=readiness'
			for WATCHDOG_ITEM in "$RUN"/*; do
				[ -e "$WATCHDOG_ITEM" ] || continue
				[ "$WATCHDOG_ITEM" != "$WATCHDOG_TMP" ] || continue
				if [ -f "$WATCHDOG_ITEM" ] && [ -r "$WATCHDOG_ITEM" ]; then
					printf 'file=%s value=' "$WATCHDOG_ITEM"
					$BUSYBOX dd if="$WATCHDOG_ITEM" bs=256 count=1 2>/dev/null || :
					printf '\n'
				elif [ -p "$WATCHDOG_ITEM" ]; then
					printf 'fifo=%s\n' "$WATCHDOG_ITEM"
				else
					printf 'node=%s\n' "$WATCHDOG_ITEM"
				fi
			done
			printf '%s\n' 'section=processes'
			for WATCHDOG_COMM in /proc/[0-9]*/comm; do
				[ -r "$WATCHDOG_COMM" ] || continue
				WATCHDOG_PROCESS=${WATCHDOG_COMM#/proc/}
				printf 'pid=%s comm=' "${WATCHDOG_PROCESS%/comm}"
				$BUSYBOX cat "$WATCHDOG_COMM" || :
			done
			printf '%s\n' 'section=early-launcher'
			[ ! -r "$LOG" ] || $BUSYBOX cat "$LOG" || :
			# From here on the card itself is read.
			printf '%s\n' 'section=storage-paths'
			$BUSYBOX ls -ld /birddata /run/bird-data /birddata/Bird/runtime/* \
				/storage /storage/bird-data 2>&1 || :
			printf '%s\n' 'section=mount-storage'
			for WATCHDOG_ROOT in /birddata /run/bird-data; do
				WATCHDOG_MOUNT_LOG=$WATCHDOG_ROOT/Bird/log/mount-storage-latest.log
				[ -r "$WATCHDOG_MOUNT_LOG" ] || continue
				printf 'path=%s\n' "$WATCHDOG_MOUNT_LOG"
				$BUSYBOX cat "$WATCHDOG_MOUNT_LOG" || :
				break
			done
			printf '%s\n' 'capture=complete'
		}

		# Keep the record on BIRD-DATA, or on BIRD when that is the failed
		# part. Leave whichever was written clean for the coming power off.
		watchdog_record() {
			watchdog_capture >>"$WATCHDOG_TMP" 2>&1
			for WATCHDOG_ROOT in /birddata /run/bird-data; do
				[ -d "$WATCHDOG_ROOT/Bird/log" ] || continue
				$BUSYBOX cat "$WATCHDOG_TMP" \
					>"$WATCHDOG_ROOT/Bird/log/$WATCHDOG_NAME" 2>/dev/null || continue
				$BUSYBOX sync || :
				$BUSYBOX mount -o remount,ro "$WATCHDOG_ROOT" 2>/dev/null || :
				return 0
			done
			$BUSYBOX mount -o remount,rw /flash 2>/dev/null || return 0
			$BUSYBOX cat "$WATCHDOG_TMP" \
				>/flash/bird-watchdog-failure.txt 2>/dev/null || :
			$BUSYBOX sync || :
			$BUSYBOX mount -o remount,ro /flash 2>/dev/null || :
		}

		# Touch nothing on the card while waiting. A card that stopped
		# answering would block this process too.
		WATCHDOG_COUNT=$WATCHDOG_SECONDS
		while [ "$WATCHDOG_COUNT" -gt 0 ] && [ ! -e "$BOOT_FAILED" ]; do
			if [ -s "$WATCHDOG_DISARM" ]; then
				$BUSYBOX rm -f "$WATCHDOG_TMP" "$WATCHDOG_PID_FILE"
				exit 0
			fi
			# switch_root empties this root, so BusyBox is gone once the
			# final system runs. The deadline ended there.
			$BUSYBOX sleep 1 || exit 0
			WATCHDOG_COUNT=$((WATCHDOG_COUNT - 1))
		done
		if [ -s "$WATCHDOG_DISARM" ]; then
			$BUSYBOX rm -f "$WATCHDOG_TMP" "$WATCHDOG_PID_FILE"
			exit 0
		fi
		[ -x "$BUSYBOX" ] || exit 0
		if [ -e "$BOOT_FAILED" ]; then
			printf '%s\n' 'status=fatal reason=boot-step-failed' >>"$WATCHDOG_TMP"
		else
			printf '%s\n' 'status=fatal reason=storage-readiness-timeout' >>"$WATCHDOG_TMP"
		fi
		# The menu cannot open anything now. Take the screen from it.
		if [ -s "$PID_FILE" ]; then
			IFS= read -r PID <"$PID_FILE"
			case "$PID" in *[!0-9]*|'') ;; *) $BUSYBOX kill -KILL "$PID" 2>/dev/null || : ;; esac
		fi
		$NOTICE || :
		# The record may never finish on a failed card. Do not wait for it.
		watchdog_record &
		WATCHDOG_COUNT=$NOTICE_SECONDS
		WATCHDOG_LED=/sys/class/leds/red:status/brightness
		while [ "$WATCHDOG_COUNT" -gt 0 ]; do
			[ ! -w "$WATCHDOG_LED" ] || \
				printf '%s\n' $((WATCHDOG_COUNT % 2)) >"$WATCHDOG_LED"
			$BUSYBOX sleep 1
			WATCHDOG_COUNT=$((WATCHDOG_COUNT - 1))
		done
		# No final sync: it blocks on a failed card, and the record did its own.
		$BUSYBOX poweroff -n -f &
		$BUSYBOX sleep 5
		# Still here: a driver is stuck in its power-off step. Restart instead.
		printf b >"$SYSRQ"
		;;
	root-ready)
		# The storage tree is complete at /storage. Init runs this beside its
		# next steps and waits for it before prepare_sysroot moves the mount,
		# so the persistent process can open it by its final name. Init disarms
		# the watchdog itself, after prepare_sysroot, when this succeeded.
		if [ -p "$STORAGE_SIGNAL" ]; then
			# Keep the read/write endpoint open through the acknowledgement
			# wait, so the byte remains queued even if Bird opens a moment later.
			exec 4<>"$STORAGE_SIGNAL"
			printf '%s\n' ready >&4
		else
			printf '%s\n' 'Bird final-root storage FIFO missing' >>"$LOG"
		fi
		COUNT=0
		READY=no
		# The opt-in native archive has an immutable shell continuation.
		# Keep this process's FIFO open and its timeout authority;
		# native code only waits for the same nonempty marker. PID1
		# disarms the watchdog after the successful storage move.
		if [ -x /bird-init-shell ]; then
			/init --bird-native-wait-storage
			case "$?" in
				0) READY=yes ;;
				2) COUNT=500 ;;
			esac
		fi
		while [ "$READY" != yes ] && [ "$COUNT" -lt 500 ]; do
			if [ -s "$STORAGE_MARKER" ]; then
				READY=yes
				break
			fi
			$BUSYBOX usleep 1000
			COUNT=$((COUNT + 1))
		done
		[ "$READY" != yes ] || exit 0
		printf 'Bird final-root storage timeout wait_ms=%s uptime=' "$COUNT" >>"$LOG"
		$BUSYBOX cut -d ' ' -f 1 /proc/uptime >>"$LOG"
		log_leds root-timeout >>"$LOG" 2>&1
		# Never preserve a launcher that cannot reach content. Its framebuffer
		# remains visible while the normal final-root supervisor takes over.
		if [ -s "$PID_FILE" ]; then
			PID=$($BUSYBOX cat "$PID_FILE")
			case "$PID" in *[!0-9]*|'') PID= ;; esac
			if [ -n "$PID" ]; then
				$BUSYBOX kill -TERM "$PID" 2>/dev/null || :
				printf 'Bird final-root timeout retired pid=%s uptime=' "$PID" >>"$LOG"
				$BUSYBOX cut -d ' ' -f 1 /proc/uptime >>"$LOG"
			fi
			$BUSYBOX rm -f "$PID_FILE"
		fi
		exit 1
		;;
	handoff)
		if [ -s "$PID_FILE" ]; then
			# The ordinary writer emits one positive decimal PID and
			# newline. Use ash's own read/kill, not two applet processes.
			# Extra data, unreadable or unusual records keep the exact
			# old diagnostic path below.
			PID=
			EXTRA_PID=
			if { IFS= read -r PID && ! IFS= read -r EXTRA_PID &&
				[ -z "$EXTRA_PID" ]; } <"$PID_FILE"; then
				case "$PID" in
					*[!0-9]*|''|0*) ;;
					*) if kill -0 "$PID" 2>/dev/null; then exit 0; fi ;;
				esac
			fi
			PID=$($BUSYBOX cat "$PID_FILE")
			case "$PID" in *[!0-9]*|'') PID= ;; esac
			if [ -n "$PID" ] && $BUSYBOX kill -0 "$PID" 2>/dev/null; then
				exit 0
			fi
		fi
		log_leds handoff-missing >>"$LOG" 2>&1
		printf '%s\n' 'Bird early-init owner missing before mount move' >>"$LOG"
		;;
	storage-failed)
		# Wake the watchdog first: it shows the message, keeps the record and
		# switches off. Everything after this line may block on a failed card.
		: >"$BOOT_FAILED"
		FAILURE_LOG=$LOG
		for FAILURE_ROOT in /run/bird-data /birddata; do
			if [ -d "$FAILURE_ROOT/Bird/log" ]; then
				FAILURE_LOG=$FAILURE_ROOT/Bird/log/mount-storage-latest.log
				break
			fi
		done
		printf 'status=fatal boot_watchdog=armed deadline_s=%s uptime=' \
			"$WATCHDOG_SECONDS" >>"$FAILURE_LOG"
		$BUSYBOX cut -d ' ' -f 1 /proc/uptime >>"$FAILURE_LOG"
		;;
	*)
		printf 'usage: %s {start|watchdog|root-ready|handoff|storage-failed}\n' "$0" >&2
		exit 2
		;;
esac
