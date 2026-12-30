#!/bin/bash
# release.sh runs its stages in order, stops after LAST and goes on from STEP. Docker, git
# and the stages themselves are stand-ins that only write down what they were asked.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
mkdir -p "$work/repo/tools/system" "$work/bin" "$work/keys"
cp "$root/tools/system/release.sh" "$work/repo/tools/system/"
: >"$work/repo/tools/system/portmaster-newest.py"
touch "$work/keys/key.pem" "$work/keys/key.pub"
cat >"$work/repo/tools/system/build.sh" <<'STUB'
#!/bin/bash
echo "stage $1${BIRD_ALPHA_PARTS:+ parts}" >>"$CALLS"
[[ $1 != "${FAIL:-}" ]] || exit 1
# boot-test leaves the folder where the parts are unpacked. BSD tar
# checks the destination even when the test archive has no files.
[[ $1 != boot-test ]] || mkdir -p "${BIRD_GUEST_DIR:?}"
STUB
printf '#!/bin/bash\necho "docker $1 $2" >>"$CALLS"\n[[ "$*" != *" tar cf - "* ]] || tar cf - -T /dev/null\n' >"$work/bin/docker"
printf '#!/bin/bash\n[[ $1 != rev-parse ]] || echo "${COMMIT:-one}"\n[[ $1 != archive ]] || tar -C "%s" -cf - tools\n' "$work/repo" >"$work/bin/git"
printf 'import os, sys\nprint(*sys.argv[1:], file=open(os.environ["CALLS"], "a"))\nsys.exit("STALE" in os.environ)\n' >"$work/repo/tools/system/changed-steps.py"
chmod +x "$work/bin/"* "$work/repo/tools/system/build.sh"
cp "$work/repo/tools/system/build.sh" "$work/build-plain"
export PATH="$work/bin:$PATH" CALLS="$work/calls" BIRD_SOURCE_VOLUME=test-pair
release() { : >"$CALLS"; bash "$work/repo/tools/system/release.sh" "$work/$1" 21 15 "$work/keys" "${@:2}" >"$work/said" 2>&1; }
fail() { echo "FAIL: $*"; cat "$CALLS" "$work/said"; exit 1; }

# The base alone. The image comes first: copying the downloads runs in it.
BIRD_CACHE_VOLUME=old release a prepare base || fail 'base alone'
[[ $(head -1 "$CALLS") = 'docker build --platform' ]] || fail 'the image is not built first'
grep -q '^docker run' "$CALLS" || fail 'nothing was copied from the older pair'
grep -q '^stage armhf$' "$CALLS" && grep -q '^stage base$' "$CALLS" || fail 'a base is missing'
! grep -q '^stage \(kernel\|cores\|system\)' "$CALLS" || fail 'it did not stop after the base'
grep -q 'stopped after base' "$work/said" || fail 'it does not say that it stopped'

# A later commit goes on in a new folder. The same folder is refused.
! COMMIT=two release a fetch base || fail 'two commits in one folder'
COMMIT=two release b fetch cores || fail 'a new folder'
[[ $(cat "$work/b/commit") = two ]] || fail 'the commit was not kept'
grep -q '^stage fetch$' "$CALLS" && grep -q '^stage cores$' "$CALLS" && ! grep -q '^stage apps' "$CALLS" || fail 'fetch to cores'
! grep -q '^docker volume' "$CALLS" || fail 'the volumes were made again'

