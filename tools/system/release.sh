#!/bin/bash
# The one build, from sources to a signed .birdupdate file.
#
#   release.sh OUT NUMBER FOLLOWS KEYS [STEP [LAST]]
#
# Run it from a clean checkout of a pushed commit. OUT gets one log per stage,
# times.txt, the signed build in bNUMBER and names-bNUMBER, which reads its crash
# logs: keep that folder as long as anybody runs the build. KEYS holds key.pem and key.pub,
# and apps.pub once there is a key for apps: without it the store adds none.
# apps.pem beside it signs the looks made for this build, in OUT/along/apps. The
# update file only lists them (docs/ONE_BUILD_UPDATE.md): a card gets a new version
# of those it has, and nobody downloads the others. Without it a card's look stays behind.
# An empty file named release beside them makes a release build, where Auto sleep
# starts at 10 minutes. Without it the build is a development build and starts
# with it off. Two keys in key.pub are release keys, so they need that file.
# A folder named public beside them holds the update file of every build that was
# ever given to people. A release build needs it, empty before the first one: the
# own updater of each of them then has to install this build
# (check-update-path.py). Put this one there once it is published.
# FOLLOWS is the lowest build number this one may replace. With an unused
# BIRD_SOURCE_VOLUME pair every stage is rebuilt. BIRD_CACHE_VOLUME names an
# older pair to copy only the checked downloads from. STEP resumes a stopped
# run: prepare fetch base boot cores apps providers dsperate system sign. LAST ends it after
# that step. A later commit goes on in the same volumes with a new OUT and fetch.
# changed-steps.py BUILT says which of the steps between it needs: fetch fetch, then
# each of those as STEP STEP, then system. The volume keeps the commit that each step
# was built from, and system refuses one that is out of date.
# A release build also gets OUT/source, the source to offer beside it, and
# OUT/newest, which goes into the same GitHub release: a console that is asked to
# look online finds the update file through it. OUT/along/apps/*.birdapp have to be
# in that release too, under their own names, or a card's look can't be renewed.
# OUT/languages and OUT/*.birdlang go there too: the Language setting downloads them.
# The signed SYSTEM holds the big emulators as parts that can be deleted and
# added again (docs/CHOICES.md). It is made after the whole one has passed its
# checks, and must be that one with files only moved.
# Nothing here writes to a card or publishes anything.
# BIRD_SIDE_BY_SIDE=1 runs boot, cores and apps at the same time.
# BIRD_CHECKS_AFTER=1 signs beside the guest checks of SYSTEM; a failed one marks the file .failed.
# BIRD_KEEP=1 keeps boot, apps, providers and dsperate where nothing they read has changed.
# BIRD_OWN=1, as own-build.sh sets it, builds a commit that is not on origin/main, and key.pub may
# hold up to three keys without the file release, which it may not have (docs/BUILDING.md).
set -euo pipefail
[[ $# -ge 4 && $# -le 6 ]] || { sed -n '2,41s/^# \{0,1\}//p' "$0"; exit 2; }
# A release is the RG34XX-SP's. Another handheld's parts never go into one (devices/README.md).
if [[ -n ${BIRD_DEVICE:-} ]]; then echo 'release.sh builds the RG34XX-SP only: unset BIRD_DEVICE' >&2; exit 2; fi
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
mkdir -p "$1"
out=$(cd "$1" && pwd); number=$2; follows=$3; keys=$(cd "$4" && pwd); from=${5:-prepare}; last=${6:-sign}
# Told at each start of a build, never a reason to stop it.
python3 -B "$here/portmaster-newest.py" | tee "$out/portmaster-newest.txt" || :
for name in "$from" "$last"; do
    case $name in prepare|fetch|base|boot|cores|apps|providers|dsperate|system|sign) ;; *) exit 2 ;; esac
