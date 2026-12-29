#!/bin/bash
# Runs as PID 1's only job in the audio guest (tools/cloud/audio_guest.py).
# check-audio.sh time|check wireplumber|bird
# "time" prints one line of measurements. "check" exercises the session.
set -u
here=$(cd "$(dirname "$0")" && pwd)
mode=$1 arm=$2
export PIPEWIRE_RUNTIME_DIR=/run/pipewire XDG_RUNTIME_DIR=/run/0-runtime-dir GIO_USE_VFS=local
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/dbus/none
settings=/storage/.config/system/configs/system.cfg
codec=alsa_output.platform-5096000.codec.stereo-fallback
mkdir -p "$PIPEWIRE_RUNTIME_DIR" "$XDG_RUNTIME_DIR/pulse" /run/udev/data /run/bird "${settings%/*}"
chmod 700 "$XDG_RUNTIME_DIR"
echo audio.volume=70 >"$settings"
control=$here/check-controls
module() { insmod "/usr/lib/modules/$1.ko" "${@:2}"; }
for m in soundcore snd snd-timer snd-pcm snd-hrtimer; do module "$m"; done
if [ "$arm" = bird ]; then
    # A second card stands in for the HDMI tree's sound card (docs/HDMI.md).
    module snd-dummy id=Codec,HDMI index=0,1 enable=1,1 pcm_devs=1,1 pcm_substreams=1,1 hrtimer=1
    printf 'E:SOUND_INITIALIZED=1\nE:ID_PATH=platform-hdmi-sound\nV:1\n' >/run/udev/data/+sound:card1
    echo disconnected >/run/hdmi-status
    # audio_guest.py points the session at this file instead of the connector.
    grep -q 'bird.hdmi-status = /run/hdmi-status' "$here/pipewire.conf" || exit 1
else
    module snd-dummy id=Codec index=0 pcm_devs=1 pcm_substreams=1 hrtimer=1
fi
"$control" create || exit 1
# What bird-dev restores on the device.
printf 'E:SOUND_INITIALIZED=1\nE:ID_PATH=platform-5096000.codec\nV:1\n' >/run/udev/data/+sound:card0

ms() { local t=${EPOCHREALTIME/./}; echo $((t / 1000)); }
until_ok() { local i; for ((i = 0; i < $1; i++)); do "${@:2}" >/dev/null 2>&1 && return 0; sleep .02; done; return 1; }
running() { grep -q RUNNING /proc/asound/card0/pcm0p/sub0/status; }
advancing() { local v; v=$(awk '/hw_ptr/{print $3}' /proc/asound/card0/pcm0p/sub0/status); [ "${v:-0}" -gt 0 ]; }
sink_is() { [ "$(pactl get-default-sink 2>/dev/null)" = "$1" ]; }
pids=() job=
start() {
    pids=()
    rm -f /run/pipewire/pipewire-0 "$XDG_RUNTIME_DIR/pulse/native"
    if [ "$arm" = bird ]; then
        # As bird-init: the shell starts the codec's job and becomes the daemon.
        (
            if [ -n "$job" ]; then $job & export BIRD_CODEC_JOB=$!; fi
            PIPEWIRE_CONFIG_DIR=$here exec pipewire 2>>/run/audio.log
        ) & pids+=($!)
    else
        # bird-init's order and its two readiness paths.
        pipewire 2>>/run/audio.log & pids+=($!)
        until [ -S /run/pipewire/pipewire-0 ]; do sleep .005; done
        wireplumber 2>>/run/audio.log & pids+=($!)
        pipewire-pulse 2>>/run/audio.log & pids+=($!)
    fi
}
total() {
    local p
    for p in "${pids[@]}"; do cat "/proc/$p/$1"; done | awk "$2"
}
# Nanoseconds every thread has run, where ticks are too coarse.
ran() { local p; for p in "${pids[@]}"; do cat /proc/"$p"/task/*/schedstat; done | awk '{n+=$1} END{printf "%.0f\n", n}'; }
switches() { local p; for p in "${pids[@]}"; do cat /proc/"$p"/task/*/status; done | awk '/ctxt_switches/{n+=$2} END{print n}'; }

