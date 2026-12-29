#!/bin/bash
# Route Bird selections through the exact ROCKNIX 20260701 application
# contract. No chroot, copied library set, hand-written device metadata or
# substitute audio stack exists in this path.

set -u

CATALOG_PATH_MAX_BYTES=4095
APPLICATION_CONTRACT_REVISION=bird-application-v1
APPLICATION_READY=${BIRD_APPLICATION_READY:-/run/bird/application-contract-ready}
PROFILE_CONTRACT_REVISION=bird-profiles-v1
PROFILE_READY=${BIRD_PROFILE_READY:-/run/bird/profile-contract-ready}
SYSTEMCTL_PROGRAM=${BIRD_SYSTEMCTL_PROGRAM:-/usr/bin/systemctl}
TIMEOUT_PROGRAM=${BIRD_TIMEOUT_PROGRAM:-/usr/bin/timeout}
NETWORK_DIRECT_BOUND=90s
NETWORK_DIRECT_HARD_BOUND=91s
NETWORK_STOP_BOUND=12s
NETWORK_STOP_HARD_BOUND=13s

# Only the stock generator still writes automatic buttons. The independent
# frontend owns them per connected pad, so its settings need no device scan.
# Unknown reads fail closed. An absent profile is a distinct, valid input.
retroarch_controls() {
	local LC_ALL=C devices line name= pad= first= fallback= file
	RAD_INPUT=$RAD_RELEASE$'\n'
	RAD_MAP=
	[[ $'\n'$RAD_INPUT != *$'\nID=birdos\n'* ]] || return 0
	devices=$(<"$RAD_ROOT/proc/bus/input/devices") || return 1
	while IFS= read -r line; do
		case "$line" in
			'N: Name="'*)
				name=${line#*\"}
				name=${name%%\"*}
				[ "$name" != 'Sony Interactive Entertainment DualSense Wireless Controller' ] || pad=$name ;;
			'P: '*joypad*) [ -n "$fallback" ] || fallback=$name ;;
			'H: '*) case "$line " in *' js0 '*|*'=js0 '*) first=$name ;; esac ;;
			*) continue ;;
		esac
		RAD_INPUT+=$line$'\n'
	done <<<"$devices"
	name=${pad:-${first:-$fallback}}
	[[ -n $name && $name != */* ]] || return 0
	file=${RAD_ROOT:-}/tmp/joypads/$name.cfg
	[[ -e $file || -L $file ]] || return 0
	[[ -f $file && -r $file ]] || return 1
	RAD_MAP=$(<"$file") || return 1
	RAD_INPUT+="profile=$name"
}

# Fingerprint the same settings snapshot used for the wrapper checks. The
# volume and brightness helpers move their lines to EOF on every button press.
# The suspend helper likewise saves and removes its own governor keys.
# None are RetroArch settings. Include the files setsettings itself rewrites
# so a different platform cannot vouch for a stale entry (notably GB vs GBC).
retroarch_fingerprint() {
	set -o pipefail  # called only inside command substitution
	set -- "$RAD_CONFIG"
	case "$RAD_CORE" in
		gambatte)
			RAD_OPT=${RAD_CONFIG%/*}/config/Gambatte/Gambatte.opt
			[ ! -e "$RAD_OPT" ] || set -- "$@" "$RAD_OPT"
			;;
		mame2003_plus)
			for RAD_OPT in "${RAD_CONFIG%/*}/config/MAME 2003-Plus/MAME 2003-Plus.opt" \
				"$RAD_ROOT/storage/remappings/MAME 2003-Plus/MAME 2003-Plus.rmp"; do
				[ ! -e "$RAD_OPT" ] || set -- "$@" "$RAD_OPT"
			done
			;;
	esac
	LC_ALL=C BIRD_INPUT="$RAD_INPUT" BIRD_PAD_MAP="$RAD_MAP" awk '
		BEGIN {
			print "bird-hotkeys-v3"
			print length(ENVIRON["BIRD_INPUT"]), ENVIRON["BIRD_INPUT"]
			print length(ENVIRON["BIRD_PAD_MAP"]), ENVIRON["BIRD_PAD_MAP"]
		}
		FNR == 1 { print FILENAME }
		FILENAME == "-" && /^(audio[.]volume|display[.]brightness)=[0-9]+$/ { next }
		FILENAME == "-" && /^sleep[.](cpu|gpu)governor=[a-z0-9_]+$/ { next }
		{ print }
	' "$@" - <<<"$RAD_SETTINGS" | sha256sum
}

# The fresh card builder also includes this function in its copy of
# ROCKNIX's full wrapper, immediately after setsettings creates the config.
retroarch_save_profile() {
	[ "$(<"$RAD_DATA/Bird/state/save-profile")" = bird-saves-v1 ] || return 1
	[[ $RAD_ROM == /storage/roms/*/* ]] || return 1
	[[ $RAD_CORE =~ ^[a-zA-Z0-9_]+$ ]] || return 1
	# bird-scope found it out: another card's game can share a name.
	RAD_TITLE=${BIRD_SAVE_TITLE:-${RAD_ROM#/storage/roms/}}
	case "/$RAD_TITLE/" in
		*'//'*|*'/../'*|*'/./'*|*'"'*|*'\'*|*[[:cntrl:]]*) return 1 ;;
	esac
	RAD_SAVE=$RAD_DATA/Saves/$RAD_TITLE
	RAD_STATE=$RAD_DATA/States/$RAD_CORE/$RAD_TITLE
	if [ -n "${BIRD_PROVIDER_DIR:-}" ]; then
		# Require the verified pair, even after loading settings and
		# per-game overrides. It names the writer inside each state.
		[[ $RAD_CORE == "${BIRD_PROVIDER_CORE:-}" &&
			${BIRD_PROVIDER_ID:-} =~ ^[0-9a-f]{64}_[0-9a-f]{64}$ ]] || return 1
		# Neither folder names the binary, so an update or going back
		# finds the same files. Give a core a new state format here when
		# its new build can misread older states (state-formats.tsv).
		local LC_ALL=C format=1 parent
		case $RAD_CORE in
			# ParaLLEl N64 took this name over from a core with other states.
			mupen64plus_next) format=2 ;;
		esac
		RAD_SAVE=$RAD_DATA/Saves/${RAD_CORE}_p2/$RAD_TITLE
		RAD_STATE=$RAD_DATA/States/${RAD_CORE}_p2_s$format/$RAD_TITLE
		# Reject truncation and directory aliases into another provider.
		[ "${#RAD_STATE}" -lt 1024 ] || return 1
		for parent in "$RAD_STATE" "$RAD_SAVE"; do
			while [ "$parent" != "$RAD_DATA" ]; do
				[ ! -L "$parent" ] || return 1
				parent=${parent%/*}
			done
		done
		# Only until the idle menu has brought every older folder over.
		[ -e "$RAD_DATA/Bird/state/saves-p2" ] || [ ! -x /usr/bin/bird-scope ] ||
			/usr/bin/bird-scope adopt "$RAD_CORE" "$RAD_TITLE" || return
		export BIRD_PROVIDER_STATES=$RAD_STATE BIRD_PROVIDER_SAVES=$RAD_SAVE
		export LIBRETRO_DIRECTORY=$BIRD_PROVIDER_DIR
	fi
	if [ ! -d "$RAD_SAVE" ] || [ ! -d "$RAD_STATE" ]; then
		mkdir -p "$RAD_SAVE" "$RAD_STATE" || return 1
	fi
	[ "${1:-}" != paths ] || return 0
	# Reuse the existing per-launch copy. Exclude conflicting provider
	# keys even on a cache hit from an earlier version.
	{
		while IFS= read -r RAD_LINE || [ -n "$RAD_LINE" ]; do
			case "$RAD_LINE" in
				savestate_directory\ *|savefile_directory\ *|savefiles_in_content_dir\ *|savestates_in_content_dir\ *) continue ;;
			esac
			printf '%s\n' "$RAD_LINE" || return 1
		done <"$RAD_SOURCE" || return 1
		printf '%s\n' 'savefiles_in_content_dir = "false"' 'savestates_in_content_dir = "false"' &&
			printf 'savefile_directory = "%s"\nsavestate_directory = "%s"\n' "$RAD_SAVE" "$RAD_STATE" || return 1
		if [ -n "${BIRD_PROVIDER_DIR:-}" ]; then
			printf '%s\n' 'core_info_cache_enable = "false"' || return 1
		fi
	} >"$RAD_APPEND" || return 1
}

# The other cores a folder's games can be played with, beside rocknix_tuple's.
# Each starts the same files and keeps saves of its own (docs/MENU.md, Emulator
# and power). The native owner's table and the menu's are generated from this.
other_cores() {
	case $1 in
		GB|GBC) echo mgba ;;
		GBA) echo arq_gba ;;
		MD|SEGACD) echo picodrive ;;
		MS) echo 'genesis_plus_gx picodrive' ;;
		GG) echo genesis_plus_gx ;;
		MAME) echo fbneo ;;
		FBNEO|CPS1|CPS2|NEOGEO) echo mame2003_plus ;;
	esac
}

# The core the player chose for this game, or else for its system, when it is one
# the folder offers, is installed, saves are kept per core and nobody is linked.
# Else the given one.
chosen_core() {
	local content=$1 default=$2 root=${BIRD_RETROARCH_ROOT:-} folder address core power game=- system=-
	local file=$root/storage/bird-data/Bird/state/play-choices
	folder=${content#/storage/roms/}
	folder=${folder%%/*}
	# Two handhelds that play together (docs/NETPLAY.md) need the same core.
	if [ -f "$file" ] && [ -f "$root/storage/bird-data/Bird/state/save-profile" ] &&
		[ ! -e "${BIRD_NETPLAY_DIR:-$root/run/bird/netplay}/args" ]; then
		while IFS=$'\t' read -r address core power || [ -n "$address" ]; do
			case $address in
				"$content") game=${core:--} ;;
				"system:$folder") system=${core:--} ;;
			esac
		done <"$file"
		[ "$game" != - ] || game=$system
		case " $(other_cores "$folder") " in
			*" $game "*)
				[ ! -s "$root/usr/lib/libretro/${game}_libretro.so" ] || default=$game
				;;
		esac
	fi
	printf '%s\n' "$default"
}

# Play > Multiplayer (docs/NETPLAY.md): bird-link left a session for one game.
# Without its file this is one test a launch. $1 is the game.
netplay_for() {
	RAD_NET_DIR=${BIRD_NETPLAY_DIR:-${BIRD_RETROARCH_ROOT:-}/run/bird/netplay}
	local game=
	[ -e "$RAD_NET_DIR/args" ] && IFS= read -r game <"$RAD_NET_DIR/game" && [ "$game" = "$1" ]
}

# Adds the link to the launch that retroarch_direct prepared, and protects the
# saves: the guest of a two-player game gets the host's save from RetroArch, so
# its own folders are swapped for ones in RAM. Every other side plays on its
# real save, with a copy kept from just before.
#
# The resume point holds the cartridge's memory too: loaded at the next start it
# would take the game's save back to before the link, and undo a trade. So it is
# put aside, and bird-link returns it only when the link left the save as it was.
retroarch_netplay() {
	local role= kind= copy file player own=$RAD_DATA/Bird mark=$RAD_DATA/Bird/state/link-resume
	RAD_NET=()
	netplay_for "$RAD_ROM" || return 0
	IFS= read -r role <"$RAD_NET_DIR/role" && IFS= read -r kind <"$RAD_NET_DIR/kind" || return 1
	# Without the save profile nothing says where this game's saves are.
	[ -n "${RAD_SAVE:-}" ] || return 1
	mapfile -t RAD_NET <"$RAD_NET_DIR/args"
	RAD_APPEND="$RAD_APPEND|$RAD_NET_DIR/append.cfg"
	if [ "$role:$kind" = join:netplay ]; then
		mkdir -p "$RAD_NET_DIR/guest/saves" "$RAD_NET_DIR/guest/states" || return 1
		printf 'savefile_directory = "%s"\nsavestate_directory = "%s"\n' \
			"$RAD_NET_DIR/guest/saves" "$RAD_NET_DIR/guest/states" >"$RAD_NET_DIR/guest.cfg" || return 1
		RAD_APPEND="$RAD_APPEND|$RAD_NET_DIR/guest.cfg"
		RAD_NET+=(--sram-mode noload-nosave)
		# The frontend applies these over every file it reads.
		[ -z "${BIRD_PROVIDER_DIR:-}" ] || export \
			BIRD_PROVIDER_SAVES="$RAD_NET_DIR/guest/saves" BIRD_PROVIDER_STATES="$RAD_NET_DIR/guest/states"
	else
		# Each player has a record and copies of their own: the paths in it
		# show the saves of whoever plays. bird-link.sh knows the same places.
		player=${BIRD_PLAYER_NOW:-/run/bird/player}
		if [ -e "$player" ]; then
			IFS= read -r player <"$player" && [[ $player =~ ^[a-z0-9]+$ ]] || return 1
			own=$own/players/$player
			mark=$own/link-resume
		fi
		# An earlier resume point that could not go back yet is the only one.
		if [ -e "$mark" ] || [ -L "$mark" ]; then
			printf 'bird together an earlier resume point is still aside\n'
			return 1
		fi
		# Remove exactly the files put aside. A second expansion can see
		# names the first one missed when a card read failed.
		local -a moving
		mapfile -d '' -t moving < <(find "$RAD_STATE/." -maxdepth 1 -name '*.state.auto*' -print0) || return 1
		wait "$!" || return 1
		# A missing or damaged record can leave the only resume point here.
		# Keep it and the matching save together until recovery is certain.
		local slot=1 settled=
		copy=$own/link-backup/$RAD_CORE/$RAD_TITLE
		while [ -e "$copy.resume" ] || [ -L "$copy.resume" ]; do
			if [ ! -L "$copy.resume" ] && [ -d "$copy.resume/.settled" ] && [ ! -L "$copy.resume/.settled" ]; then
				settled=$copy.resume
				break
			fi
			(( ++slot <= 99 )) || return 1
			copy=$own/link-backup/kept-$slot/$RAD_CORE/$RAD_TITLE
		done
		if [ -n "$settled" ]; then
			rm -rf "$copy" "$settled" && mkdir "$copy.resume" || return 1
		elif [ -d "$copy" ]; then
			# First prove the resume folder was free, even after a read error.
			mkdir "$copy.resume" && rm -rf "$copy" || return 1
		else
			mkdir -p "${copy%/*}" && mkdir "$copy" "$copy.resume" || return 1
		fi
		cp -a "$RAD_SAVE/." "$copy" || { rmdir "$copy.resume"; return 1; }
		# On the card before anything moves: bird-link gives it back after
		# the game, or at the next start when the power went.
		mkdir -p "${mark%/*}" &&
			printf '%s\n' "$copy" "$RAD_SAVE" "$RAD_STATE" >"$mark" && sync || return 1
		for file in "${moving[@]}"; do
			[ -f "$file" ] && cp -p "$file" "$copy.resume/" || return 1
		done
		if (( ${#moving[@]} )); then
			sync && rm -- "${moving[@]}" && sync || return 1
		fi
	fi
}

# Run one RetroArch game without ROCKNIX's runemu.sh. That wrapper spends about
# 1.4 s per launch, mostly asking setsettings.sh for some forty settings that
# only change when its inputs do. Its output is kept per platform and core, and
# asked for again whenever any input differs. Exit 64 means this launch needs
# the full wrapper.
retroarch_direct() {
	# The sourced ROCKNIX profile functions assign unprefixed globals.
	RAD_PLATFORM=$1
	RAD_CORE=$2
	RAD_ROM=$3
	RAD_ROOT=${BIRD_RETROARCH_ROOT:-}
	RAD_SYSTEM_CFG=$RAD_ROOT/storage/.config/system/configs/system.cfg
	RAD_CONFIG=$RAD_ROOT/storage/.config/retroarch/retroarch.cfg
	RAD_APPEND=$RAD_ROOT/tmp/.retroarch.cfg
	RAD_CACHE=$RAD_ROOT/storage/.cache/bird-retroarch
	RAD_OUTPUT=$RAD_ROOT/var/log/exec.log

	case "$RAD_CORE" in freej2me*) return 64 ;; esac
	case "$RAD_PLATFORM" in atomiswave) return 64 ;; esac
	case "$RAD_ROM" in *.sh) return 64 ;; esac
	[ -r "$RAD_SYSTEM_CFG" ] && [ -r "$RAD_CONFIG" ] || return 64
	# Per-game bezels are looked up by ROM name.
	[ ! -e "$RAD_ROOT/storage/roms/bezels" ] || return 64
	RAD_SETTINGS=$(<"$RAD_SYSTEM_CFG")
	# Per-game overrides and the rarely used knobs only runemu.sh applies.
	[[ $RAD_SETTINGS != *'["'* ]] || return 64
	[[ ! $'\n'$RAD_SETTINGS =~ $'\n'([^=$'\n']*\.)?(gpuperf|cores|threads|display_mode|forcepack|mangohud\.enabled)=[^$'\n'] ]] || return 64
	[[ ! $'\n'$RAD_SETTINGS =~ $'\n'(global\.netplay|cloud\.backup)=1 ]] || return 64

	# One bounded entry for each fixed tuple. Never use a ROM name in a path.
	[[ $RAD_PLATFORM =~ ^[a-zA-Z0-9_-]+$ && $RAD_CORE =~ ^[a-zA-Z0-9_]+$ ]] || return 64
	# The scope inherits the profile exported after wait_application_contract.
	# H700 has a single CPU policy and no separate DMC governor. Use the same
	# node as the supervisor instead of enumerating policies on every switch.
	RAD_CPU=$RAD_ROOT/sys/devices/system/cpu/cpufreq/policy0/scaling_governor
	[ -w "$RAD_CPU" ] && printf 'performance\n' >"$RAD_CPU" || return 64
	RAD_KEY=$RAD_CACHE/$RAD_PLATFORM-$RAD_CORE
	local RAD_BEFORE= RAD_AFTER RAD_INPUT RAD_MAP RAD_RELEASE
	RAD_RELEASE=$(<"$RAD_ROOT/etc/os-release") || return 1
	retroarch_controls || return 1
	local initial_input=$RAD_INPUT initial_map=$RAD_MAP
	RAD_SUM=
	if [ -s "$RAD_KEY.cfg" ] && [ -f "$RAD_KEY.opts" ] && [ -f "$RAD_KEY.governor" ] && \
		[ -f "$RAD_KEY.sha256" ] && RAD_SUM=$(retroarch_fingerprint) && \
		[ "$RAD_SUM" = "$(<"$RAD_KEY.sha256")" ]; then
		printf '%s\n' 'Bird RetroArch settings=cached'
	else
		printf '%s\n' 'Bird RetroArch settings=computed'
		# setsettings replaces Gambatte.opt with a few options. RetroArch
		# expands them back to a full file on a normal exit. Remember the
		# original fingerprint only when we actually checked this tuple.
		if [ "$RAD_CORE" = gambatte ]; then RAD_BEFORE=$RAD_SUM; fi
		# Only a miss needs the shell function get_setting.
		. "$RAD_ROOT/etc/profile"
		mkdir -p "$RAD_CACHE" || return 64
		"$RAD_ROOT/usr/bin/setsettings.sh" "$RAD_PLATFORM" "$RAD_ROM" "$RAD_CORE" \
			--controllers= --autosave= --snapshot= >"$RAD_CACHE/opts.new" || return 64
		# A reconnect or profile edit during generation cannot authorize a
		# launch or a new cache entry. Let the next selection try again.
		retroarch_controls && [[ $RAD_INPUT == "$initial_input" && $RAD_MAP == "$initial_map" ]] || return 1
		# An unset filter comes out as a bare directory, which makes RetroArch
		# load every filter plugin before rejecting it.
		# DOSBox Pure freezes when a state is loaded before its program starts,
		# which is exactly when RetroArch resumes an autosave.
		RAD_SED=()
		[ "$RAD_CORE" != dosbox_pure ] || \
			RAD_SED=(-e 's#^\(savestate_auto_[a-z]* = \)"true"#\1"false"#')
		# The text menu saves about 0.4 s of icon and font loading per launch.
		sed -e 's#^\(video_filter = \)".*/"$#\1""#' \
			-e 's#^menu_driver = .*#menu_driver = "rgui"#' \
			${RAD_SED[@]+"${RAD_SED[@]}"} "$RAD_APPEND" >"$RAD_CACHE/cfg.new" &&
			get_setting cpugovernor "$RAD_PLATFORM" "${RAD_ROM##*/}" \
				>"$RAD_CACHE/governor.new" &&
			# Invalidate before replacing any member. Publish only after
			# hashing the post-setsettings config and per-core side effects.
			RAD_SUM=$(retroarch_fingerprint) &&
			printf '%s\n' "$RAD_SUM" >"$RAD_CACHE/sum.new" &&
			rm -f "$RAD_KEY.sha256" &&
			mv -f "$RAD_CACHE/opts.new" "$RAD_KEY.opts" &&
			mv -f "$RAD_CACHE/governor.new" "$RAD_KEY.governor" &&
			mv -f "$RAD_CACHE/cfg.new" "$RAD_KEY.cfg" &&
			mv -f "$RAD_CACHE/sum.new" "$RAD_KEY.sha256" || return 64
	fi
	# The stock wrapper expects a shared savestates directory. A fresh
	# library can lack it and RetroArch silently falls back to STORAGE.
	# Keep title paths out of the shared tuple cache and legacy profiles.
	RAD_DATA=$RAD_ROOT/storage/bird-data
	if [ -n "${BIRD_PROVIDER_DIR:-}" ] || [ -f "$RAD_DATA/Bird/state/save-profile" ]; then
		RAD_SOURCE=$RAD_KEY.cfg
		retroarch_save_profile || return
	else
		cp -f "$RAD_KEY.cfg" "$RAD_APPEND" || return 64
	fi
	retroarch_netplay || return 1
	read -r -a RAD_OPTIONS <"$RAD_KEY.opts" || :
	# Same for an unset shader.
	[ "${RAD_OPTIONS[*]:-}" != '--set-shader /tmp/shaders/' ] || RAD_OPTIONS=()
	RAD_GOVERNOR=$(<"$RAD_KEY.governor")

	# The exit chord terminates the whole scope. Outlive RetroArch's own save and
	# exit so its status is reported and the governor is restored.
	trap : TERM
	# Start at full speed, then settle to the configured governor.
	RAD_GOVERNOR_PID=
	case "$RAD_GOVERNOR" in
		ondemand|schedutil|conservative|powersave|userspace)
			( sleep 3 & RAD_SLEEPER=$!
				trap 'kill $RAD_SLEEPER 2>/dev/null; exit 0' TERM
				wait $RAD_SLEEPER && printf '%s\n' "$RAD_GOVERNOR" >"$RAD_CPU" ) &
			RAD_GOVERNOR_PID=$!
			;;
	esac
	"$RAD_ROOT/usr/bin/retroarch" -L "${BIRD_PROVIDER_DIR:-/tmp/cores}/${RAD_CORE}_libretro.so" \
		${RAD_OPTIONS[@]+"${RAD_OPTIONS[@]}"} ${RAD_NET[@]+"${RAD_NET[@]}"} --config "$RAD_CONFIG" \
		--appendconfig "$RAD_APPEND" "$RAD_ROM" >>"$RAD_OUTPUT" 2>&1
	RAD_RESULT=$?
	# Reap the delayed switch first so an exit at three seconds cannot undo
	# the boost. The supervisor restores the menu policy after the frame.
	if [ -n "$RAD_GOVERNOR_PID" ]; then
		kill "$RAD_GOVERNOR_PID" 2>/dev/null
		wait "$RAD_GOVERNOR_PID" 2>/dev/null
	fi
	printf 'performance\n' >"$RAD_CPU" || :
	[ "$RAD_RESULT" -ne 74 ] || return 74
	[ "$RAD_RESULT" -eq 0 ] || return 1
	# A changed option, input device, config or platform must still miss.
	# Never learn arbitrary exit-time edits. Only recognize an exact round
	# trip, and keep the normal post-setsettings key on any failure.
	if [ -n "$RAD_BEFORE" ] && [ "$RAD_BEFORE" != "$RAD_SUM" ] &&
		[ "$RAD_SUM" = "$(<"$RAD_KEY.sha256")" ] &&
		retroarch_controls && RAD_AFTER=$(retroarch_fingerprint) && [ "$RAD_BEFORE" = "$RAD_AFTER" ]; then
		printf '%s\n' "$RAD_AFTER" >"$RAD_KEY.new" &&
			mv -f "$RAD_KEY.new" "$RAD_KEY.sha256" || rm -f "$RAD_KEY.new"
	fi
	return 0
}

