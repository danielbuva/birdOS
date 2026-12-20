#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2022-present JELOS (https://github.com/JustEnoughLinuxOS)
# Based on ROCKNIX drastic-sa/scripts/start_drastic.sh at 3e4ee585.
. /etc/profile

profile=/storage/.config/drastic
defaults=/usr/config/drastic
roms=/storage/roms
game=${1##*/}
stem=${game%.*}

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
    tmp=$(mktemp -d "$profile.XXXXXX") || fail "$profile"
    trap 'rm -rf -- "$tmp"' EXIT
    cp -a "$defaults/." "$tmp/" && mv -nT "$tmp" "$profile" && [[ ! -e $tmp ]] || fail "$profile"
    trap - EXIT
fi
cd "$profile" || fail "$profile"
[[ -x ./drastic && -f config/drastic.cfg ]] || fail "$profile"
backup=$roms/nds
# On case-sensitive storage the catalogue spelling may be the only one.
if [[ ! -e $backup && ! -L $backup && -d $roms/NDS ]]; then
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
for bios in nds_bios_arm9.bin nds_bios_arm7.bin; do
    if [[ ! -e system/$bios && ! -L system/$bios && -f $roms/bios/$bios ]]; then
        ln -sT "$roms/bios/$bios" "system/$bios" || fail "$profile/system/$bios"
    fi
done
if [[ ! -e drastic.gptk && ! -L drastic.gptk ]]; then
    cp "$defaults/drastic.gptk" . || fail "$profile/drastic.gptk"
fi
[[ -f drastic.gptk ]] || fail "$profile/drastic.gptk"

hires=$(get_setting hires_3d nds "$game")
threaded=$(get_setting threaded_3d nds "$game")
follow=$(get_setting follow_3d_renderer nds "$game")
mic=$(get_setting microphone_sensitivity nds "$game")
shader=$(get_setting shader nds "$game")
[[ $hires == 1 ]] || hires=0
[[ $threaded == 1 ]] || threaded=0
[[ $follow == 1 ]] || follow=0
cfg=config/drastic.cfg
if [[ -L $cfg ]]; then cfg=$(readlink -f "$cfg") || fail "$profile/config"; fi
sed -i -e "s/^hires_3d = .*/hires_3d = $hires/" \
    -e "s/^threaded_3d = .*/threaded_3d = $threaded/" \
    -e "s/^fix_main_2d_screen = .*/fix_main_2d_screen = $follow/" "$cfg" || fail "$cfg"

# control-gen only supplied a link to this same database and the command
# below. The mapper and SDL still discover and handle external controllers.
set_kill set "-9 drastic"
export SDL_GAMECONTROLLERCONFIG_FILE=/usr/config/SDL-GameControllerDB/gamecontrollerdb.txt
/usr/bin/gptokeyb -sudokill drastic -c drastic.gptk &
mapper=$!
trap 'kill "$mapper" 2>/dev/null || :; wait "$mapper" 2>/dev/null || :' EXIT
LD_PRELOAD=/usr/lib/libdrastouch.so SDL_TOUCH_MOUSE_EVENTS=0 \
    DSHOOK_MIC_THRESH="$mic" DSHOOK_SHADER="${shader:-none}" ./drastic "$1"
