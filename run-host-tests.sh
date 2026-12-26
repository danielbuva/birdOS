#!/bin/bash
# Run every host test (macOS or Linux) and print one summary.
#
#   ./run-host-tests.sh            run everything
#   ./run-host-tests.sh kiosk xor  run only tests whose file name contains a word
#   BIRD_TEST_PART=1/4 ./run-host-tests.sh  one quarter of the tests (CI runs all four)
#   BIRD_TEST_JOBS=1 ./run-host-tests.sh  force the original serial order
#   BIRD_TEST_JOBS=4 ./run-host-tests.sh  overlap only reviewed host fixtures
#
# A test exits 77 to skip itself with a "SKIP:" reason, when the host truly
# lacks what it needs (Docker, the Mac-only kernel/work ROCKNIX trees). Tests
# that run but skip a section print "skip - ..."; those lines are listed too, and
# so is a Python test that left cases out ("skipped=3"). A skip is never a pass:
# the summary says SKIPPED, and a run in which nothing was tested exits 77, or 2
# when no test has such a name.
# Keep $BIRD_TEST_LOGS on every run. Remove only our temporary logs on success.

set -u

ROOT=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
cd "$ROOT" || exit 1

# The default remains serial. Opt-in bounded workers are deliberately separate
# from the workload environment and never run unreviewed tests or heavy builds.
jobs=${BIRD_TEST_JOBS:-1}
case "$jobs" in
	1|2|3|4) ;;
	*) printf '%s\n' 'BIRD_TEST_JOBS must be 1, 2, 3 or 4' >&2; exit 2 ;;
esac

# Last-resort whole-entrypoint deadline in seconds. Six hours allows much
# slower hosts and multiple clean builds; individual tests keep their own
# workload limits. Raise for exceptionally slow builds.
deadline=${BIRD_TEST_DEADLINE_SECONDS:-21600}
case "$deadline" in
    ''|*[!0-9]*) printf '%s\n' 'BIRD_TEST_DEADLINE_SECONDS must be a positive integer' >&2; exit 2 ;;
esac
if ! [ "$deadline" -gt 0 ] 2>/dev/null; then
    printf '%s\n' 'BIRD_TEST_DEADLINE_SECONDS must be a positive integer' >&2
    exit 2
fi
part=${BIRD_TEST_PART:-1/1}
case "$part" in
	1/1|1/2|2/2|1/4|2/4|3/4|4/4) ;;
	*) printf '%s\n' 'BIRD_TEST_PART must be a half (1/2, 2/2) or a quarter (1/4 to 4/4)' >&2; exit 2 ;;
esac

# Record ownership before clearing BIRD_* from the test environment.
temporary_logs=0
if [ -n "${BIRD_TEST_LOGS:-}" ]; then
	LOGS=$BIRD_TEST_LOGS
	mkdir -p -- "$LOGS" || exit 1
else
	LOGS=$(mktemp -d "${TMPDIR:-/tmp}/bird-host-tests.XXXXXX") || exit 1
	temporary_logs=1
fi

# Hermetic environment: no host build overrides or BIRD_* settings.
for name in DATA OUTPUT CLANG LLD READELF CC CFLAGS CPPFLAGS LDFLAGS; do
	unset "$name"
done
for name in $(env | sed -n 's/^\(BIRD_[A-Za-z0-9_]*\)=.*/\1/p'); do
	unset "$name"
done
export LC_ALL=C LANG=C TZ=UTC PYTHONDONTWRITEBYTECODE=1 COPYFILE_DISABLE=1
export BIRD_NO_COVERS=1 # no test fetches the sample library's covers (tools/look/library.py)

TESTS=()
count=0
for test in kernel/rocknix/tests/test-* configurator/test_*.py; do
	[ -f "$test" ] || continue
	if [ "$#" -gt 0 ]; then
		match=0
		for word in "$@"; do
			case "${test##*/}" in *"$word"*) match=1 ;; esac
		done
		[ "$match" -eq 1 ] || continue
	fi
	count=$((count + 1))
	# Pairs, because the slowest tests are all at odd places.
	[ $((count / 2 % ${part#*/} + 1)) -eq "${part%/*}" ] || continue
	TESTS+=("$test")
done

if [ "$count" -eq 0 ]; then
	printf 'NOTHING WAS TESTED: no test has a name with: %s\n' "$*" >&2
	exit 2
fi

command_for() {
	case "$1" in
		*.py) printf '%s\n' python3 ;;
		*)
			case "$(head -n 1 "$1")" in
				'#!/bin/sh') printf '%s\n' /bin/sh ;;
				*) printf '%s\n' /bin/bash ;;
			esac
			;;
	esac
}