# A failed stage ends the run, and an unknown step does nothing.
! FAIL=armhf release c prepare base || fail 'a failed base passed'
! release d prepare nonsense || fail 'an unknown last step'
[[ ! -s $CALLS ]] || fail 'an unknown last step ran something'
# A release build has to have the public builds beside its keys, and is signed for nothing without them.
touch "$work/keys/release"
! release f prepare base || fail 'a release without the public builds'
[[ ! -s $CALLS ]] && grep -q 'update files of all public builds' "$work/said" || fail 'it says what is missing'
mkdir "$work/keys/public"
release f prepare base || fail 'the first release'
rm -r "$work/keys/release" "$work/keys/public"
# A person's own build trusts their key and the card's, and is never a release build.
printf '%s\n' '-----BEGIN PUBLIC KEY-----' '-----BEGIN PUBLIC KEY-----' >"$work/keys/key.pub"
! release h prepare base || fail 'two keys passed without BIRD_OWN'
BIRD_OWN=1 release h prepare base || fail 'an own build with two keys'
touch "$work/keys/release"; mkdir "$work/keys/public"
! BIRD_OWN=1 release i prepare base || fail 'an own build as a release'
rm -r "$work/keys/release" "$work/keys/public"; : >"$work/keys/key.pub"
# A step's record goes before the step runs and comes back when all of it has passed.
release g fetch fetch && release g cores cores || fail 'one step alone'
[[ $(grep -v '^docker \(build\|image\)' "$CALLS" | tail -3 | cut -d' ' -f1,2 | tr '\n' ,) = 'docker run,stage cores,docker run,' ]] || fail 'the record of a step'
! FAIL=cores release g cores cores || fail 'a failed step passed'
[[ $(tail -1 "$CALLS") = 'stage cores' ]] || fail 'a failed step left a record'
# The older output goes first, in both volumes, only this step's, and only where the base has a record.
# The Docker stand-in runs the volume cleanup locally, including GNU rm's mount guard.
if ! rm -f --one-file-system "$work/absent" 2>/dev/null && command -v grm >/dev/null; then
    ln -s "$(command -v grm)" "$work/bin/rm"
    hash -r
fi
if ! rm -f --one-file-system "$work/absent" 2>/dev/null; then
    echo 'skip - local volume cleanup and reuse need rm --one-file-system or grm'