# The fixed ROCKNIX starter clears Paks even when the game cannot open.
# Keep its surrounding runemu policy. Change only the program it dispatches.
if [ "${1:-}" = --stock-openbor ]; then
	shift
	BOR_WRAPPER=$(</usr/bin/runemu.sh) || exit 1
	BOR_HOOK='"/usr/bin/start_${CORE%-*}.sh" "${ROMNAME}" "${PLATFORM}"'
	BOR_CALL='"/flash/bird/run-content.sh" --stock-pak "${ROMNAME}"'
	[[ $BOR_WRAPPER == *"$BOR_HOOK"* ]] || exit 1
	exec /bin/bash -c "${BOR_WRAPPER/"$BOR_HOOK"/"$BOR_CALL"}" /usr/bin/runemu.sh "$@"
fi

if [ "${1:-}" = --stock-pak ]; then
	set -e
	# The old engine appends .controls before it strips directories.
	# A private link also keeps a long parent out of its 256-byte field.
	BOR_LEAF=${2##*/}
	BOR_NAME=${BOR_LEAF%.*}
	[[ $2 == /* && $BOR_LEAF == *.[pP][aA][kK] && $BOR_NAME && $BOR_NAME != . &&
	   $BOR_NAME != .. && $BOR_NAME != *'\'* && -f $2 ]] || exit 1
	exec 6<"$2"
	IFS= read -r -n4 BOR_HEADER <&6
	[[ $BOR_HEADER == PACK && -f /proc/self/fd/6 ]] || exit 1
	BOR_DIR=$(mktemp -d /run/bird/bor.XXXXXX)
	BOR_LINK=$BOR_DIR/$BOR_LEAF
	bor_cleanup() {
		if [ "${BOR_MAPPER:-}" = started ]; then
			# Asked to end it would sleep for a second first.
			kill -KILL %1 2>/dev/null || :
			wait 2>/dev/null || :
		fi
		rm -f -- "$BOR_LINK"
		rmdir "$BOR_DIR"
	}
	BOR_MAPPER=
	trap bor_cleanup EXIT
	(LC_ALL=C; (( ${#BOR_LINK} <= 250 ))) || exit 1
	ln -s /proc/self/fd/6 "$BOR_LINK"
	[[ -r $BOR_LINK ]] || exit 1
	mkdir -p /storage/openbor/Saves
	cd /storage/openbor
	BOR_CFG=Saves/$BOR_NAME.cfg
	if [[ ! -e $BOR_CFG && ! -L $BOR_CFG ]]; then
		if [[ ! -e master.cfg && ! -L master.cfg ]]; then
			BOR_TEMP=$(mktemp .master.XXXXXX)
			if ! cp /usr/config/openbor/master.cfg "$BOR_TEMP" || ! ln "$BOR_TEMP" master.cfg; then
				rm -f "$BOR_TEMP"
				exit 1
			fi
			rm -f "$BOR_TEMP"
		fi
		[[ -f master.cfg ]] && ln -s ../master.cfg "$BOR_CFG"
	fi
	[[ -f $BOR_CFG ]] || exit 1
	/usr/bin/gptokeyb openbor 6<&- &
	BOR_MAPPER=started
	/usr/bin/OpenBOR "$BOR_LINK"
	exit $?
fi

if [ "${1:-}" = --retroarch ]; then
	if [ -n "${BIRD_PROVIDER_DIR:-}" ]; then
		[ -f "${BIRD_RETROARCH_ROOT:-}/storage/bird-data/Bird/state/save-profile" ] || exit 1
	fi
	set +u
	retroarch_direct "$2" "$3" "$4"
	RESULT=$?
	# The full wrapper knows nothing of the link and would write a guest's
	# saves, so a linked game does not fall back to it.
	if [ "$RESULT" -eq 64 ] && netplay_for "$4"; then exit 1; fi
	[ "$RESULT" -ne 64 ] || exec /usr/bin/runemu.sh "$4" "-P$2" \
		"--core=$3" --emulator=retroarch --controllers=""
	exit "$RESULT"
fi

read_uptime() {
	BIRD_UPTIME_PATH=${BIRD_UPTIME_PATH:-/proc/uptime}
	if [ ! -r "$BIRD_UPTIME_PATH" ] || \
		! IFS=' ' read -r BIRD_UPTIME_VALUE _ <"$BIRD_UPTIME_PATH"; then
		BIRD_UPTIME_VALUE=unknown
	fi
}

uptime_now() {
	read_uptime
	printf '%s\n' "$BIRD_UPTIME_VALUE"
}

classify_exit_status() {
	case "$1" in
		0) BIRD_EXIT_CLASS=success ;;
		129|1[3-8][0-9]|19[0-2])
			BIRD_EXIT_SIGNAL=$(($1 - 128))
			case "$BIRD_EXIT_SIGNAL" in
				9) BIRD_EXIT_CLASS=sigkill ;;
				15) BIRD_EXIT_CLASS=sigterm ;;
				*) BIRD_EXIT_CLASS=signal-$BIRD_EXIT_SIGNAL ;;
			esac
			;;
		*) BIRD_EXIT_CLASS=exit-$1 ;;
	esac
}

# A wedged systemd client must never strand the launcher off-screen. Callers
# retain their existing exact state checks; a timeout is an unknown/failure,
# never proof that a resource stopped.
systemctl() {
	"$TIMEOUT_PROGRAM" --signal=TERM --kill-after=1s 3s \
		"$SYSTEMCTL_PROGRAM" "$@"
}

content_stage() {
	printf 'Bird content stage=%s uptime=' "$1"
	uptime_now
}

application_contract_valid() {
	contract_valid "$APPLICATION_READY" "$APPLICATION_CONTRACT_REVISION"
}

contract_valid() {
	[ -f "$1" ] || return 1
	CONTRACT_EXTRA_LINE=0
	CONTRACT_TRAILING_LINE=
	{
		IFS= read -r CONTRACT_REVISION_LINE || return 1
		IFS= read -r CONTRACT_UPTIME_LINE || return 1
		# read(1) still assigns bytes when EOF arrives without a trailing newline,
		# but returns nonzero. Treat either result or assigned data as a third line.
		if IFS= read -r CONTRACT_TRAILING_LINE ||
			[ -n "$CONTRACT_TRAILING_LINE" ]; then
			CONTRACT_EXTRA_LINE=1
		fi
	} <"$1"
	[ "$CONTRACT_EXTRA_LINE" -eq 0 ] && \
		[ "$CONTRACT_REVISION_LINE" = \
			"contract_revision=$2" ] || return 1
	case "$CONTRACT_UPTIME_LINE" in
		published_uptime=*) CONTRACT_UPTIME=${CONTRACT_UPTIME_LINE#published_uptime=} ;;
		*) return 1 ;;
	esac
	case "$CONTRACT_UPTIME" in
		*.*)
			CONTRACT_UPTIME_WHOLE=${CONTRACT_UPTIME%%.*}
			CONTRACT_UPTIME_FRACTION=${CONTRACT_UPTIME#*.}
			;;
		*) return 1 ;;
	esac
	case "$CONTRACT_UPTIME_WHOLE" in ''|*[!0-9]*) return 1 ;; esac
	case "$CONTRACT_UPTIME_FRACTION" in ''|*[!0-9]*) return 1 ;; esac
	return 0
}

# RetroArch on the panel uses the prepared profiles and settings but none of
# the compositor, audio route or platform work that follows them.
session_contract_valid() {
	CONTRACT_READY=$APPLICATION_CONTRACT_REVISION
	application_contract_valid && return 0
	[ "${SESSION_MODE:-}:${DISPLAY_PATH:-}" = content:kms ] || return 1
	CONTRACT_READY=$PROFILE_CONTRACT_REVISION
	contract_valid "$PROFILE_READY" "$PROFILE_CONTRACT_REVISION"
}

wait_application_contract() {
	session_contract_valid && return 0
	# A selection may arrive from initramfs before ROCKNIX has generated the
	# exact Sway/application configuration. Request that existing job and join
	# only its first usable milestone; the launcher remains independent.
	systemctl start --no-block rocknix-autostart.service 8>&- 9>&- || return 1
	for _ in $(seq 1 1200); do
		session_contract_valid && return 0
		usleep 25000
	done
	return 1
}

if [ "${BIRD_TEST_WAIT_APPLICATION_CONTRACT:-0}" = 1 ]; then
	wait_application_contract
	exit $?
fi

scope_poll_delay() {
	if [ "$1" -le 10 ]; then
		SCOPE_POLL_DELAY_US=10000
	elif [ "$1" -le 30 ]; then
		SCOPE_POLL_DELAY_US=50000
	else
		SCOPE_POLL_DELAY_US=250000
	fi
}

if [ -n "${BIRD_TEST_SCOPE_POLL_STEPS:-}" ]; then
	BIRD_TEST_POLL_INDEX=1
	while [ "$BIRD_TEST_POLL_INDEX" -le "$BIRD_TEST_SCOPE_POLL_STEPS" ]; do
		scope_poll_delay "$BIRD_TEST_POLL_INDEX"
		printf '%s\n' "$SCOPE_POLL_DELAY_US"
		BIRD_TEST_POLL_INDEX=$((BIRD_TEST_POLL_INDEX + 1))
	done
	exit 0
fi

validate_host_path() {
	EXTRA_LINE=$1
	# C-locale shell length is the exact byte count. Keep validation in this
	# process instead of forking wc, tr and grep before every provider handoff.
	local LC_ALL=C
	HOST_PATH_BYTES=${#HOST_PATH}
	case "$HOST_PATH" in
		*[[:cntrl:]]*) HOST_PATH_CONTROL=1 ;;
		*) HOST_PATH_CONTROL=0 ;;
	esac
	if [ "$EXTRA_LINE" -ne 0 ] || \
		[ "$HOST_PATH_BYTES" -gt "$CATALOG_PATH_MAX_BYTES" ] || \
		[ "$HOST_PATH_CONTROL" -ne 0 ]; then
		PATH_REJECTION="malformed ($HOST_PATH_BYTES bytes)"
		return 1
	fi
	case "$HOST_PATH" in
		*/../*|*/..|../*|..) PATH_REJECTION=traversal; return 1 ;;
		/storage/roms/*|/storage/media/*) return 0 ;;
		*) PATH_REJECTION=prefix; return 1 ;;
	esac
}

if [ "${BIRD_TEST_VALIDATE_HOST_PATH:-0}" = 1 ]; then
	HOST_PATH=${BIRD_TEST_HOST_PATH:-}
	if validate_host_path "${BIRD_TEST_EXTRA_LINE:-0}"; then exit 0; fi
	exit 1
fi

REQUEST=${1:-/run/bird/bird-launch-request}
LOG_DIR=/storage/bird-data/Bird/log
LOG=$LOG_DIR/stock-root-content-latest.log
SWAY_SOCKET=/var/run/0-runtime-dir/sway-ipc.0.sock
SESSION_MODE=content
PORT_PREP=/flash/bird/prepare-ports.sh
NETWORK=/flash/bird/bird-network.sh
RUN_CONTENT=/flash/bird/run-content.sh
MPV_PLAYER=${BIRD_MPV_PLAYER:-/flash/bird/bird-mpv-player.sh}
SESSION_PID=/run/bird/content-session.pid
SESSION_DIR=/run/bird/content-sessions
SCOPE_UNIT=
SCOPE_INVOCATION=
SCOPE_CONTROL_GROUP=
SCOPE_CLIENT=/usr/bin/bird-scope
SCOPE_RUNNER_PID=
SCOPE_RUNNER_START_TICKS=
SCOPE_START_GATE=
SCOPE_START_READY=
SCOPE_START_CANCEL=
SCOPE_EXPECTED=0
SWAY_OWNED=0
PORTMASTER_NETWORK=0
PORTMASTER_NETWORK_PID=
CLEANUP_STATE=not-started
CLEANUP_MODE=foreground
RUNNER_STATE=
VOLUME_PID=
VOLUME_START=
RUNNER_START_TICKS=
GUARD_UNIT=
GUARD_STARTED=0
SESSION_TOKEN=
SESSION_RECORD=
SWAY_LOCK=/run/bird/sway-resource.lock
NETWORK_LOCK=/run/bird/network-resource.lock
RESOURCE_LOCK_HELD=0
RESOURCE_LOCK_PATH=
SESSION_LOCK=/run/bird/content-session.lock
SESSION_LOCK_HELD=0
SWAY_OWNER=/run/bird/sway-owner
RETROARCH_CONFIG=${BIRD_RETROARCH_CONFIG:-/storage/.config/retroarch/retroarch.cfg}
OSD_TARGET=${BIRD_OSD_TARGET:-/run/bird/osd-target}
KIOSK_PROGRAM=${BIRD_KIOSK_PROGRAM:-/flash/bird/bird-kiosk}
KIOSK_READY=${BIRD_KIOSK_READY:-/run/bird/kiosk-ready}
KIOSK_UNIT=bird-kiosk.service
KIOSK_SHELL='[ -S "$XDG_RUNTIME_DIR/bus" ] || dbus-daemon --session --address="unix:path=$XDG_RUNTIME_DIR/bus" & exec "$0"'
COMPOSITOR_SWAY_FLAG=${BIRD_COMPOSITOR_SWAY_FLAG:-/storage/bird-data/Bird/dev/compositor-sway}
COMPOSITOR_UNIT=sway.service
RETROARCH_SWAY_FLAG=${BIRD_RETROARCH_SWAY_FLAG:-/storage/bird-data/Bird/dev/retroarch-sway}
DISPLAY_PATH=sway
NETWORK_OWNER=/run/bird/network-owner
NETWORK_RESULT=${BIRD_NETWORK_RESULT:-/run/bird/network-result}
SCOPE_QUERY_RESULT=unknown
SCOPE_QUERY_VALUE=
PROCESS_PROC_ROOT=${BIRD_PROCESS_PROC_ROOT:-/proc}
KOREADER_NATIVE=/usr/lib/koreader
KOREADER_PORT_SOURCE=${BIRD_KOREADER_PORT_SOURCE:-/storage/roms/ports/KOReader.sh}
KOREADER_PORT_SOURCE_SHA=af3f0850da81d5c3777588e597803195384d82eb3b298bab611d19aa0fb423b5
KOREADER_ARCHIVE_SHA=be706d106d80063ec7471249011da6ee483ac18b77adb8d61571f272c88d3a57
KOREADER_ARCHIVE_BYTES=43069001
KOREADER_EXPANDED_BYTES=108544222
KOREADER_ARCHIVE_ENTRIES=1139
KOREADER_SHA256_PROGRAM=${BIRD_KOREADER_SHA256_PROGRAM:-/usr/bin/sha256sum}
KOREADER_EXTRACTION_STATE_DIR=/storage/bird-data/Bird/state/koreader-extraction
KOREADER_PORT_SCRIPT=
KOREADER_PORT_TEMP=

load_runner_start_ticks() {
	local PROCESS_STAT_RECORD PROCESS_STAT_TAIL
	[ -r "$1" ] || return 1
	IFS= read -r PROCESS_STAT_RECORD <"$1" || return 1
	case "$PROCESS_STAT_RECORD" in
		*") "*) PROCESS_STAT_TAIL=${PROCESS_STAT_RECORD##*) } ;;
		*) return 1 ;;
	esac
	set -- $PROCESS_STAT_TAIL
	[ "$#" -ge 20 ] || return 1
	RUNNER_START_TICKS=${20}
}

load_launch_request() {
	[ -s "$REQUEST" ] || { PATH_REJECTION=missing; return 1; }
	EXTRA_REQUEST_LINE=0
	TRAILING_REQUEST_LINE=
	KIND=
	REQUESTED_CORE=
	NAME=
	HOST_PATH=
	REQUEST_KIND_OK=0
	REQUEST_CORE_OK=0
	REQUEST_NAME_OK=0
	REQUEST_HOST_OK=0
	{
		if IFS= read -r KIND; then REQUEST_KIND_OK=1; fi
		if IFS= read -r REQUESTED_CORE; then REQUEST_CORE_OK=1; fi
		if IFS= read -r NAME; then REQUEST_NAME_OK=1; fi
		if IFS= read -r HOST_PATH; then REQUEST_HOST_OK=1; fi
		if IFS= read -r TRAILING_REQUEST_LINE ||
			[ -n "$TRAILING_REQUEST_LINE" ]; then
			EXTRA_REQUEST_LINE=1
		fi
	} <"$REQUEST"
	if [ "$REQUEST_KIND_OK$REQUEST_CORE_OK$REQUEST_NAME_OK$REQUEST_HOST_OK" \
		!= 1111 ]; then
		PATH_REJECTION='malformed request record'
		return 1
	fi
	validate_host_path "$EXTRA_REQUEST_LINE" || return 1
	CONTENT=$HOST_PATH
	return 0
}

select_session_mode() {
	case "$REQUEST" in
		--portmaster) SESSION_MODE=portmaster ;;
		*) SESSION_MODE=content ;;
	esac
}

if [ "${BIRD_TEST_SESSION_MODE:-0}" = 1 ]; then
	REQUEST=${BIRD_TEST_SESSION_REQUEST:-}
	select_session_mode
	printf '%s\n' "$SESSION_MODE"
	exit 0
fi

if [ "${BIRD_TEST_PARSE_LAUNCH_REQUEST:-0}" = 1 ]; then
	REQUEST=${BIRD_TEST_REQUEST_PATH:-}
	load_launch_request
	exit $?
fi

[ -d "$LOG_DIR" ] && [ -d "$SESSION_DIR" ] || \
	mkdir -p "$LOG_DIR" /run/bird "$SESSION_DIR"

select_session_mode
if [ "$SESSION_MODE" = content ]; then
	if ! load_launch_request; then
		printf 'Rejected Bird content path (%s): %s\n' \
			"$PATH_REJECTION" "$HOST_PATH" >"$LOG"
		exit 1
	fi
fi

IFS= read -r BOOT_ID_FULL </proc/sys/kernel/random/boot_id || BOOT_ID_FULL=unknown
BOOT_ID=${BOOT_ID_FULL:0:8}
[ -n "$BOOT_ID" ] || BOOT_ID=boot
load_runner_start_ticks "$PROCESS_PROC_ROOT/$$/stat" || RUNNER_START_TICKS=unknown
[ -n "$RUNNER_START_TICKS" ] || RUNNER_START_TICKS=unknown
SESSION_TOKEN=${BOOT_ID}-$$-${RUNNER_START_TICKS}
SESSION_RECORD=$SESSION_DIR/$SESSION_TOKEN.session
RUNNER_STATE=/run/bird/content-runner-$SESSION_TOKEN.state
SCOPE_START_GATE=/run/bird/content-scope-$SESSION_TOKEN.start
SCOPE_START_READY=/run/bird/content-scope-$SESSION_TOKEN.ready
SCOPE_START_CANCEL=/run/bird/content-scope-$SESSION_TOKEN.cancel
KOREADER_PORT_SCRIPT=/run/bird/ports/KOReader-$SESSION_TOKEN.sh
KOREADER_PORT_TEMP=$KOREADER_PORT_SCRIPT.tmp
read_uptime
SESSION_TICK=${BIRD_UPTIME_VALUE/./}
case "$SESSION_MODE" in
	content) SESSION_KIND=kind$KIND ;;
	portmaster) SESSION_KIND=portmaster ;;
esac
SESSION_LOG=$LOG_DIR/stock-root-content-$BOOT_ID-$SESSION_TICK-$SESSION_KIND.log

session_lock() {
	[ "$SESSION_LOCK_HELD" -eq 0 ] || return 0
	exec 8>"$SESSION_LOCK" || return 1
	flock -x 8 || { exec 8>&-; return 1; }
	SESSION_LOCK_HELD=1
}

session_unlock() {
	[ "$SESSION_LOCK_HELD" -eq 1 ] || return 0
	flock -u 8 2>/dev/null || :
	exec 8>&-
	SESSION_LOCK_HELD=0
}

resource_lock() {
	RESOURCE_LOCK_REQUEST=$1
	if [ "$RESOURCE_LOCK_HELD" -eq 1 ]; then
		[ "$RESOURCE_LOCK_PATH" = "$RESOURCE_LOCK_REQUEST" ]
		return $?
	fi
	RESOURCE_LOCK_PATH=$RESOURCE_LOCK_REQUEST
	exec 9>"$RESOURCE_LOCK_PATH" || return 1
	flock -x 9 || { exec 9>&-; return 1; }
	RESOURCE_LOCK_HELD=1
}

sway_lock() {
	resource_lock "$SWAY_LOCK"
}

network_lock() {
	resource_lock "$NETWORK_LOCK"
}

resource_unlock() {
	[ "$RESOURCE_LOCK_HELD" -eq 1 ] || return 0
	flock -u 9 2>/dev/null || :
	exec 9>&-
	RESOURCE_LOCK_HELD=0
	RESOURCE_LOCK_PATH=
}

owner_matches() {
	OWNER_FILE=$1
	[ -s "$OWNER_FILE" ] || return 1
	IFS= read -r OWNER_TOKEN <"$OWNER_FILE" || return 1
	[ "$OWNER_TOKEN" = "$SESSION_TOKEN" ]
}

owner_relation() {
	OWNER_RELATION=unknown
	OWNER_TOKEN=
	OWNER_FILE=$1
	[ -s "$OWNER_FILE" ] || return 0
	IFS= read -r OWNER_TOKEN <"$OWNER_FILE" || return 0
	[ -n "$OWNER_TOKEN" ] || return 0
	if [ "$OWNER_TOKEN" = "$SESSION_TOKEN" ]; then
		OWNER_RELATION=ours
	else
		OWNER_RELATION=transferred
	fi
}

claim_owner() {
	OWNER_FILE=$1
	TMP=$OWNER_FILE.tmp.$$
	if printf '%s\n' "$SESSION_TOKEN" >"$TMP" && \
		mv -f "$TMP" "$OWNER_FILE"; then
		return 0
	fi
	rm -f "$TMP" 2>/dev/null || :
	return 1
}

remove_owned_token() {
	OWNER_FILE=$1
	owner_matches "$OWNER_FILE" || return 1
	rm -f "$OWNER_FILE"
}

rollback_sway_start() {
	if ! stop_sway; then
		printf '%s\n' 'Bird Sway startup rollback unresolved; cleanup retained'
	fi
	return 1
}

start_sway_request() {
	# graphical.target normally owns seatd, but an early queued selection can
	# reach this path while that target is still starting. Join the fixed seat
	# provider before publishing compositor ownership.
	if ! systemctl start seatd.service 8>&- 9>&-; then
		printf '%s\n' 'Bird Sway start failed stage=seatd'
		return 1
	fi
	content_stage sway-owner-claim
	sway_lock || return 1
	if ! claim_owner "$SWAY_OWNER"; then
		resource_unlock
		return 1
	fi
	# Ownership is published while holding the cross-session lock. An older
	# crash guard must either finish first or observe this newer token and leave
	# the compositor alone.
	SWAY_OWNED=1
	if ! publish_runner_state 1; then
		SWAY_OWNED=0
		remove_owned_token "$SWAY_OWNER" || :
		resource_unlock
		return 1
	fi
	if ! start_compositor_unit; then
		resource_unlock
		printf '%s\n' 'Bird Sway start failed stage=service'
		rollback_sway_start
		return 1
	fi
	resource_unlock
	return 0
}

# The kiosk is a transient unit: nothing to install in SYSTEM and no daemon
# reload. Like sway.sh, it provides a session bus when none exists; both live
# in the unit's cgroup and stop with it.
start_compositor_unit() {
	if [ "$COMPOSITOR_UNIT" = sway.service ]; then
		systemctl start --no-block sway.service 8>&- 9>&-
		return $?
	fi
	rm -f "$KIOSK_READY" || return 1
	"$TIMEOUT_PROGRAM" --signal=TERM --kill-after=1s 3s \
		/usr/bin/systemd-run --quiet --collect --no-block \
		--expand-environment=no --unit="$KIOSK_UNIT" \
		--description='birdOS kiosk compositor' \
		--setenv=HOME=/storage \
		--setenv=XDG_RUNTIME_DIR=/var/run/0-runtime-dir \
		--setenv=WLR_DRM_DEVICES=/dev/dri/card1 \
		--setenv=WLR_BACKENDS=drm,libinput \
		--setenv=WLR_LIBINPUT_NO_DEVICES=1 \
		--setenv=XKB_CONFIG_ROOT=/usr/share/X11/xkb \
		-- /bin/sh -c "$KIOSK_SHELL" "$KIOSK_PROGRAM" 8>&- 9>&-
}

compositor_ready() {
	if [ "$COMPOSITOR_UNIT" = sway.service ]; then
		[ -S "$SWAY_SOCKET" ]
	else
		[ -e "$KIOSK_READY" ]
	fi
}

# Sway's start job runs asynchronously. Callers may overlap independent
# session preparation (audio, D-Bus) between the request and this wait.
wait_sway_ready() {
	local attempt=0
	while [ "$attempt" -lt 200 ]; do
		if compositor_ready; then
			if [ "$COMPOSITOR_UNIT" = sway.service ]; then
				content_stage sway-ready
			else
				content_stage kiosk-ready
			fi
			return 0
		fi
		attempt=$((attempt + 1))
		usleep 25000
	done
	printf '%s\n' 'Bird Sway start failed stage=socket-timeout'
	rollback_sway_start
	return 1
}

start_sway() {
	start_sway_request && wait_sway_ready
}

ensure_content_services() {
	# Bird can be selected before the background compatibility graph completes.
	# Join only the services every proven application session actually needs.
	# D-Bus is a completed barrier: the pinned audio units do not express that
	# ordering themselves, so merging these transactions is not equivalent.
	systemctl start dbus.service 8>&- 9>&- || return 1
	# One process carries all audio (docs/AUDIO_SESSION.md).
	systemctl start pipewire.service 8>&- 9>&- || return 1
	# The writable ROCKNIX image can persist a muted internal route even while
	# every audio service, app stream and ALSA control looks healthy. Reapply the
	# saved Bird volume and explicitly clear that route mute before every app.
	# RetroArch opens audio most of a second after this point, and the restore
	# never refuses a launch, so a direct launch does not wait for it.
	if [ "$DISPLAY_PATH" = kms ]; then
		"$TIMEOUT_PROGRAM" --signal=TERM --kill-after=1s 3s \
			/flash/bird/bird-volume.sh restore "$SESSION_TOKEN" 8>&- 9>&- &
		VOLUME_PID=$!
		VOLUME_START=$(process_start_ticks "$VOLUME_PID") || VOLUME_START=
	else
		"$TIMEOUT_PROGRAM" --signal=TERM --kill-after=1s 3s \
			/flash/bird/bird-volume.sh restore "$SESSION_TOKEN" \
			8>&- 9>&- || return 1
	fi
	content_stage services-ready
}

# RetroArch drives the panel directly through its KMS/EGL context when no
# Wayland socket exists, so its sessions skip Sway's start and teardown on both
# launch and return. Standalone providers and PortMaster use a compositor.
# The developer flag restores Sway for RetroArch without a rebuild (A/B runs).
select_display_path() {
	# The immutable request determines both display ownership and the later
	# provider command. Resolve it once, even when joining a live compositor.
	BIRD_PLATFORM= BIRD_EMULATOR= BIRD_CORE= BIRD_ARCH_READER= BIRD_ARCH_READY=
	unset BIRD_PROVIDER_ID BIRD_PROVIDER_CORE BIRD_PROVIDER_DIR BIRD_PROVIDER_STATES BIRD_PROVIDER_SAVES
	case "$SESSION_MODE:${KIND:-}" in
		content:1|content:2|content:4|content:5)
			read -r BIRD_PLATFORM BIRD_EMULATOR BIRD_CORE < <(rocknix_tuple) ||
				BIRD_EMULATOR=
			[ "$BIRD_EMULATOR" != retroarch ] ||
				BIRD_CORE=$(chosen_core "$HOST_PATH" "$BIRD_CORE")
			;;
	esac
	# A compositor still running from another session keeps its own kind so
	# the ownership-transfer path joins it instead of racing it for DRM.
	if [ -S "$SWAY_SOCKET" ]; then
		select_compositor sway
		return 0
	fi
	if [ -e "$KIOSK_READY" ]; then
		select_compositor kiosk
		return 0
	fi
	select_compositor_default
	[ ! -e "$SWAY_OWNER" ] || return 0
	[ "$BIRD_EMULATOR" = retroarch ] || return 0
	if [ -e "$RETROARCH_SWAY_FLAG" ]; then
		select_compositor sway
	else
		DISPLAY_PATH=kms
	fi
}

# Every provider that needs a display server gets Bird's kiosk compositor.
# Sway remains installed: the developer flag (or a missing kiosk binary)
# selects it without a rebuild.
select_compositor_default() {
	if [ -x "$KIOSK_PROGRAM" ] && [ ! -e "$COMPOSITOR_SWAY_FLAG" ]; then
		select_compositor kiosk
	else
		select_compositor sway
	fi
}

select_compositor() {
	DISPLAY_PATH=$1
	case "$1" in
		kiosk) COMPOSITOR_UNIT=$KIOSK_UNIT ;;
		*) COMPOSITOR_UNIT=sway.service ;;
	esac
}

# RetroArch shows Bird's volume/brightness messages itself on the KMS path:
# while it is DRM master no other process can put pixels on any plane. Its UDP
# command interface (SHOW_MSG) carries them. The key is persistent, so after
# the first launch this is a read-only check with no card write.
set_retroarch_key() {
	RA_KEY=$1
	RA_VALUE=$2
	[[ $RA_CURRENT == *$'\n'"$RA_KEY = \"$RA_VALUE\""$'\n'* ]] && return 0
	if [[ $RA_CURRENT == *$'\n'"$RA_KEY = "* ]]; then
		sed "s/^$RA_KEY = .*/$RA_KEY = \"$RA_VALUE\"/" "$RETROARCH_CONFIG" \
			>"$RETROARCH_CONFIG.bird.$$" &&
			mv -f "$RETROARCH_CONFIG.bird.$$" "$RETROARCH_CONFIG"
	else
		printf '%s = "%s"\n' "$RA_KEY" "$RA_VALUE" >>"$RETROARCH_CONFIG"
	fi
}

prepare_retroarch_osd() {
	# One read for four distinct keys. A repair only touches that key, so
	# the snapshot remains valid for the rest of this launch.
	local RA_CURRENT
	BIRD_ARCH_READY=
	if [ ! -f "$RETROARCH_CONFIG" ] || ! RA_CURRENT=$(<"$RETROARCH_CONFIG"); then
		printf '%s\n' 'Bird RetroArch config unavailable'
		rm -f "$OSD_TARGET" 2>/dev/null || :
		return 0
	fi
	RA_CURRENT=$'\n'$RA_CURRENT$'\n'
	# The stock root never advertises this source-frontend contract.
	# Keep explicit player binds, save-on-exit and layered configs on
	# the original path. Reuse the KMS snapshot for this decision.
	if [[ -n ${BIRD_ARCH_READER:-} && ${J_CONF:-} == /storage/.config/system/configs/system.cfg &&
		$BIRD_ARCH_READER == "$(declare -f get_setting)" &&
		$RA_CURRENT == *$'\nconfig_save_on_exit = "false"\n'* &&
		$RA_CURRENT != *'#include'* && $RA_CURRENT != *'#reference'* &&
		! ${RA_CURRENT/$'\nconfig_save_on_exit = "false"\n'/$'\n'} =~ $'\n'[[:blank:]]*(config_save_on_exit|input_player[0-9]) ]]; then
		BIRD_ARCH_READY=1
	fi
	# ROCKNIX's 640x480 request has no matching KMS mode on this 720x480 panel,
	# so RetroArch aborts; zero selects the panel's preferred mode.
	set_retroarch_key video_fullscreen_x 0 &&
		set_retroarch_key video_fullscreen_y 0 ||
		printf '%s\n' 'Bird RetroArch panel mode unavailable'
	set_retroarch_key network_cmd_enable true &&
		set_retroarch_key network_cmd_port 55355 &&
		printf '%s\n' retroarch >"$OSD_TARGET" || {
			printf '%s\n' 'Bird RetroArch OSD commands unavailable'
			rm -f "$OSD_TARGET" 2>/dev/null || :
		}
	return 0
}

# Prepare the shared provider while the compositor is starting. This stays
# in the guarded runner, after audio and before the readiness barrier. No
# network lease or application scope may start until the display is ready.
prepare_port_launch() {
	if [ "$SESSION_MODE" = portmaster ]; then
		prepare_portmaster_python_cache || return 1
		printf '%s\n' 'Bird portmaster prepare start'
		local PORT_PREP_STATUS=0
		"$PORT_PREP" || PORT_PREP_STATUS=$?
		printf 'Bird portmaster prepare status=%s uptime=' "$PORT_PREP_STATUS"
		uptime_now
		[ "$PORT_PREP_STATUS" -eq 0 ] || return "$PORT_PREP_STATUS"
	elif [ "$KIND" = 3 ]; then
		prepare_portmaster_python_cache || return 1
		"$PORT_PREP" || return 1
	else
		return 0
	fi
	PORTS_PREPARED=1
}

start_display_and_services() {
	# Split images already bound their verified pair. Fixed source images
	# provide the same identity at construction. Leave legacy cards alone.
	if [ "${BIRD_EMULATOR:-}" = retroarch ]; then
		if [[ -d /usr/lib/bird/core-id && ( -e /storage/bird-data/Bird/state/save-profile ||
			-L /storage/bird-data/Bird/state/save-profile ) ]]; then
			[[ $BIRD_CORE =~ ^[a-zA-Z0-9_]+$ && -z ${BIRD_PROVIDER_DIR:-} ]] || return 1
			IFS= read -r BIRD_PROVIDER_ID <"/usr/lib/bird/core-id/$BIRD_CORE" || return 1
			export BIRD_PROVIDER_ID BIRD_PROVIDER_DIR=/usr/lib/libretro BIRD_PROVIDER_CORE=$BIRD_CORE
		fi
		if [ -n "${BIRD_PROVIDER_DIR:-}" ]; then
			[ -s "$BIRD_PROVIDER_DIR/${BIRD_CORE}_libretro.so" ] &&
				[ -s "$BIRD_PROVIDER_DIR/${BIRD_CORE}_libretro.info" ] &&
				[ -f /storage/bird-data/Bird/state/save-profile ] || return 1
		fi
	fi
	PORTS_PREPARED=0
	if [ "$DISPLAY_PATH" = kms ]; then
		content_stage kms-direct
		prepare_retroarch_osd
		content_stage services-start
		ensure_content_services
		return $?
	fi
	content_stage sway-start-request
	printf 'compositor_unit=%s\n' "$COMPOSITOR_UNIT"
	if [ "$DISPLAY_PATH" = kiosk ]; then
		printf '%s\n' kiosk >"$OSD_TARGET" 2>/dev/null || :
	fi
	start_sway_request || return 1
	# Audio and D-Bus do not depend on the compositor. Prepare them while
	# Sway initializes; a failure here leaves Sway owned for normal cleanup.
	content_stage services-start
	ensure_content_services || return 1
	prepare_port_launch || return $?
	wait_sway_ready
}

stop_sway() {
	[ "$SWAY_OWNED" -eq 1 ] || return 0
	sway_lock || return 1
	owner_relation "$SWAY_OWNER"
	if [ "$OWNER_RELATION" = transferred ]; then
		# Ownership was deliberately transferred to a newer session.
		SWAY_OWNED=0
		if ! publish_runner_state 1; then
			SWAY_OWNED=1
			resource_unlock
			return 1
		fi
		resource_unlock
		return 0
	fi
	if [ "$OWNER_RELATION" != ours ]; then
		resource_unlock
		return 1
	fi
	content_stage sway-stop-request
	systemctl stop --no-block "$COMPOSITOR_UNIT" 8>&- 9>&- || :
	for _ in $(seq 1 100); do
		if sway_stopped_confirmed; then
			SWAY_OWNED=0
			if ! publish_runner_state 1; then
				SWAY_OWNED=1
				resource_unlock
				return 1
			fi
			if ! remove_owned_token "$SWAY_OWNER"; then
				SWAY_OWNED=1
				publish_runner_state 1 || :
				resource_unlock
				return 1
			fi
			resource_unlock
			return 0
		fi
		usleep 20000
	done
	systemctl kill --kill-whom=all --signal=KILL "$COMPOSITOR_UNIT" \
		8>&- 9>&- 2>/dev/null || :
	systemctl stop --no-block "$COMPOSITOR_UNIT" 8>&- 9>&- 2>/dev/null || :
	for _ in $(seq 1 50); do
		if sway_stopped_confirmed; then
			SWAY_OWNED=0
			if ! publish_runner_state 1; then
				SWAY_OWNED=1
				resource_unlock
				return 1
			fi
			if ! remove_owned_token "$SWAY_OWNER"; then
				SWAY_OWNED=1
				publish_runner_state 1 || :
				resource_unlock
				return 1
			fi
			resource_unlock
			return 0
		fi
		usleep 20000
	done
	publish_runner_state 1 || :
	resource_unlock
	return 1
}

# A core that can't start without a BIOS file the card lacks only drops back to
# the menu. Name the file instead. Only cores that refuse to start are listed, and
# any one of the names a core accepts is enough, so no game that would run is held.
bios_any() {
	local file
	for file; do
		[ ! -e "${BIRD_BIOS_DIR:-/storage/roms/bios}/$file" ] || return 0
	done
	return 1
}

missing_bios() {
	BIOS_NEEDED=
	case "$BIRD_CORE" in
		hatari) bios_any tos.img || BIOS_NEEDED='tos.img' ;;
		px68k)
			bios_any keropi/iplrom.dat keropi/iplrom30.dat keropi/iplromco.dat keropi/iplromxv.dat &&
				bios_any keropi/cgrom.dat keropi/cgrom.tmp || BIOS_NEEDED='keropi/iplrom.dat and keropi/cgrom.dat' ;;
		o2em) bios_any o2rom.bin c52.bin g7400.bin jopac.bin || BIOS_NEEDED='o2rom.bin' ;;
		freechaf)
			bios_any sl31253.bin sl90025.bin && bios_any sl31254.bin || BIOS_NEEDED='sl31253.bin and sl31254.bin' ;;
		freeintv) bios_any exec.bin && bios_any grom.bin || BIOS_NEEDED='exec.bin and grom.bin' ;;
		quasi88)
			bios_any quasi88/n88.rom n88.rom || BIOS_NEEDED='quasi88/n88.rom' ;;
		np2kai) bios_any np2kai/bios.rom && bios_any np2kai/font.bmp np2kai/FONT.ROM np2kai/font.rom || BIOS_NEEDED='np2kai/bios.rom and np2kai/font.bmp' ;;
		opera) bios_any panafz1.bin panafz10.bin panafz10-norsa.bin panafz10e-anvil.bin panafz10e-anvil-norsa.bin panafz1j.bin panafz1j-norsa.bin goldstar.bin sanyotry.bin 3do_arcade_saot.bin || BIOS_NEEDED='panafz10.bin' ;;
		applewin)
			bios_any apple2/Apple2e_Enhanced.rom && bios_any apple2/Apple2e_Enhanced_Video.rom && bios_any apple2/DISK2.rom ||
				BIOS_NEEDED='apple2/Apple2e_Enhanced.rom, apple2/Apple2e_Enhanced_Video.rom and apple2/DISK2.rom' ;;
		handy) bios_any lynxboot.img || BIOS_NEEDED='lynxboot.img' ;;
		gearcoleco) bios_any colecovision.rom || BIOS_NEEDED='colecovision.rom' ;;
		beetle_pce_fast)
			case "$CONTENT" in
				*.[cC][uU][eE]|*.[cC][hH][dD]|*.[cC][cC][dD]|*.[mM]3[uU])
					bios_any syscard3.pce syscard2.pce syscard1.pce gexpress.pce || BIOS_NEEDED='syscard3.pce' ;;
			esac ;;
		genesis_plus_gx|picodrive)
			[ "$BIRD_PLATFORM" != segacd ] ||
				bios_any bios_CD_U.bin bios_CD_E.bin bios_CD_J.bin || BIOS_NEEDED='bios_CD_U.bin' ;;
	esac
	[ -n "$BIOS_NEEDED" ]
}

