#!/bin/bash
# Builds changed emulators ahead of a release, on the Mac, only while it is quiet.
#
#   prebuild.sh install VOLUME   every 15 minutes from now on, into this volume pair
#   prebuild.sh use VOLUME       build into another pair, as after a new base
#   prebuild.sh hold | resume    leave the volume alone, as while a release is frozen
#   prebuild.sh uninstall        stop, and remove the checkout
#   prebuild.sh status | run
#
# Quiet: on mains power, no key or pointer for 10 minutes, no release build, no handheld
# tool, no emulated machine or Codex task, no other container, and memory free. It takes
# origin/main into a checkout of its own and builds one emulator whose key has changed
# (release.sh, BIRD_CORES_MAX), then looks again. It stops as soon as the Mac is used.
# release.sh takes over at once: it ends this, and keeps what was finished. Nothing is
# signed, packed, published or written to a card.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
# Shared by every checkout of this repository, so release.sh finds it from any.
common=$(cd "$repo" && cd "$(git rev-parse --git-common-dir)" && pwd) || exit 1
lock=$common/bird-prebuild
checkout=${BIRD_PREBUILD_CHECKOUT:-$HOME/.codex/worktrees/prebuild/birdOS}
agent=$HOME/Library/LaunchAgents/os.bird.prebuild.plist
idle_after=${BIRD_PREBUILD_IDLE:-600}
memory_free=${BIRD_PREBUILD_FREE:-40}

say() { echo "$(date '+%F %T') $*"; }
idle_for() { ioreg -c IOHIDSystem | awk '/"HIDIdleTime"/ { printf "%d\n", $NF / 1000000000; exit }'; }
# Why the Mac is not ours now, or nothing. Containers that hold VOLUME are our own.
busy() {
    local volume=$1 other idle
    [[ ! -e $common/bird-prebuild-hold ]] || { echo 'held'; return; }
    [[ ! -e $lock/stop ]] || { echo 'a release build wants the volume'; return; }
    pmset -g batt | grep -q "'AC Power'" || { echo 'on battery'; return; }
    idle=$(idle_for)
    [[ ${idle:-0} -ge $idle_after ]] || { echo 'the Mac is in use'; return; }
    ! pgrep -f 'bird-usb\.sh|bird-bench\.py|kernel/work/device-lab' >/dev/null || { echo 'a handheld tool runs'; return; }
    ! pgrep -f 'qemu-system|codex exec' >/dev/null || { echo 'an emulated machine or a Codex task runs'; return; }
    [[ $(sysctl -n kern.memorystatus_vm_pressure_level) = 1 ]] || { echo 'memory is short'; return; }
    other=$(comm -23 <(docker ps -q 2>/dev/null | sort) <(docker ps -q --filter "volume=$volume" --filter "volume=$volume-armhf" | sort))
    [[ -z $other ]] || { echo 'another container runs'; return; }
}
# What only a start asks for: a build of our own takes memory, and needs a container.
full() {
    local free
    free=$(memory_pressure -Q | awk -F '[ %]+' '/free percentage/ { print $(NF - 1) }')
    [[ ${free:-0} -ge $memory_free ]] || { echo "only ${free:-0}% of memory is free"; return; }
    [[ -z $(docker ps -q 2>/dev/null) ]] || echo 'another container runs'
}
stop_build() { local ids; ids=$(docker ps -q --filter label=bird.prebuild); [[ -z $ids ]] || docker kill $ids >/dev/null 2>&1; }

