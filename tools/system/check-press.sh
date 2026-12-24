#!/bin/bash
# Runs as PID 1's only job in the press-to-sound guest (tools/cloud/press_guest.py).
# Each line of "cases": NAME ra MS [VAR=VALUE...]            RetroArch at audio_latency MS
#                       NAME sdl RATE SAMPLES [VAR=VALUE...] an SDL game
#                       - headset                            one is connected, the speaker still plays
#                       - load                               a busy loop and card writes from here on
# Prints "CASE NAME: " and the JSON of tools/a53/press-sound.c.
set -u
here=$(cd "$(dirname "$0")" && pwd)
export PIPEWIRE_RUNTIME_DIR=/run/pipewire XDG_RUNTIME_DIR=/run/0-runtime-dir HOME=/storage
export LD_LIBRARY_PATH=$here SDL_AUDIODRIVER=pulseaudio
settings=/storage/.config/system/configs/system.cfg
mkdir -p "$PIPEWIRE_RUNTIME_DIR" "$XDG_RUNTIME_DIR/pulse" /run/udev/data "${settings%/*}"
chmod 700 "$XDG_RUNTIME_DIR"
echo audio.volume=70 >"$settings"
for m in soundcore snd snd-timer snd-pcm snd-hrtimer; do insmod "/usr/lib/modules/$m.ko"; done
insmod /usr/lib/modules/snd-dummy.ko id=Codec index=0 enable=1 pcm_devs=1 pcm_substreams=1 hrtimer=1
"$here/check-controls" create || exit 1
printf 'E:SOUND_INITIALIZED=1\nE:ID_PATH=platform-5096000.codec\nV:1\n' >/run/udev/data/+sound:card0
/usr/lib/systemd/systemd-udevd --daemon 2>/dev/null
[ -e /dev/uinput ] || mknod /dev/uinput c 10 223
"$here/press-sound" --make-pad 'H700 Gamepad' &
sleep 1
udevadm settle
PIPEWIRE_CONFIG_DIR=$here pipewire 2>/run/audio.log &
until pactl get-default-sink 2>/dev/null | grep -q 5096000; do sleep .1; done

while read -r name what first rest; do
    case $what in
        headset)
            speaker=$(pactl get-default-sink)
            pactl load-module module-null-sink sink_name=bluez_output.test >/dev/null
            until pactl list short sinks | grep -q bluez_output; do sleep .1; done
            pactl set-default-sink "$speaker"
            continue ;;
        load)
            while :; do :; done &
            while :; do dd if=/dev/zero of=/storage/busy bs=256k count=8 conv=fsync 2>/dev/null; done &
            continue ;;
        ra)
            cat >/tmp/ra.cfg <<C
video_driver = "null"
menu_driver = "null"
input_driver = "null"
input_joypad_driver = "udev"
input_autodetect_enable = "false"
input_player1_joypad_index = "0"
input_player1_a_btn = "0"
audio_driver = "pipewire"
audio_out_rate = "48000"
audio_latency = "$first"
video_threaded = "false"
config_save_on_exit = "false"
C
            # The null video driver waits for nothing, so the core keeps 60 Hz.
            env PRESS_SOUND_HZ=60 $rest "$here/retroarch" -v -c /tmp/ra.cfg \
                -L "$here/press_sound_libretro.so" >/run/game.log 2>&1 & ;;
        sdl)
            read -r samples rest <<<"$rest"
            env $rest "$here/press-sdl" "$first" "$samples" >/run/game.log 2>&1 & ;;
    esac
    game=$!
    echo "CASE $name: $("$here/press-sound" --presses 30 --listen 10 2>&1 | tail -n 1)"
    kill "$game"; wait "$game" 2>/dev/null
    grep -a 'press-sound core\|^SDL ' /run/game.log
    sleep 1
done <"$here/cases"
echo DONE