# A disc list that names a file which isn't there drops back to the menu just as
# silently. Only the first file it names is looked at: without that no core can
# start, while a later track or disc may be done without. A file beside the list
# under its own name counts too, since some cores look for that.
missing_disc_file() { # disc-list
	local list=$1 line name= folder stem
	DISC_NEEDED=
	case "$list" in
		*.[cC][uU][eE]|*.[gG][dD][iI]|*.[mM]3[uU]) ;;
		*) return 1 ;;
	esac
	[ -r "$list" ] || return 1
	while IFS= read -r line || [ -n "$line" ]; do
		line=${line%$'\r'}
		line=${line#$'\xef\xbb\xbf'}
		case "$list" in
			*.[cC][uU][eE])
				[[ $line =~ ^[[:space:]]*[Ff][Ii][Ll][Ee][[:space:]]+(\"([^\"]+)\"|([^[:space:]]+)) ]] || continue
				name=${BASH_REMATCH[2]:-${BASH_REMATCH[3]}} ;;
			*.[gG][dD][iI])
				[[ $line =~ ^[[:space:]]*[0-9]+[[:space:]]+[0-9]+[[:space:]]+[0-9]+[[:space:]]+[0-9]+[[:space:]]+(\"([^\"]+)\"|([^[:space:]]+)) ]] || continue
				name=${BASH_REMATCH[2]:-${BASH_REMATCH[3]}} ;;
			*)
				case "$line" in ''|'#'*) continue ;; esac
				name=${line%%|*} ;;
		esac
		break
	done <"$list"
	[ -n "$name" ] || return 1
	name=${name//\\//}
	folder=${list%/*}
	stem=${list%.*}
	[[ $name == /* ]] || name=$folder/$name
	if [ -e "$name" ]; then
		# A list of discs may name a cue sheet whose own file is missing.
		[[ $list == *.[mM]3[uU] && $name == *.[cC][uU][eE] ]] || return 1
		missing_disc_file "$name"
		return
	fi
	[ ! -e "$stem.bin" ] && [ ! -e "$stem.img" ] && [ ! -e "$stem.iso" ] || return 1
	DISC_NEEDED=${name##*/}
}

prepare_fmsx_bios() {
	SOURCE='/storage/roms/bios/Machines/Shared Roms'
	for BIOS in MSX MSX2 MSX2EXT MSX2P MSX2PEXT KANJI; do
		[ -f "/storage/roms/bios/$BIOS.ROM" ] ||
			cp "$SOURCE/$BIOS.rom" "/storage/roms/bios/$BIOS.ROM" || return 1
	done
}

scope_query_property() {
	PROPERTY=$1
	UNIT=$2
	SCOPE_QUERY_RESULT=unknown
	SCOPE_QUERY_VALUE=
	PROPERTY_QUERY_OK=0
	if SCOPE_QUERY_VALUE=$(systemctl show --property="$PROPERTY" --value \
		"$UNIT" 8>&- 9>&- 2>/dev/null); then
		PROPERTY_QUERY_OK=1
		if [ -n "$SCOPE_QUERY_VALUE" ]; then
			SCOPE_QUERY_RESULT=present
			return 0
		fi
	fi

	scope_query_property_fallback "$UNIT"
}

# Finish an empty/failed property observation without repeating that request.
# Callers set PROPERTY_QUERY_OK and preserve its result/value classification.
scope_query_property_fallback() {
	UNIT=$1
	# systemctl may successfully print an empty property for an unloaded unit.
	# LoadState=not-found or a successful exact list with no unit are the only
	# confirmations; every bus/query error remains unknown.
	if LOAD_STATE=$(systemctl show --property=LoadState --value "$UNIT" \
		8>&- 9>&- 2>/dev/null); then
		case "$LOAD_STATE" in
			not-found) SCOPE_QUERY_RESULT=not-found; return 0 ;;
			'') ;;
			*)
				[ "$PROPERTY_QUERY_OK" -eq 0 ] || SCOPE_QUERY_RESULT=present
				return 0
				;;
		esac
	fi
	if UNIT_LIST=$(systemctl list-units --all --full --plain --no-legend \
		"$UNIT" 8>&- 9>&- 2>/dev/null); then
		UNIT_FOUND=0
		while IFS=' ' read -r LISTED_UNIT _; do
			[ "$LISTED_UNIT" = "$UNIT" ] && UNIT_FOUND=1
		done <<EOF
$UNIT_LIST
EOF
		[ "$UNIT_FOUND" -eq 1 ] || SCOPE_QUERY_RESULT=not-found
	fi
	return 0
}