build() {
    local volume why base left build
    # Not local: the trap reads it after this function has returned.
    volume=$(cat "$common/bird-prebuild-volume" 2>/dev/null) || { say 'no volume, see: prebuild.sh use'; return 1; }
    why=$(busy "$volume")
    why=${why:-$(full)}
    [[ -z $why ]] || { say "not now: $why"; return 0; }
    ! pgrep -f 'tools/system/release\.sh' >/dev/null || { say 'not now: a release build runs'; return 0; }
    docker volume inspect "$volume" >/dev/null 2>&1 || { say "no volume $volume, or Docker is not running"; return 0; }
    if [[ -d $lock ]] && ! kill -0 "$(cat "$lock/pid" 2>/dev/null)" 2>/dev/null; then rm -rf "$lock"; fi
    mkdir "$lock" 2>/dev/null || { say 'not now: the last run still works'; return 0; }
    echo $$ >"$lock/pid"
    work=$(mktemp -d)
    trap 'stop_build; rm -rf "$work" "$lock"' EXIT
    trap 'exit 1' INT TERM
    git -C "$repo" fetch -q origin main && git -C "$repo" checkout -q --detach origin/main || { say 'origin/main not taken'; return 1; }
    base=$(docker run --rm --network none -v "$volume:/work:ro" bird-source:2025.02.21 \
        bash -c 'cat /work/built/base 2>/dev/null || true')
    [[ -n $base ]] || { say "$volume has no finished base"; return 0; }
    if python3 -B "$here/changed-steps.py" "$base" HEAD | grep -q '^base '; then
        say "the base has changed since $volume was built: nothing to do until a new pair has it"
        return 0
    fi
    # release.sh only asks that they are there. Nothing here signs.
    mkdir "$work/keys"; : >"$work/keys/key.pem"; : >"$work/keys/key.pub"
    export BIRD_PREBUILD=1 BIRD_CORES_MAX=1 BIRD_SOURCE_VOLUME=$volume
    export BIRD_SOURCE_DIR=${BIRD_SOURCE_DIR:-${common%/.git}/kernel/work/composition}
    bash "$here/release.sh" "$work/out" 0 0 "$work/keys" fetch fetch >"$work/said" 2>&1 ||
        { say 'the fetch failed'; tail -20 "$work/said"; return 1; }
    while why=$(busy "$volume"); [[ -z $why ]]; do
        rm -f "$work/out/times.txt"
        bash "$here/release.sh" "$work/out" 0 0 "$work/keys" cores cores >"$work/said" 2>&1 &
        build=$!
        while kill -0 $build 2>/dev/null; do
            sleep "${BIRD_PREBUILD_LOOK:-20}"
            why=$(busy "$volume")
            [[ -z $why ]] || stop_build
        done
        if ! wait $build; then
            [[ -n $why ]] && break
            say 'a build failed'; tail -20 "$work/said"; return 1
        fi
        left=$(awk '/^emulators: / { print $4 }' "$work/out/times.txt")
        grep -E '^emulators: |^cores ' "$work/out/times.txt" | cut -c1-120
        [[ ${left:-0} -gt 1 ]] || { say 'every emulator is built'; return 0; }
    done
    say "stopped: ${why:-the Mac is wanted}"
}

install() {
    git -C "$repo" fetch -q origin main
    [[ -d $checkout ]] || git -C "$repo" worktree add -q --detach "$checkout" origin/main
    echo "$1" >"$common/bird-prebuild-volume"
    mkdir -p "${agent%/*}"
    cat >"$agent" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>os.bird.prebuild</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$checkout/tools/system/prebuild.sh</string><string>run</string></array>
<key>EnvironmentVariables</key><dict><key>PATH</key><string>$PATH</string></dict>
<key>StartInterval</key><integer>900</integer>
<key>ProcessType</key><string>Background</string>
<key>LowPriorityIO</key><true/>
<key>StandardOutPath</key><string>$common/bird-prebuild.log</string>
<key>StandardErrorPath</key><string>$common/bird-prebuild.log</string>
</dict></plist>
PLIST
    launchctl bootout "gui/$(id -u)/os.bird.prebuild" 2>/dev/null
    launchctl bootstrap "gui/$(id -u)" "$agent"
}

main() {
    case "${1:-} $#" in
        'run 1') build ;;
        'install 2') install "$2" ;;
        'use 2') echo "$2" >"$common/bird-prebuild-volume" ;;
        'hold 1') : >"$common/bird-prebuild-hold" ;;
        'resume 1') rm -f "$common/bird-prebuild-hold" ;;
        'uninstall 1')
            launchctl bootout "gui/$(id -u)/os.bird.prebuild" 2>/dev/null
            rm -f "$agent" "$common"/bird-prebuild-{volume,hold,log}
            [[ ! -d $checkout ]] || git -C "$repo" worktree remove "$checkout" ;;
        'status 1')
            echo "volume: $(cat "$common/bird-prebuild-volume" 2>/dev/null || echo none)"
            [[ ! -e $common/bird-prebuild-hold ]] || echo held
            tail -8 "$common/bird-prebuild.log" 2>/dev/null ;;
        *) sed -n '2,15s/^# \{0,1\}//p' "$0"; return 2 ;;
    esac
}
# Read whole before it runs: a run takes origin/main into the checkout this file is in.
main "$@"; exit
