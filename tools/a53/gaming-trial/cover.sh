#!/bin/bash
# cover.sh on|off   shadow.sh, and a menu without the person's own order of the home tiles: drive.py finds Recent by its place
cd "$(dirname "$0")" || exit
case $1 in
on) bash shadow.sh on || exit 1; rm -f /storage/bird-data/Bird/state/home-tiles; systemctl restart essway ;;
off) bash shadow.sh off ;;
*) echo "on | off"; exit 2 ;; esac