if [ "$mode" = time ]; then
    head -c 1920000 /dev/zero >/tmp/tone
    # Read every file once, so both arms start from the page cache.
    start; until_ok 400 sink_is "$codec"; kill "${pids[@]}"; wait; sleep .3
    t0=$(ms)
    start
    until [ -S "$XDG_RUNTIME_DIR/pulse/native" ]; do sleep .005; done; pulse=$(ms)
    until sink_is "$codec"; do sleep .005; done; ready=$(ms)
    sleep 2
    ticks=$(total stat '{n+=$14+$15} END{print n*10}') start_us=$(($(ran) / 1000))
    pss=$(total smaps_rollup '/^Pss:/{n+=$2} END{print n}')
    uss=$(total smaps_rollup '/^Private_/{n+=$2} END{print n}')
    a=$(switches); sleep 5; b=$(switches)
    # One client through Pulse, one through the ALSA plugin RetroArch uses.
    for client in "paplay --raw --rate=48000 --channels=2 --format=s16le" "aplay -q -D pipewire -t raw -r 48000 -c 2 -f S16_LE"; do
        for ((n = 0; n < 5; n++)); do
            s=$(ms); $client /tmp/tone & c=$!
            until advancing; do sleep .002; done
            echo "start ${client%% *} $(($(ms) - s))"
            kill "$c"; wait "$c" 2>/dev/null
            # Close the output, so each start opens it again.
            until grep -q closed /proc/asound/card0/pcm0p/sub0/status; do sleep .1; done
        done
    done
    # The server's share of steady play, at the codec's rate and resampled,
    # in microseconds of CPU per second of sound. Then a client that
    # asks for the least delay.
    head -c 9600000 /dev/zero >/tmp/long
    for rate in 48000 44100; do
        paplay --raw --rate=$rate --channels=2 --format=s16le /tmp/long & c=$!
        until advancing; do sleep .01; done; sleep 1
        a2=$(ran); sleep 5; eval "play$rate=$((($(ran) - a2) / 5000))"
        kill $c; wait $c 2>/dev/null
    done
    pacat --raw --rate=48000 --channels=2 --format=s16le --latency-msec=1 /tmp/long & c=$!
    until advancing; do sleep .01; done; sleep 1
    # Frames waiting at the codec, on average. The steps between samples vary,
    # because a fixed one falls into step with the blocks and misleads.
    block=$(for ((n = 0; n < 250; n++)); do
        awk '/^delay/{print $3}' /proc/asound/card0/pcm0p/sub0/status; sleep ".00$((RANDOM % 9 + 1))"
    done | awk '{s += $1} END{printf "%d", s / NR}')
    kill $c; wait $c 2>/dev/null
    echo "RESULT $arm start_us=$start_us play48000=$play48000 play44100=$play44100 queue=$block pulse=$((pulse - t0)) ready=$((ready - t0)) cpu=$ticks pss=$pss uss=$uss idle_switches=$((b - a)) processes=${#pids[@]}"
    exit 0
fi

# ---- Behaviour ----
failures=0
ok() { if "${@:2}"; then echo "ok   $1"; else echo "FAIL $1"; failures=$((failures + 1)); fi; }
equal() { [ "$1" = "$2" ] || { echo "     got '$1', want '$2'"; return 1; }; }
volume() { pactl get-sink-volume "${1:-@DEFAULT_SINK@}" | grep -oE '[0-9]+%' | sort -u | tr -d '\n'; }
muted() { pactl get-sink-mute "${1:-@DEFAULT_SINK@}"; }
port() { pactl list sinks | awk -v s="$codec" '/Name:/{on=$2==s} on&&/Active Port/{print $3}'; }
port_is() { [ "$(port)" = "$1" ]; }
get() { "$control" get "$1" | cut -d' ' -f1; }
# A client's name to the output it plays on.
stream_sink() {
    pw-link -l 2>/dev/null | awk -v a="$1" '$0 !~ /^ /{out=$1} index($0, "<- " a ":"){sub(/:.*/,"",out); print out}' | sort -u
}
stream_on() { [ "$(stream_sink "$1")" = "$2" ]; }
server_class() { cut -d' ' -f40-41 /proc/"${pids[0]}"/stat | awk '{print $2, $1}'; }
play() { head -c 9600000 /dev/zero | exec pacat --raw --rate=48000 --channels=2 --format=s16le --client-name="$1" -n "$1" "${@:2}"; }