# Only explicitly reviewed, disposable host fixtures can overlap. In particular,
# raw/guest card, delivery/transaction, storage seed, browser, live socket,
# device/sudo/Docker and image-building tests stay serial. The named look
# fixtures below build into their private TMPDIR, use a disposable card and
# hosted film, and only read/check checked-in assets. They need no shared
# writable tree. External-art, sanitizer-matrix and unusual look fixtures
# remain serial. Unknown tests stay serial until reviewed. The parallel lane
# and serial lane never overlap.
parallel_safe() {
	case "$1" in
		test-cart-theme.py|test-fetch-cart-labels.py|test-launcher-runtime-c.sh|\
		test-uboot-fel.py|test-post-flash-transactions.sh|test-launcher-boot-frame.sh|\
		test-launcher-theme.py|test-fixed-controls-c.sh|test-bird-library-index.py|\
		test-launcher-catalog.py|test-core-options.sh) return 0 ;;
		test-albatross.sh|test-bellbird.sh|test-birdcube.sh|test-birdtext.sh|\
		test-bladebird.sh|test-bowerbird.sh|test-cardinal.sh|test-chorus.sh|\
		test-condor.sh|test-cormorant.sh|test-courser.sh|test-crossbill.sh|\
		test-dipper.sh|test-duckling.sh|test-dunnock.sh|test-egret.sh|\
		test-fantail.sh|test-finch.sh|test-gannet.sh|test-goldcrest.sh|\
		test-goshawk.sh|test-halcyon.sh|test-heron.sh|test-hummingbird.sh|\
		test-jay.sh|test-jotter.sh|test-kestrel.sh|test-kingfisher.sh|\
		test-lark.sh|test-lifelist.sh|test-linnet.sh|test-lorikeet.sh|\
		test-lovebird.sh|test-merlin.sh|test-nightingale.sh|test-nightjar.sh|\
		test-nuthatch.sh|test-oriole.sh|test-owlet.sh|test-peacock.sh|\
		test-pigeonholes.sh|test-plover.sh|test-puffin.sh|test-raven.sh|\
		test-roadrunner.sh|test-robin.sh|test-roller.sh|test-roost.sh|\
		test-sandpiper.sh|test-shearwater.sh|test-shrike.sh|test-siskin.sh|\
		test-skylark.sh|test-stopover.sh|test-swift.sh|test-tanager.sh|\
		test-tern.sh|test-toucan.sh|test-treecreeper.sh|test-tumbler.sh|\
		test-turnstone.sh|test-violetear.sh|test-warbler.sh|test-waxbill.sh|\
		test-waxwing.sh|test-weaver.sh|test-xmbird.sh) return 0 ;;
		*) return 1 ;;
	esac
}

# Per-run scheduling state is not mixed with user-supplied persistent logs.
# All tests have unique filenames (including the distinct configurator prefix).
state=$(mktemp -d "${TMPDIR:-/tmp}/bird-test-state.XXXXXX") || exit 1
workers=()
active_child= active_tmp=
cleanup_active() {
	if [ -n "$active_child" ]; then
		kill -TERM "$active_child" 2>/dev/null || :
		wait "$active_child" 2>/dev/null || :
	fi
	[ -z "$active_tmp" ] || rm -rf -- "$active_tmp"
}
cancel() {
	code=$1
	cleanup_active
	for pid in ${workers[@]+"${workers[@]}"}; do kill -TERM "$pid" 2>/dev/null || :; done
	for pid in ${workers[@]+"${workers[@]}"}; do wait "$pid" 2>/dev/null || :; done
	exit "$code"
}
trap 'rm -rf -- "$state"' EXIT
trap 'cancel 130' INT
trap 'cancel 143' TERM HUP