done
[[ $number =~ ^[0-9]+$ && $follows =~ ^[0-9]+$ && -f $keys/key.pem && -f $keys/key.pub ]] || exit 2
if [[ -n ${BIRD_OWN:-} && -f $keys/release ]]; then
    echo 'BIRD_OWN makes no release build'; exit 2
fi
[[ -z ${BIRD_OWN:-} ]] || export BIRD_OWN_NUMBER=$number  # version.py
if [[ $(grep -c '^-----BEGIN' "$keys/key.pub") -gt 1 && ! -f $keys/release && -z ${BIRD_OWN:-} ]]; then
    echo "release keys without the file $keys/release"; exit 2
fi
if [[ -f $keys/release && ! -d $keys/public ]]; then
    echo "a release build needs $keys/public with the update files of all public builds, empty before the first"; exit 2
fi
# The test key for apps is for our own units (dani, 2026-12-24). Its private half
# lies on a computer that is online, so no build for other people may trust it.
if [[ -f $keys/release && -f $keys/apps.pub ]]; then
    python3 -B - "$keys/apps.pub" <<'PY'
import base64, hashlib, re, sys
TEST = "512a5abe1e4f8f26f1b23a4057d1122fbea7eaaa6b2375d630d95bec5f384e38"
found = re.findall(r"-----BEGIN PUBLIC KEY-----(.*?)-----END PUBLIC KEY-----", open(sys.argv[1]).read(), re.S)
if not found or TEST in (hashlib.sha256(base64.b64decode(k)).hexdigest() for k in found):
    sys.exit("a release build needs the real apps key, not the test one")
PY
fi
# Two looks draw their pictures as they are built, which is the last step.
if [[ -f $keys/apps.pem ]] && ! python3 -c 'import numpy, PIL'; then
    echo 'the looks need NumPy and Pillow for this python3'; exit 2
fi
export BIRD_SOURCE_VOLUME=${BIRD_SOURCE_VOLUME:?name the volume pair to build in}
image=bird-source:2025.02.21
cd "$repo"
[[ -z $(git status --porcelain --untracked-files=no) ]] || { echo 'commit or drop the local changes first'; exit 1; }
if [[ -z ${BIRD_OWN:-} ]]; then
    git fetch -q origin main
    git merge-base --is-ancestor HEAD origin/main || { echo 'this commit is not on origin/main'; exit 1; }
fi
commit=$(git rev-parse HEAD)
# The builds that prebuild.sh makes while the Mac is quiet end as soon as a release is
# built here. What they finished is kept.
if [[ -z ${BIRD_PREBUILD:-} ]]; then
    early=$(git rev-parse --git-common-dir)/bird-prebuild
    while [[ -d $early ]] && kill -0 "$(cat "$early/pid" 2>/dev/null)" 2>/dev/null; do
        : >"$early/stop"
        ids=$(docker ps -q --filter label=bird.prebuild)
        [[ -z $ids ]] || docker kill $ids >/dev/null 2>&1 || true
        sleep 1
    done
fi
if [[ $from = prepare || ! -e $out/commit ]]; then echo "$commit" >"$out/commit"; fi
[[ $(cat "$out/commit") = "$commit" ]] || { echo 'the earlier steps used another commit'; exit 1; }

