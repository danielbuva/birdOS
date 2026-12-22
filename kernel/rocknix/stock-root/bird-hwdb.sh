#!/bin/bash
# systemd-hwdb compiles the immutable vendor rules and the writable overrides
# into /run on every boot. Reuse only a complete result from identical inputs.
set -uo pipefail
export LC_ALL=C
RUN=/run
PREBUILT=/usr/lib/udev/hwdb.bin
RULES=/etc/udev/hwdb.d
OVERRIDES=/storage/.config/hwdb.d
LOCAL=/usr/local/lib/udev/hwdb.d
CACHE=/storage/bird-data/Bird/state/hwdb.bin.zst
RECORD=/storage/.cache/bird-hwdb.sha256
DB=$RUN/hwdb.bin
PENDING=$RUN/bird/hwdb.pending
KEY=$RUN/bird/hwdb.key
TMP=$RUN/bird/hwdb.tmp

# Only the verified SYSTEM image supplies the compiler and vendor rules.
# A new release can reuse both. Never guess how masks or extra directories merge.
fingerprint() {
	[ -f "$1" ] && [ ! -e "$LOCAL" ] && [ ! -e "$RUN/udev/hwdb.d" ] || return 1
	# Clean STORAGE omits the empty override directory behind ROCKNIX's
	# symlink. Initialize only that exact missing target, once.
	if [ ! -d "$RULES" ]; then
		[ -L "$RULES" ] && [ "$(readlink "$RULES")" = "$OVERRIDES" ] &&
			mkdir "$OVERRIDES" || return 1
	fi
	local file key
	local -a sources=()
	shopt -s nullglob dotglob
	for file in "$RULES"/*.hwdb; do
		[ -f "$file" ] && [ ! -L "$file" ] && [[ "$file" != *$'\n'* ]] || return 1
		sources+=("$file")
	done
	key=$({
		awk -F '\t' '
			$1 == "input" && $2 == "ROCKNIX-SYSTEM" {
				if (++count != 1 || NF != 6 || $3 !~ /^[0-7][0-7][0-7]$/ ||
				    $4 !~ /^[1-9][0-9]*$/ || length($5) != 64 ||
				    $5 ~ /[^0-9a-f]/ || $6 == "") exit 1
				print "bird-hwdb-v2", $4, $5
			}
			END { if (count != 1) exit 1 }
		' "$1" || exit 1
		# sha256sum includes the rule paths. Without arguments it reads stdin.
		if [ "${#sources[@]}" -gt 0 ]; then
			sha256sum "${sources[@]}"
		fi
	} | sha256sum) || return 1
	printf '%s\n' "${key%% *}"
}

# A SYSTEM that carries its own database was compiled from exactly its vendor
# rules. libudev looks there when /run/hwdb.bin is absent, so with nothing to
# merge there is nothing to do. Any other source still compiles below.
prebuilt() {
	[ -f "$PREBUILT" ] && [ -s "$PREBUILT" ] && [ ! -e "$DB" ] && [ ! -L "$DB" ] &&
		[ ! -e "$LOCAL" ] && [ ! -e "$RUN/udev/hwdb.d" ] || return 1
	if [ ! -d "$RULES" ]; then
		[ -L "$RULES" ] && [ "$(readlink "$RULES")" = "$OVERRIDES" ] && [ ! -e "$RULES" ]
		return
	fi
	shopt -s nullglob dotglob
	local -a sources=("$RULES"/*)
	[ "${#sources[@]}" -eq 0 ]
}

restore() {
	local input digest size actual worker=$RUN/bird/hwdb-sha256
	[ -f "$RECORD" ] && [ -f "$CACHE" ] || return 1
	read -r input digest <"$RECORD" && [ "$input" = "$1" ] &&
		[[ "$digest" =~ ^[0-9a-f]{64}$ ]] || return 1
	# Hold an exact, bounded copy on tmpfs. Verify against the ext4 record
	# before decoding any BIRD-DATA bytes. zstd also checks its frame checksum.
	size=$(stat -c %s "$CACHE") && [ "$size" -le 8388608 ] || return 1
	cp "$CACHE" "$TMP.zst" || return 1
	# Reuse the immutable early worker if the release hook staged it.
	# As in bird-release-loader, only an unavailable AF_ALG permits retry.
	if [ -x "$worker" ]; then
		actual=$("$worker" "$TMP.zst") || {
			[ "$?" -eq 77 ] || return 1
			actual=$(sha256sum "$TMP.zst") || return 1
		}
	else
		actual=$(sha256sum "$TMP.zst") || return 1
	fi
	[ "${actual%% *}" = "$digest" ] || return 1
	zstd -qdc "$TMP.zst" >"$TMP" && [ -s "$TMP" ] &&
		chmod 0444 "$TMP" && mv -f "$TMP" "$DB"
}

update() {
	local key
	prebuilt && return 0
	[ ! -e "$DB" ] && [ ! -L "$DB" ] && key=$(fingerprint "$1") ||
		exec systemd-hwdb update
	if restore "$key"; then
		rm -f "$TMP.zst"
		return 0
	fi
	rm -f "$TMP" "$TMP.zst"
	systemd-hwdb update || return $?
	# Pin the exact compiler output even if another update replaces it before
	# the menu settles. Cache work must never block application readiness.
	if [ -s "$DB" ] && [ "$key" = "$(fingerprint "$1")" ]; then
		printf '%s\n' "$key" >"$KEY" && ln "$DB" "$PENDING"
	fi
	return 0
}

store() {
	local key digest
	trap 'rm -f "$TMP.new" "$PENDING" "$KEY" "$CACHE.new" "$RECORD.new"' EXIT
	read -r key <"$KEY" && [ -s "$PENDING" ] || return 1
	[ -s "$RUN/bird/application-contract-ready" ] || return 0
	[ ! -e "$RUN/bird/bird-launch-request" ] &&
		[ ! -e "$RUN/bird/content-session.pid" ] || return 0
	rm -f "$CACHE.new" "$RECORD.new" || return 1
	zstd -q -1 -T1 -c "$PENDING" >"$TMP.new" &&
		digest=$(sha256sum "$TMP.new") &&
		cp "$TMP.new" "$CACHE.new" &&
		printf '%s %s\n' "$key" "${digest%% *}" >"$RECORD.new" &&
		mv -f "$CACHE.new" "$CACHE" && mv -f "$RECORD.new" "$RECORD"
}

case "${1:-}" in
	update) update "$2" ;;
	store) store ;;
	*) exit 2 ;;
esac
