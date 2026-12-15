#!/bin/bash
# Run every host test (macOS or Linux) and print one summary.
#
#   ./run-host-tests.sh            run everything
#   ./run-host-tests.sh kiosk xor  run only tests whose file name contains a word
#
# A test exits 77 to skip itself with a "SKIP:" reason, when the host truly
# lacks what it needs (Docker, the Mac-only kernel/work ROCKNIX trees). Tests
# that run but skip a section print "skip - ..."; those lines are listed too.
# Keep $BIRD_TEST_LOGS on every run. Remove only our temporary logs on success.

set -u

ROOT=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
cd "$ROOT" || exit 1

# Record ownership before clearing BIRD_* from the test environment.
temporary_logs=0
if [ -n "${BIRD_TEST_LOGS:-}" ]; then
	LOGS=$BIRD_TEST_LOGS
	mkdir -p -- "$LOGS" || exit 1
else
	LOGS=$(mktemp -d "${TMPDIR:-/tmp}/bird-host-tests.XXXXXX") || exit 1
	temporary_logs=1
fi

# Same hermetic environment the dev gate uses (dev-release-tool.py).
for name in DATA OUTPUT CLANG LLD READELF CC CFLAGS CPPFLAGS LDFLAGS; do
	unset "$name"
done
for name in $(env | sed -n 's/^\(BIRD_[A-Za-z0-9_]*\)=.*/\1/p'); do
	unset "$name"
done
export LC_ALL=C LANG=C TZ=UTC PYTHONDONTWRITEBYTECODE=1 COPYFILE_DISABLE=1

TESTS=()
for test in kernel/rocknix/tests/test-* configurator/test_*.py; do
	[ -f "$test" ] || continue
	if [ "$#" -gt 0 ]; then
		match=0
		for word in "$@"; do
			case "${test##*/}" in *"$word"*) match=1 ;; esac
		done
		[ "$match" -eq 1 ] || continue
	fi
	TESTS+=("$test")
done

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

pass=0 fail=0 skip=0
FAILED=() SKIPPED=() PARTIAL=()
start_all=$(date +%s)
for test in "${TESTS[@]}"; do
	name=${test##*/}
	log=$LOGS/$name.log
	started=$(date +%s)
	tmp=$(mktemp -d "${TMPDIR:-/tmp}/bird-test.XXXXXX")
	TMPDIR=$tmp "$(command_for "$test")" "$test" </dev/null >"$log" 2>&1
	status=$?
	rm -rf "$tmp"
	seconds=$(($(date +%s) - started))
	case "$status" in
		0)
			pass=$((pass + 1))
			printf 'ok   %3ss  %s\n' "$seconds" "$name"
			while IFS= read -r line; do
				PARTIAL+=("$name: ${line#skip - }")
			done < <(grep '^skip - ' "$log")
			;;
		77)
			skip=$((skip + 1))
			reason=$(grep -m1 '^SKIP:' "$log" | sed 's/^SKIP: *//')
			printf 'skip %3ss  %s (%s)\n' "$seconds" "$name" "${reason:-no reason given}"
			SKIPPED+=("$name: ${reason:-no reason given}")
			;;
		*)
			fail=$((fail + 1))
			printf 'FAIL %3ss  %s (exit %s)\n' "$seconds" "$name" "$status"
			FAILED+=("$name")
			;;
	esac
done

printf '\n%s passed, %s failed, %s skipped in %ss on %s\n' \
	"$pass" "$fail" "$skip" "$(($(date +%s) - start_all))" "$(uname -s)"
if [ "${#SKIPPED[@]}" -gt 0 ] || [ "${#PARTIAL[@]}" -gt 0 ]; then
	printf '\nNot covered on this host:\n'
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
exit 0