# BIRD_SIDE_BY_SIDE=1 runs boot, cores and the building of apps at the same time. Each writes folders
# of its own in the volume and only reads the base (compose.sh shares the volume's lock with them).
pids=()
beside=
aside() {
    if [[ -z ${BIRD_SIDE_BY_SIDE:-} ]]; then "$@"; return; fi
    [[ -n $beside ]] || idle
    beside=1
    "$@" &
    pids+=($!)
}
# Every one is waited for, so a failed step never leaves another at work behind a closed run.
join() {
    local pid bad=0
    for pid in ${pids[@]+"${pids[@]}"}; do wait "$pid" || bad=1; done
    pids=()
    beside=
    [[ $bad = 0 ]] || { echo 'FAILED: a step that ran side by side, see above'; exit 1; }
}
checks=
verdict() {
    local pid=$checks
    checks=
    [[ -n $pid ]] || return 0
    if wait "$pid"; then echo 'the checks of SYSTEM passed'; return 0; fi
    echo "FAILED: the checks of SYSTEM, see $out/system-multilib-test.log. Don't hand this build on."
    [[ -z ${file:-} || ! -f $file ]] || mv "$file" "$file.failed"
    return 1
}
on=
step() {
    if [[ -n ${ended:-} ]]; then join; echo "stopped after $last"; exit 0; fi
    if [[ $from = "$1" ]]; then on=1; fi
    if [[ $last = "$1" ]]; then ended=1; fi
    [[ -n $on ]] || return 1
    echo "== $1 $(date +%T)"
}
run() {
    local log=$out/${LOG:-$1}.log start=$SECONDS
    "$here/build.sh" "$@" >"$log" 2>&1 || { echo "FAILED: $*, see $log"; tail -25 "$log"; return 1; }
    echo "$* $((SECONDS - start)) s" | tee -a "$out/times.txt"
}
# The two ABIs have separate volumes, so their long stages run together.
both() {
    local other
    run "$1" & other=$!
    run "$2" || { wait "$other" || true; return 1; }
    wait "$other"
}

# Which commit an output in the volume comes from. Nothing says so while a step runs or after it failed.
# Only the first volume of the pair keeps it.
built() {
    docker run --rm --network none --user 0 -v "$BIRD_SOURCE_VOLUME:/work" "$image" \
        bash -ec 'mkdir -p /work/built; rm -f "/work/built/$1"; if [[ -n $2 ]]; then echo "$2" >"/work/built/$1"; fi' built "$1" "${2:-}"
}

# The two volumes of a pair name it, so that neither is taken for another pair's.
name_pair() {
    local abi
    for abi in '' -armhf; do
        docker run --rm --network none --user 0 -v "$BIRD_SOURCE_VOLUME$abi:/work" "$image" \
            bash -ec 'mkdir -p /work/built; echo "$1" >/work/built/pair' pair "$BIRD_SOURCE_VOLUME"
    done
}
# clear STEP FOLDER...: the recipes refuse to write into an older output, so it goes before the step runs again.
# Only where this script has kept the base's record: in any other volume the recipe stops, as it always did.
# Nothing goes while a container still has one of the volumes, or if they are not one pair.
idle() {
    local abi busy
    for abi in '' -armhf; do
        busy=$(docker ps -q --filter "volume=$BIRD_SOURCE_VOLUME$abi")
        [[ -z $busy ]] || { echo "container ${busy//$'\n'/ } still works in $BIRD_SOURCE_VOLUME$abi"; exit 1; }
    done
}
clear() {
    local step=$1 abi; shift
    # Side by side, the steps have their own containers in the volume: aside looked before the first.
    [[ -n $beside ]] || idle
    for abi in '' -armhf; do
        docker run --rm --network none --user 0 -v "$BIRD_SOURCE_VOLUME:/record:ro" -v "$BIRD_SOURCE_VOLUME$abi:/work:ro" \
            "$image" bash -ec '[[ ! -s /record/built/base || $(cat /work/built/pair 2>/dev/null) = "$1" ]]' same "$BIRD_SOURCE_VOLUME" ||
            { echo "$BIRD_SOURCE_VOLUME$abi does not say that it belongs to the pair $BIRD_SOURCE_VOLUME"; exit 1; }
    done
    built "$step"
    for abi in '' -armhf; do
        docker run --rm --network none --user 0 -v "$BIRD_SOURCE_VOLUME:/record:ro" -v "$BIRD_SOURCE_VOLUME$abi:/work" "$image" \
            bash -ec '[[ -s /record/built/base ]] || exit 0
                cd /work; for folder; do rm -rf --one-file-system "./${folder:?}"; done' clear "$@"
    done
}

