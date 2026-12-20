#!/bin/bash
# Print the native owner's folders of run-content.sh as a C table. The script
# stays the only place that decides which core and frontend a folder uses.
# Usage: content-tuples.sh RUN_CONTENT
set -euo pipefail
eval "$(sed -n '/^rocknix_tuple() {$/,/^}$/p;/^retroarch_binary() {$/,/^}$/p' "$1")"
count=0
while IFS= read -r folder; do
    HOST_PATH=/storage/roms/$folder/x
    read -r platform emulator core < <(rocknix_tuple)
    case $emulator:$core in
        retroarch:*) retroarch_binary "$core" ;;
        ppsspp:ppsspp-sa) RAD_BINARY=ppsspp ;;
        drastic:drastic-sa) RAD_BINARY=drastic ;;
        portmaster:portmaster) RAD_BINARY=bash ;;
        *) continue ;;
    esac
    [[ $folder$platform$core$RAD_BINARY =~ ^[A-Za-z0-9_-]+$ ]]
    printf '    { "%s", "%s", "%s", "%s" },\n' "$folder" "$platform" "$core" "$RAD_BINARY"
    count=$((count + 1))
done < <(sed -n '/^rocknix_tuple() {$/,/^}$/s#^[[:space:]]*/storage/roms/\([^/]*\)/\*).*#\1#p' "$1")
[ "$count" -ge 40 ]
