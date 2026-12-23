#!/bin/bash
# run-content has already prepared the verified provider, its adapters
# and network policy. Never reinstall or remove files from a launch.
. /etc/profile
. /etc/os-release
cd /storage/roms/ports/PortMaster || exit 1
[ -s /run/bird/ports-ready ] && cmp -s /run/bird/ports-ready .bird-release-complete || exit 1
[ -f pugwash ] && [ -x PortMaster.sh ] || exit 1
set_kill set PortMaster
# Python loads the network wait from here, outside PortMaster's own files.
export PYTHONPATH=/usr/lib/bird-portmaster
# When ports were added or removed, PortMaster.sh ends by restarting the menu
# service. That service is what started PortMaster and is waiting for it to end,
# so the restart cut off its cleanup and the new list. The menu comes back
# anyway: leave that one call out.
systemctl() {
	[ "$*" != "restart $UI_SERVICE" ] || return 0
	command systemctl "$@"
}
export -f systemctl
exec ./PortMaster.sh
