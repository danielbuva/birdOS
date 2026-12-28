#!/bin/bash
# prebuild.sh builds one emulator after another while the Mac is quiet, and leaves at once
# when it is used or a release build wants the volume. The Mac's tools, Docker, git and
# release.sh are stand-ins.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
mkdir -p "$work/repo/tools/system" "$work/repo/.git" "$work/bin" "$work/home"
cp "$root/tools/system/prebuild.sh" "$work/repo/tools/system/"
stub() { printf '#!/bin/bash\n%s\n' "$2" >"$work/bin/$1"; chmod +x "$work/bin/$1"; }
stub git '[[ $* != *--git-common-dir* ]] || echo .git'
stub ioreg 'echo "  \"HIDIdleTime\" = $(cat "$S/idle")000000000"'
stub pmset 'echo "Now drawing from '"'"'$(cat "$S/power")'"'"'"'
stub pgrep 'for a; do :; done; [[ -e $S/runs && $(cat "$S/runs") =~ $a ]]'
stub sysctl 'echo 1'
stub memory_pressure 'echo "System-wide memory free percentage: $(cat "$S/free")%"'
stub docker 'case $1 in
    ps) [[ $* != *label=bird.prebuild* || ! -e $S/building ]] || echo ours
        [[ -e $S/other && $* != *--filter* ]] && echo other; true ;;
    kill) echo kill >>"$S/calls"; rm -f "$S/building" ;;
    run) echo base1 ;;
esac'
printf 'import sys\n' >"$work/repo/tools/system/changed-steps.py"
# release.sh: as many to build as $S/left says. With $S/slow it waits to be killed.
cat >"$work/repo/tools/system/release.sh" <<'EOS'
echo "release ${*: -2} max=${BIRD_CORES_MAX:-} volume=$BIRD_SOURCE_VOLUME" >>"$S/calls"
[[ ${*: -1} = cores ]] || exit 0
mkdir -p "$1"; left=$(cat "$S/left")
echo "emulators: 3 kept, $left to build" >>"$1/times.txt"
if [[ -e $S/slow ]]; then
    : >"$S/building"; echo 30 >"$S/idle.next"; cp "$S/idle.next" "$S/idle"
    while [[ -e $S/building ]]; do sleep 0.1; done
    exit 1
fi
echo $((left - 1)) >"$S/left"
EOS
export S=$work/state PATH="$work/bin:$PATH" HOME=$work/home BIRD_PREBUILD_LOOK=0.1
quiet() {
    rm -rf "$S"; mkdir "$S"; : >"$S/calls"
    echo 700 >"$S/idle"; echo 'AC Power' >"$S/power"; echo 60 >"$S/free"; echo 3 >"$S/left"
}
pre() { bash "$work/repo/tools/system/prebuild.sh" "$@" >"$work/said" 2>&1; }
fail() { echo "FAIL: $*"; cat "$S/calls" "$work/said"; exit 1; }
builds() { grep -c '^release cores cores max=1 volume=pair$' "$S/calls" || true; }

quiet
pre use pair || fail 'use'
pre run || fail 'a quiet Mac'
[[ $(builds) = 3 ]] && grep -q 'every emulator is built' "$work/said" || fail 'not one after another to the end'
[[ ! -e $work/repo/.git/bird-prebuild ]] || fail 'the lock stayed'
for case in 'idle 30' 'power Battery Power' 'free 20' 'runs bird-usb.sh' 'runs codex exec' 'runs tools/system/release.sh' 'other 1'; do
    quiet; echo "${case#* }" >"$S/${case%% *}"
    pre run || fail "$case"
    [[ $(builds) = 0 ]] && grep -q 'not now' "$work/said" || fail "it built with $case"
done
quiet; pre hold; pre run; [[ $(builds) = 0 ]] || fail 'held'
pre resume; pre run; [[ $(builds) = 3 ]] || fail 'resumed'
quiet; : >"$S/slow"
pre run || fail 'the Mac is used during a build'
grep -q '^kill$' "$S/calls" && grep -q 'stopped: the Mac is in use' "$work/said" && [[ $(builds) = 1 ]] || fail 'it went on'
[[ ! -e $work/repo/.git/bird-prebuild ]] || fail 'the lock stayed after a stop'
echo 'prebuild: PASS'
