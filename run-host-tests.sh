#!/bin/sh
# ./run-host-tests.sh             Run the whole suite.
# ./run-host-tests.sh kiosk xor   Match either word in a test name.
# BIRD_TEST_JOBS=4                Use up to four workers. One keeps serial order.
# BIRD_TEST_PART=1/4              Run one of four parts. Up to 20 are possible.
# BIRD_TEST_LOGS=DIR              Keep the individual logs, even on success.
# BIRD_TEST_TIMES=FILE            Write each test's exit status and elapsed seconds.
set -eu
CDPATH= cd -- "$(dirname "$0")"
export LC_ALL=C LANG=C TZ=UTC PYTHONDONTWRITEBYTECODE=1 COPYFILE_DISABLE=1
unset PYTHONOPTIMIZE
exec python3 -B kernel/rocknix/tests/host_runner.py "$@"
