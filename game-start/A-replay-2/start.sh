B=/usr/bin/busybox
# /run arrives here only when SYSTEM's PID 1 moves it.
until [ -x /run/b47/game-start ] && [ -d /run/bird ] && [ -e /proc/uptime ]; do $B usleep 3000; done
read -r mode </run/b47/mode
out=/run/bird/game-start.txt
case $mode in
save)
	/run/b47/game-start 12 >$out 2>&1 &
	until $B awk '/^retroarch/{r=1} r && /^picture .* drawn/{f=1} END{exit !f}' $out 2>/dev/null; do $B usleep 10000; done
	read -r up _ </proc/uptime
	/run/b47/page-replay save /flash/SYSTEM >/run/bird/replay.list 2>/run/bird/replay.kb
	echo "saved from $up: $($B cat /run/bird/replay.kb)" >/run/bird/replay.kb
	wait ;;
diff)
	/run/b47/page-replay mark /flash/SYSTEM >/run/bird/before 2>/run/bird/mark.kb &
	/run/b47/game-start 12 >$out 2>&1 &
	until $B awk '/^retroarch/{r=1} r && /^picture .* drawn/{f=1} END{exit !f}' $out 2>/dev/null; do $B usleep 10000; done
	read -r up _ </proc/uptime
	/run/b47/page-replay save /flash/SYSTEM /run/bird/before >/run/bird/replay.list 2>/run/bird/replay.kb
	echo "saved from $up: $($B cat /run/bird/replay.kb); before: $($B cat /run/bird/mark.kb)" >/run/bird/replay.kb
	wait ;;
wait)
	/run/b47/page-replay wait /flash/SYSTEM /run/b47/list >/run/bird/replay.kb 2>&1 &
	exec /run/b47/game-start 12 >$out 2>&1 ;;
*)
	exec /run/b47/game-start 12 >$out 2>&1 ;;
esac
