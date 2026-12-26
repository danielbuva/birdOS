#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2022-present JELOS (https://github.com/JustEnoughLinuxOS)
# Based on ROCKNIX drastic-sa/scripts/start_drastic.sh at 3e4ee585.
# The native owner supplies the environment and settings path.
if [[ -z ${J_CONF:-} ]]; then
    . /etc/profile
    set_kill set "-9 drastic"
fi

profile=/storage/.config/drastic
defaults=/usr/config/drastic
# The person's own DraStic (bird-drastic.h said it is complete). Only read here.
own=/storage/bird-data/DraStic
roms=/storage/roms
game=${1##*/}
stem=${game%.*}

# Someone other than the first person plays (docs/PLAYERS.md): a profile and
# saves of their own. Their savestates folder already shows in the usual place.
player=
if [[ -e /run/bird/player ]]; then
    IFS= read -r player </run/bird/player && [[ $player =~ ^[a-z0-9]+$ ]] || exit 1
    first=$profile
    profile=/storage/.config/bird-players/$player/drastic
fi

fail() {
    printf 'DraStic could not start. Check %s.\n' "$1" >&2
    exit 1
}

# The current profile can contain real directories or links to other
# storage. Both belong to the player. Only create a missing entry.
save_directory() {
    local name=$1 dest=$2 file
    local -a files
    if [[ -d $name ]]; then
        [[ -w $name && -x $name ]] || fail "$profile/$name"
        if [[ ! -L $name && -d $dest && ! $name -ef $dest ]]; then
            # An unlinked legacy directory and a second store for this
            # game need explicit reconciliation. Never pick by mtime.
            if [[ $name == backup ]]; then
                files=("$dest/$stem.dsv")
            else
                files=("$dest/$stem.dss" "$dest/$stem"_*.dss)
            fi
            for file in "${files[@]}"; do
                [[ ! -e $file && ! -L $file || $file -ef $name/${file##*/} ]] ||
                    fail "$profile/$name and $dest"
            done
        fi
        return
    fi
    [[ ! -e $name && ! -L $name ]] || fail "$profile/$name"
    [[ -d $dest ]] || mkdir -p "$dest" || fail "$dest"
    [[ -w $dest && -x $dest ]] && ln -sT "$dest" "$name" || fail "$profile/$name"
}

[[ -n $stem && -f $1 && -r $1 ]] || fail "$1"
# Normal profiles are seeded before first use. A newly added component
# can be missing on an existing card. Never merge over a partial copy.
if [[ ! -e $profile && ! -L $profile ]]; then
    [[ -z $player ]] || mkdir -p "${profile%/*}" || fail "$profile"
    tmp=$(mktemp -d "$profile.XXXXXX") || fail "$profile"
    trap 'rm -rf -- "$tmp"' EXIT
    files=()
    from=$defaults
    # The first person's buttons and settings, without what they saved.
    [[ -z $player || ! -f $first/config/drastic.cfg ]] || from=$first
    for file in "$from"/*; do
        case ${file##*/} in drastic|backup|savestates) ;; *) files+=("$file") ;; esac
    done
    cp -a "${files[@]}" "$tmp/" &&
        mv -nT "$tmp" "$profile" && [[ ! -e $tmp ]] || fail "$profile"
    trap - EXIT
fi
cd "$profile" || fail "$profile"
[[ -x $own/drastic && -f config/drastic.cfg ]] || fail "$profile"
backup=$roms/nds
[[ -z $player ]] || backup=/storage/bird-data/Bird/players/$player/nds
# On case-sensitive storage the catalogue spelling may be the only one.
if [[ -n $player ]]; then
    :
elif [[ ! -e $backup && ! -L $backup && -d $roms/NDS ]]; then
    backup=$roms/NDS
elif [[ -d $roms/NDS && ! $backup -ef $roms/NDS &&
        ( ! -L backup || backup -ef $backup ) &&
        ( -e $roms/NDS/$stem.dsv || -L $roms/NDS/$stem.dsv ) &&
        ! backup/$stem.dsv -ef $roms/NDS/$stem.dsv ]]; then
    fail "$backup and $roms/NDS"
fi
save_directory backup "$backup"
save_directory savestates "$roms/savestates/nds"

[[ -d system ]] || mkdir system || fail "$profile/system"
# What DraStic reads beside its settings, copied once. A cheat list may be absent.
# An empty file counts as missing: power cut right after a copy can leave one.
for file in game_database.xml usrcheat.dat drastic_logo_0.raw drastic_logo_1.raw \
        system/drastic_bios_arm7.bin system/drastic_bios_arm9.bin; do
    [[ -s $file || -L $file || ! -s $own/$file ]] ||
        { cp "$own/$file" "$file.part" && mv "$file.part" "$file"; } || fail "$profile/$file"
done
for bios in nds_bios_arm9.bin nds_bios_arm7.bin; do
    if [[ ! -e system/$bios && ! -L system/$bios && -f $roms/bios/$bios ]]; then
        ln -sT "$roms/bios/$bios" "system/$bios" || fail "$profile/system/$bios"
    fi
done
if [[ ! -e drastic.gptk && ! -L drastic.gptk ]]; then
    cp "$defaults/drastic.gptk" . || fail "$profile/drastic.gptk"
fi
[[ -f drastic.gptk ]] || fail "$profile/drastic.gptk"

# Changes to DraStic's own settings that each profile gets once. The empty file says so.
# It comes last, and a game starts even if this fails.
once() {
    local file done=$1
    shift
    [[ ! -e $done ]] || return 0
    { file=$(readlink -f config/drastic.cfg) && sed -i "$@" "$file" && : >"$done"; } 2>/dev/null ||
        printf 'The settings in %s could not be changed, the next start tries again.\n' "$profile" >&2
}
# DraStic comes with both 3D settings on: hires_3d draws four times the dots and is
# slower, threaded_3d shows a press about a picture later. Both go to 0, as every
# start wrote them up to build 21.
once own-3d-settings -e 's/^hires_3d = 1/hires_3d = 0/' -e 's/^threaded_3d = 1/threaded_3d = 0/'
# It also comes without a button for fast forward, save state and load state. Each gets
# one that no pad has (24 to 26), so that Menu + R2, R1 and L1 can press it
# (drastic-touch.patch). A button of the player's own stays.
once own-menu-buttons -e 's/^\(controls_b\[CONTROL_INDEX_FAST_FORWARD\] = \)65535/\11048/' \
    -e 's/^\(controls_b\[CONTROL_INDEX_SAVE_STATE\] = \)65535/\11049/' \
    -e 's/^\(controls_b\[CONTROL_INDEX_LOAD_STATE\] = \)65535/\11050/'

# Settings > Games > DS 3D. Only a change there is written, once, so a choice made in
# DraStic since then stays. The file holds the word that was written last.
sharp= shaped=
{ read -r sharp </storage/bird-data/Bird/state/ds-3d; } 2>/dev/null
{ read -r shaped <3d-from-menu; } 2>/dev/null
if [[ $sharp != "$shaped" ]]; then
    hires=0
    if [[ $sharp == sharper ]]; then hires=1; fi
    { file=$(readlink -f config/drastic.cfg) &&
        sed -i "s/^hires_3d = .*/hires_3d = $hires/" "$file" &&
        printf '%s\n' "$sharp" >3d-from-menu; } 2>/dev/null ||
        printf 'DS 3D could not be written to %s, the next start tries again.\n' "$profile" >&2
fi

# After that DraStic's own menu decides about its 3D, unless system.cfg has a line
# for it. A line for one game stays in force for the next one too.
# Read the five settings together in get_setting order. Match the game
# literally, including any regexp punctuation, backslashes and '='.
cfg=config/drastic.cfg
settings=$J_CONF
if [[ ! -e $settings && ! -L $settings ]]; then settings=/dev/null; fi
# The DS speaks the menu's language, and English for those it doesn't have. The
# file beside its settings holds the number written here. Any other number but the
# English it came with was picked in DraStic, and stays.
code= wrote=1 games=
{ read -r code </storage/bird-data/Bird/state/language; } 2>/dev/null
if [[ -n $code ]]; then { read -r games </storage/bird-data/Bird/state/game-language; } 2>/dev/null; fi
if [[ $games == off ]]; then code=; fi
{ IFS= read -r wrote <language-from-menu; } 2>/dev/null
case $code in
    fr) language=2 ;;
    de) language=3 ;;
    it) language=4 ;;
    es) language=5 ;;
    *) language=1 ;;
