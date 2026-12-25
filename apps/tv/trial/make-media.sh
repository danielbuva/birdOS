#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# The test channels' pictures and sound, made from nothing but ffmpeg: moving
# detail with noise, and a tone. 40 seconds each, in 4 second pieces.
#
#   sh make-media.sh OUT [SECONDS]
#
# Needs an ffmpeg with libx264.
set -eu
out=${1:?usage: make-media.sh OUT [SECONDS]}
seconds=${2:-40}
mkdir -p "$out"
make() { # name size rate kbit h264|mpeg2
    if [ "$5" = h264 ]; then
        video="-c:v libx264 -preset medium -profile:v high" audio="-c:a aac -b:a 128k"
    else
        video="-c:v mpeg2video" audio="-c:a mp2 -b:a 192k"
    fi
    # shellcheck disable=SC2086
    ffmpeg -loglevel error -y -f lavfi -i "testsrc2=size=$2:rate=$3" -f lavfi -i "sine=frequency=440" \
        -t "$seconds" -vf "noise=alls=12:allf=t+u,setsar=1" $video -pix_fmt yuv420p \
        -b:v "${4}k" -maxrate "${4}k" -bufsize "$(($4 * 2))k" -g "$(($3 * 4))" \
        -force_key_frames "expr:gte(t,n_forced*4)" $audio -ac 2 -ar 48000 \
        -f segment -segment_time 4 -segment_format mpegts "$out/$1_%03d.ts"
    echo "made $1"
}
make v360 640x360 30 800 h264
make v720 1280x720 30 2500 h264
make v1080 1920x1080 30 5000 h264
make v720p50 1280x720 50 3500 h264
make v576 720x576 25 3500 mpeg2