/usr/lib/systemd/systemd-udevd --daemon 2>/dev/null
start
ok "the speaker is the default output" until_ok 300 sink_is "$codec"
ok "the first volume read is the saved one" equal "$(volume)" 70%
ok "it starts audible" equal "$(muted)" "Mute: no"
ok "speaker route" equal "$(port)" bird-speaker
ok "amplifier on" equal "$(get 'Speaker Switch')" 1
ok "DAC on" equal "$(get 'DAC Playback Switch')" 1
level=$(get 'Line Out Playback Volume')
ok "analog level follows the volume" test "$level" = 25
ok "card name" grep -q 'Name: alsa_card.platform-5096000.codec' <(pactl list cards)
ok "sink priority" grep -q 'priority.session = "1000"' <(pactl list sinks)

if [ -x "$here/bird-gain" ]; then
    ok "bird-gain agrees at boot" "$here/bird-gain" 70 boot
    ok "bird-gain sees sink, port and level" equal "$("$here/bird-gain" | cut -d' ' -f1,3-)" "$codec 70 no"
    ok "bird-gain sets 35%" "$here/bird-gain" 35
    ok "35% read back" equal "$(volume)" 35%
    ok "bird-gain back to 70%" "$here/bird-gain" 70
fi
ok "analog level restored" equal "$(get 'Line Out Playback Volume')" "$level"

play game & client=$!
ok "a stream reaches the speaker" until_ok 150 stream_on game "$codec"
ok "it plays" until_ok 150 running
if [ "$arm" = bird ]; then
    # docs/SCHEDULING.md#sound-under-load: class and priority of the server's own thread.
    ok "the server's thread goes ahead of a busy game" until_ok 50 eval '[ "$(server_class)" = "2 5" ]'
fi
"$control" jack 1
ok "headphones take over" until_ok 100 port_is bird-headphones
ok "amplifier off" until_ok 50 equal "$(get 'Speaker Switch')" 0
ok "same volume on headphones" equal "$(volume)" 70%
ok "headphones audible" equal "$(muted)" "Mute: no"
ok "still playing" running
pactl set-sink-volume @DEFAULT_SINK@ 45%
pactl set-sink-mute @DEFAULT_SINK@ 1
ok "mute reaches the codec" until_ok 50 equal "$(get 'Line Out Playback Switch')" 0
"$control" jack 0
ok "speaker returns" until_ok 100 port_is bird-speaker
ok "amplifier on again" until_ok 50 equal "$(get 'Speaker Switch')" 1
ok "volume followed the jack" until_ok 50 equal "$(volume)" 45%
ok "the new route is audible" equal "$(muted)" "Mute: no"

# A second card arrives and leaves, as a USB headset would.
play music & second=$!
until_ok 100 stream_on music "$codec"
module snd-aloop id=Headset index=2 pcm_substreams=1
headset() { pactl list short sinks | awk '$2 !~ /5096000|hdmi/ && $2 != "auto_null"{print $2; exit}'; }
ok "a new card appears" until_ok 300 eval '[ -n "$(headset)" ]'
other=$(headset)
ok "in an ordinary profile" equal "${other##*.}" analog-stereo
ok "it has the saved loudness" equal "$(volume "$other")" 45%
pactl set-default-sink "$other"
ok "the chosen default is published" until_ok 100 sink_is "$other"
ok "streams follow the default" until_ok 100 stream_on game "$other"
serial=$(pactl list short sink-inputs | head -1 | cut -f1)
name=$(pactl list sink-inputs | awk '/media.name/{gsub(/"/,"",$3); print $3; exit}')
pactl move-sink-input "$serial" "$codec"
ok "a moved stream goes where it was sent" until_ok 100 stream_on "$name" "$codec"
timeout 3 parecord --raw --device="$codec.monitor" >/tmp/monitor 2>/dev/null
ok "the monitor records" test -s /tmp/monitor
timeout 3 arecord -q -D pipewire -t raw -r 48000 -c 2 -f S16_LE >/tmp/mic 2>/dev/null
ok "the default input records" test -s /tmp/mic
pactl set-default-sink "$codec"
until_ok 100 sink_is "$codec"
pactl set-default-sink "$other"
until_ok 100 sink_is "$other"
# Unbinding disconnects the card under its users, like pulling a USB plug.
echo snd_aloop.0 >/sys/bus/platform/drivers/snd_aloop/unbind &
ok "the speaker takes over when the card leaves" until_ok 300 sink_is "$codec"
ok "both streams come back" until_ok 100 eval 'stream_on game "$codec" && stream_on music "$codec"'