if step prepare; then
    # A new Buildroot has a new image, and fetch builds it only after this step.
    docker build --platform linux/arm64 -t "$image" "$here" >"$out/image.log" 2>&1 || { tail -25 "$out/image.log"; exit 1; }
    for abi in '' -armhf; do
        docker volume create "$BIRD_SOURCE_VOLUME$abi" >/dev/null
        [[ -n ${BIRD_CACHE_VOLUME:-} ]] || continue
        docker run --rm --network none --user 0 -v "$BIRD_CACHE_VOLUME$abi:/old:ro" -v "$BIRD_SOURCE_VOLUME$abi:/new" \
            "$image" bash -ec '[ -z "$(ls -A /new)" ] || { echo "volume is in use"; exit 1; }
            cp -a /old/cache /new/cache; chown --reference=/old /new; chmod --reference=/old /new'
    done
fi
if step fetch; then
    for stage in fetch fetch-boot fetch-cores fetch-providers fetch-reader fetch-dsperate fetch-armhf check; do run $stage; done
fi
# For commands without input, redirect from /dev/null. An empty
# pipeline writer can lose a race with a fast reader under pipefail.
cores_volume() {
    docker run --rm -i --network none --user 0 -v "$BIRD_SOURCE_VOLUME:/work$1" "$image" bash -ec "$2" cores "${@:3}"
}
# BIRD_KEEP=1, for a fast build, leaves boot, apps, providers or dsperate as the volume holds it
# when no file that the step or the base reads has changed since it was made.
kept() {
    local was
    [[ -n ${BIRD_KEEP:-} ]] || return 1
    was=$(</dev/null cores_volume :ro "cat /work/built/$1 2>/dev/null || true")
    [[ -n $was ]] || return 1
    python3 -B "$here/changed-steps.py" --check "$commit" "base=$was" "$1=$was" >/dev/null || return 1
    built "$1" "$commit"
    echo "$1 kept, built from ${was:0:9}" | tee -a "$out/times.txt"
}
docker run --rm --network none -v "$BIRD_SOURCE_VOLUME:/work:ro" "$image" test ! -e /work/built/device ||
    { echo "$BIRD_SOURCE_VOLUME holds another handheld's parts, or could not be read"; exit 1; }