run_one() {
	local test=$1 name=${1##*/} log started tmp status seconds
	log=$LOGS/$name.log
	started=$(date +%s)
	if tmp=$(mktemp -d "${TMPDIR:-/tmp}/bird-test.XXXXXX"); then
		active_tmp=$tmp
		TMPDIR=$tmp python3 "$ROOT/kernel/rocknix/tests/host_test_deadline.py" "$deadline" "$(command_for "$test")" "$test" </dev/null >"$log" 2>&1 &
		active_child=$!
		wait "$active_child"
		status=$?
		active_child=
		rm -rf -- "$tmp"
		active_tmp=
	else
		printf '%s\n' 'could not allocate the test scratch directory' >"$log"
		status=125
	fi
	seconds=$(($(date +%s) - started))
	printf '%s %s\n' "$status" "$seconds" >"$state/$name.status"
}

worker() {
	# Background subshell: only its own active test and scratch are cleaned.
	trap - EXIT
	trap 'cleanup_active; exit 143' TERM HUP INT
	local test name
	for test in ${TESTS[@]+"${TESTS[@]}"}; do
		name=${test##*/}
		parallel_safe "$name" || continue
		# Atomic claim inside this invocation's private directory. A worker
		# cannot execute a test already claimed by any other worker.
		# Bash's own O_EXCL create, because the mkdir command of some hosts also
		# succeeds when another process has just made the directory.
		if (set -C; : >"$state/$name.claim") 2>/dev/null; then
			run_one "$test"
		fi
	done
}

pass=0 fail=0 skip=0
FAILED=() SKIPPED=() PARTIAL=()
start_all=$(date +%s)
if [ "$jobs" -gt 1 ]; then
	printf 'Running reviewed host fixtures with up to %s workers; all other tests serially.\n' "$jobs"
	for ((i=0; i<jobs; i++)); do
		worker &
		workers+=("$!")
	done
	for pid in ${workers[@]+"${workers[@]}"}; do wait "$pid" || :; done
	workers=()
fi

# Report in the same deterministic test selection order regardless of execution
# order. A worker that never completed a claimed test is a failure, not a skip
# or an invisible rerun. Keep normal per-test logs and actual durations.
for test in ${TESTS[@]+"${TESTS[@]}"}; do
	name=${test##*/}
	log=$LOGS/$name.log
	if [ "$jobs" -eq 1 ] || ! parallel_safe "$name"; then
		run_one "$test"
	fi
	if ! read -r status seconds <"$state/$name.status"; then
		printf '%s\n' 'test runner did not receive a completion record' >"$log"
		status=125 seconds=0
	fi
	case "$status" in
		0)
			pass=$((pass + 1))
			printf 'ok   %3ss  %s\n' "$seconds" "$name"
			while IFS= read -r line; do
				PARTIAL+=("$name: ${line#skip - }")
			done < <(grep '^skip - ' "$log")
			# Python's own summary, which gives only the number.
			while IFS= read -r line; do
				PARTIAL+=("$name: $line of its cases (run it with -v for the reasons)")
			done < <(sed -nE 's/^OK \(.*skipped=([0-9]+).*/\1/p' "$log")
			;;
		77)
			skip=$((skip + 1))
			reason=$(grep -m1 '^SKIP:' "$log" | sed 's/^SKIP: *//')
			printf 'SKIP %3ss  %s: NOT TESTED (%s)\n' "$seconds" "$name" "${reason:-no reason given}"
			SKIPPED+=("$name: ${reason:-no reason given}")
			;;
		*)
			fail=$((fail + 1))
			printf 'FAIL %3ss  %s (exit %s)\n' "$seconds" "$name" "$status"
			FAILED+=("$name")
			;;
	esac
done

skipped="$skip skipped"
[ "$skip" -eq 0 ] || skipped="$skip SKIPPED (NOT TESTED)"
[ "${#PARTIAL[@]}" -eq 0 ] || skipped="$skipped, parts left out: ${#PARTIAL[@]},"
printf '\n%s passed, %s failed, %s in %ss on %s\n' \
	"$pass" "$fail" "$skipped" "$(($(date +%s) - start_all))" "$(uname -s)"
if [ "${#SKIPPED[@]}" -gt 0 ] || [ "${#PARTIAL[@]}" -gt 0 ]; then
	printf '\nNOT TESTED on this host:\n'
	# macOS Bash 3 treats an empty array as unset under nounset.
	for line in ${SKIPPED[@]+"${SKIPPED[@]}"} ${PARTIAL[@]+"${PARTIAL[@]}"}; do
		printf '  %s\n' "$line"
	done
fi
if [ "$fail" -gt 0 ]; then
	printf '\nFailed (logs in %s):\n' "$LOGS"
	for name in "${FAILED[@]}"; do
		printf '  %s\n' "$name"
		tail -n 15 "$LOGS/$name.log" | sed 's/^/    | /'
	done
	exit 1
fi
if [ "$temporary_logs" = 1 ]; then rm -rf -- "$LOGS"; fi
if [ "$pass" -eq 0 ] && [ "$skip" -gt 0 ]; then
	printf '\nNOTHING WAS TESTED: every chosen test was skipped.\n'
	exit 77
fi
exit 0
