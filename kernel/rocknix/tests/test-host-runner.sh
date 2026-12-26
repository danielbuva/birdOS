#!/bin/sh
# Run only a disposable fixture, never recursively run the repository tests.
set -eu
cd "$(dirname "$0")/../../.."
root=$(mktemp -d "${TMPDIR:-/tmp}/bird-runner.XXXXXX")
trap 'rm -rf "$root"' EXIT
cp run-host-tests.sh "$root/"
mkdir -p "$root/kernel/rocknix/tests"
cp kernel/rocknix/tests/host_*.py "$root/kernel/rocknix/tests/"
cd "$root"
mkdir -p kernel/rocknix/tests "caller logs" temp
export TMPDIR="$PWD/temp"
cat >kernel/rocknix/tests/test-small.sh <<'EOF'
#!/bin/sh
test -z "${BIRD_TEST_LOGS+x}" || exit 2
test "${SPLEEN:-}" = "${EXPECT_FONT:-}" || exit 3
echo result
EOF

echo retain >"caller logs/existing"
mkdir fonts
SPLEEN="$PWD/fonts" EXPECT_FONT="$PWD/fonts" BIRD_TEST_LOGS="$PWD/caller logs" bash run-host-tests.sh
grep -qx retain "caller logs/existing"
grep -qx result "caller logs/test-small.sh.log"
unset BIRD_TEST_LOGS
if ! SPLEEN="$PWD/missing" bash run-host-tests.sh; then
    echo 'Two tests could try to fill the same missing font folder.' >&2
    exit 1
fi
test -z "$(ls -A temp)"
echo 'exit 1' >>kernel/rocknix/tests/test-small.sh
if bash run-host-tests.sh >/dev/null; then exit 1; fi
grep -qx result temp/bird-host-tests.*/test-small.sh.log

# A Mac with a newer Bash installed should use it for Bash tests, just as
# it uses the selected Python for Python tests. Keep /bin/sh for sh tests.
mkdir bin
printf '%s\n' '#!/bin/sh' 'export LOCAL_BASH=yes' 'exec /bin/bash "$@"' >bin/bash
chmod +x bin/bash
printf '%s\n' '#!/bin/bash' '[[ ${LOCAL_BASH:-} = yes ]]' >kernel/rocknix/tests/test-selected.sh
if ! PATH="$PWD/bin:$PATH" sh run-host-tests.sh selected >/dev/null; then
    echo 'The runner missed the selected Bash.' >&2
    exit 1
fi
rm kernel/rocknix/tests/test-selected.sh

# Exercise real overlap using the reviewed names but harmless synthetic tests.
# They rendezvous in this fixture cwd only in parallel mode. Every test must
# run exactly once, receive a private TMPDIR, and preserve its raw log.
rm -f kernel/rocknix/tests/test-small.sh
cat >kernel/rocknix/tests/test-handheld.py <<'PY'
import os, pathlib, time
assert not {"BIRD_TEST_LOGS", "BIRD_TEST_JOBS", "BIRD_TEST_TIMES"} & os.environ.keys()
assert pathlib.Path(os.environ["TMPDIR"]).is_dir()
pathlib.Path("markers/python-start").mkdir()
if os.environ.get("EXPECT_OVERLAP") == "1":
    for _ in range(100):
        if pathlib.Path("markers/shell-start").is_dir():
            break
        time.sleep(.02)
    else:
        raise AssertionError("parallel worker never started")
pathlib.Path("markers/python-end").mkdir()
print("python result")
PY
cat >kernel/rocknix/tests/test-launcher-runtime-c.sh <<'SH'
#!/bin/sh
set -eu
test -z "${BIRD_TEST_JOBS+x}" && test -z "${BIRD_TEST_LOGS+x}"
test -d "$TMPDIR"
mkdir markers/shell-start
if [ "$EXPECT_OVERLAP" = 1 ]; then
    python3 - <<'PY'
from pathlib import Path
import time
for _ in range(100):
    if Path("markers/python-start").is_dir():
        break
    time.sleep(.02)
else:
    raise AssertionError("parallel worker never started")