if step base; then built base; both armhf base; name_pair; built base "$commit"; fi
boot() { if kept boot; then return; fi; clear boot boot; run firmware; run early; run kernel; if grep -q '^START = 1' "$here/card.py"; then run start; fi; built boot "$commit"; }
if step boot; then aside boot; fi
# Each emulator has a folder of its own in cores, and in it core-key, the key it was built with:
# a hash of all that goes into it (changed-steps.py --core-keys). It is kept while that stays.
cores() {
    local base wanted plan name total kept=0 names=() gone=() prove=() ok=1
    base=$(</dev/null cores_volume :ro 'cat /work/built/base 2>/dev/null || true')
    # A volume whose base has no record: nothing says what its emulators are.
    if [[ -z $base ]]; then clear cores cores; run cores; return; fi
    wanted=$(python3 -B "$here/changed-steps.py" --core-keys "$commit" "$base")
    total=$(grep -c . <<<"$wanted")
    # BIRD_CORES_BUILD, for a fast build, says which emulators changed: those are built, and every
    # other one that is there is taken as it is and gets this commit's key. Nothing proves it.
    if [[ -n ${BIRD_CORES_BUILD+set} ]]; then
        for name in ${BIRD_CORES_BUILD}; do
            grep -q "^$name " <<<"$wanted" || { echo "BIRD_CORES_BUILD: there is no emulator $name"; return 1; }
        done
    fi
    plan=$(cores_volume :ro 'shopt -s nullglob
        ours=" "
        while read -r name key; do
            [[ -n $name ]] || continue
            dir=core-${name//_/-}; ours="$ours$dir "
            if [[ $1 = set && -d /work/cores/$dir && " $2 " != *" $name "* ]]; then echo "kept $name"
            elif [[ $1 != set && -d /work/cores/$dir && $(cat "/work/cores/$dir/core-key" 2>/dev/null) = "$key" ]]; then echo "kept $name"
            else echo "build $name"; if [[ -e /work/cores/$dir ]]; then echo "gone $dir"; fi; fi
        done
        for path in /work/cores/*; do
            [[ ${path##*/} = build.lock || $ours = *" ${path##*/} "* ]] || echo "gone ${path##*/}"
        done' "${BIRD_CORES_BUILD+set}" "$(echo ${BIRD_CORES_BUILD-})" <<<"$wanted")
    while read -r what name; do
        case $what in
            build) names+=("$name") ;;
            gone) gone+=("cores/$name") ;;
            kept)
                # BIRD_CORES_FRESH builds them all again. BIRD_CORES_PROVE, a list of names
                # or all, also compares what it builds with what would have been kept.
                if [[ " ${BIRD_CORES_PROVE:-} " = *" $name "* || ${BIRD_CORES_PROVE:-} = all ]]; then
                    prove+=("$name"); names+=("$name"); gone+=("cores/core-${name//_/-}")
                elif [[ -n ${BIRD_CORES_FRESH:-} ]]; then
                    names+=("$name"); gone+=("cores/core-${name//_/-}")
                else kept=$((kept + 1)); fi ;;
        esac
    done <<<"$plan"
    if [[ -n ${BIRD_CORES_BUILD+set} ]]; then
        printf '%s\n' "$wanted" | cores_volume '' 'building=" $* "
            while read -r name key; do
                dir=/work/cores/core-${name//_/-}
                if [[ -n $name && $building != *" $name "* && -d $dir ]]; then echo "$key" >"$dir/core-key"; fi
            done' ${names[@]+"${names[@]}"}
    fi
    echo "emulators: $kept kept, ${#names[@]} to build" | tee -a "$out/times.txt"
    # BIRD_CORES_MAX builds no more than that many of them, and leaves the rest as it is.
    if [[ -n ${BIRD_CORES_MAX:-} && ${#names[@]} -gt 0 ]]; then
        [[ ${#names[@]} -le $BIRD_CORES_MAX ]] || partial=1
        names=("${names[@]:0:$BIRD_CORES_MAX}")
        gone=()
        for name in "${names[@]}"; do gone+=("cores/core-${name//_/-}"); done
    fi
    if [[ ${#prove[@]} -gt 0 ]]; then
        </dev/null cores_volume '' 'rm -rf /work/core-proof; mkdir /work/core-proof
            for name; do cp -a "/work/cores/core-${name//_/-}" /work/core-proof/; done' "${prove[@]}"
    fi
    if [[ ${#gone[@]} -gt 0 ]]; then clear cores "${gone[@]}"; else built cores; fi
    [[ ${#names[@]} -gt 0 ]] || return 0
    # They are built from the commit's own files, so that a file edited here meanwhile can't get
    # into a build that carries the commit's key. cores.sh puts each key into its emulator's folder.
    local tree
    tree=$(cd "$out" && pwd)/cores-tree
    rm -rf "$tree"; mkdir "$tree"
    git archive "$commit" | tar -x -C "$tree"
    # Without names, the recipe builds them all.
    [[ ${#names[@]} != "$total" ]] || set -- cores
    [[ ${#names[@]} = "$total" ]] || set -- cores "${names[@]}"
    here=$tree/tools/system BIRD_SOURCE_DIR=${BIRD_SOURCE_DIR:-$repo/kernel/work/composition} BIRD_CORE_KEYS=$wanted \
        run "$@" || ok=
    rm -rf "$tree"
    [[ -n $ok ]] || return 1
    if [[ ${#prove[@]} -gt 0 ]]; then
        </dev/null cores_volume '' 'bad=0
            for name; do
                dir=core-${name//_/-}
                if diff -rq --no-dereference "/work/core-proof/$dir" "/work/cores/$dir"; then echo "$name: the same"; else bad=1; fi
            done
            [[ $bad = 1 ]] || rm -rf /work/core-proof
            exit $bad' "${prove[@]}" >"$out/cores-proof.txt" 2>&1 || {
            echo "FAILED: a fresh build differs from the kept one, see $out/cores-proof.txt; the kept ones are in core-proof"
            return 1; }
    fi
}
emulators() {
    partial=
    cores
    [[ -n $partial ]] || built cores "$commit"
}
if step cores; then aside emulators; fi
if step apps && ! kept apps; then
    clear apps apps clients box86 compat portmaster
    aside both apps-armhf apps
    # What follows starts the emulators, so it waits for them.
    join
    run clients; run saves; built apps "$commit"
fi
# Each of the three has a folder of its own, so a fast build can build one of them alone.
providers() {
    local was part
    if kept providers; then return; fi
    was=$(</dev/null cores_volume :ro 'cat /work/built/providers 2>/dev/null || true')
    local build=()
    for part in providers port-libs reader; do
        if [[ -n ${BIRD_KEEP:-} && -n $was ]] && python3 -B "$here/changed-steps.py" --part "$part" "$was" "$commit" &&
            </dev/null cores_volume :ro "[[ -d /work/$part ]]"; then
            echo "$part kept, built from ${was:0:9}" | tee -a "$out/times.txt"
        else build+=("$part"); fi
    done
    if [[ ${#build[@]} -gt 0 ]]; then
        clear providers "${build[@]}"
        for part in "${build[@]}"; do run "$part"; done
    fi
    built providers "$commit"
}
# Alone: it installs libraries into the base, which the three before it read.
if step providers; then join; providers; fi
# A step of its own: its patches change more often than the other programs.
dsperate() { if kept dsperate; then return; fi; clear dsperate dsperate; run dsperate; built dsperate "$commit"; }
if step dsperate; then dsperate; fi
if step system; then
    join
    # The system stage packs whatever is there, so an old output would be signed unseen.
    from_commit=()
    for one in base boot cores apps providers dsperate; do
        from_commit+=("$one=$(docker run --rm --network none -v "$BIRD_SOURCE_VOLUME:/work:ro" "$image" \
            bash -c 'cat "/work/built/$1" 2>/dev/null || true' cat "$one")")
    done
    python3 -B "$here/changed-steps.py" --check "$commit" "${from_commit[@]}" || {
        echo 'run those steps first, each as STEP STEP'; exit 1; }
    docker run --rm --network none --user 0 -v "$BIRD_SOURCE_VOLUME:/work" "$image" rm -rf /work/console-multilib
    rm -rf "${out:?}/guest" "$out/checked"
    run system-multilib
    rm -f "$out/check-ppsspp"
    BIRD_PPSSPP_PROBE=$out/check-ppsspp run system-multilib-test & checks=$!
    BIRD_PROFILE=console-multilib BIRD_GUEST_DIR=$out/guest run boot-test || { wait "$checks" || true; exit 1; }
    # A fast build is signed beside them and hears the verdict at its end. Never a release build,
    # and only when this run signs.
    if [[ -n ${BIRD_CHECKS_AFTER:-} && $last = sign && ! -f $keys/release ]]; then
        trap 'code=$?; verdict || code=1; exit $code' EXIT
    else
        wait "$checks"; checks=
    fi
    docker run --rm --network none --user 0 -v "$BIRD_SOURCE_VOLUME:/work" "$image" rm -rf /work/console-multilib-alpha-parts
    LOG=system-parts BIRD_ALPHA_PARTS=1 run system-multilib
    docker run --rm --network none --user 0 -v "$BIRD_SOURCE_VOLUME:/work:ro" -v "$here:/recipe:ro" \
        "$image" bash /recipe/check-parts.sh >"$out/check-parts.log" 2>&1 ||
        { echo "FAILED: the parts are not the whole SYSTEM, see $out/check-parts.log"; tail -25 "$out/check-parts.log"; exit 1; }
    docker run --rm --network none -v "$BIRD_SOURCE_VOLUME:/work:ro" "$image" \
        tar cf - -C /work console-multilib-alpha-parts/SYSTEM console-multilib-alpha-parts/packs |
        tar xf - -C "$out/guest"
    if [[ -f $keys/release ]] && grep -q 'license texts are missing' "$out/system-multilib.log"; then
        echo "a release needs every license text, see $out/system-multilib.log"; exit 1
    fi
    echo "$commit" >"$out/checked"
fi
if step sign; then
    # Only what the system step built and checked from this commit.
    [[ -f $out/checked && $(cat "$out/checked") = "$commit" ]] || { echo 'the system step has not passed'; exit 1; }
    rm -rf "${out:?}/scratch" "$out/b$number"
    mkdir "$out/scratch"
    release=$(python3 -B "$here/version.py")
    # Every look for this build's menu, and every language. A card takes what it has.
    # The languages go into the update file, the looks are published beside it.
    rm -rf "${out:?}/along"
    mkdir -p "$out/along/languages"
    python3 -B generate-launcher-menu.py --languages "$out/along/languages"
    if [[ -f $keys/apps.pem ]]; then
        python3 -B tools/apps/card-themes.py --number "$number" "$out/along/apps" "$keys/apps.pem" "$keys/key.pem"
        # A card made on the page starts with this one. Without it our menu shows before the welcome.
        [[ -f $out/along/apps/welcome-$number.birdapp ]] || { echo 'the welcome'"'"'s start program is not packed'; exit 1; }
    fi
    PYTHONPATH=$here python3 -B - "$out" "$release" "$number" "$follows" "$keys" <<'PY'
import json
import shutil
import sys
from pathlib import Path
import updates
out, release, number, follows, keys = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], Path(sys.argv[5])
# Signed here first: it becomes bNUMBER only after it has started in a guest.
guest, build = out/"guest", out/"scratch/signed"
how = dict(rescue_key=keys/"key.pub", apps_key=apps if (apps := keys/"apps.pub").is_file() else None,
           release_build=(keys/"release").is_file(), pack=bool(updates.payload.PACK_BIRD), along=out/"along")
# The whole build's files are started first: the guest's checks use every emulator.
whole = out/"scratch/whole"
updates.specialize(guest, out/"scratch/first", release, whole/"boot", whole/"runtime",
                   image="console-multilib", **how)
updates.start_release(guest, out/"scratch/start", whole/"boot", whole/"runtime")
# What is signed: the same build with the parts beside its SYSTEM.
updates.specialize(guest, out/"scratch/parts", release, build/"boot", build/"runtime",
                   image="console-multilib-alpha-parts", **how)
packs = guest/"console-multilib-alpha-parts/packs"
shutil.copytree(packs, build/"runtime/packs", ignore=shutil.ignore_patterns("*.json"))
rows = {name: row for name, row in json.loads((packs/"alpha-layout.json").read_bytes())["parts"].items()
        if row["packed"]}
# The marker and the libraries go together (offline.MOVED): a card with ports gets
# compat32 by the marker, and needs it only when the libraries are in there.
missing = [what for what, there in (
    ("update/lib32-in-part in the boot files", (build/"boot/update/lib32-in-part").is_file()),
    ("usr/lib32 in compat32", "usr/lib32" in rows.get("compat32", {}).get("roots", ()))) if not there]
if missing:
    sys.exit("not signed, the build lacks " + " and ".join(missing))
updates.offline.sign_build(build, keys/"key.pem", int(number), int(follows),
                           {name: row["requires"] for name, row in rows.items()},
                           [name for name, row in rows.items() if row.get("extra")])
desc = updates.offline.verify_build(build, keys/"key.pub")
print("signed", desc["release"], "build", desc["build"], "parts", " ".join(sorted(desc["packs"])))
PY
    # The guest starts its own image's kernel, so the signed one is compared here.
    for file in KERNEL dtb.img; do
        cmp "$out/scratch/whole/boot/$file" "$out/scratch/signed/boot/$file" || {
            rm -rf "${out:?}/scratch/signed"
            echo "FAILED: the parts build has another $file"; exit 1; }
    done
    # The parts files themselves, started before they count as a build: PID 1 is
    # compiled for parts, so the whole build's start says nothing about it.
    # Its PPSSPP probe is built early in the checks of SYSTEM, which may still run.
    while [[ -n $checks && ! -f $out/check-ppsspp ]] && kill -0 "$checks" 2>/dev/null; do sleep 5; done
    started=$SECONDS
    "$repo/tools/cloud/parts-guest-docker.sh" "$out/scratch/signed" "$BIRD_SOURCE_VOLUME" \
        "$out/check-ppsspp" >"$out/parts-guest.log" 2>&1 || {
        rm -rf "${out:?}/scratch/signed"
        echo "FAILED: the signed parts build did not pass in the guest, see $out/parts-guest.log"
        tail -25 "$out/parts-guest.log"; exit 1; }
    echo "parts-guest $((SECONDS - started)) s" | tee -a "$out/times.txt"
    # What turns a crash log's addresses back into names stays here, never on a card. It has to
    # be of this very KERNEL (docs/CRASH_LOG.md#names-for-the-addresses).
    rm -rf "${out:?}/names-b$number"
    cp -R "$out/guest/linux/names" "$out/scratch/names"
    (cd "$out/scratch/signed/boot" && shasum -a 256 -c "$out/scratch/names/KERNEL.sha256") >/dev/null || {
        rm -rf "${out:?}/scratch/signed"
        echo "FAILED: the names are of another KERNEL"; exit 1; }
    { echo "birdOS $release"; echo "build $number"; } >"$out/scratch/names/build.txt"
    mv "$out/scratch/names" "$out/names-b$number"
    mv "$out/scratch/signed" "$out/b$number"
    rm -rf "${out:?}/scratch" "$out/guest"
    file=$out/birdOS-${release#v}-build$number.birdupdate
    rm -f "$file"
    python3 -B kernel/rocknix/provision/handheld.py pack "$out/b$number" "$file" "$out/along"
    ls -l "$file"
    # What is on people's cards can't be repaired later. Each has to take this one.
    shopt -s nullglob
    older=("$keys"/public/*.birdupdate)
    shopt -u nullglob
    if [[ ${#older[@]} -gt 0 ]]; then
        python3 -B "$here/check-update-path.py" "$file" "${older[@]}" >"$out/update-path.log" 2>&1 || {
            mv "$file" "$file.refused"
            echo "FAILED: a public build's own updater does not take this one, see $out/update-path.log"
            tail -25 "$out/update-path.log"; exit 1; }
        cat "$out/update-path.log"
    fi
    # The source offered beside a release (docs/ALPHA_SOURCE_OFFER.md).
    if [[ -f $keys/release ]]; then
        rm -f "$out/newest"
        python3 -B kernel/rocknix/provision/handheld.py announce "$file" \
            "https://github.com/danielbuva/birdOS/releases/download/$release/${file##*/}" "$out/newest"
        # What Settings > System > Language downloads (docs/LANGUAGES.md).
        rm -f "$out"/*.birdlang "$out/languages"
        cp "$out"/along/languages/*.birdlang "$out"
        python3 -B tools/apps/app.py languages "$out" \
            "https://github.com/danielbuva/birdOS/releases/download/$release" "$keys/key.pem" "$out/languages"
        rm -rf "${out:?}/source"
        python3 -B "$here/source-bundle.py" "$out/source" --commit "$commit" --fetch \
            --volume "$BIRD_SOURCE_VOLUME" || echo "DO NOT PUBLISH: the source is incomplete, see $out/source/MISSING.txt"
    fi
fi
verdict || exit 1
echo "done $(date +%T)"