else
cp "$work/bin/docker" "$work/docker-plain"
cp "$work/repo/tools/system/changed-steps.py" "$work/steps-plain"
cat >"$work/bin/docker" <<'STUB'
#!/bin/bash
if [[ $1 = ps ]]; then [[ $* != *"=${BUSY:-none}" ]] || echo abc; exit; fi
[[ $1 = run && ( $* = *' clear '* || $* = *' same '* ) ]] || exit 0
for a; do case $a in *:/work) volume=${a%:/work} ;; *:/work:ro) volume=${a%:/work:ro} ;; *:/record:ro) record=${a%:/record:ro} ;; esac; done
while [[ $1 != -ec ]]; do shift; done
script=${2//\/record/$VOLUMES/$record}; shift 2
bash -ec "${script//\/work/$VOLUMES/$volume}" "$@"
STUB
export VOLUMES=$work/volumes; mkdir -p "$VOLUMES"/test-pair{,-armhf}/{apps,clients,box86,compat,cores,root}/x
release i fetch fetch && release i apps apps || fail 'a step without a record'
[[ -d $VOLUMES/test-pair/apps && -d $VOLUMES/test-pair-armhf/compat ]] || fail 'an output went from a volume without a record'
mkdir "$VOLUMES/test-pair/built"; echo one >"$VOLUMES/test-pair/built/base"
! release i apps apps || fail 'a pair without its name'
mkdir "$VOLUMES/test-pair-armhf/built"; echo test-pair >"$VOLUMES/test-pair/built/pair"
echo other >"$VOLUMES/test-pair-armhf/built/pair"
! release i apps apps || fail 'the -armhf volume of another pair'
grep -q 'test-pair-armhf does not say' "$work/said" || fail 'it does not say which volume is wrong'
echo test-pair >"$VOLUMES/test-pair-armhf/built/pair"
! BUSY=test-pair-armhf release i apps apps || fail 'a container in the volume'
[[ -d $VOLUMES/test-pair/apps && -d $VOLUMES/test-pair-armhf/compat ]] || fail 'something went although it was refused'
release i apps apps || fail 'a step again'
[[ $(cd "$VOLUMES" && echo */*) = 'test-pair-armhf/built test-pair-armhf/cores test-pair-armhf/root test-pair/built test-pair/cores test-pair/root' ]] || {
    ls "$VOLUMES"/*; fail 'another output went, or an old one stayed'; }
# An emulator is kept while its key is the one it was built with, and built again when not.
cat >"$work/bin/docker" <<'STUB'
#!/bin/bash
[[ $1 != ps ]] || exit 0
[[ $1 = run && $* = *' -ec '* ]] || exit 0
for a; do case $a in *:/work) volume=${a%:/work} ;; *:/work:ro) volume=${a%:/work:ro} ;; *:/record:ro) record=${a%:/record:ro} ;; esac; done
while [[ $1 != -ec ]]; do shift; done
script=${2//\/record/$VOLUMES/${record:-none}}; shift 2
bash -ec "${script//\/work/$VOLUMES/$volume}" "$@"
STUB
# The stand-in for build.sh makes the folders that the recipe would, up to the one in FAIL_AT.
cat >"$work/repo/tools/system/build.sh" <<'STUB'
#!/bin/bash
echo "stage $*" >>"$CALLS"
# Built from a copy of the commit, never from the checkout.
[[ $1 != cores || $0 = */cores-tree/tools/system/build.sh ]] || exit 1
[[ $1 = cores ]] || exit 0
shift
[[ $# -gt 0 ]] || set -- one two_b three
for name; do
    [[ $name != "${FAIL_AT:-}" ]] || exit 1
    dir=$VOLUMES/test-pair/cores/core-${name//_/-}
    [[ ! -e $dir ]] || exit 1
    mkdir -p "$dir"; echo "${MADE:-same}" >"$dir/so"
    awk -v name="$name" '$1 == name {print $2}' <<<"$BIRD_CORE_KEYS" >"$dir/core-key"
done
STUB
printf 'import os, sys\nif sys.argv[1] == "--core-keys":\n    for name in ("one", "two_b", "three"):\n        print(name, os.environ.get("KEY_"+name, "k1")+"-"+sys.argv[3])\nelse:\n    stale = os.environ.get("STALE"); print(*sys.argv[1:], file=open(os.environ["CALLS"], "a"))\n    sys.exit(bool(stale) and (stale == "1" or sys.argv[1] == "--check" and "providers=one" in sys.argv or sys.argv[1:3] == ["--part", stale]))\n' >"$work/repo/tools/system/changed-steps.py"
rm -rf "$VOLUMES"; mkdir -p "$VOLUMES/test-pair/built" "$VOLUMES/test-pair-armhf/built" "$VOLUMES/test-pair/cores/core-dropped"
echo test-pair >"$VOLUMES/test-pair/built/pair"; echo test-pair >"$VOLUMES/test-pair-armhf/built/pair"
echo base1 >"$VOLUMES/test-pair/built/base"
built_now() { grep '^stage cores' "$CALLS" || true; }
kept() { (cd "$VOLUMES/test-pair" && echo cores/*); }
release k fetch fetch && release k cores cores || fail 'the first emulators'
[[ $(built_now) = 'stage cores' && $(kept) = 'cores/core-one cores/core-three cores/core-two-b' ]] || fail 'all of them, and no other'
release k cores cores || fail 'nothing changed'
[[ -z $(built_now) && $(cat "$VOLUMES/test-pair/built/cores") = one ]] || fail 'built again although nothing changed'
KEY_two_b=k2 release k cores cores || fail 'one changed'
[[ $(built_now) = 'stage cores two_b' ]] || fail 'not the changed one alone'
# A failed build keeps what passed, and the next run builds the rest.
! KEY_one=k3 KEY_three=k3 KEY_two_b=k2 FAIL_AT=three release k cores cores || fail 'a failed emulator passed'
[[ ! -e $VOLUMES/test-pair/built/cores ]] || fail 'a failed step left a record'
KEY_one=k3 KEY_three=k3 KEY_two_b=k2 release k cores cores || fail 'after a failure'
[[ $(built_now) = 'stage cores three' ]] || fail 'what had passed was built again'
keys='KEY_one=k3 KEY_three=k3 KEY_two_b=k2'
# One at a time, as prebuild.sh asks: the record comes back only once all are built.
( export KEY_one=k4 KEY_three=k4 KEY_two_b=k2 BIRD_CORES_MAX=1; release k cores cores ) || fail 'one at a time'
[[ $(built_now) = 'stage cores one' && ! -e $VOLUMES/test-pair/built/cores ]] || fail 'the first of two'
grep -q '^emulators: 1 kept, 2 to build$' "$work/said" || fail 'how many are left'
[[ $(kept) = 'cores/core-one cores/core-three cores/core-two-b' ]] || fail 'another one went'
( export KEY_one=k4 KEY_three=k4 KEY_two_b=k2 BIRD_CORES_MAX=1; release k cores cores ) || fail 'the second'
[[ $(built_now) = 'stage cores three' && -e $VOLUMES/test-pair/built/cores ]] || fail 'the last one'
KEY_one=k3 KEY_three=k3 KEY_two_b=k2 release k cores cores || fail 'back'
env $keys BIRD_CORES_FRESH=1 bash "$work/repo/tools/system/release.sh" "$work/k" 21 15 "$work/keys" cores cores >"$work/said" 2>&1 || fail 'from nothing'
: >"$CALLS"
( export $keys BIRD_CORES_PROVE=one; release k cores cores ) || fail 'a proof'
grep -q 'one: the same' "$work/k/cores-proof.txt" && [[ $(built_now) = 'stage cores one' ]] || fail 'the proof'
! ( export $keys BIRD_CORES_PROVE=one MADE=other; release k cores cores ) || fail 'another build passed the proof'
grep -q 'differs from the kept one' "$work/said" && [[ -e $VOLUMES/test-pair/core-proof/core-one ]] || fail 'what differs'
# A fast build names what changed. The others are taken as they are, also from a volume that
# holds no keys yet, and keep this commit's key from then on.
rm -rf "$VOLUMES"/test-pair/cores/*/core-key "$VOLUMES/test-pair/core-proof"
( export KEY_one=k9 KEY_three=k9 KEY_two_b=k9 BIRD_CORES_BUILD=two_b; release k cores cores ) || fail 'named'
[[ $(built_now) = 'stage cores two_b' && $(kept) = 'cores/core-one cores/core-three cores/core-two-b' ]] || fail 'not the named one alone'
KEY_one=k9 KEY_three=k9 KEY_two_b=k9 release k cores cores || fail 'after the named one'
[[ -z $(built_now) ]] || fail 'the keys were not written'
# One that is not there is built too, and a name no emulator has stops the step.
rm -rf "$VOLUMES/test-pair/cores/core-one"
( export KEY_one=k10 KEY_three=k10 KEY_two_b=k10 BIRD_CORES_BUILD=; release k cores cores ) || fail 'none named'
[[ $(built_now) = 'stage cores one' ]] || fail 'the missing one'
! ( export BIRD_CORES_BUILD=tow_b; release k cores cores ) || fail 'a name no emulator has passed'
grep -q 'there is no emulator tow_b' "$work/said" && [[ -z $(built_now) ]] || fail 'what was wrong'
# A folder that an older checkout built carries no key, whatever was there before.
rm "$VOLUMES/test-pair/cores/core-two-b/core-key"
KEY_one=k10 KEY_three=k10 KEY_two_b=k10 release k cores cores || fail 'a folder without a key'
[[ $(built_now) = 'stage cores two_b' ]] || fail 'a folder without a key was kept'
# A named one that fails is built again next time, never taken for the old one.
! ( export KEY_one=k10 KEY_three=k10 KEY_two_b=k10 BIRD_CORES_BUILD=three FAIL_AT=three; release k cores cores ) || fail 'a failed named one passed'
KEY_one=k10 KEY_three=k10 KEY_two_b=k10 release k cores cores || fail 'after the failed named one'
[[ $(built_now) = 'stage cores three' ]] || fail 'the failed named one was kept'
# A fast build keeps a whole step where nothing it reads has changed, and takes over its record.
release k boot dsperate || fail 'the other steps'
( export BIRD_KEEP=1 COMMIT=one; release k boot boot ) || fail 'kept'
[[ -z $(grep '^stage' "$CALLS") ]] && grep -q '^boot kept, built from one$' "$work/said" || fail 'the kernel was built again'
[[ $(cat "$VOLUMES/test-pair/built/boot") = one ]] || fail 'the record of a kept step'
rm "$VOLUMES/test-pair/built/apps"
( export BIRD_KEEP=1; release k apps providers ) || fail 'one without a record'
grep -q '^stage clients$' "$CALLS" && ! grep -q '^stage providers$' "$CALLS" || fail 'not the one without a record alone'
( export BIRD_KEEP=1 STALE=1; release k providers providers ) || fail 'a changed step'
grep -q '^stage providers$' "$CALLS" || fail 'a changed step was kept'
release k dsperate dsperate && grep -q '^stage dsperate$' "$CALLS" || fail 'kept without being asked'
# The port libraries and the reader are kept on their own where the rest of their step changed.
mkdir -p "$VOLUMES"/test-pair/{providers,port-libs,reader}
( export BIRD_KEEP=1 STALE=1; release k providers providers ) || fail 'all three changed'
[[ $(grep -c '^stage \(providers\|port-libs\|reader\)$' "$CALLS") = 3 ]] || fail 'not all three'
mkdir -p "$VOLUMES"/test-pair/{providers,port-libs,reader}
( export BIRD_KEEP=1 STALE=providers; release k providers providers ) || fail 'one of the three'
grep -q '^stage providers$' "$CALLS" && ! grep -q '^stage \(port-libs\|reader\)$' "$CALLS" || fail 'not the changed part alone'
[[ -d $VOLUMES/test-pair/reader && -d $VOLUMES/test-pair/port-libs ]] || fail 'a kept part was cleared'
[[ $(cat "$VOLUMES/test-pair/built/providers") = one ]] || fail 'the record of the step'
cp "$work/docker-plain" "$work/bin/docker"; cp "$work/steps-plain" "$work/repo/tools/system/changed-steps.py"
cp "$work/build-plain" "$work/repo/tools/system/build.sh"
fi
# Side by side: every step runs, and one that fails ends the run
# after the others have finished.
( export BIRD_SIDE_BY_SIDE=1; release s boot dsperate ) || fail 'side by side'
for stage in firmware kernel early clients saves providers port-libs reader dsperate; do
    grep -q "^stage $stage\b" "$CALLS" || fail "side by side left out $stage"
done
grep -q 'stopped after dsperate' "$work/said" || fail 'it did not wait and stop'
# The save checks of apps start the emulators, so they come after them.
[[ $(grep -n '^stage cores' "$CALLS" | cut -d: -f1) -lt $(grep -n '^stage saves$' "$CALLS" | cut -d: -f1) ]] || fail 'saves before the emulators'
! ( export BIRD_SIDE_BY_SIDE=1 FAIL=kernel; release s boot dsperate ) || fail 'a failed step passed side by side'
grep -q 'a step that ran side by side' "$work/said" && grep -q '^stage cores' "$CALLS" || fail 'it did not wait for the others'
! grep -q '^stage \(clients\|providers\)$' "$CALLS" || fail 'it went on after a failed step'
# Nothing is packed from an output that is out of date.
! STALE=1 release h system system || fail 'an old output was packed'
grep -q '^--check one base= boot= cores= apps= providers= dsperate=$' "$CALLS" || fail 'nobody asked how old the outputs are'
! grep -q '^stage' "$CALLS" && grep -q 'run those steps first' "$work/said" || fail 'it went on with an old output'
# The system step builds and checks the whole SYSTEM first, then the parts one,
# which only that one stage is told about.
release e system system || fail 'the system step'
[[ $(grep -c '^stage system-multilib$' "$CALLS") = 1 ]] || fail 'the whole SYSTEM'
[[ $(grep -c ' parts$' "$CALLS") = 1 ]] && grep -q '^stage system-multilib parts$' "$CALLS" || fail 'the parts SYSTEM'
[[ $(grep -n '^stage boot-test$' "$CALLS" | cut -d: -f1) -lt $(grep -n ' parts$' "$CALLS" | cut -d: -f1) ]] ||
    fail 'the parts came before the checks of the whole one'
[[ -s $work/e/system-parts.log || -e $work/e/system-parts.log ]] || fail 'its log'
# A fast build may sign beside the checks of SYSTEM. Whatever else happens, a failed check is said
# before the run ends. A release build waits for them as ever.
! ( export BIRD_CHECKS_AFTER=1 FAIL=system-multilib-test; release e system sign ) || fail 'failed checks passed'
grep -q "FAILED: the checks of SYSTEM" "$work/said" || fail 'nobody said that the checks failed'
touch "$work/keys/release"; mkdir -p "$work/keys/public"
! ( export BIRD_CHECKS_AFTER=1 FAIL=system-multilib-test; release e system sign ) || fail 'a release passed'
! grep -q '^stage system-multilib parts$' "$CALLS" || fail 'a release went on before its checks'
rm -r "$work/keys/release" "$work/keys/public"
echo 'release steps: PASS'