PY
fi
mkdir markers/shell-end
echo 'skip - fixture partial'
SH
cat >kernel/rocknix/tests/test-core-options.sh <<'SH'
#!/bin/sh
echo 'SKIP: fixture facility'
mkdir markers/skip-once || exit 1
exit 77
SH
cat >kernel/rocknix/tests/test-alpha-serial.sh <<'SH'
#!/bin/sh
set -eu
mkdir markers/serial-once
if [ "$EXPECT_OVERLAP" = 1 ]; then
    # The exclusive lane must wait until both parallel workers have finished.
    test -d markers/python-end && test -d markers/shell-end && test -d markers/skip-once
else
    test ! -e markers/python-start && test ! -e markers/shell-start
fi
echo 'fixture failure'
exit 42
SH
for jobs in 1 2; do
    rm -rf markers
    mkdir markers
    if [ "$jobs" = 1 ]; then overlap=0; else overlap=1; fi
    if EXPECT_OVERLAP="$overlap" BIRD_TEST_JOBS=$jobs BIRD_TEST_LOGS="$PWD/logs-$jobs" BIRD_TEST_TIMES="times-$jobs" \
        bash run-host-tests.sh >"result-$jobs"; then
        echo 'runner lost a failing status' >&2
        exit 1
    fi
    grep -q '^2 passed, 1 failed, 1 SKIPPED (NOT TESTED), parts left out: 1, in ' "result-$jobs"
    grep -q '^FAIL .*test-alpha-serial.sh (exit 42)' "result-$jobs"
    grep -q '^SKIP .*test-core-options.sh: NOT TESTED (fixture facility)' "result-$jobs"
    grep -q '^  test-core-options.sh: fixture facility' "result-$jobs"
    grep -q '^  test-launcher-runtime-c.sh: fixture partial' "result-$jobs"
    python3 - "times-$jobs" <<'PY'
from pathlib import Path
import sys

header, *rows = Path(sys.argv[1]).read_text().splitlines()
assert header == "test\texit\tseconds"
parsed = [row.split("\t") for row in rows]
assert [(Path(name).name, int(code)) for name, code, _ in parsed] == [
    ("test-alpha-serial.sh", 42), ("test-core-options.sh", 77),
    ("test-handheld.py", 0), ("test-launcher-runtime-c.sh", 0)]
assert all(float(duration) > 0 for _, _, duration in parsed)
PY
    for marker in python-start python-end shell-start shell-end skip-once serial-once; do
        test -d "markers/$marker"
    done
    # The initial fixture's failure leaves its diagnostic logs intentionally;
    # neither new run may leak its scheduling state or test temp directories.
    for scratch in temp/bird-test.* temp/bird-test-state.*; do
        test ! -e "$scratch"
    done
    grep -E '^(ok|SKIP|FAIL) |^[0-9]+ passed|^  test' "result-$jobs" |
        sed -E 's/ +[0-9]+s / TIME /; s/ in [0-9]+s / in TIME /' >"normalized-$jobs"
done
cmp normalized-1 normalized-2
diff -r logs-1 logs-2
if BIRD_TEST_JOBS=0 bash run-host-tests.sh >/dev/null 2>&1; then
    echo 'runner accepted an invalid worker count' >&2
    exit 1
fi

# The two halves together are every test, each once.
rm kernel/rocknix/tests/test-*
for name in one two three four five; do echo 'exit 0' >"kernel/rocknix/tests/test-$name.sh"; done
for part in 1/2 2/2; do
    BIRD_TEST_PART=$part bash run-host-tests.sh | grep '^ok' | grep -o 'test-.*' >"half-${part%/*}"
    test -s "half-${part%/*}"
done
cat half-1 half-2 | sort >halves
(cd kernel/rocknix/tests && ls test-*) | sort | cmp - halves
if BIRD_TEST_PART=3/2 bash run-host-tests.sh >/dev/null 2>&1; then exit 1; fi

# A skip can't be read as a pass: alone it exits 77, and cases that a Python
# test leaves out are counted. A name that no test has is an error.
status() { bash run-host-tests.sh "$@" >said 2>&1 && echo 0 || echo $?; }
echo 'echo "SKIP: no library"; exit 77' >kernel/rocknix/tests/test-left.sh
printf '%s\n' 'import unittest' 'class T(unittest.TestCase):' '    def test_a(self): pass' \
    '    def test_b(self): self.skipTest("no tool")' 'unittest.main()' >kernel/rocknix/tests/test-cases.py
