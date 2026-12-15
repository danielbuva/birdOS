#!/bin/sh
# Run only a disposable fixture, never recursively run the repository tests.
set -eu
cd "$(dirname "$0")/../../.."
root=$(mktemp -d "${TMPDIR:-/tmp}/bird-runner.XXXXXX")
trap 'rm -rf "$root"' EXIT
cp run-host-tests.sh "$root/"
cd "$root"
mkdir -p kernel/rocknix/tests "caller logs" temp
export TMPDIR="$PWD/temp"
cat >kernel/rocknix/tests/test-small.sh <<'EOF'
#!/bin/sh
test -z "${BIRD_TEST_LOGS+x}" || exit 2
echo result
EOF

echo retain >"caller logs/existing"
BIRD_TEST_LOGS="$PWD/caller logs" bash run-host-tests.sh
grep -qx retain "caller logs/existing"
grep -qx result "caller logs/test-small.sh.log"
unset BIRD_TEST_LOGS
bash run-host-tests.sh
test -z "$(ls -A temp)"
echo 'exit 1' >>kernel/rocknix/tests/test-small.sh
if bash run-host-tests.sh >/dev/null; then exit 1; fi
grep -qx result temp/bird-host-tests.*/test-small.sh.log