sway_stopped_confirmed() {
	if [ "$COMPOSITOR_UNIT" = sway.service ]; then
		[ ! -S "$SWAY_SOCKET" ] || return 1
	fi
	scope_query_property ActiveState "$COMPOSITOR_UNIT"
	case "$SCOPE_QUERY_RESULT:$SCOPE_QUERY_VALUE" in
		not-found:*|present:inactive|present:failed) ;;
		*) return 1 ;;
	esac
	# A killed kiosk cannot remove its readiness file; the unit state is proof.
	[ "$COMPOSITOR_UNIT" = sway.service ] || rm -f "$KIOSK_READY" || return 1
	return 0
}

# Return 0 only for this exact invocation, 1 for confirmed gone/replaced, and
# 2 when systemd cannot currently prove either state.
scope_identity_status() {
	[ -n "$SCOPE_UNIT" ] || return 2
	scope_query_property InvocationID "$SCOPE_UNIT"
	case "$SCOPE_QUERY_RESULT" in
		not-found) return 1 ;;
		unknown) return 2 ;;
	esac
	CURRENT_INVOCATION=$SCOPE_QUERY_VALUE
	case "$CURRENT_INVOCATION" in
		00000000000000000000000000000000|*[!0-9a-fA-F]*|'') return 2 ;;
	esac
	[ "${#CURRENT_INVOCATION}" -eq 32 ] || return 2
	if [ -z "$SCOPE_INVOCATION" ]; then
		SCOPE_INVOCATION=$CURRENT_INVOCATION
		write_scope_metadata active || return 2
	fi
	[ "$CURRENT_INVOCATION" = "$SCOPE_INVOCATION" ] && return 0
	return 1
}

# A healthy observation needs both identity and activity. Read their named
# properties in one bounded manager request. Malformed replies are unknown.
# A failed request keeps only the established not-found confirmation path,
# without retrying the failed identity request. Return 3 before adoption only.
scope_activity_snapshot() {
    [ -n "$SCOPE_UNIT" ] && [ -n "$SCOPE_INVOCATION" ] || return 3
    if [ -x "${SCOPE_CLIENT:-}" ]; then
        "$SCOPE_CLIENT" "${1:-active}" "$SCOPE_UNIT" "$SCOPE_INVOCATION" 8>&- 9>&-
        case $? in 0) return 0 ;; 1) return 1 ;; *) return 2 ;; esac
    fi
    SCOPE_SNAPSHOT=
    if ! SCOPE_SNAPSHOT=$(systemctl show --property=InvocationID \
        --property=ActiveState --property=LoadState --all "$SCOPE_UNIT" \
        8>&- 9>&- 2>/dev/null); then
        SCOPE_QUERY_RESULT=unknown
        SCOPE_QUERY_VALUE=
        PROPERTY_QUERY_OK=0
        scope_query_property_fallback "$SCOPE_UNIT"
        [ "$SCOPE_QUERY_RESULT" = not-found ] && return 1
        return 2
    fi
    SNAPSHOT_INVOCATION=
    SNAPSHOT_ACTIVE=
    SNAPSHOT_LOAD=
    SNAPSHOT_SEEN_ID=0
    SNAPSHOT_SEEN_ACTIVE=0
    SNAPSHOT_SEEN_LOAD=0
    while IFS= read -r SNAPSHOT_LINE; do
        case "$SNAPSHOT_LINE" in
            InvocationID=*)
                [ "$SNAPSHOT_SEEN_ID" -eq 0 ] || return 2
                SNAPSHOT_SEEN_ID=1
                SNAPSHOT_INVOCATION=${SNAPSHOT_LINE#InvocationID=}
                ;;
            ActiveState=*)
                [ "$SNAPSHOT_SEEN_ACTIVE" -eq 0 ] || return 2
                SNAPSHOT_SEEN_ACTIVE=1
                SNAPSHOT_ACTIVE=${SNAPSHOT_LINE#ActiveState=}
                ;;
            LoadState=*)
                [ "$SNAPSHOT_SEEN_LOAD" -eq 0 ] || return 2
                SNAPSHOT_SEEN_LOAD=1
                SNAPSHOT_LOAD=${SNAPSHOT_LINE#LoadState=}
                ;;
            *) return 2 ;;
        esac
    done <<EOF
$SCOPE_SNAPSHOT
EOF
    [ "$SNAPSHOT_SEEN_ID$SNAPSHOT_SEEN_ACTIVE$SNAPSHOT_SEEN_LOAD" = 111 ] || return 2
    if [ -z "$SNAPSHOT_INVOCATION" ] && [ "$SNAPSHOT_LOAD" = not-found ]; then
        return 1
    fi
    case "$SNAPSHOT_INVOCATION" in
        00000000000000000000000000000000|*[!0-9a-fA-F]*|'') return 2 ;;
    esac
    [ "${#SNAPSHOT_INVOCATION}" -eq 32 ] || return 2
    [ "$SNAPSHOT_INVOCATION" = "$SCOPE_INVOCATION" ] || return 1
    case "$SNAPSHOT_ACTIVE" in
        active|activating|deactivating|reloading) return 0 ;;
        inactive) return 1 ;;
        '') return 2 ;;
        *) return 2 ;;
    esac
}

# Return 0 active, 1 confirmed inactive/gone/replaced, 2 query unknown.
scope_activity_status() {
    if scope_activity_snapshot "$@"; then
        return 0
    else
        SNAPSHOT_STATUS=$?
        [ "$SNAPSHOT_STATUS" -eq 3 ] || return "$SNAPSHOT_STATUS"
    fi
	scope_identity_status
	IDENTITY_STATUS=$?
	[ "$IDENTITY_STATUS" -eq 0 ] || return "$IDENTITY_STATUS"
	scope_query_property ActiveState "$SCOPE_UNIT"
	case "$SCOPE_QUERY_RESULT" in
		not-found) return 1 ;;
		unknown) return 2 ;;
	esac
	case "$SCOPE_QUERY_VALUE" in
		active|activating|deactivating|reloading) return 0 ;;
		inactive) return 1 ;;
		*) return 2 ;;
	esac
}

