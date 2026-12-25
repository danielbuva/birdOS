#!/bin/bash
# Print the native owner's folders of run-content.sh as a C table. The script
# stays the only place that decides which core and frontend a folder uses.
# With "others": the rows of the cores a person can choose instead.
# Usage: content-tuples.sh RUN_CONTENT [others]
set -euo pipefail
eval "$(sed -n '/^rocknix_tuple() {$/,/^}$/p;/^other_cores() {$/,/^}$/p;/^retroarch_save_profile() {$/,/^}$/p' "$1")"
# Ask the script's own policy for the save folders, on an empty card.
RAD_DATA=$(mktemp -d)
trap 'rm -r "$RAD_DATA"' EXIT
mkdir -p "$RAD_DATA/Bird/state"
echo bird-saves-v1 >"$RAD_DATA/Bird/state/save-profile"
: >"$RAD_DATA/Bird/state/saves-p2"
zeros=$(printf %064d 0)
BIRD_PROVIDER_DIR=/ BIRD_PROVIDER_ID=${zeros}_$zeros
count=0
while IFS= read -r folder; do
    HOST_PATH=/storage/roms/$folder/x
    read -r platform emulator core < <(rocknix_tuple)
    case $emulator:$core in
        retroarch:*) RAD_BINARY=retroarch ;;
        ppsspp:ppsspp-sa) RAD_BINARY=ppsspp ;;
        drastic:drastic-sa) RAD_BINARY=drastic ;;
        portmaster:portmaster) RAD_BINARY=bash ;;
        *) continue ;;
    esac
    cores=$core
    if [[ ${2:-} = others ]]; then
        [[ $emulator = retroarch ]] || continue
        cores=$(other_cores "$folder")
    fi
    for core in $cores; do
        saves= states=
        if [[ $emulator = retroarch ]]; then
            RAD_CORE=$core BIRD_PROVIDER_CORE=$core RAD_ROM=$HOST_PATH
            retroarch_save_profile paths
            saves=${RAD_SAVE#"$RAD_DATA/Saves/"} states=${RAD_STATE#"$RAD_DATA/States/"}
            saves=${saves%%/*} states=${states%%/*}
            [[ $saves =~ ^[a-z0-9_]+$ && $states =~ ^[a-z0-9_]+$ ]]
        fi
        [[ $folder$platform$core$RAD_BINARY =~ ^[A-Za-z0-9_-]+$ ]]
        printf '    { "%s", "%s", "%s", "%s", "%s", "%s" },\n' "$folder" "$platform" "$core" "$RAD_BINARY" "$saves" "$states"
        count=$((count + 1))
    done
done < <(sed -n '/^rocknix_tuple() {$/,/^}$/s#^[[:space:]]*/storage/roms/\([^/]*\)/\*).*#\1#p' "$1")
[[ ${2:-} = others ]] || [ "$count" -ge 40 ]