kill $client $second; wait $client $second 2>/dev/null
idle() { grep -q closed /proc/asound/card0/pcm0p/sub0/status; }
ok "the output closes after the last sound" until_ok 400 idle
[ "$arm" != bird ] || ok "the server's thread is an ordinary one again" equal "$(server_class)" "0 0"

# Order of arrival: clients first, sound server restarting under them.
kill -9 "${pids[@]}"; wait 2>/dev/null
start
ok "it returns after a crash" until_ok 300 sink_is "$codec"
ok "with the saved volume, not the last one" equal "$(volume)" 70%
aplay -q -D pipewire -t raw -r 44100 -c 2 -f S16_LE /dev/zero & client=$!
ok "an ALSA client plays" until_ok 200 running
kill $client; wait $client 2>/dev/null

if [ "$arm" = bird ]; then
    # Stand in for the player while the menu starts its first click.
    ok "the codec is free for the player" until_ok 400 idle
    aplay -q -N -D hw:Codec,0 -t raw -r 48000 -c 2 -f S16_LE /dev/zero & hold=$!
    ok "the player holds the codec" until_ok 100 running
    play click & client=$!
    ok "the menu sends sound to the busy codec" until_ok 150 stream_on click "$codec"
    sleep .3
    ok "the player still owns the codec" grep -Eq "^owner_pid[[:space:]]*:[[:space:]]+$hold$" /proc/asound/card0/pcm0p/sub0/status
    kill $hold; wait $hold 2>/dev/null
    ok "the same stream plays once the codec is free" until_ok 100 advancing
    ok "on the speaker" until_ok 50 stream_on click "$codec"
    kill $client; wait $client 2>/dev/null
    ok "and the output closes after it" until_ok 400 idle

    # Something holds the card's PCM while the daemon starts. A client that
    # comes first plays on the dummy output, then moves to the speaker.
    kill "${pids[@]}"; wait 2>/dev/null
    hold="aplay -q -N -D hw:Codec,0 -t raw -r 48000 -c 2 -f S16_LE"
    job="$hold -d 4 /dev/zero"
    start
    ok "the server answers while the codec is busy" until_ok 100 sink_is auto_null
    play early & client=$!
    ok "an early client plays without the card" until_ok 100 stream_on early auto_null
    ok "the card waits for the codec's job" eval 'running && ! sink_is "$codec"'
    # The loudest the codec can be, and a volume key pressed meanwhile.
    "$control" set 'Line Out Playback Volume' 31
    echo audio.volume=30 >"$settings"
    until idle; do :; done
    until running; do :; done
    level=$(get 'Line Out Playback Volume')
    ok "its first sample is not louder than the saved volume" test "$level" -lt 25
    ok "then the speaker takes over" until_ok 400 sink_is "$codec"
    ok "with the early client" until_ok 100 stream_on early "$codec"
    ok "at the volume saved last" equal "$(volume)" 30%
    ok "the level did not change after the first sample" equal "$(get 'Line Out Playback Volume')" "$level"
    echo audio.volume=70 >"$settings"
    ok "the job is reaped" equal "$(grep -l "^PPid:.${pids[0]}$" /proc/[0-9]*/status 2>/dev/null)" ""
    kill $client; wait $client 2>/dev/null
    kill "${pids[@]}"; wait 2>/dev/null
    job="$hold /missing"
    start 2>/dev/null
    ok "a failed job does not cost the speaker" until_ok 300 sink_is "$codec"
    job=
fi

before=$(total smaps_rollup '/^Private_/{n+=$2} END{print n}')
for ((n = 0; n < 40; n++)); do timeout .2 aplay -q -D pipewire -t raw -r 48000 -c 2 -f S16_LE /dev/zero; done 2>/dev/null
after=$(total smaps_rollup '/^Private_/{n+=$2} END{print n}')
echo "     private memory after 40 streams: $before -> $after KiB"
ok "no growth per stream" test $((after - before)) -lt 1000