write_scope_metadata() {
	STATE=$1
	if [ "$STATE" = active ]; then
		if [ -n "${2:-}" ]; then
			SCOPE_CONTROL_GROUP=$2
		else
			scope_query_property ControlGroup "$SCOPE_UNIT"
			[ "$SCOPE_QUERY_RESULT" = present ] || return 1
			SCOPE_CONTROL_GROUP=$SCOPE_QUERY_VALUE
		fi
		case "$SCOPE_CONTROL_GROUP" in
			/*) ;;
			*) return 1 ;;
		esac
	fi
	TMP=$SESSION_RECORD.tmp.$$
	if ! (
		umask 077
		{
			printf '%s\n' 'version=2' 'boundary=systemd-scope'
			printf 'state=%s\n' "$STATE"
			printf 'session_token=%s\n' "$SESSION_TOKEN"
			printf 'boot_id=%s\n' "$BOOT_ID_FULL"
			printf 'unit=%s\n' "$SCOPE_UNIT"
			printf 'invocation_id=%s\n' "${SCOPE_INVOCATION:-pending}"
			printf 'control_group=%s\n' "$SCOPE_CONTROL_GROUP"
		} >"$TMP" && mv -f "$TMP" "$SESSION_RECORD"
	); then
		rm -f "$TMP" "$SESSION_PID.tmp.$$"
		return 1
	fi
	METADATA_LOCK_LOCAL=0
	if [ "$SESSION_LOCK_HELD" -eq 0 ]; then
		session_lock || return 1
		METADATA_LOCK_LOCAL=1
	fi
	if ! cp -f "$SESSION_RECORD" "$SESSION_PID.tmp.$$" || \
		! mv -f "$SESSION_PID.tmp.$$" "$SESSION_PID"; then
		rm -f "$SESSION_PID.tmp.$$" 2>/dev/null || :
		[ "$METADATA_LOCK_LOCAL" -eq 0 ] || session_unlock
		return 1
	fi
	[ "$METADATA_LOCK_LOCAL" -eq 0 ] || session_unlock
	return 0
}

scope_metadata_matches() {
	METADATA_FILE=$1
	[ -f "$METADATA_FILE" ] || return 1
	RECORDED_TOKEN=
	RECORDED_UNIT=
	RECORDED_INVOCATION=
	METADATA_TOKEN_FOUND=0
	METADATA_UNIT_FOUND=0
	METADATA_INVOCATION_FOUND=0
	while IFS= read -r METADATA_LINE || [ -n "$METADATA_LINE" ]; do
		case "$METADATA_LINE" in
			session_token=*)
				if [ "$METADATA_TOKEN_FOUND" -eq 0 ]; then
					RECORDED_TOKEN=${METADATA_LINE#session_token=}
					METADATA_TOKEN_FOUND=1
				fi
				;;
			unit=*)
				if [ "$METADATA_UNIT_FOUND" -eq 0 ]; then
					RECORDED_UNIT=${METADATA_LINE#unit=}
					METADATA_UNIT_FOUND=1
				fi
				;;
			invocation_id=*)
				if [ "$METADATA_INVOCATION_FOUND" -eq 0 ]; then
					RECORDED_INVOCATION=${METADATA_LINE#invocation_id=}
					METADATA_INVOCATION_FOUND=1
				fi
				;;
		esac
	done <"$METADATA_FILE"
	[ "$RECORDED_TOKEN" = "$SESSION_TOKEN" ] && \
		[ "$RECORDED_UNIT" = "$SCOPE_UNIT" ] && \
		{ [ "$RECORDED_INVOCATION" = "$SCOPE_INVOCATION" ] || \
			{ [ "$RECORDED_INVOCATION" = pending ] && \
				{ [ -z "$SCOPE_INVOCATION" ] || \
				  [ "${SCOPE_GONE_INVOCATION:-}" = "$SCOPE_INVOCATION" ]; }; }; }
}

discard_unlaunched_metadata() {
	DISCARD_LOCK_LOCAL=0
	if [ "$SESSION_LOCK_HELD" -eq 0 ]; then
		session_lock || return 1
		DISCARD_LOCK_LOCAL=1
	fi
	DISCARD_STATUS=0
	if scope_metadata_matches "$SESSION_PID"; then
		rm -f "$SESSION_PID" || DISCARD_STATUS=1
	fi
	if [ -e "$SESSION_RECORD" ]; then
		if scope_metadata_matches "$SESSION_RECORD"; then
			rm -f "$SESSION_RECORD" || DISCARD_STATUS=1
		else
			DISCARD_STATUS=1
		fi
	fi
	[ "$DISCARD_LOCK_LOCAL" -eq 0 ] || session_unlock
	[ "$DISCARD_STATUS" -eq 0 ]
}

remove_scope_metadata() {
	METADATA_LOCK_LOCAL=0
	if [ "$SESSION_LOCK_HELD" -eq 0 ]; then
		session_lock || return 1
		METADATA_LOCK_LOCAL=1
	fi
	# Revalidate immediately before either unlink. Unknown manager state keeps
	# both records for the runner guard or a later explicit exit attempt.
	# An invocation already confirmed gone can never become active again, so that
	# observation needs no second manager query.
	if [ -n "$SCOPE_INVOCATION" ] && \
		[ "${SCOPE_GONE_INVOCATION:-}" = "$SCOPE_INVOCATION" ]; then
		:
	elif [ -n "$SCOPE_INVOCATION" ]; then
		scope_activity_status
		ACTIVITY_STATUS=$?
		if [ "$ACTIVITY_STATUS" -ne 1 ]; then
			[ "$METADATA_LOCK_LOCAL" -eq 0 ] || session_unlock
			return 1
		fi
		# Allow the exact pending pointer left by a failed active write
		# only after confirming that the adopted invocation is gone.
		SCOPE_GONE_INVOCATION=$SCOPE_INVOCATION
	elif [ "${1:-}" != unlaunched ]; then
		scope_query_property InvocationID "$SCOPE_UNIT"
		if [ "$SCOPE_QUERY_RESULT" != not-found ]; then
			[ "$METADATA_LOCK_LOCAL" -eq 0 ] || session_unlock
			return 1
		fi
	fi
	# This path is token-specific. An existing mismatch means corrupt or partial
	# recovery data and must never be silently abandoned. The global pointer may
	# legitimately belong to a newer session and is handled separately below.
	if [ -e "$SESSION_RECORD" ] && \
		! scope_metadata_matches "$SESSION_RECORD"; then
		[ "$METADATA_LOCK_LOCAL" -eq 0 ] || session_unlock
		return 1
	fi
	EXACT_RECORD_PRESENT=0
	[ ! -e "$SESSION_RECORD" ] || EXACT_RECORD_PRESENT=1

	# Publish that no live scope can remain before deleting its recovery data.
	# If publication fails, the external guard must continue to expect and
	# revalidate the exact scope rather than assuming cleanup succeeded.
	if ! rm -f "$SCOPE_START_GATE" "$SCOPE_START_READY" \
		"$SCOPE_START_CANCEL" "$SCOPE_START_READY".tmp.*; then
		[ "$METADATA_LOCK_LOCAL" -eq 0 ] || session_unlock
		return 1
	fi
	SCOPE_EXPECTED=0
	if ! publish_runner_state 1; then
		SCOPE_EXPECTED=1
		[ "$METADATA_LOCK_LOCAL" -eq 0 ] || session_unlock
		return 1
	fi
	# The shared pointer is removed under the same lock used by every publisher,
	# so an old cleanup cannot unlink a newer session after checking its token.
	if scope_metadata_matches "$SESSION_PID"; then
		if ! rm -f "$SESSION_PID"; then
			if [ "$EXACT_RECORD_PRESENT" -eq 1 ]; then
				SCOPE_EXPECTED=1
				publish_runner_state 1 || :
			fi
			[ "$METADATA_LOCK_LOCAL" -eq 0 ] || session_unlock
			return 1
		fi
	fi
	# Delete the required token-specific record last. No subsequent operation can
	# restore scope_expected=1 and strand the strict crash guard without it.
	if [ "$EXACT_RECORD_PRESENT" -eq 1 ] && ! rm -f "$SESSION_RECORD"; then
		SCOPE_EXPECTED=1
		publish_runner_state 1 || :
		[ "$METADATA_LOCK_LOCAL" -eq 0 ] || session_unlock
		return 1
	fi
	[ "$METADATA_LOCK_LOCAL" -eq 0 ] || session_unlock
	return 0
}

runner_process_alive() {
	process_identity_alive "$SCOPE_RUNNER_PID" \
		"$SCOPE_RUNNER_START_TICKS"
}

signal_scope() {
	SIGNAL=$1
	scope_identity_status
	IDENTITY_STATUS=$?
	[ "$IDENTITY_STATUS" -eq 0 ] || return "$IDENTITY_STATUS"
	systemctl kill --kill-whom=all --signal="$SIGNAL" "$SCOPE_UNIT" \
		8>&- 9>&- 2>/dev/null || return 2
	return 0
}

wait_scope_inactive_bounded() {
	LIMIT=$1
	COUNT=0
	while [ "$COUNT" -lt "$LIMIT" ]; do
		scope_activity_status
		ACTIVITY_STATUS=$?
		case "$ACTIVITY_STATUS" in
			1) return 0 ;;
			2) return 2 ;;
		esac
		COUNT=$((COUNT + 1))
		usleep 10000
	done
	return 1
}

terminate_scope() {
	[ -n "$SCOPE_UNIT" ] || return 0
	TERMINATE_STATUS=0
	scope_activity_status
	ACTIVITY_STATUS=$?
	if [ "$ACTIVITY_STATUS" -eq 0 ] && [ -n "$SCOPE_INVOCATION" ] && \
		[ -x "${SCOPE_CLIENT:-}" ]; then
		# Even abnormal cleanup must preserve the save grace and target
		# the verified invocation if a unit name has been reused.
		"$SCOPE_CLIENT" stop "$SCOPE_UNIT" "$SCOPE_INVOCATION" 8>&- 9>&-
		ACTIVITY_STATUS=$?
		if [ "$ACTIVITY_STATUS" -eq 1 ]; then
			SCOPE_GONE_INVOCATION=$SCOPE_INVOCATION
		else
			ACTIVITY_STATUS=2
		fi
	fi
	case "$ACTIVITY_STATUS" in
		0)
			printf 'Bird content scope=%s action=term\n' "$SCOPE_UNIT"
			signal_scope TERM
			SIGNAL_STATUS=$?
			if [ "$SIGNAL_STATUS" -eq 2 ]; then
				TERMINATE_STATUS=1
			elif [ "$SIGNAL_STATUS" -eq 0 ]; then
				wait_scope_inactive_bounded 100
				WAIT_STATUS=$?
				if [ "$WAIT_STATUS" -eq 1 ]; then
					printf 'Bird content scope=%s action=kill\n' "$SCOPE_UNIT"
					signal_scope KILL
					SIGNAL_STATUS=$?
					[ "$SIGNAL_STATUS" -eq 1 ] || \
						wait_scope_inactive_bounded 100
					WAIT_STATUS=$?
				fi
				[ "$WAIT_STATUS" -eq 0 ] || TERMINATE_STATUS=1
			fi
			;;
		1) ;;
		2) TERMINATE_STATUS=1 ;;
	esac
	if [ "$TERMINATE_STATUS" -eq 0 ]; then
		if remove_scope_metadata; then
			SCOPE_UNIT=
			SCOPE_INVOCATION=
			SCOPE_CONTROL_GROUP=
			SCOPE_RUNNER_PID=
			SCOPE_RUNNER_START_TICKS=
		else
			TERMINATE_STATUS=1
		fi
	else
		printf 'Bird content scope=%s state=query-unknown-or-not-empty\n' \
			"$SCOPE_UNIT"
	fi
	return "$TERMINATE_STATUS"
}

wait_for_scope_registration() {
	# A gated provider cannot reach exec until its record is active.
	[ -z "$SCOPE_INVOCATION" ] || return 0

	COUNT=0
	while [ "$COUNT" -lt 100 ]; do
		scope_query_property InvocationID "$SCOPE_UNIT"
		case "$SCOPE_QUERY_RESULT:$SCOPE_QUERY_VALUE" in
			present:00000000000000000000000000000000|present:|unknown:*) ;;
			not-found:*)
				runner_process_alive || return 1
				;;
			present:*)
				SCOPE_INVOCATION=$SCOPE_QUERY_VALUE
				case "$SCOPE_INVOCATION" in
					*[!0-9a-fA-F]*|'') SCOPE_INVOCATION= ;;
					*) [ "${#SCOPE_INVOCATION}" -eq 32 ] && \
						write_scope_metadata active && return 0 ;;
				esac
				;;
		esac
		if ! runner_process_alive; then
			[ "$SCOPE_QUERY_RESULT" = not-found ] && return 1
			# The provider has exited but the manager cannot prove whether its
			# transient cgroup registered. Hand recovery to cleanup/the exact guard
			# instead of spinning forever in the foreground registration path.
			return 3
		fi
		COUNT=$((COUNT + 1))
		usleep 10000
	done
	return 2
}

process_stat_tail() {
	[ -r "$PROCESS_PROC_ROOT/$1/stat" ] || return 1
	IFS= read -r PROCESS_STAT_RECORD \
		<"$PROCESS_PROC_ROOT/$1/stat" || return 1
	case "$PROCESS_STAT_RECORD" in
		*") "*) PROCESS_STAT_TAIL=${PROCESS_STAT_RECORD##*) } ;;
		*) return 1 ;;
	esac
	[ -n "$PROCESS_STAT_TAIL" ]
}

process_start_ticks() {
	process_stat_tail "$1" || return 1
	set -- $PROCESS_STAT_TAIL
	[ "$#" -ge 20 ] || return 1
	printf '%s\n' "${20}"
}

process_pid_running() {
	process_stat_tail "$1" || return 1
	PROCESS_PID_STATE=${PROCESS_STAT_TAIL%% *}
	[ -n "$PROCESS_PID_STATE" ] && [ "$PROCESS_PID_STATE" != Z ]
}

process_identity_alive() {
	IDENTITY_PID=$1
	IDENTITY_START_TICKS=$2
	case "$IDENTITY_PID:$IDENTITY_START_TICKS" in
		*[!0-9:]*|:*) return 1 ;;
	esac
	process_stat_tail "$IDENTITY_PID" || return 1
	IDENTITY_STATE=${PROCESS_STAT_TAIL%% *}
	set -- $PROCESS_STAT_TAIL
	[ "$#" -ge 20 ] || return 1
	IDENTITY_CURRENT_START=${20}
	[ "$IDENTITY_CURRENT_START" = "$IDENTITY_START_TICKS" ] && \
		[ -n "$IDENTITY_STATE" ] && [ "$IDENTITY_STATE" != Z ]
}

stop_and_reap_scope_runner() {
	SCOPE_RUNNER_STOP_PID=$1
	SCOPE_RUNNER_STOP_START=$2
	[ -n "$SCOPE_RUNNER_STOP_PID" ] || return 0
	if process_identity_alive "$SCOPE_RUNNER_STOP_PID" \
		"$SCOPE_RUNNER_STOP_START"; then
		kill -TERM "$SCOPE_RUNNER_STOP_PID" 2>/dev/null || :
	fi
	SCOPE_RUNNER_STOP_COUNT=0
	while process_identity_alive "$SCOPE_RUNNER_STOP_PID" \
		"$SCOPE_RUNNER_STOP_START" && \
		[ "$SCOPE_RUNNER_STOP_COUNT" -lt 100 ]; do
		SCOPE_RUNNER_STOP_COUNT=$((SCOPE_RUNNER_STOP_COUNT + 1))
		usleep 10000
	done
	if process_identity_alive "$SCOPE_RUNNER_STOP_PID" \
		"$SCOPE_RUNNER_STOP_START"; then
		kill -KILL "$SCOPE_RUNNER_STOP_PID" 2>/dev/null || :
	fi
	wait "$SCOPE_RUNNER_STOP_PID" 2>/dev/null || :
	rm -f "$SCOPE_START_GATE" "$SCOPE_START_READY" \
		"$SCOPE_START_CANCEL" "$SCOPE_START_READY".tmp.* 2>/dev/null || :
	return 0
}

stop_and_reap_direct_child() {
	# Before the child's immutable start time has been captured, $1 is still an
	# unreaped direct child of this shell. The kernel cannot recycle that PID
	# until wait(2), so a numeric signal in this narrow pre-identity path cannot
	# hit an unrelated process.
	SCOPE_DIRECT_CHILD_PID=$1
	[ -n "$SCOPE_DIRECT_CHILD_PID" ] || return 0
	if process_pid_running "$SCOPE_DIRECT_CHILD_PID"; then
		kill -TERM "$SCOPE_DIRECT_CHILD_PID" 2>/dev/null || :
	fi
	SCOPE_DIRECT_CHILD_WAIT=0
	while process_pid_running "$SCOPE_DIRECT_CHILD_PID" && \
		[ "$SCOPE_DIRECT_CHILD_WAIT" -lt 100 ]; do
		SCOPE_DIRECT_CHILD_WAIT=$((SCOPE_DIRECT_CHILD_WAIT + 1))
		usleep 10000
	done
	if process_pid_running "$SCOPE_DIRECT_CHILD_PID"; then
		kill -KILL "$SCOPE_DIRECT_CHILD_PID" 2>/dev/null || :
	fi
	wait "$SCOPE_DIRECT_CHILD_PID" 2>/dev/null || :
	rm -f "$SCOPE_START_GATE" "$SCOPE_START_READY" \
		"$SCOPE_START_CANCEL" "$SCOPE_START_READY".tmp.* 2>/dev/null || :
	return 0
}

scope_start_ready_valid() {
	SCOPE_READY_LINE=
	SCOPE_READY_TRAILING=
	SCOPE_READY_FIRST_OK=0
	SCOPE_READY_EXTRA=0
	[ -s "$SCOPE_START_READY" ] || return 1
	{
		if IFS= read -r SCOPE_READY_LINE; then SCOPE_READY_FIRST_OK=1; fi
		if IFS= read -r SCOPE_READY_TRAILING || \
			[ -n "$SCOPE_READY_TRAILING" ]; then
			SCOPE_READY_EXTRA=1
		fi
	} <"$SCOPE_START_READY"
	[ "$SCOPE_READY_FIRST_OK" -eq 1 ] && \
		[ "$SCOPE_READY_LINE" = ready ] && \
		[ "$SCOPE_READY_EXTRA" -eq 0 ]
}

terminate_scope_until_gone() {
	RECONCILE_CONTEXT=$1
	RECONCILE_WARNING=0
	while ! terminate_scope; do
		if [ "$RECONCILE_WARNING" -eq 0 ]; then
			printf 'Bird content foreground unresolved context=%s; waiting\n' \
				"$RECONCILE_CONTEXT"
			RECONCILE_WARNING=1
		fi
		usleep 250000
	done
	return 0
}

reconcile_registration_failure() {
	REGISTRATION_FAILURE_STATUS=$1
	UNRESOLVED_RUNNER_PID=$SCOPE_RUNNER_PID
	UNRESOLVED_RUNNER_START=$SCOPE_RUNNER_START_TICKS
	session_unlock
	case "$REGISTRATION_FAILURE_STATUS" in
		2) stop_and_reap_scope_runner "$UNRESOLVED_RUNNER_PID" \
			"$UNRESOLVED_RUNNER_START" ;;
		3) wait "$UNRESOLVED_RUNNER_PID" 2>/dev/null || : ;;
		*) return 1 ;;
	esac
	# Foreground ownership remains here until systemd proves this exact scope is
	# inactive/gone and its recovery metadata has been durably removed. The guard
	# exists only for an abrupt runner death, never as an asynchronous handoff.
	terminate_scope_until_gone "registration-$REGISTRATION_FAILURE_STATUS"
	return 1
}

release_network_until_done() {
	NETWORK_RELEASE_WARNING=0
	while [ "$PORTMASTER_NETWORK" -eq 1 ]; do
		if ! stop_portmaster_network; then
			if [ "$NETWORK_RELEASE_WARNING" -eq 0 ]; then
				printf '%s\n' 'Bird network ownership unresolved; waiting'
				NETWORK_RELEASE_WARNING=1
			fi
			usleep 250000
		fi
	done
}

release_sway_until_done() {
	SWAY_RELEASE_WARNING=0
	while [ "$SWAY_OWNED" -eq 1 ]; do
		if ! stop_sway; then
			if [ "$SWAY_RELEASE_WARNING" -eq 0 ]; then
				printf '%s\n' 'Bird Sway ownership unresolved; waiting'
				SWAY_RELEASE_WARNING=1
			fi
			usleep 250000
		fi
	done
}

release_owned_resources_until_done() {
	# The synchronous fallback keeps Sway scanout present until variable network
	# teardown has converged. Normal PortMaster return uses the explicit
	# background-network handoff after releasing Sway below.
	release_network_until_done
	release_sway_until_done
	return 0
}

accept_gated_scope() {
	IFS= read -r -t 4 SCOPE_REPLY <&7 || return 1
	SCOPE_CANDIDATE=${SCOPE_REPLY%% *}
	SCOPE_GROUP=${SCOPE_REPLY#* }
	case "$SCOPE_CANDIDATE" in
		''|*[!0-9a-f]*|00000000000000000000000000000000) return 1 ;;
	esac
	[ "${#SCOPE_CANDIDATE}" -eq 32 ] && \
		[ "$SCOPE_GROUP" = "/system.slice/$SCOPE_UNIT" ] || return 1
	SCOPE_INVOCATION=$SCOPE_CANDIDATE
	# A partial write can leave one pointer pending. Retry the
	# same invocation, never adopt a reused unit name.
	COUNT=0
	while [ "$COUNT" -lt 100 ]; do
		if write_scope_metadata active "$SCOPE_GROUP"; then
			printf A >&6 || return 1
			return 0
		fi
		COUNT=$((COUNT + 1))
		usleep 10000
	done
	return 1
}

# The first byte permits scope creation after the crash guard has
# the exact PID/starttime. The second permits the provider to exec.
# Open both ends to avoid a blocking open if either process dies.
start_gated_scope() {
	mkfifo -m 600 "$SCOPE_START_GATE" "$SCOPE_START_READY" || return 1
	exec 6<>"$SCOPE_START_GATE" 7<>"$SCOPE_START_READY" || return 1
	"$SCOPE_CLIENT" launch "$SCOPE_UNIT" "$@" 3>&7 4<&6 6>&- 7>&- 8>&- 9>&- &
	SCOPE_RUNNER_PID=$!
	SCOPE_RUNNER_START_TICKS=
	if ! IFS= read -r -t 2 SCOPE_READY_LINE <&7 || [ "$SCOPE_READY_LINE" != ready ]; then
		stop_and_reap_direct_child "$SCOPE_RUNNER_PID"
		SCOPE_RUNNER_PID=
		SCOPE_RUNNER_START_TICKS=
		return 1
	fi
	SCOPE_RUNNER_START_TICKS=$(process_start_ticks "$SCOPE_RUNNER_PID")
	case "$SCOPE_RUNNER_START_TICKS" in
		''|*[!0-9]*)
			stop_and_reap_direct_child "$SCOPE_RUNNER_PID"
			SCOPE_RUNNER_PID=
			SCOPE_RUNNER_START_TICKS=
			return 1 ;;
	esac
	if ! process_identity_alive "$SCOPE_RUNNER_PID" "$SCOPE_RUNNER_START_TICKS" || \
		! publish_runner_state 1 || ! printf G >&6 || ! accept_gated_scope; then
		printf X >&6 || :
		stop_and_reap_scope_runner "$SCOPE_RUNNER_PID" "$SCOPE_RUNNER_START_TICKS"
		SCOPE_RUNNER_PID=
		SCOPE_RUNNER_START_TICKS=
		publish_runner_state 1 || :
		return 1
	fi
	exec 6>&- 7>&-
	return 0
}

start_scope_runner() {
	# These paths are initialized once with the session token. Keeping them as
	# injected state also lets host fault tests exercise this exact function
	# without touching the device-only /run/bird namespace.
	[ -n "$SCOPE_START_GATE" ] && [ -n "$SCOPE_START_READY" ] && \
		[ -n "$SCOPE_START_CANCEL" ] || return 1
	rm -f "$SCOPE_START_GATE" "$SCOPE_START_READY" \
		"$SCOPE_START_CANCEL" "$SCOPE_START_READY".tmp.* || return 1

	if [ -x "${SCOPE_CLIENT:-}" ]; then
		start_gated_scope "$@" && return 0
		exec 6>&- 7>&-
		# No final permission was sent, and the only child has been
		# reaped. A pre-existing unit with this name is not ours.
		SCOPE_START_FAILURE=unlaunched
		return 1
	fi

	# The bootstrap may not contact systemd until its exact PID/starttime has
	# been committed to the armed crash-recovery lease. If this runner dies in
	# the pre-publication window, the still-gated child observes the exact parent
	# death and exits without ever creating a scope.
	(
		SCOPE_READY_TMP=$SCOPE_START_READY.tmp.$$
		trap 'rm -f "$SCOPE_READY_TMP" 2>/dev/null || :; exit 125' \
			INT TERM HUP
		printf '%s\n' ready >"$SCOPE_READY_TMP" && \
			mv -f "$SCOPE_READY_TMP" "$SCOPE_START_READY" || exit 125
		SCOPE_GATE_WAIT=0
		while [ ! -e "$SCOPE_START_GATE" ] && \
			[ "$SCOPE_GATE_WAIT" -lt 500 ]; do
			[ ! -e "$SCOPE_START_CANCEL" ] || exit 125
			process_identity_alive "$$" "$RUNNER_START_TICKS" || exit 125
			SCOPE_GATE_WAIT=$((SCOPE_GATE_WAIT + 1))
			usleep 10000
		done
		[ -e "$SCOPE_START_GATE" ] || exit 125
		exec /usr/bin/systemd-run --quiet --scope --collect \
			--expand-environment=no \
			--unit="$SCOPE_UNIT" \
			--description='birdOS foreground content' -- "$@" 8>&- 9>&-
	) &
	SCOPE_RUNNER_PID=$!
	SCOPE_RUNNER_START_TICKS=
	# The READY sentinel proves the child installed its cancellation trap and is
	# blocked behind the gate. Because it remains our unreaped direct child, its
	# $! cannot be recycled while the parent reads and validates starttime.
	SCOPE_START_WAIT=0
	while [ ! -s "$SCOPE_START_READY" ] && \
		process_pid_running "$SCOPE_RUNNER_PID" && \
		[ "$SCOPE_START_WAIT" -lt 100 ]; do
		SCOPE_START_WAIT=$((SCOPE_START_WAIT + 1))
		usleep 10000
	done
	if ! scope_start_ready_valid; then
			: >"$SCOPE_START_CANCEL" 2>/dev/null || :
			stop_and_reap_direct_child "$SCOPE_RUNNER_PID"
			SCOPE_RUNNER_PID=
			SCOPE_RUNNER_START_TICKS=
			return 1
	fi
	SCOPE_RUNNER_START_TICKS=$(process_start_ticks "$SCOPE_RUNNER_PID")
	case "$SCOPE_RUNNER_START_TICKS" in
		''|*[!0-9]*)
			: >"$SCOPE_START_CANCEL" 2>/dev/null || :
			stop_and_reap_direct_child "$SCOPE_RUNNER_PID"
			SCOPE_RUNNER_PID=
			SCOPE_RUNNER_START_TICKS=
			return 1
			;;
	esac
	if ! process_identity_alive "$SCOPE_RUNNER_PID" \
		"$SCOPE_RUNNER_START_TICKS" || ! publish_runner_state 1; then
		stop_and_reap_scope_runner "$SCOPE_RUNNER_PID" \
			"$SCOPE_RUNNER_START_TICKS"
		SCOPE_RUNNER_PID=
		SCOPE_RUNNER_START_TICKS=
		return 1
	fi
	# This is the one-way release edge. Before it exists, a surviving bootstrap
	# can only wait or die; afterward the armed lease identifies it exactly.
	if ! : >"$SCOPE_START_GATE"; then
		stop_and_reap_scope_runner "$SCOPE_RUNNER_PID" \
			"$SCOPE_RUNNER_START_TICKS"
		SCOPE_RUNNER_PID=
		SCOPE_RUNNER_START_TICKS=
		publish_runner_state 1 || :
		return 1
	fi
	return 0
}

run_managed() {
	command -v systemd-run >/dev/null 2>&1 || {
		printf '%s\n' 'Bird content boundary unavailable: systemd-run missing'
		return 1
	}

	rm -f "$SESSION_RECORD" || return 1
	read_uptime
	SCOPE_TICK=${BIRD_UPTIME_VALUE/./}
	case "$SCOPE_TICK" in *[!0-9]*) SCOPE_TICK=0 ;; esac
	[ -n "$SCOPE_TICK" ] || SCOPE_TICK=0
	SCOPE_UNIT=bird-content-${BOOT_ID}-$$-${SCOPE_TICK}.scope
	SCOPE_INVOCATION=
	SCOPE_GONE_INVOCATION=
	SCOPE_CONTROL_GROUP=
	if ! write_scope_metadata starting; then
		discard_unlaunched_metadata || :
		return 1
	fi
	SCOPE_EXPECTED=1
	if ! publish_runner_state 1; then
		SCOPE_EXPECTED=0
		if ! discard_unlaunched_metadata; then
			SCOPE_EXPECTED=1
			publish_runner_state 1 || :
		fi
		return 1
	fi
	# Serialize the pending-to-active handshake with the global control helper.
	# A pending exit removes this session pointer under the same lock; holding it
	# through registration means the helper either cancels before exec or sees the
	# published real InvocationID and terminates that exact scope afterward.
	if ! session_lock; then
		# Keep the strict guard contract intact: the exact pending record lets it
		# confirm that no unit registered and clean up once locking recovers.
		return 1
	fi
	if ! scope_metadata_matches "$SESSION_RECORD" || \
		! scope_metadata_matches "$SESSION_PID"; then
		SCOPE_EXPECTED=0
		if publish_runner_state 1; then
			discard_unlaunched_metadata || :
		else
			SCOPE_EXPECTED=1
		fi
		session_unlock
		return 1
	fi

	# A transient scope is a kernel-enforced cgroup boundary while retaining
	# the provider command's normal parent, environment and terminal contract.
	# Descendants remain in it across forks, reparenting and setsid(2).
	SCOPE_START_FAILURE=
	if ! start_scope_runner "$@"; then
		if [ "$SCOPE_START_FAILURE" = unlaunched ] && [ -z "$SCOPE_INVOCATION" ]; then
			# Retire a rejected bootstrap before an exit can observe the
			# pending record and try to adopt an unrelated invocation.
			while ! remove_scope_metadata unlaunched; do usleep 250000; done
			session_unlock
		else
			session_unlock
			while ! remove_scope_metadata; do usleep 250000; done
		fi
		SCOPE_UNIT=
		SCOPE_INVOCATION=
		SCOPE_CONTROL_GROUP=
		SCOPE_RUNNER_PID=
		SCOPE_RUNNER_START_TICKS=
		return 1
	fi
	while :; do
		wait_for_scope_registration
		REGISTRATION_STATUS=$?
		case "$REGISTRATION_STATUS" in
			0)
				# InvocationID publication proves the bootstrap crossed its gate;
				# these one-shot handshake files no longer carry recovery state.
				rm -f "$SCOPE_START_GATE" "$SCOPE_START_READY" \
					"$SCOPE_START_CANCEL" "$SCOPE_START_READY".tmp.* \
					2>/dev/null || :
				session_unlock
				break
				;;
			1)
				session_unlock
				wait "$SCOPE_RUNNER_PID"
				STATUS=$?
				while ! remove_scope_metadata; do usleep 250000; done
				SCOPE_UNIT=
				SCOPE_INVOCATION=
				SCOPE_CONTROL_GROUP=
				SCOPE_RUNNER_PID=
				SCOPE_RUNNER_START_TICKS=
				return "$STATUS"
				;;
			2)
				printf 'Bird content scope registration query unresolved unit=%s\n' \
					"$SCOPE_UNIT"
				reconcile_registration_failure 2 || :
				return 1
				;;
			3)
				printf 'Bird content scope registration unresolved after provider exit unit=%s\n' \
					"$SCOPE_UNIT"
				reconcile_registration_failure 3 || :
				return 1
				;;
		esac
	done

	printf 'Bird managed application scope=%s invocation=%s\n' \
		"$SCOPE_UNIT" "$SCOPE_INVOCATION"
	wait "$SCOPE_RUNNER_PID"
	STATUS=$?
	classify_exit_status "$STATUS"
	printf 'Bird managed scope return status=%s class=%s uptime=' \
		"$STATUS" "$BIRD_EXIT_CLASS"
	uptime_now

	# systemd-run follows the provider root. A surviving child keeps the scope
	# active. Joining the already-completed start job is not an inactivity wait,
	# so use exact-state observations and back off to four wakeups per
	# second while retaining exact-identity checks on every observation.
	SCOPE_QUERY_WARNING=0
	SCOPE_POLL_COUNT=0
	while :; do
		scope_activity_status wait
		ACTIVITY_STATUS=$?
		case "$ACTIVITY_STATUS" in
			0)
				SCOPE_POLL_COUNT=$((SCOPE_POLL_COUNT + 1))
				scope_poll_delay "$SCOPE_POLL_COUNT"
				usleep "$SCOPE_POLL_DELAY_US"
			;;
			1)
				SCOPE_GONE_INVOCATION=$SCOPE_INVOCATION
				break
				;;
			2)
				if [ "$SCOPE_QUERY_WARNING" -eq 0 ]; then
					printf 'Bird content scope state query unknown unit=%s; retrying\n' \
						"$SCOPE_UNIT"
					SCOPE_QUERY_WARNING=1
				fi
				usleep 250000
				;;
		esac
	done
	while ! remove_scope_metadata; do usleep 250000; done
	SCOPE_UNIT=
	SCOPE_INVOCATION=
	SCOPE_CONTROL_GROUP=
	SCOPE_RUNNER_PID=
	SCOPE_RUNNER_START_TICKS=
	return "$STATUS"
}

rocknix_tuple() {
	case "$HOST_PATH" in
		/storage/roms/32X/*)        printf '%s %s %s\n' sega32x retroarch picodrive ;;
		/storage/roms/A2600/*)      printf '%s %s %s\n' atari2600 retroarch stella ;;
		/storage/roms/A5200/*)      printf '%s %s %s\n' atari5200 retroarch a5200 ;;
		/storage/roms/A7800/*)      printf '%s %s %s\n' atari7800 retroarch prosystem ;;
		/storage/roms/AMIGA/*)      printf '%s %s %s\n' amiga retroarch puae2021 ;;
		/storage/roms/ARDUBOY/*)    printf '%s %s %s\n' arduboy retroarch arduous ;;
		/storage/roms/ATARI800/*)   printf '%s %s %s\n' atari800 retroarch atari800 ;;
		/storage/roms/ATARIST/*)    printf '%s %s %s\n' atarist retroarch hatari ;;
		/storage/roms/ATOMISWAVE/*) printf '%s %s %s\n' atomiswave retroarch flycast2021 ;;
		/storage/roms/C64/*)        printf '%s %s %s\n' c64 retroarch vice_x64 ;;
		/storage/roms/CAVESTORY/*)  printf '%s %s %s\n' cavestory retroarch nxengine ;;
		/storage/roms/PC88/*)    printf '%s %s %s\n' pc88 retroarch quasi88 ;;
		/storage/roms/PC98/*)    printf '%s %s %s\n' pc98 retroarch np2kai ;;
		/storage/roms/X1/*)      printf '%s %s %s\n' x1 retroarch x1 ;;
		/storage/roms/VIC20/*)   printf '%s %s %s\n' vic20 retroarch vice_xvic ;;
		/storage/roms/PLUS4/*)   printf '%s %s %s\n' plus4 retroarch vice_xplus4 ;;
		/storage/roms/C128/*)    printf '%s %s %s\n' c128 retroarch vice_x128 ;;
		/storage/roms/PET/*)     printf '%s %s %s\n' pet retroarch vice_xpet ;;
		/storage/roms/3DO/*)     printf '%s %s %s\n' 3do retroarch opera ;;
		/storage/roms/J2ME/*)    printf '%s %s %s\n' j2me retroarch nano_j2me ;;
		/storage/roms/WOLF/*)    printf '%s %s %s\n' wolf retroarch ecwolf ;;
		/storage/roms/OUTRUN/*)  printf '%s %s %s\n' outrun retroarch cannonball ;;
		/storage/roms/ONSCRIPTER/*) printf '%s %s %s\n' onscripter retroarch onscripter ;;
		/storage/roms/APPLE2/*)  printf '%s %s %s\n' apple2 retroarch applewin ;;
		/storage/roms/DAPHNE/*)  printf '%s %s %s\n' daphne retroarch hypseushw ;;
		/storage/roms/CHANNELF/*)   printf '%s %s %s\n' channelf retroarch freechaf ;;
		/storage/roms/CHIP8/*)      printf '%s %s %s\n' chip8 retroarch jaxe ;;
		/storage/roms/COLECO/*)     printf '%s %s %s\n' colecovision retroarch gearcoleco ;;
		/storage/roms/CPC/*)        printf '%s %s %s\n' amstradcpc retroarch cap32 ;;
		/storage/roms/CPS1/*)       printf '%s %s %s\n' cps1 retroarch fbneo ;;
		/storage/roms/CPS2/*)       printf '%s %s %s\n' cps2 retroarch fbneo ;;
		/storage/roms/CPS3/*)       printf '%s %s %s\n' cps3 retroarch fbneo ;;
		/storage/roms/DOOM/*)       printf '%s %s %s\n' doom retroarch prboom ;;
		/storage/roms/DOS/*)        printf '%s %s %s\n' pc retroarch dosbox_pure ;;
		/storage/roms/DREAMCAST/*)  printf '%s %s %s\n' dreamcast retroarch flycast2021 ;;
		/storage/roms/EASYRPG/*)    printf '%s %s %s\n' easyrpg retroarch easyrpg ;;
		/storage/roms/FBNEO/*)      printf '%s %s %s\n' fbneo retroarch fbneo ;;
		/storage/roms/FC/*)         printf '%s %s %s\n' famicom retroarch nestopia ;;
		/storage/roms/GB/*)         printf '%s %s %s\n' gb retroarch gambatte ;;
		/storage/roms/GBA/*)        printf '%s %s %s\n' gba retroarch mgba ;;
		/storage/roms/GBC/*)        printf '%s %s %s\n' gbc retroarch gambatte ;;
		/storage/roms/GG/*)         printf '%s %s %s\n' gamegear retroarch gearsystem ;;
		/storage/roms/GW/*)         printf '%s %s %s\n' gameandwatch retroarch gw ;;
		/storage/roms/HBMAME/*)     printf '%s %s %s\n' arcade retroarch fbneo ;;
		/storage/roms/INTV/*)       printf '%s %s %s\n' intellivision retroarch freeintv ;;
		/storage/roms/LYNX/*)       printf '%s %s %s\n' atarilynx retroarch handy ;;
		/storage/roms/MAME/*)       printf '%s %s %s\n' mame retroarch mame2003_plus ;;
		/storage/roms/MD/*)         printf '%s %s %s\n' megadrive retroarch genesis_plus_gx ;;
		/storage/roms/MEGADUCK/*)   printf '%s %s %s\n' megaduck retroarch sameduck ;;
		/storage/roms/MS/*)         printf '%s %s %s\n' mastersystem retroarch gearsystem ;;
		/storage/roms/MSX/*)        printf '%s %s %s\n' msx retroarch fmsx ;;
		/storage/roms/N64/*)        printf '%s %s %s\n' n64 retroarch mupen64plus_next ;;
		/storage/roms/NAOMI/*)      printf '%s %s %s\n' naomi retroarch flycast2021 ;;
		/storage/roms/NDS/*)        printf '%s %s %s\n' nds drastic drastic-sa ;;
		/storage/roms/NEOCD/*)      printf '%s %s %s\n' neocd retroarch neocd ;;
		/storage/roms/NEOGEO/*)     printf '%s %s %s\n' neogeo retroarch fbneo ;;
		/storage/roms/NGP/*)        printf '%s %s %s\n' ngpc retroarch beetle_ngp ;;
		/storage/roms/ODYSSEY2/*)   printf '%s %s %s\n' odyssey2 retroarch o2em ;;
		/storage/roms/OPENBOR/*)    printf '%s %s %s\n' openbor OpenBOR OpenBOR ;;
		/storage/roms/PCE/*)        printf '%s %s %s\n' pcengine retroarch beetle_pce_fast ;;
		/storage/roms/PCECD/*)      printf '%s %s %s\n' pcenginecd retroarch beetle_pce_fast ;;
		/storage/roms/PICO/*)       printf '%s %s %s\n' pico-8 retroarch fake08 ;;
		/storage/roms/POKEMINI/*)   printf '%s %s %s\n' pokemini retroarch pokemini ;;
		/storage/roms/PS/*)         printf '%s %s %s\n' psx retroarch pcsx_rearmed ;;
		/storage/roms/PSP/*)        printf '%s %s %s\n' psp ppsspp ppsspp-sa ;;
		/storage/roms/Ports/*)      printf '%s %s %s\n' ports portmaster portmaster ;;
		/storage/roms/QUAKE/*)      printf '%s %s %s\n' quake retroarch tyrquake ;;
		/storage/roms/SATURN/*)     printf '%s %s %s\n' saturn retroarch yabasanshiro ;;
		/storage/roms/SCUMMVM/*)    printf '%s %s %s\n' scummvm retroarch scummvm ;;
		/storage/roms/SEGACD/*)     printf '%s %s %s\n' segacd retroarch genesis_plus_gx ;;
		/storage/roms/SEGAPICO/*)   printf '%s %s %s\n' segapico retroarch genesis_plus_gx ;;
		/storage/roms/SG1000/*)     printf '%s %s %s\n' sg-1000 retroarch gearsystem ;;
		/storage/roms/SGB/*)        printf '%s %s %s\n' sgb retroarch mgba ;;
		/storage/roms/SNES/*)       printf '%s %s %s\n' snes retroarch snes9x ;;
		/storage/roms/SUPERGRAFX/*) printf '%s %s %s\n' supergrafx retroarch beetle_supergrafx ;;
		/storage/roms/SUPERVISION/*) printf '%s %s %s\n' supervision retroarch potator ;;
		/storage/roms/TIC80/*)      printf '%s %s %s\n' tic-80 retroarch tic80 ;;
		/storage/roms/UZEBOX/*)     printf '%s %s %s\n' uzebox retroarch uzem ;;
		/storage/roms/VB/*)         printf '%s %s %s\n' virtualboy retroarch beetle_vb ;;
		/storage/roms/VECTREX/*)    printf '%s %s %s\n' vectrex retroarch vecx ;;
		/storage/roms/VIRCON32/*)   printf '%s %s %s\n' vircon32 retroarch vircon32 ;;
		/storage/roms/WASM4/*)      printf '%s %s %s\n' wasm4 retroarch wasm4 ;;
		/storage/roms/WS/*)         printf '%s %s %s\n' wonderswancolor retroarch beetle_wswan ;;
		/storage/roms/X68000/*)     printf '%s %s %s\n' x68000 retroarch px68k ;;
		/storage/roms/ZX81/*)       printf '%s %s %s\n' zx81 retroarch 81 ;;
		/storage/roms/ZXS/*)        printf '%s %s %s\n' zxspectrum retroarch fuse ;;
		*) return 1 ;;
	esac
}

run_network_helper() {
	NETWORK_HELPER_MODE=$1
	case "$NETWORK_HELPER_MODE" in
		start)
			NETWORK_HELPER_BOUND=$NETWORK_DIRECT_BOUND
			NETWORK_HELPER_HARD_BOUND=$NETWORK_DIRECT_HARD_BOUND
			;;
		stop)
			NETWORK_HELPER_BOUND=$NETWORK_STOP_BOUND
			NETWORK_HELPER_HARD_BOUND=$NETWORK_STOP_HARD_BOUND
			;;
		*) return 2 ;;
	esac
	# The helper subtree inherits fd9 so a killed owner cannot release the
	# network lock while its bounded destructive transaction is still running.
	# NETWORK_HELPER_EXEC=exec makes a background copy of this shell the helper.
	${NETWORK_HELPER_EXEC:-} "$TIMEOUT_PROGRAM" --signal=TERM --kill-after=1s \
		"$NETWORK_HELPER_BOUND" "$NETWORK" "$NETWORK_HELPER_MODE" 8>&-
}

# PortMaster loads while Wi-Fi connects. Its first download waits for this
# result (tools/system/portmaster-sitecustomize.py): 0 is online, anything else
# is offline. The child keeps the network lock until its helper has ended.
start_network_behind_portmaster() {
	rm -f "$NETWORK_RESULT" || {
		resource_unlock
		return 1
	}
	(
		HELPER_PID=
		HELPER_END=0
		trap 'HELPER_END=1; [ -z "$HELPER_PID" ] || kill -TERM "$HELPER_PID" 2>/dev/null || :' TERM
		trap '' INT HUP
		NETWORK_HELPER_EXEC=exec
		run_network_helper start &
		HELPER_PID=$!
		[ "$HELPER_END" -eq 0 ] || kill -TERM "$HELPER_PID" 2>/dev/null || :
		NETWORK_STATUS=0
		wait "$HELPER_PID" || NETWORK_STATUS=$?
		# A signal ends the first wait early, before the helper is gone.
		while kill -0 "$HELPER_PID" 2>/dev/null; do wait "$HELPER_PID" 2>/dev/null || :; done
		printf 'Bird portmaster network start mode=background helper_status=%s uptime=' \
			"$NETWORK_STATUS"
		uptime_now
		printf '%s\n' "$NETWORK_STATUS" >"$NETWORK_RESULT.tmp" &&
			mv -f "$NETWORK_RESULT.tmp" "$NETWORK_RESULT"
	) &
	PORTMASTER_NETWORK_PID=$!
	# Close only this copy: "flock -u" would release the child's too.
	exec 9>&-
	RESOURCE_LOCK_HELD=0
	RESOURCE_LOCK_PATH=
	return 0
}

# Leaving while Wi-Fi still connects must not wait for it.
end_network_behind_portmaster() {
	kill -TERM "$PORTMASTER_NETWORK_PID" 2>/dev/null || :
	wait "$PORTMASTER_NETWORK_PID" 2>/dev/null || :
	PORTMASTER_NETWORK_PID=
}

start_portmaster_network() {
	NETWORK_START_MODE=${1:-start}
	printf 'Bird portmaster network start begin uptime='
	uptime_now
	if [ -e /run/bird/network-request ]; then
		printf '%s\n' 'Bird network request flag present before start'
	else
		printf '%s\n' 'Bird network request flag absent before start'
	fi
	if [ -s "$NETWORK_OWNER" ]; then
		owner_relation "$NETWORK_OWNER" || :
		printf 'Bird portmaster network owner relation=%s token=%s\n' \
			"$OWNER_RELATION" "$OWNER_TOKEN"
	else
		printf '%s\n' 'Bird portmaster network owner relation=none token=none'
	fi
	NETWORK_OWNER_WAIT=0
	while :; do
		network_lock || return 1
		if [ -e "$NETWORK_OWNER" ] || [ -L "$NETWORK_OWNER" ]; then
			owner_relation "$NETWORK_OWNER"
			case "$OWNER_RELATION" in
				ours) break ;;
				transferred)
					resource_unlock
					NETWORK_OWNER_WAIT=$((NETWORK_OWNER_WAIT + 1))
					if [ "$NETWORK_OWNER_WAIT" -ge 60 ]; then
						printf '%s\n' \
							'Bird portmaster network start aborted: prior cleanup unresolved'
						return 1
					fi
					usleep 250000
					continue
					;;
				*)
					printf '%s\n' \
						'Bird portmaster network start aborted: malformed owner'
					resource_unlock
					return 1
					;;
			esac
		fi
		break
	done
	if ! claim_owner "$NETWORK_OWNER"; then
		printf '%s\n' 'Bird portmaster network start aborted: no owner token'
		resource_unlock
		return 1
	fi
	PORTMASTER_NETWORK=1
	if ! publish_runner_state 1; then
		printf '%s\n' 'Bird portmaster network start aborted: publish runner state failed'
		PORTMASTER_NETWORK=0
		remove_owned_token "$NETWORK_OWNER" || :
		resource_unlock
		return 1
	fi
	if [ "$NETWORK_START_MODE" = background ]; then
		start_network_behind_portmaster
		return $?
	fi
	NETWORK_STATUS=0
	run_network_helper "$NETWORK_START_MODE" || NETWORK_STATUS=$?
	resource_unlock
	if [ -e /run/bird/network-request ]; then
		printf '%s\n' 'Bird network request flag present after start'
	else
		printf '%s\n' 'Bird network request flag absent after start'
	fi
	if [ -s "$NETWORK_OWNER" ]; then
		owner_relation "$NETWORK_OWNER" || :
		printf 'Bird portmaster network owner relation=%s token=%s\n' \
			"$OWNER_RELATION" "$OWNER_TOKEN"
	else
		printf '%s\n' 'Bird portmaster network owner relation=none token=none'
	fi
	printf 'Bird portmaster network start mode=%s helper_status=%s hard_bound=%s uptime=' \
		"$NETWORK_START_MODE" "$NETWORK_STATUS" "$NETWORK_HELPER_HARD_BOUND"
	uptime_now
	return "$NETWORK_STATUS"
}

stop_portmaster_network() {
	printf 'Bird portmaster network stop begin uptime='
	uptime_now
	if [ -e /run/bird/network-request ]; then
		printf '%s\n' 'Bird network request flag present before stop'
	else
		printf '%s\n' 'Bird network request flag absent before stop'
	fi
	if [ -s "$NETWORK_OWNER" ]; then
		owner_relation "$NETWORK_OWNER" || :
		printf 'Bird portmaster network owner relation=%s token=%s\n' \
			"$OWNER_RELATION" "$OWNER_TOKEN"
	else
		printf '%s\n' 'Bird portmaster network owner relation=none token=none'
	fi
	[ "$PORTMASTER_NETWORK" -eq 1 ] || return 0
	[ -z "${PORTMASTER_NETWORK_PID:-}" ] || end_network_behind_portmaster
	network_lock || return 1
	owner_relation "$NETWORK_OWNER"
	if [ "$OWNER_RELATION" = transferred ]; then
		printf '%s\n' 'Bird portmaster network stop transfer: already owned by replacement'
		PORTMASTER_NETWORK=0
		if ! publish_runner_state 1; then
			PORTMASTER_NETWORK=1
			resource_unlock
			return 1
		fi
		resource_unlock
		return 0
	fi
	if [ "$OWNER_RELATION" != ours ]; then
		printf '%s\n' 'Bird portmaster network stop aborted: stale ownership'
		resource_unlock
		return 1
	fi
	NETWORK_STOP_STATUS=0
	run_network_helper stop || NETWORK_STOP_STATUS=$?
	if [ "$NETWORK_STOP_STATUS" -eq 0 ]; then
		PORTMASTER_NETWORK=0
		if ! publish_runner_state 1; then
			PORTMASTER_NETWORK=1
			resource_unlock
			return 1
		fi
		if ! remove_owned_token "$NETWORK_OWNER"; then
			PORTMASTER_NETWORK=1
			publish_runner_state 1 || :
			resource_unlock
			return 1
		fi
		if [ -e /run/bird/network-request ]; then
			printf '%s\n' 'Bird network request flag present after stop'
		else
			printf '%s\n' 'Bird network request flag absent after stop'
		fi
		if [ -s "$NETWORK_OWNER" ]; then
			owner_relation "$NETWORK_OWNER" || :
			printf 'Bird portmaster network owner token=%s\n' \
				"$OWNER_TOKEN"
		else
			printf '%s\n' 'Bird portmaster network owner relation=none token=none'
		fi
		resource_unlock
		printf '%s\n' 'Bird portmaster network stop status=ok'
		return 0
	fi
	resource_unlock
	printf 'Bird portmaster network stop status=%s\n' "$NETWORK_STOP_STATUS"
	return "$NETWORK_STOP_STATUS"
}

remove_koreader_port_script() {
	KOREADER_REMOVE_STATUS=0
	if [ -n "$KOREADER_PORT_TEMP" ] &&
		! rm -f "$KOREADER_PORT_TEMP"; then
		KOREADER_REMOVE_STATUS=1
	fi
	if [ -n "$KOREADER_PORT_SCRIPT" ] &&
		! rm -f "$KOREADER_PORT_SCRIPT"; then
		KOREADER_REMOVE_STATUS=1
	fi
	return "$KOREADER_REMOVE_STATUS"
}

prepare_koreader_port_script() {
	[ -n "$KOREADER_PORT_SCRIPT" ] && [ -n "$KOREADER_PORT_TEMP" ] ||
		return 1
	[ -f "$KOREADER_PORT_SOURCE" ] && [ ! -L "$KOREADER_PORT_SOURCE" ] ||
		return 1
	[ -x "$KOREADER_SHA256_PROGRAM" ] || return 1
	[ -n "$KOREADER_ARCHIVE_SHA" ] &&
		[ -n "$KOREADER_EXTRACTION_STATE_DIR" ] || return 1
	KOREADER_SOURCE_DIGEST_LINE=$(
		"$KOREADER_SHA256_PROGRAM" "$KOREADER_PORT_SOURCE" 2>/dev/null
	) || return 1
	KOREADER_SOURCE_DIGEST=${KOREADER_SOURCE_DIGEST_LINE%% *}
	[ "$KOREADER_SOURCE_DIGEST" = "$KOREADER_PORT_SOURCE_SHA" ] || return 1
	mkdir -p "${KOREADER_PORT_SCRIPT%/*}" || return 1
	remove_koreader_port_script || return 1

	# Keep the downloaded PortMaster launcher and archive immutable. The
	# session-local copy changes exactly two audited regions: interrupted first
	# extraction becomes restartable, and reader.lua receives the selected
	# catalog path instead of opening the generic books directory. Any upstream
	# structural change fails closed before the temporary script is published.
	if ! awk -v archive_sha="$KOREADER_ARCHIVE_SHA" \
		-v complete_dir="$KOREADER_EXTRACTION_STATE_DIR" \
		-v sha_program="$KOREADER_SHA256_PROGRAM" '
		BEGIN { block = 0; launch = 0; state = 0 }
		state == 0 && $0 == "if [ -f \"$ZIPFILE\" ]; then" {
			block += 1
			state = 1
			next
		}
		state == 1 {
			if ($0 != "    echo \"Unzipping $ZIPFILE to $TARGET_DIR...\"") exit 71
			state = 2
			next
		}
		state == 2 {
			if ($0 != "    unzip \"$ZIPFILE\" -d \"$TARGET_DIR\"") exit 71
			state = 3
			next
		}
		state == 3 {
			if ($0 != "elif [ -f \"$GAMEDIR/koreader/luajit\" ]; then") exit 71
			state = 4
			next
		}
		state == 4 {
			if ($0 != "    echo \"ZIP IS ALREADY EXTRACTED\"") exit 71
			state = 5
			next
		}
		state == 5 {
			if ($0 != "    rm $ZIPFILE") exit 71
			state = 6
			next
		}
		state == 6 {
			if ($0 != "else") exit 71
			state = 7
			next
		}
		state == 7 {
			if ($0 != "    echo \"File $ZIPFILE does not exist 😢\"") exit 71
			state = 8
			next
		}
		state == 8 {
			if ($0 != "fi") exit 71
			print "BIRD_KOREADER_ARCHIVE_SHA=\"" archive_sha "\""
			print "BIRD_KOREADER_SHA256_PROGRAM=\"" sha_program "\""
			print "BIRD_KOREADER_COMPLETE_DIR=\"" complete_dir "\""
			print "BIRD_KOREADER_COMPLETE=\"$BIRD_KOREADER_COMPLETE_DIR/$BIRD_KOREADER_ARCHIVE_SHA.complete\""
			print "BIRD_KOREADER_COMPLETE_TEMP=\"$BIRD_KOREADER_COMPLETE.tmp\""
			print "BIRD_KOREADER_RECORD_SHA="
			print "if [ -f \"$BIRD_KOREADER_COMPLETE\" ]; then"
			print "    BIRD_KOREADER_RECORD_SHA=$(cat \"$BIRD_KOREADER_COMPLETE\" 2>/dev/null) || BIRD_KOREADER_RECORD_SHA="
			print "fi"
			print "if [ \"$BIRD_KOREADER_RECORD_SHA\" = \"$BIRD_KOREADER_ARCHIVE_SHA\" ] && [ -f \"$GAMEDIR/koreader/luajit\" ] && [ -f \"$GAMEDIR/koreader/reader.lua\" ] && [ -f \"$GAMEDIR/koreader/frontend/apps/reader/readerui.lua\" ] && [ -f \"$GAMEDIR/koreader/libs/libkoreader-cre.so\" ] && [ -f \"$GAMEDIR/koreader/libs/libwrap-mupdf.so\" ] && [ -f \"$GAMEDIR/koreader/defaults.custom.lua\" ]; then"
			print "    echo \"ZIP IS ALREADY EXTRACTED\""
			print "elif [ -f \"$ZIPFILE\" ]; then"
			print "    [ -x \"$BIRD_KOREADER_SHA256_PROGRAM\" ] || exit 1"
			print "    mkdir -p \"$BIRD_KOREADER_COMPLETE_DIR\" || exit 1"
			print "    chmod 0700 \"$BIRD_KOREADER_COMPLETE_DIR\" || exit 1"
			print "    rm -f \"$BIRD_KOREADER_COMPLETE\" \"$BIRD_KOREADER_COMPLETE_TEMP\" || exit 1"
			print "    BIRD_KOREADER_ARCHIVE_DIGEST_LINE=$(\"$BIRD_KOREADER_SHA256_PROGRAM\" \"$ZIPFILE\" 2>/dev/null) || exit 1"
			print "    BIRD_KOREADER_ARCHIVE_DIGEST=${BIRD_KOREADER_ARCHIVE_DIGEST_LINE%% *}"
			print "    [ \"$BIRD_KOREADER_ARCHIVE_DIGEST\" = \"$BIRD_KOREADER_ARCHIVE_SHA\" ] || exit 1"
			print "    echo \"Unzipping $ZIPFILE to $TARGET_DIR...\""
			print "    unzip -o \"$ZIPFILE\" -d \"$TARGET_DIR\" || exit 1"
			print "    for BIRD_KOREADER_REQUIRED in luajit reader.lua frontend/apps/reader/readerui.lua libs/libkoreader-cre.so libs/libwrap-mupdf.so defaults.custom.lua; do"
			print "        [ -f \"$GAMEDIR/koreader/$BIRD_KOREADER_REQUIRED\" ] || exit 1"
			print "    done"
			print "    printf \"%s\\n\" \"$BIRD_KOREADER_ARCHIVE_SHA\" >\"$BIRD_KOREADER_COMPLETE_TEMP\" || exit 1"
			print "    chmod 0600 \"$BIRD_KOREADER_COMPLETE_TEMP\" || { rm -f \"$BIRD_KOREADER_COMPLETE_TEMP\"; exit 1; }"
			print "    mv -f \"$BIRD_KOREADER_COMPLETE_TEMP\" \"$BIRD_KOREADER_COMPLETE\" || { rm -f \"$BIRD_KOREADER_COMPLETE_TEMP\"; exit 1; }"
			print "else"
			print "    echo \"File $ZIPFILE does not exist\""
			print "    exit 1"
			print "fi"
			print "for BIRD_KOREADER_REQUIRED in luajit reader.lua frontend/apps/reader/readerui.lua libs/libkoreader-cre.so libs/libwrap-mupdf.so defaults.custom.lua; do"
			print "    [ -f \"$GAMEDIR/koreader/$BIRD_KOREADER_REQUIRED\" ] || exit 1"
			print "done"
			state = 0
			next
		}
		$0 == "LD_PRELOAD=$GAMEDIR/libcrusty.so CRUSTY_BLOCK_INPUT=1 ./luajit reader.lua ../books" {
			launch += 1
			print "[ -n \"${BIRD_EBOOK_PATH:-}\" ] || exit 1"
			print "LD_PRELOAD=$GAMEDIR/libcrusty.so CRUSTY_BLOCK_INPUT=1 ./luajit reader.lua \"$BIRD_EBOOK_PATH\""
			next
		}
		{ print }
		END {
			if (state != 0 || block != 1 || launch != 1) exit 72
		}
	' "$KOREADER_PORT_SOURCE" >"$KOREADER_PORT_TEMP"; then
		remove_koreader_port_script || :
		return 1
	fi
	KOREADER_SOURCE_DIGEST_LINE=$(
		"$KOREADER_SHA256_PROGRAM" "$KOREADER_PORT_SOURCE" 2>/dev/null
	) || {
		remove_koreader_port_script || :
		return 1
	}
	KOREADER_SOURCE_DIGEST=${KOREADER_SOURCE_DIGEST_LINE%% *}
	[ "$KOREADER_SOURCE_DIGEST" = "$KOREADER_PORT_SOURCE_SHA" ] || {
		remove_koreader_port_script || :
		return 1
	}
	/bin/bash -n "$KOREADER_PORT_TEMP" || {
		remove_koreader_port_script || :
		return 1
	}
	chmod 0755 "$KOREADER_PORT_TEMP" || {
		remove_koreader_port_script || :
		return 1
	}
	mv -f "$KOREADER_PORT_TEMP" "$KOREADER_PORT_SCRIPT" || {
		remove_koreader_port_script || :
		return 1
	}
	return 0
}

prepare_portmaster_python_cache() {
	PORTMASTER_PYCACHE=/run/bird/portmaster-pycache
	if [ -e "$PORTMASTER_PYCACHE" ] || [ -L "$PORTMASTER_PYCACHE" ]; then
		[ -d "$PORTMASTER_PYCACHE" ] && [ ! -L "$PORTMASTER_PYCACHE" ] || \
			return 1
		rm -rf "$PORTMASTER_PYCACHE" || return 1
	fi
	(umask 077; mkdir -p "$PORTMASTER_PYCACHE") || return 1
	export PYTHONPYCACHEPREFIX="$PORTMASTER_PYCACHE"
	export PYTHONDONTWRITEBYTECODE=1
}

# PortMaster's own compiled files stay on STORAGE between launches: loading it
# took 5.5 s on C without them and 1.75 s with them. Python checks each against
# its source's time and size, so an update of PortMaster replaces them. The
# "whole" mark is there only when the last session's files reached the card: a
# half-written one would stop PortMaster from ever opening. Ports keep the
# empty folder above.
PORTMASTER_KEPT_PYCACHE=${BIRD_PORTMASTER_KEPT_PYCACHE:-/storage/.cache/portmaster-pycache}

open_portmaster_kept_cache() {
	if [ -L "$PORTMASTER_KEPT_PYCACHE" ] || [ ! -f "$PORTMASTER_KEPT_PYCACHE/whole" ]; then
		rm -rf "$PORTMASTER_KEPT_PYCACHE"
	fi
	rm -f "$PORTMASTER_KEPT_PYCACHE/whole"
	(umask 077; mkdir -p "$PORTMASTER_KEPT_PYCACHE") ||
		printf '%s\n' 'Bird portmaster program files are not kept'
}

# Behind the menu's return. Without the mark the next launch starts afresh.
close_portmaster_kept_cache() {
	[ -d "$PORTMASTER_KEPT_PYCACHE" ] || return 0
	(
		trap '' INT TERM HUP
		sync -f "$PORTMASTER_KEPT_PYCACHE" && : >"$PORTMASTER_KEPT_PYCACHE/whole"
	) 8>&- 9>&- </dev/null >/dev/null 2>&1 &
}

# Two things PortMaster does before its first picture, on every opening. Its
# splash is a second program on the graphics chip, and PortMaster then looks
# every half second until that has gone: an empty file in its place. And
# `chmod -R +x .` walks the whole folder, thousands of pictures of ports on a
# used card, where the programs can be run already.
open_portmaster_sooner() {
	PORTMASTER_SPLASH=${BIRD_PORTMASTER_ROOT:-/storage/roms/ports/PortMaster}/utils/pmsplash.txt
	[ ! -s "$PORTMASTER_SPLASH" ] || [ -L "$PORTMASTER_SPLASH" ] || : >"$PORTMASTER_SPLASH" ||
		printf '%s\n' 'Bird portmaster splash stays'
	chmod() {
		[ "$*" = "-R +x ." ] && [ -x pugwash ] && [ -x gptokeyb ] && [ -x gptokeyb2 ] ||
			command chmod "$@"
	}
	export -f chmod
}

# PortMaster's fixed upstream frontend reads /tmp/battery.percent before it
# falls back to the AXP717 sysfs attribute.  The kernel attribute can
# transiently return ETIMEDOUT; publish the last value already acquired by
# Bird's long-lived power owner so a provider launch never performs that read.
prepare_portmaster_battery_cache() {
	PORTMASTER_POWER_LOG=${BIRD_PORTMASTER_POWER_LOG:-/run/bird/log/powerstate}
	PORTMASTER_BATTERY_CACHE=${BIRD_PORTMASTER_BATTERY_CACHE:-/tmp/battery.percent}
	PORTMASTER_BATTERY_PERCENT=
	PORTMASTER_BATTERY_LINE=

	if [ -r "$PORTMASTER_POWER_LOG" ]; then
		while IFS= read -r PORTMASTER_BATTERY_LINE ||
			[ -n "$PORTMASTER_BATTERY_LINE" ]; do
			if [[ $PORTMASTER_BATTERY_LINE =~ (^|[[:space:]])capacity=([0-9]{1,3})([[:space:]]|$) ]] &&
				[ "${BASH_REMATCH[2]}" -le 100 ]; then
				PORTMASTER_BATTERY_PERCENT=${BASH_REMATCH[2]}
			fi
		done <"$PORTMASTER_POWER_LOG"
	fi

	# A prior verified tmpfs value remains better than touching wedged sysfs.
	if [ -z "$PORTMASTER_BATTERY_PERCENT" ] &&
		[ -f "$PORTMASTER_BATTERY_CACHE" ] &&
		[ ! -L "$PORTMASTER_BATTERY_CACHE" ]; then
		IFS= read -r PORTMASTER_BATTERY_PERCENT <"$PORTMASTER_BATTERY_CACHE" || :
		case "$PORTMASTER_BATTERY_PERCENT" in
			''|*[!0-9]*) PORTMASTER_BATTERY_PERCENT= ;;
			*) [ "$PORTMASTER_BATTERY_PERCENT" -le 100 ] ||
				PORTMASTER_BATTERY_PERCENT= ;;
		esac
	fi
	[ -n "$PORTMASTER_BATTERY_PERCENT" ] || return 1

	if [ -e "$PORTMASTER_BATTERY_CACHE" ] ||
		[ -L "$PORTMASTER_BATTERY_CACHE" ]; then
		[ -f "$PORTMASTER_BATTERY_CACHE" ] &&
			[ ! -L "$PORTMASTER_BATTERY_CACHE" ] || return 1
	fi
	PORTMASTER_BATTERY_TEMP=${PORTMASTER_BATTERY_CACHE}.bird-new.$$
	[ ! -e "$PORTMASTER_BATTERY_TEMP" ] &&
		[ ! -L "$PORTMASTER_BATTERY_TEMP" ] || return 1
	(umask 077; printf '%s\n' "$PORTMASTER_BATTERY_PERCENT" \
		>"$PORTMASTER_BATTERY_TEMP") || return 1
	chmod 0644 "$PORTMASTER_BATTERY_TEMP" || {
		rm -f "$PORTMASTER_BATTERY_TEMP"
		return 1
	}
	mv -f "$PORTMASTER_BATTERY_TEMP" "$PORTMASTER_BATTERY_CACHE" || {
		rm -f "$PORTMASTER_BATTERY_TEMP"
		return 1
	}
	printf 'Bird portmaster battery-cache percent=%s\n' \
		"$PORTMASTER_BATTERY_PERCENT"
}

# The Vulkan add-on (tools/system/bird-app-run.h) for a port that bird-scope left
# to this script. Without the add-on it prints nothing.
find_port_libraries() {
	PORT_LIBRARIES=()
	[ -x "${SCOPE_CLIENT:-}" ] || return 0
	while IFS= read -r PORT_LIBRARY; do
		PORT_LIBRARIES+=("$PORT_LIBRARY")
	done < <("$SCOPE_CLIENT" port-libraries 8>&- 9>&-)
}

run_selected() {
	if [ "$SESSION_MODE" = portmaster ]; then
		[ "$PORTS_PREPARED" -eq 1 ] || return 1
		prepare_portmaster_battery_cache || {
			printf '%s\n' 'Bird portmaster battery-cache unavailable'
			return 1
		}
		# The start helper can partially configure an interface before returning
		# failure, so cleanup owns a stop attempt from this point onward. It
		# took 5 to 15 s on C, so PortMaster loads meanwhile.
		PORTMASTER_NETWORK_STATUS=0
		start_portmaster_network background || PORTMASTER_NETWORK_STATUS=$?
		printf 'Bird portmaster network-start status=%s\n' "$PORTMASTER_NETWORK_STATUS"
		[ "$PORTMASTER_NETWORK_STATUS" -eq 0 ] || return "$PORTMASTER_NETWORK_STATUS"
		# PortMaster is English-only on this fixed profile. Disable X11 compose
		# parsing so xkbcommon does not load unrelated legacy encodings.
		printf '%s\n' 'Bird portmaster launch start'
		open_portmaster_kept_cache
		open_portmaster_sooner
		run_managed env XCOMPOSEFILE=/dev/null \
			PYTHONPYCACHEPREFIX="$PORTMASTER_KEPT_PYCACHE" PYTHONDONTWRITEBYTECODE= \
			/usr/bin/start_portmaster.sh
		PORTMASTER_RUN_STATUS=$?
		unset -f chmod
		close_portmaster_kept_cache
		printf 'Bird portmaster launch status=%s\n' "$PORTMASTER_RUN_STATUS"
		return "$PORTMASTER_RUN_STATUS"
	fi
	case "$KIND" in
		1|2|4|5)
			[ -n "$BIRD_EMULATOR" ] || return 1
			[ "$BIRD_CORE" != fmsx ] || prepare_fmsx_bios || return 1
			if [ "$BIRD_EMULATOR" = retroarch ] && missing_bios; then
				run_managed /usr/bin/bird-ask message 'BIOS FILE MISSING' \
					"This game needs $BIOS_NEEDED in the bios folder on the card."
				return 0
			fi
			if [ "$BIRD_EMULATOR" = retroarch ] && missing_disc_file "$CONTENT"; then
				run_managed /usr/bin/bird-ask message 'GAME FILE MISSING' \
					"This game needs $DISC_NEEDED beside it on the card."
				return 0
			fi
			local OWNED
			unset BIRD_SAVE_TITLE
			# A second card's game (docs/SECOND_CARD.md), one that met a
			# namesake, or one in a folder that keeps its own name
			# (docs/LIBRARY_INDEX.md). OpenBOR has no such table row.
			if [[ -d /storage/bird-data/Saves/.games || $CONTENT == */.sd2/* || $CONTENT == */.as/* ||
				-d /storage/bird-data/Bird/library/same-name ]] &&
				[[ $BIRD_EMULATOR != OpenBOR ]]; then
				OWNED=$(/usr/bin/bird-scope owner "$CONTENT") || return
				export BIRD_SAVE_TITLE=${OWNED%%$'\n'*}
				CONTENT=${OWNED#*$'\n'}
			fi
			# Another emulator than last time (docs/SAVE_CARRY.md): its save may
			# come along, or the person goes back to the menu.
			if [ "$BIRD_EMULATOR" = retroarch ] &&
				[ -f /storage/bird-data/Bird/state/save-profile ]; then
				OWNED=0
				/usr/bin/bird-scope carry "$BIRD_CORE" "${BIRD_SAVE_TITLE:-${CONTENT#/storage/roms/}}" "$CONTENT" || OWNED=$?
				[ "$OWNED" -ne 3 ] || return 0
				if [ "$OWNED" -ne 0 ]; then
					run_managed /usr/bin/bird-ask message "COULDN'T CHECK YOUR SAVES" \
						"The game didn't start. No save was changed. Try again."
					return 0
				fi
			fi
			# A computer's game in a folder of its own name saves onto its
			# own disk (docs/LIBRARY_INDEX.md). The folder is read-only to
			# everyone but this game.
			local WRITABLE=()
			[[ $CONTENT != */.as/* ]] || WRITABLE=(/usr/bin/bird-scope writable "$CONTENT" --)
			if [[ $BIRD_EMULATOR == retroarch && ${BIRD_ARCH_READY:-} == 1 &&
				$CONTENT != *.sh && ! -e /storage/roms/bezels &&
				-f /storage/bird-data/Bird/state/save-profile &&
				! -e /run/bird/netplay/args &&
				( $BIRD_CORE != gambatte || -f /storage/.config/retroarch/config/Gambatte/Gambatte.opt ) ]]; then
				local RAD_CORE=$BIRD_CORE RAD_ROM=$CONTENT RAD_DATA=/storage/bird-data
				local RAD_SAVE RAD_STATE RAD_TITLE
				retroarch_save_profile paths || return
				run_managed ${WRITABLE[@]+"${WRITABLE[@]}"} /usr/bin/retroarch --bird-session "$BIRD_PLATFORM" \
					"$RAD_CORE" "$CONTENT" "$RAD_SAVE" "$RAD_STATE"
			elif [ "$BIRD_EMULATOR" = retroarch ]; then
				run_managed ${WRITABLE[@]+"${WRITABLE[@]}"} /bin/bash "$RUN_CONTENT" --retroarch \
					"$BIRD_PLATFORM" "$BIRD_CORE" "$CONTENT"
			elif [[ $BIRD_EMULATOR == OpenBOR &&
				$(</usr/bin/start_OpenBOR.sh) != *'exec /usr/bin/OpenBOR "$1"' ]]; then
				run_managed ${WRITABLE[@]+"${WRITABLE[@]}"} /bin/bash "$RUN_CONTENT" --stock-openbor "$CONTENT" "-P$BIRD_PLATFORM" \
					"--core=$BIRD_CORE" "--emulator=$BIRD_EMULATOR" --controllers=""
			else
				run_managed ${WRITABLE[@]+"${WRITABLE[@]}"} /usr/bin/runemu.sh "$CONTENT" "-P$BIRD_PLATFORM" \
					"--core=$BIRD_CORE" "--emulator=$BIRD_EMULATOR" --controllers=""
			fi
			;;
		3)
			[ "$PORTS_PREPARED" -eq 1 ] || return 1
			PORT_SCRIPT=/storage/roms/ports/${CONTENT##*/}
			# This one retained Stardew launcher predates the native ROCKNIX
			# PortMaster tree. Translate a volatile copy onto the pinned provider;
			# never rewrite the user's only launcher or its game data.
			if [ "${CONTENT##*/}" = StardewValley.sh ]; then
				mkdir -p /run/bird/ports
				PORT_SCRIPT=/run/bird/ports/StardewValley.sh
				sed \
					-e 's#/mnt/mmc/MUOS/PortMaster#/storage/roms/ports/PortMaster#g' \
					-e 's#/mnt/mmc/ports#/storage/roms/ports#g' \
					-e '/source "$controlfolder\/tasksetter"/d' \
					-e 's#mod_muOS\.txt#mod_ROCKNIX.txt#g' \
					-e 's#libgl_muOS\.txt#libgl_ROCKNIX.txt#g' \
					-e 's#\$TASKSET mono#mono#' \
					"$CONTENT" >"$PORT_SCRIPT" || return 1
				chmod 0755 "$PORT_SCRIPT" || return 1
			fi
			find_port_libraries
			run_managed env ${PORT_LIBRARIES[@]+"${PORT_LIBRARIES[@]}"} \
				/usr/bin/runemu.sh "$PORT_SCRIPT" -Pports \
				--core=portmaster --emulator=portmaster --controllers=""
			;;
		6)
			run_managed "$MPV_PLAYER" "$CONTENT" "$DISPLAY_PATH"
			;;
		7)
			case "$HOST_PATH" in
				/storage/media/READ/*.[eE][pP][uU][bB]|\
				/storage/media/READ/*.[pP][dD][fF]) ;;
				*) return 1 ;;
			esac
			[ -f "$CONTENT" ] || return 1
			# Never shadow an installed port, its private settings or an
			# interrupted install. An uncertain storage view needs repair.
			if [ -x "$KOREADER_NATIVE/luajit" ] &&
				[ /storage/roms/ports -ef /storage/roms/Ports ] &&
				[ ! -e "$KOREADER_PORT_SOURCE" ] && [ ! -L "$KOREADER_PORT_SOURCE" ] &&
				[ ! -e /storage/roms/ports/koreader ] && [ ! -L /storage/roms/ports/koreader ]; then
				run_managed env -C "$KOREADER_NATIVE" \
					KO_HOME=/storage/.config/koreader KO_MULTIUSER=1 \
					XDG_RUNTIME_DIR=/var/run/0-runtime-dir WAYLAND_DISPLAY=wayland-1 \
					SDL_VIDEODRIVER=wayland SDL_FULLSCREEN=1 SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=1 \
					./luajit reader.lua "$CONTENT"
				return $?
			fi
			prepare_portmaster_python_cache || return 1
			"$PORT_PREP" || return 1
			prepare_koreader_port_script || return 1
			find_port_libraries
			run_managed env BIRD_EBOOK_PATH="$CONTENT" ${PORT_LIBRARIES[@]+"${PORT_LIBRARIES[@]}"} \
				/usr/bin/runemu.sh "$KOREADER_PORT_SCRIPT" -Pports \
				--core=portmaster --emulator=portmaster --controllers=""
			KOREADER_RUN_STATUS=$?
			remove_koreader_port_script || return 1
			return "$KOREADER_RUN_STATUS"
			;;
		*) return 1 ;;
	esac
}

publish_runner_state() {
	ARMED=$1
	[ -n "$RUNNER_STATE" ] || return 0
	TMP=$RUNNER_STATE.tmp.$$
	(
		umask 077
		RUNNER_SCOPE_INVOCATION=${SCOPE_INVOCATION:-pending}
		[ "$SCOPE_EXPECTED" -eq 1 ] || RUNNER_SCOPE_INVOCATION=none
		{
			printf '%s\n' 'version=2'
			printf 'armed=%s\n' "$ARMED"
			printf 'session_token=%s\n' "$SESSION_TOKEN"
			printf 'boot_id=%s\n' "$BOOT_ID_FULL"
			printf 'runner_pid=%s\n' "$$"
			printf 'runner_start_ticks=%s\n' "$RUNNER_START_TICKS"
			printf 'scope_expected=%s\n' "$SCOPE_EXPECTED"
			printf 'scope_unit=%s\n' "$SCOPE_UNIT"
			printf 'scope_invocation=%s\n' "$RUNNER_SCOPE_INVOCATION"
			printf 'scope_runner_pid=%s\n' "$SCOPE_RUNNER_PID"
			printf 'scope_runner_start_ticks=%s\n' \
				"$SCOPE_RUNNER_START_TICKS"
			printf 'sway_owned=%s\n' "$SWAY_OWNED"
			printf 'network_owned=%s\n' "$PORTMASTER_NETWORK"
			printf 'cleanup_mode=%s\n' "$CLEANUP_MODE"
			printf 'guard_unit=%s\n' "$GUARD_UNIT"
			printf 'session_log=%s\n' "$SESSION_LOG"
		} >"$TMP" && mv -f "$TMP" "$RUNNER_STATE"
	) || {
		rm -f "$TMP"
		return 1
	}
}

start_cleanup_guard() {
	# A transient service keeps the guard outside the supervisor/runner cgroup;
	# it sleeps in pidfd/ppoll with no periodic wakeups. Direct or service-level
	# runner death wakes the exact pidfd (not a reused numeric PID) to reconcile
	# the validated scope, network and compositor. Start it before publishing the
	# foreground lease: a crash before the service exec owns no resources and
	# needs no lease; after publication, the live guard owns recovery. Ordinary
	# EXIT disarms it; the typed PortMaster network handoff deliberately does not.
	case "$RUNNER_START_TICKS" in
		*[!0-9]*|'') return 1 ;;
	esac
	GUARD_UNIT=bird-content-guard-${BOOT_ID}-$$-${RUNNER_START_TICKS}.service
	if ! /usr/bin/timeout --signal=TERM --kill-after=1s 3s \
		/usr/bin/systemd-run --quiet --collect --service-type=exec \
		--expand-environment=no \
		--unit="$GUARD_UNIT" --description='birdOS content cleanup guard' \
		--property=StartLimitIntervalSec=0 \
		--property=Restart=on-failure --property=RestartSec=250ms \
		-- /bin/sh -c '
		trap "" HUP
		umask 077
		PIDWAIT=$1
		PARENT=$2
		STATE_FILE=$3
		PARENT_START=$4
		EXPECTED_BOOT=$5
		EXIT_HELPER=$6
		NETWORK_HELPER=$7
		GUARD_LOG=$8
		SESSION_RECORD=$9
		GLOBAL_SESSION=${10}
		SESSION_TOKEN=${11}
		SWAY_LOCK=${12}
		NETWORK_LOCK=${13}
		SWAY_OWNER=${14}
		NETWORK_OWNER=${15}
		SWAY_SOCKET=${16}
		SCOPE_START_GATE=${17}
		SCOPE_START_READY=${18}
		SCOPE_START_CANCEL=${19}
		PROC_ROOT=${20}
		KOREADER_PORT_SCRIPT=${21:-}
		COMPOSITOR_UNIT=${22:-sway.service}
		KIOSK_READY=${23:-/run/bird/kiosk-ready}
		"$PIDWAIT" --wait-exact "$PARENT" "$PARENT_START"
		PIDWAIT_STATUS=$?
		case "$PIDWAIT_STATUS" in
			0|5) ;;
			*) exit 1 ;;
		esac
		[ -s "$STATE_FILE" ] || exit 0
		value() { sed -n "s/^$1=//p" "$STATE_FILE" | head -n 1; }
		[ "$(value version)" = 2 ] || exit 0
		if [ "$(value armed)" != 1 ]; then
			while ! rm -f "$STATE_FILE"; do usleep 250000; done
			exit 0
		fi
		[ "$(value boot_id)" = "$EXPECTED_BOOT" ] || exit 0
		[ "$(value session_token)" = "$SESSION_TOKEN" ] || exit 0
		[ "$(cat "$PROC_ROOT/sys/kernel/random/boot_id" 2>/dev/null || :)" = "$EXPECTED_BOOT" ] || exit 0
		[ "$(value runner_pid)" = "$PARENT" ] || exit 0
		[ "$(value runner_start_ticks)" = "$PARENT_START" ] || exit 0
		SCOPE_EXPECTED_GUARD=$(value scope_expected)
		SCOPE_RUNNER_PID_GUARD=$(value scope_runner_pid)
		SCOPE_RUNNER_START_GUARD=$(value scope_runner_start_ticks)
		SWAY_OWNED_GUARD=$(value sway_owned)
		NETWORK_OWNED_GUARD=$(value network_owned)
		CLEANUP_MODE_GUARD=$(value cleanup_mode)
		case "$SCOPE_EXPECTED_GUARD:$SWAY_OWNED_GUARD:$NETWORK_OWNED_GUARD" in
			[01]:[01]:[01]) ;;
			*) exit 0 ;;
		esac
		case "$CLEANUP_MODE_GUARD" in
			foreground|background-network-pending|background-network-active) ;;
			*) exit 0 ;;
		esac
		case "$SCOPE_RUNNER_PID_GUARD:$SCOPE_RUNNER_START_GUARD" in
			:) ;;
			*[!0-9:]*) exit 0 ;;
			[0-9]*:[0-9]*) ;;
			*) exit 0 ;;
		esac

		# A gated bootstrap is published before its release edge. Stop that exact
		# process first so it cannot create the pending scope after a not-found
		# observation. pidfd_open pins the task, the helper validates start ticks
		# around that open, and pidfd_send_signal can never hit a reused numeric PID.
		if [ -n "$SCOPE_RUNNER_PID_GUARD" ]; then
			while :; do
				"$PIDWAIT" --terminate "$SCOPE_RUNNER_PID_GUARD" \
					"$SCOPE_RUNNER_START_GUARD"
				SCOPE_RUNNER_STOP_STATUS=$?
				case "$SCOPE_RUNNER_STOP_STATUS" in
					0|5) break ;;
					*) usleep 250000 ;;
				esac
			done
		fi
		rm -f "$SCOPE_START_GATE" "$SCOPE_START_READY" \
			"$SCOPE_START_CANCEL" "$SCOPE_START_READY".tmp.* \
			2>/dev/null || :
		if [ -n "$KOREADER_PORT_SCRIPT" ]; then
			while ! rm -f "$KOREADER_PORT_SCRIPT" \
				"$KOREADER_PORT_SCRIPT.tmp"; do
				usleep 250000
			done
		fi
		{
			printf "Bird runner guard reconciled pid=%s uptime=" "$PARENT"
			if IFS=" " read -r GUARD_UPTIME _ </proc/uptime; then
				printf "%s\n" "$GUARD_UPTIME"
			else
				printf "%s\n" unknown
			fi
			if [ "$SCOPE_EXPECTED_GUARD" = 1 ]; then
				for TARGET in "$SESSION_RECORD" "$GLOBAL_SESSION"; do
					EXIT_STATUS=2
					while [ "$EXIT_STATUS" -ne 0 ]; do
					BIRD_SESSION_PID="$TARGET" \
						BIRD_EXPECTED_SESSION_TOKEN="$SESSION_TOKEN" \
						BIRD_REQUIRE_SESSION_RECORD=$([ "$TARGET" = "$SESSION_RECORD" ] && printf 1 || printf 0) \
						BIRD_STABLE_NOT_FOUND_COUNT=$([ "$TARGET" = "$SESSION_RECORD" ] && printf 20 || printf 1) \
							"$EXIT_HELPER" 8>&- 9>&-
						EXIT_STATUS=$?
						[ "$EXIT_STATUS" -eq 0 ] || usleep 250000
					done
				done
			fi

			owner_relation() {
				OWNER_RELATION=unknown
				if [ ! -e "$1" ] && [ ! -L "$1" ]; then
					OWNER_RELATION=none
					return 0
				fi
				[ -s "$1" ] || return 0
				IFS= read -r OWNER_TOKEN <"$1" || return 0
				[ -n "$OWNER_TOKEN" ] || return 0
				if [ "$OWNER_TOKEN" = "$SESSION_TOKEN" ]; then
					OWNER_RELATION=ours
				else
					OWNER_RELATION=transferred
				fi
			}
			activate_background_network() {
				[ "$CLEANUP_MODE_GUARD" = background-network-pending ] || return 0
				[ "$SCOPE_EXPECTED_GUARD" = 0 ] && \
					[ "$SWAY_OWNED_GUARD" = 0 ] && \
					[ "$NETWORK_OWNED_GUARD" = 1 ] && \
					[ "$OWNER_RELATION" = ours ] || return 1
				ACTIVE_TMP=$STATE_FILE.active.$$
				[ "$(grep -c "^cleanup_mode=background-network-pending$" \
					"$STATE_FILE")" = 1 ] || return 1
				if ! sed \
					"s/^cleanup_mode=background-network-pending$/cleanup_mode=background-network-active/" \
					"$STATE_FILE" >"$ACTIVE_TMP" || \
					[ "$(grep -c "^cleanup_mode=background-network-active$" \
						"$ACTIVE_TMP")" != 1 ] || \
					! mv -f "$ACTIVE_TMP" "$STATE_FILE"; then
					rm -f "$ACTIVE_TMP" 2>/dev/null || :
					return 1
				fi
				CLEANUP_MODE_GUARD=background-network-active
				printf "Bird runner guard network cleanup active token=%s state=%s\n" \
					"$SESSION_TOKEN" "$STATE_FILE"
				return 0
			}
			sway_stopped() {
				if [ "$COMPOSITOR_UNIT" = sway.service ]; then
					[ ! -S "$SWAY_SOCKET" ] || return 1
				fi
				ACTIVE=$(timeout 3s systemctl show --property=ActiveState --value "$COMPOSITOR_UNIT" \
					8>&- 9>&- 2>/dev/null) || return 1
				case "$ACTIVE" in
					inactive|failed) ;;
					"")
						LOAD=$(timeout 3s systemctl show --property=LoadState --value "$COMPOSITOR_UNIT" \
							8>&- 9>&- 2>/dev/null) || return 1
						[ "$LOAD" = not-found ] || return 1
						;;
					*) return 1 ;;
				esac
				[ "$COMPOSITOR_UNIT" = sway.service ] || rm -f "$KIOSK_READY" || return 1
				return 0
			}
			while [ "$NETWORK_OWNED_GUARD" = 1 ]; do
				RESOURCE_STATUS=0
				if ! exec 9>"$NETWORK_LOCK" || ! flock -x 9; then
					RESOURCE_STATUS=1
				else
					owner_relation "$NETWORK_OWNER"
					if ! activate_background_network; then
						RESOURCE_STATUS=1
					fi
					case "$RESOURCE_STATUS:$OWNER_RELATION" in
						0:transferred) NETWORK_OWNED_GUARD=0 ;;
						0:ours|0:none)
							while ! timeout --signal=TERM --kill-after=1s 12s \
								"$NETWORK_HELPER" stop 8>&-; do
								usleep 250000
							done
							if [ "$OWNER_RELATION" = ours ] && \
								! rm -f "$NETWORK_OWNER"; then
								RESOURCE_STATUS=1
							else
								NETWORK_OWNED_GUARD=0
							fi
							;;
						*) RESOURCE_STATUS=1 ;;
					esac
					flock -u 9 || RESOURCE_STATUS=1
				fi
				exec 9>&-
				[ "$RESOURCE_STATUS" -eq 0 ] || usleep 250000
			done
			while [ "$SWAY_OWNED_GUARD" = 1 ]; do
				RESOURCE_STATUS=0
				if ! exec 9>"$SWAY_LOCK" || ! flock -x 9; then
					RESOURCE_STATUS=1
				else
					owner_relation "$SWAY_OWNER"
					case "$OWNER_RELATION" in
						transferred) SWAY_OWNED_GUARD=0 ;;
						ours|none)
							timeout 3s systemctl stop --no-block "$COMPOSITOR_UNIT" 8>&- 9>&- || :
							COUNT=0
							while ! sway_stopped && [ "$COUNT" -lt 100 ]; do
								COUNT=$((COUNT + 1))
								usleep 20000
							done
							if ! sway_stopped; then
								timeout 3s systemctl kill --kill-whom=all --signal=KILL \
									"$COMPOSITOR_UNIT" 8>&- 9>&- 2>/dev/null || :
								timeout 3s systemctl stop --no-block "$COMPOSITOR_UNIT" 8>&- 9>&- 2>/dev/null || :
							fi
							if ! sway_stopped || { \
								[ "$OWNER_RELATION" = ours ] && \
									! rm -f "$SWAY_OWNER"; }; then
								RESOURCE_STATUS=1
							else
								SWAY_OWNED_GUARD=0
							fi
							;;
						*) RESOURCE_STATUS=1 ;;
					esac
					flock -u 9 || RESOURCE_STATUS=1
				fi
				exec 9>&-
				[ "$RESOURCE_STATUS" -eq 0 ] || usleep 250000
			done
		} >>"$GUARD_LOG" 2>&1
		rm -f "$STATE_FILE".active.* 2>/dev/null || :
		while ! rm -f "$STATE_FILE"; do usleep 250000; done
	' bird-content-guard /flash/bird/bird-pidwait "$$" \
		"$RUNNER_STATE" "$RUNNER_START_TICKS" "$BOOT_ID_FULL" \
		/flash/bird/bird-fixed-control-exit.sh "$NETWORK" \
		"$SESSION_LOG" "$SESSION_RECORD" "$SESSION_PID" "$SESSION_TOKEN" \
		"$SWAY_LOCK" "$NETWORK_LOCK" "$SWAY_OWNER" "$NETWORK_OWNER" \
		"$SWAY_SOCKET" \
		"$SCOPE_START_GATE" "$SCOPE_START_READY" "$SCOPE_START_CANCEL" /proc \
		"$KOREADER_PORT_SCRIPT" "$COMPOSITOR_UNIT" "$KIOSK_READY" \
		8>&- 9>&- </dev/null >/dev/null 2>&1; then
		rm -f "$RUNNER_STATE" 2>/dev/null || :
		return 1
	fi
	GUARD_STARTED=1
	# service-type=exec returns only after the guard has execed. No Sway, network
	# or content scope is allowed to start until this atomic armed state exists.
	publish_runner_state 1 || return 1
	return 0
}

handoff_portmaster_network_cleanup() {
	[ "$SESSION_MODE" = portmaster ] && [ "$GUARD_STARTED" -eq 1 ] &&
		[ "$SCOPE_EXPECTED" -eq 0 ] && [ "$SWAY_OWNED" -eq 0 ] &&
		[ "$PORTMASTER_NETWORK" -eq 1 ] && [ -n "$GUARD_UNIT" ] || return 1
	case "$$:$RUNNER_START_TICKS" in
		*[!0-9:]*|*:|:*) return 1 ;;
	esac
	[ "$SESSION_TOKEN" = "$BOOT_ID-$$-$RUNNER_START_TICKS" ] &&
		[ "$GUARD_UNIT" = \
		"bird-content-guard-$BOOT_ID-$$-$RUNNER_START_TICKS.service" ] || return 1
	# The guard is already an independently managed service waiting on this
	# exact runner pidfd. Publish the only state the supervisor may treat as
	# non-foreground: no scope, no Sway, and this token's network still owned.
	[ -z "${PORTMASTER_NETWORK_PID:-}" ] || end_network_behind_portmaster
	network_lock || return 1
	owner_relation "$NETWORK_OWNER"
	if [ "$OWNER_RELATION" != ours ]; then
		resource_unlock
		return 1
	fi
	CLEANUP_MODE=background-network-pending
	if ! publish_runner_state 1; then
		CLEANUP_MODE=foreground
		resource_unlock
		return 1
	fi
	resource_unlock
	CLEANUP_STATE=background-network
	printf 'Bird content stage=network-cleanup-background token=%s state=%s log=%s uptime=' \
		"$SESSION_TOKEN" "$RUNNER_STATE" "$SESSION_LOG"
	uptime_now
	return 0
}

cleanup_runtime() {
	case "$CLEANUP_STATE" in
		succeeded|background-network) return 0 ;;
		running|failed) return 1 ;;
	esac
	CLEANUP_STATE=running
	# Cancel the bounded restore group before releasing the foreground lease.
	if [ -n "${VOLUME_PID:-}" ]; then
		if process_identity_alive "$VOLUME_PID" "$VOLUME_START"; then
			kill -TERM "$VOLUME_PID" 2>/dev/null || :
		fi
		wait "$VOLUME_PID" 2>/dev/null || :
		VOLUME_PID=
	fi
	[ -z "${OSD_TARGET:-}" ] || rm -f "$OSD_TARGET" 2>/dev/null || :
	# Once foreground reconciliation begins, ordinary signals cannot turn it
	# into an asynchronous handoff. SIGKILL still activates the external guard.
	trap '' INT TERM HUP
	if [ -n "$SCOPE_RUNNER_PID" ]; then
		stop_and_reap_scope_runner "$SCOPE_RUNNER_PID" \
			"$SCOPE_RUNNER_START_TICKS"
	fi
	terminate_scope_until_gone cleanup
	if [ "$SESSION_MODE" = portmaster ] && [ "$GUARD_STARTED" -eq 1 ] &&
		[ "$PORTMASTER_NETWORK" -eq 1 ]; then
		# Display and input ownership remain a foreground boundary. Once Sway is
		# proven gone, only token-checked network teardown may outlive this runner.
		release_sway_until_done
		if handoff_portmaster_network_cleanup; then
			return 0
		fi
	fi
	release_owned_resources_until_done
	if ! remove_koreader_port_script; then
		CLEANUP_STATE=failed
		return 1
	fi
	CLEANUP_STATE=succeeded
	return 0
}

cleanup_on_exit() {
	EXIT_STATUS=$?
	trap - EXIT
	trap '' INT TERM HUP
	if [ "$GUARD_STARTED" -eq 0 ]; then
		cleanup_runtime || :
		rm -f "$RUNNER_STATE" 2>/dev/null || :
	elif [ "$CLEANUP_STATE" = background-network ]; then
		# The still-armed guard wakes on this exact exit and owns the remaining
		# network teardown. Its state is a non-foreground supervisor lease.
		:
	elif cleanup_runtime; then
		# Publish disarm before removing the foreground lease. If either operation
		# fails, leave the state for the guard; if SIGKILL lands between them, the
		# guard observes armed=0 and removes the already-clean lease itself.
		if publish_runner_state 0; then
			rm -f "$RUNNER_STATE" 2>/dev/null || :
		fi
	else
		# Keep the external guard armed after the exact runner pidfd reports death.
		publish_runner_state 1 || :
	fi
	[ -f "$SESSION_LOG" ] && cp -f "$SESSION_LOG" "$LOG" 2>/dev/null || :
	exit "$EXIT_STATUS"
}

signal_exit() {
	SIGNAL_STATUS=$1
	exit "$SIGNAL_STATUS"
}

trap cleanup_on_exit EXIT
trap 'signal_exit 130' INT
trap 'signal_exit 143' TERM
trap 'signal_exit 129' HUP

{
	STATUS=0
	START_FAILURE_REASON=
	printf 'Bird session log shareability=private-raw path=%s\n' "$SESSION_LOG"
	content_stage session-start
	select_display_path
	if ! start_cleanup_guard; then
		START_FAILURE_REASON='runner cleanup guard unavailable'
		STATUS=1
		content_stage guard-failed
	else
		content_stage guard-ready
	fi
	[ -z "$START_FAILURE_REASON" ] || \
		printf 'Bird content refused: %s\n' "$START_FAILURE_REASON"
	printf 'session_mode=%s\n' "$SESSION_MODE"
	if [ "$SESSION_MODE" = content ]; then
		printf 'kind=%s core=%s name=%s host=%s content=%s\n' \
			"$KIND" "$REQUESTED_CORE" "$NAME" "$HOST_PATH" "$CONTENT"
	fi
	# An initramfs selection can start this runner before the persistent profile
	# writers finish. Reload only after the revisioned marker has validated their
	# exact outputs; otherwise this shell retains stale DEVICE_*/Sway values.
	if [ "$STATUS" -eq 0 ] && wait_application_contract && . /etc/profile; then
		printf 'Bird application contract ready revision=%s uptime=' \
			"$CONTRACT_READY"
		uptime_now
		content_stage contract-ready
		if [ "$SESSION_MODE" = content ] && ! rm -f "$REQUEST"; then
			STATUS=1
		fi
		if [ "$STATUS" -eq 0 ]; then
			# Selected before the guard started, so the guard knows the unit.
			printf 'display_path=%s\n' "$DISPLAY_PATH"
		fi
		if [ "$STATUS" -eq 0 ] && start_display_and_services; then
			: >/var/log/exec.log
			if [ "${STATUS:-0}" -eq 0 ]; then
				content_stage provider-start
				run_selected
				STATUS=$?
				content_stage provider-returned
			fi
			if [ -s /var/log/exec.log ]; then
				printf '%s\n' '--- ROCKNIX application log (private raw, last 256 KiB) ---'
				tail -c 262144 /var/log/exec.log
				printf '%s\n' '--- end ROCKNIX application log ---'
			fi
		else
			# Preserve the provider preparation status on failure.
			STATUS=$?
		fi
	else
		STATUS=1
	fi
	content_stage cleanup-start
	cleanup_runtime || STATUS=1
	content_stage cleanup-complete
	printf 'Bird ROCKNIX session result=%s uptime=' "$STATUS"
	uptime_now
} >"$SESSION_LOG" 2>&1

# The EXIT trap publishes the session log as the latest one.
exit "$STATUS"