test "$(status left)" = 77
grep -q '^NOTHING WAS TESTED' said
test "$(status left one)" = 0
grep -q '^1 passed, 0 failed, 1 SKIPPED (NOT TESTED) in ' said
test "$(status cases)" = 0
grep -q '^1 passed, 0 failed, 0 skipped, parts left out: 1, in ' said
grep -q '^  test-cases.py: 1 of its cases' said
test "$(status nosuchname)" = 2
grep -q '^NOTHING WAS TESTED: no test has' said

# An intentionally never-ending child and a normal test take the ordinary
# runner path. The watchdog must fail (not skip), name the wait, terminate
# the owned group, keep the raw log, and run the following entrypoint.
rm kernel/rocknix/tests/test-*
# The child holds the lock until it dies. Publish readiness only once it
# ignores TERM and holds the lock. A child left alive can finish on the FIFO.
cat >child.py <<'PY'
import fcntl
import os
import signal
import sys

action, name = sys.argv[1:]
ready = name + "-ready"
if action == "hold":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    signal.alarm(60)
    with open(name + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        os.mkfifo(ready)
        os.open(ready, os.O_RDONLY)
else:
    def expired(*_):
        raise TimeoutError

    if not os.path.exists(ready):
        sys.exit(f"The {name} child never started.")
    with open(name + ".lock", "r") as lock:
        signal.signal(signal.SIGALRM, expired)
        signal.alarm(2)
        try:
            fcntl.flock(lock, fcntl.LOCK_SH)
        except TimeoutError:
            os.open(ready, os.O_WRONLY | os.O_NONBLOCK)
            sys.exit(f"The runner left its {name} child alive.")
PY
cat >kernel/rocknix/tests/test-albatross.sh <<'SH'
#!/bin/sh
echo 'began waiting'
python3 child.py hold deadline &
wait "$!"
SH
# This would finish during the other test's one-second cleanup period.
cat >kernel/rocknix/tests/test-bird-library-index.py <<'PY'
import time
time.sleep(1.5)
PY
echo 'echo next' >kernel/rocknix/tests/test-b-after.sh
if BIRD_TEST_JOBS=2 BIRD_TEST_DEADLINE_SECONDS=1 BIRD_TEST_LOGS="$PWD/deadline-logs" bash run-host-tests.sh >deadline-result; then
    echo 'runner did not fail a never-ready test' >&2
    exit 1
fi
grep -q '^FAIL .* test-bird-library-index.py (exit 124)' deadline-result || {
    echo "The runner gave a second test extra time during cleanup." >&2
    exit 1
}
grep -q '^1 passed, 2 failed, 0 skipped ' deadline-result
grep -q '^FAIL .* test-albatross.sh (exit 124)' deadline-result
grep -qx 'began waiting' deadline-logs/test-albatross.sh.log
grep -q 'timed out waiting for test process .*test-albatross.sh after 1s' deadline-logs/test-albatross.sh.log
grep -qx next deadline-logs/test-b-after.sh.log
python3 child.py check deadline
if BIRD_TEST_DEADLINE_SECONDS=0 bash run-host-tests.sh >/dev/null 2>&1; then
    echo 'runner accepted zero deadline' >&2
    exit 1
fi

# Cancel the runner during a named fixture, without touching other processes.
rm kernel/rocknix/tests/test-*
cat >kernel/rocknix/tests/test-a-cancel.sh <<'SH'
#!/bin/sh
python3 child.py hold cancel &
wait "$!"
SH
echo 'stale result' >cancel-times
BIRD_TEST_LOGS="$PWD/cancel-logs" BIRD_TEST_TIMES=cancel-times bash run-host-tests.sh >cancel-result &
runner=$!
for _ in $(seq 100); do
    [ ! -e cancel-ready ] || break
    sleep .02
done
if [ ! -e cancel-ready ]; then
    kill -TERM "$runner" 2>/dev/null || :
    wait "$runner" || :
    echo 'runner cancellation fixture never became ready' >&2
    exit 1
fi
kill -TERM "$runner"
status=0
wait "$runner" || status=$?
test "$status" -eq 143
grep -q 'Canceled test process .*test-a-cancel.sh' cancel-logs/test-a-cancel.sh.log
python3 child.py check cancel
printf 'test\texit\tseconds\n' | cmp - cancel-times || {
    echo 'The canceled run left old times behind.' >&2
    exit 1
}
