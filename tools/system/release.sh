#!/bin/bash
# The one build, from sources to a signed .birdupdate file.
#
#   release.sh OUT NUMBER FOLLOWS KEYS [STEP [LAST]]
#
# Run it from a clean checkout of a pushed commit. OUT gets one log per stage,
# times.txt and the signed build in bNUMBER. KEYS holds key.pem and key.pub,
# and apps.pub once there is a key for apps: without it the store adds none.
# apps.pem beside it signs the looks that the update file carries along
# (docs/ONE_BUILD_UPDATE.md). Without it a card's look stays behind.
# An empty file named release beside them makes a release build, where Auto sleep
# starts at 10 minutes. Without it the build is a development build and starts
# with it off. Two keys in key.pub are release keys, so they need that file.
# FOLLOWS is the lowest build number this one may replace. With an unused
# BIRD_SOURCE_VOLUME pair every stage is rebuilt. BIRD_CACHE_VOLUME names an
# older pair to copy only the checked downloads from. STEP resumes a stopped
# run: prepare fetch base boot cores apps providers system sign. LAST ends it after
# that step. A later commit goes on in the same volumes with a new OUT and fetch.
# A release build also gets OUT/source, the source to offer beside it, and
# OUT/newest, which goes into the same GitHub release: a console that is asked to
# look online finds the update file through it. OUT/languages and OUT/*.birdlang
# go there too: the Language setting downloads them.
# Nothing here writes to a card or publishes anything.
set -euo pipefail
[[ $# -ge 4 && $# -le 6 ]] || { sed -n '2,22s/^# \{0,1\}//p' "$0"; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
mkdir -p "$1"
out=$(cd "$1" && pwd); number=$2; follows=$3; keys=$(cd "$4" && pwd); from=${5:-prepare}; last=${6:-sign}
for name in "$from" "$last"; do
    case $name in prepare|fetch|base|boot|cores|apps|providers|system|sign) ;; *) exit 2 ;; esac
done
[[ $number =~ ^[0-9]+$ && $follows =~ ^[0-9]+$ && -f $keys/key.pem && -f $keys/key.pub ]] || exit 2
if [[ $(grep -c '^-----BEGIN' "$keys/key.pub") -gt 1 && ! -f $keys/release ]]; then
    echo "release keys without the file $keys/release"; exit 2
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
export BIRD_SOURCE_VOLUME=${BIRD_SOURCE_VOLUME:?name the volume pair to build in}
image=bird-source:2025.02.21
cd "$repo"
[[ -z $(git status --porcelain --untracked-files=no) ]] || { echo 'commit or drop the local changes first'; exit 1; }
git fetch -q origin main
git merge-base --is-ancestor HEAD origin/main || { echo 'this commit is not on origin/main'; exit 1; }
commit=$(git rev-parse HEAD)
if [[ $from = prepare || ! -e $out/commit ]]; then echo "$commit" >"$out/commit"; fi
[[ $(cat "$out/commit") = "$commit" ]] || { echo 'the earlier steps used another commit'; exit 1; }

on=
step() {
    if [[ -n ${ended:-} ]]; then echo "stopped after $last"; exit 0; fi
    if [[ $from = "$1" ]]; then on=1; fi
    if [[ $last = "$1" ]]; then ended=1; fi
    [[ -n $on ]] || return 1
    echo "== $1 $(date +%T)"
}
run() {
    local log=$out/$1.log start=$SECONDS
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
    for stage in fetch fetch-boot fetch-cores fetch-providers fetch-reader fetch-armhf check; do run $stage; done
fi
if step base; then both armhf base; fi
if step boot; then run firmware; run kernel; run early; fi
if step cores; then run cores; fi
if step apps; then both apps-armhf apps; run clients; run saves; fi
if step providers; then run providers; run port-libs; run reader; fi
if step system; then
    docker run --rm --network none --user 0 -v "$BIRD_SOURCE_VOLUME:/work" "$image" rm -rf /work/console-multilib
    rm -rf "${out:?}/guest" "$out/checked"
    run system-multilib
    run system-multilib-test & checks=$!
    BIRD_PROFILE=console-multilib BIRD_GUEST_DIR=$out/guest run boot-test || { wait "$checks" || true; exit 1; }
    wait "$checks"
    if [[ -f $keys/release ]] && grep -q 'license texts are missing' "$out/system-multilib.log"; then
        echo "a release needs every license text, see $out/system-multilib.log"; exit 1
    fi
    echo "$commit" >"$out/checked"
fi
if step sign; then
    # Only what the system step built and checked from this commit.
    [[ -f $out/checked && $(cat "$out/checked") = "$commit" ]] || { echo 'the system step has not passed'; exit 1; }
    rm -rf "${out:?}/scratch" "$out/b$number"
    mkdir "$out/b$number"
    release=$(python3 -B "$here/version.py")
    # Every look for this build's menu, and every language. A card takes what it has.
    rm -rf "${out:?}/along"
    mkdir -p "$out/along/languages"
    python3 -B generate-launcher-menu.py --languages "$out/along/languages"
    if [[ -f $keys/apps.pem ]]; then
        python3 -B tools/apps/card-themes.py --number "$number" "$out/along/apps" "$keys/apps.pem" "$keys/key.pem"
    fi
    PYTHONPATH=$here python3 -B - "$out" "$release" "$number" "$follows" "$keys" <<'PY'
import sys
from pathlib import Path
import updates
out, release, number, follows, keys = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], Path(sys.argv[5])
build = out/("b" + number)
updates.specialize(out/"guest", out/"scratch", release, build/"boot", build/"runtime",
                   image="console-multilib", rescue_key=keys/"key.pub",
                   apps_key=apps if (apps := keys/"apps.pub").is_file() else None,
                   release_build=(keys/"release").is_file(), pack=bool(updates.payload.PACK_BIRD),
                   along=out/"along")
# Start the exact files about to be signed, with their real storage mount.
updates.start_release(out/"guest", out/"scratch/start", build/"boot", build/"runtime")
updates.offline.sign_build(build, keys/"key.pem", int(number), int(follows))
desc = updates.offline.verify_build(build, keys/"key.pub")
print("signed", desc["release"], "build", desc["build"])
PY
    rm -rf "${out:?}/scratch" "$out/guest"
    file=$out/birdOS-${release#v}-build$number.birdupdate
    rm -f "$file"
    python3 -B kernel/rocknix/provision/handheld.py pack "$out/b$number" "$file" "$out/along"
    ls -l "$file"
    # The source offered beside a release (docs/ALPHA_SOURCE_OFFER.md).
    if [[ -f $keys/release ]]; then
        rm -f "$out/newest"
        python3 -B kernel/rocknix/provision/handheld.py announce "$file" \
            "https://github.com/danielbuva/birdOS/releases/download/$release/${file##*/}" "$out/newest"
        # What Manage > System > Language downloads (docs/LANGUAGES.md).
        rm -f "$out"/*.birdlang "$out/languages"
        python3 -B generate-launcher-menu.py --languages "$out"
        python3 -B tools/apps/app.py languages "$out" \
            "https://github.com/danielbuva/birdOS/releases/download/$release" "$keys/key.pem" "$out/languages"
        rm -rf "${out:?}/source"
        python3 -B "$here/source-bundle.py" "$out/source" --commit "$commit" --fetch \
            --volume "$BIRD_SOURCE_VOLUME" || echo "DO NOT PUBLISH: the source is incomplete, see $out/source/MISSING.txt"
    fi
fi
echo "done $(date +%T)"
