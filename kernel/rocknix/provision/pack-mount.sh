# Built into the trial's verified run-content.sh, after the application gate.
bird_mount_provider() {
	local pack=$1 checksum=$2 leaf=$3 dir file actual header id version
	dir=/run/bird/packs/$pack
	file=/storage/bird-data/Bird/runtime/@RELEASE@/packs/$pack.birdpack
	if [ ! -f "$dir/pack.tsv" ]; then
		[ -f "$file" ] && [ ! -L "$file" ] || return 1
		actual=$(sha256sum <"$file") || return 1
		[ "${actual%% *}" = "$checksum" ] || return 1
		mkdir -p "$dir" && mount -t squashfs -o loop,ro,nodev,nosuid "$file" "$dir" || return 1
	fi
	{
		IFS= read -r header && IFS= read -r id && IFS= read -r version
	} <"$dir/pack.tsv" || return 1
	[ "$header" = $'birdpack\t1' ] && [ "$id" = $'id\t'"$pack" ] &&
		[ "$version" = $'release\t@RELEASE@' ] && [ -f "$dir/$leaf" ] &&
		[ ! -L "$dir/$leaf" ] && [ "/$leaf" -ef "$dir/$leaf" ]
}

bird_prepare_provider() {
	local route
	case "$SESSION_MODE:${KIND:-}" in
		content:1|content:2|content:4|content:5)
			[ "$BIRD_EMULATOR" = retroarch ] || return 1
			route=${CONTENT#/storage/roms/}
			route=${route%%/*}:$BIRD_CORE
			;;
		content:6)
			route=${CONTENT#/storage/media/}
			route=${route%%/*}:mpv
			;;
		*) return 1 ;;
	esac
	case "$route" in
# @ROUTES@
		*) printf 'Bird provider unavailable for %s\n' "$route"; return 1 ;;
	esac
}