if [ "$arm" = bird ]; then
    # The Bluetooth instance runs beside it and leaves the speaker alone.
    wireplumber -p bluetooth 2>/run/bluetooth.log & bt=$!
    sleep 4
    ok "WirePlumber's Bluetooth instance stays up" kill -0 $bt
    ok "and gets its settings" eval 'pw-metadata -n sm-settings | grep -q "metadata [0-9]"'
    ok "it leaves the output alone" sink_is "$codec"
    ok "it leaves the volume alone" equal "$(volume)" 70%
    kill $bt; wait $bt 2>/dev/null

    # HDMI: an attached TV outranks the codec, the codec returns on unplug.
    tv_sink() { pactl list short sinks | awk '$2 ~ /hdmi/{print $2; exit}'; }
    tv_event() { echo "$1" >/run/hdmi-status; "$here/check-uevent"; }
    ok "the HDMI output appears" until_ok 300 eval '[ -n "$(tv_sink)" ]'
    tv=$(tv_sink)
    ok "it ranks between the codec and a headset" grep -q 'priority.session = "1005"' <(pactl list sinks)
    ok "without a TV the speaker stays the default" sink_is "$codec"
    play game & client=$!
    until_ok 150 stream_on game "$codec"
    tv_event connected
    ok "plugging in a TV makes it the default" until_ok 100 sink_is "$tv"
    ok "the stream follows to the TV" until_ok 100 stream_on game "$tv"
    ok "the TV has the current volume" equal "$(volume "$tv")" 70%
    ok "and is audible" equal "$(muted "$tv")" "Mute: no"
    "$control" jack 1
    ok "headphones still take the codec's route" until_ok 100 port_is bird-headphones
    ok "the TV stays the default" sink_is "$tv"
    "$control" jack 0
    until_ok 100 port_is bird-speaker
    pactl set-default-sink "$codec"
    ok "a chosen output wins over the TV" until_ok 100 sink_is "$codec"
    pactl set-default-sink "$tv"
    until_ok 100 sink_is "$tv"
    tv_event disconnected
    ok "unplugging returns sound to the speaker" until_ok 100 sink_is "$codec"
    ok "the stream comes back" until_ok 100 stream_on game "$codec"
    "$here/check-uevent"
    ok "another device event changes nothing" sink_is "$codec"

    # A TV whose sound can't be opened, for as long as something holds its PCM.
    sleep 6
    aplay -q -N -D hw:HDMI,0 -t raw -r 48000 -c 2 -f S16_LE /dev/zero & hold=$!
    until_ok 100 grep -q RUNNING /proc/asound/card1/pcm0p/sub0/status
    tv_event connected
    until_ok 100 sink_is "$tv"
    sleep 1
    tv_event disconnected
    ok "the speaker takes over from a TV that took no sound" until_ok 100 stream_on game "$codec"
    ok "and plays" until_ok 100 running
    kill $hold $client; wait $hold $client 2>/dev/null
    play game & client=$!
    until_ok 150 stream_on game "$codec"

    # More device events than the socket holds: the TV's own is lost.
    kill -STOP "${pids[0]}"
    for ((n = 0; n < 1000; n++)); do echo change >/sys/class/mem/null/uevent; done
    tv_event connected
    kill -CONT "${pids[0]}"
    ok "a TV is seen when its event was lost" until_ok 100 stream_on game "$tv"
    tv_event disconnected
    ok "and its unplugging" until_ok 100 stream_on game "$codec"
    kill $client; wait $client 2>/dev/null

    # Start-up with a TV attached, then without.
    echo connected >/run/hdmi-status
    kill "${pids[@]}"; wait 2>/dev/null
    start
    ok "a TV attached at start-up becomes the default" until_ok 300 sink_is "$tv"
    ok "with the saved volume" equal "$(volume "$tv")" 70%
    play game & client=$!
    ok "the first stream plays on the TV" until_ok 150 stream_on game "$tv"
    kill $client; wait $client 2>/dev/null
    echo disconnected >/run/hdmi-status
    kill "${pids[@]}"; wait 2>/dev/null
    start
    ok "without a TV at start-up the speaker is the default" until_ok 300 sink_is "$codec"
    until_ok 300 eval '[ -n "$(tv_sink)" ]'
    sleep 1
    ok "and stays so once the HDMI output exists" sink_is "$codec"
fi
for p in "${pids[@]}"; do ok "process $p survived" kill -0 "$p"; done
[ "$failures" = 0 ] && echo "PASS audio session ($arm)" || { echo "FAILED $failures ($arm)"; tail -30 /run/audio.log; }