esac
options=$(BIRD_GAME="$game" LC_ALL=C awk -v language="$language" -v wrote="$wrote" '
    function setting(key,    i, v) {
        for (i = 1; i <= 5; i++) {
            v = values[prefix[i] key]
            if (length(v)) return v
        }
        return ""
    }
    function choice(key, now,    v) {
        v = setting(key)
        if (length(v)) now = v == "1"
        if ($3 != now) dirty = 1
        return now + 0
    }
    BEGIN {
        prefix[1] = "nds[\"" ENVIRON["BIRD_GAME"] "\"]."
        prefix[2] = "nds."
        prefix[3] = "system."
        prefix[4] = ""
        prefix[5] = "global."
    }
    FILENAME == ARGV[1] {
        start = index($0, prefix[1]) == 1 ? length(prefix[1]) : 0
        at = index(substr($0, start + 1), "=")
        if (at) {
            key = substr($0, 1, start + at - 1)
            if (!(key in values)) values[key] = substr($0, start + at + 1)
        }
        next
    }
    /^hires_3d = /          { hires = choice("hires_3d", $3) }
    /^threaded_3d = /       { threaded = choice("threaded_3d", $3) }
    /^fix_main_2d_screen = / { follow = choice("follow_3d_renderer", $3) }
    /^firmware.language = / { if ($3 != wrote) language = $3; else if ($3 != language) dirty = moved = 1 }
    END {
        print setting("microphone_sensitivity")
        print setting("shader")
        print hires + 0, threaded + 0, follow + 0, language, moved + 0, dirty + 0
    }
' "$settings" "$cfg") || fail "$settings and $cfg"
{
    IFS= read -r mic
    IFS= read -r shader
    read -r hires threaded follow language moved dirty
} <<<"$options" || fail "$cfg"
if [[ $dirty == 1 ]]; then
    if [[ -L $cfg ]]; then cfg=$(readlink -f "$cfg") || fail "$profile/config"; fi
    sed -i -e "s/^hires_3d = .*/hires_3d = $hires/" \
        -e "s/^threaded_3d = .*/threaded_3d = $threaded/" \
        -e "s/^fix_main_2d_screen = .*/fix_main_2d_screen = $follow/" \
        -e "s/^firmware.language = .*/firmware.language = $language/" "$cfg" || fail "$cfg"
    [[ $moved == 0 ]] || printf '%s\n' "$language" >language-from-menu || fail "$profile/language-from-menu"
fi

# control-gen only supplied a link to this same database and the command
# below. The mapper and SDL still discover and handle external controllers.
export SDL_GAMECONTROLLERCONFIG_FILE=/usr/config/SDL-GameControllerDB/gamecontrollerdb.txt
# On Select + Start it would also end DraStic, by force and at once, before its save.
# birdOS does that itself and asks first. Without a path it finds no pidof.
PATH=/none /usr/bin/gptokeyb -sudokill drastic -c drastic.gptk &
mapper=$!
# On SIGTERM it releases the pad, then sleeps for a second. The kernel does the
# same release when it is killed.
trap 'kill -KILL "$mapper" 2>/dev/null || :; wait "$mapper" 2>/dev/null || :' EXIT
# The profile is the data directory. An existing card may still have a
# DraStic of an earlier build in it, which is left alone.
LD_PRELOAD=/usr/lib/libdrastouch.so SDL_TOUCH_MOUSE_EVENTS=0 \
    DSHOOK_MIC_THRESH="$mic" DSHOOK_SHADER="${shader:-none}" "$own/drastic" "$1"
