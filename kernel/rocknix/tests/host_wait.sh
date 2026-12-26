# Host fixture waits only. Source after setting ROOT to this checkout.
# The caller must pass a PID returned from its own background command.
host_wait_path() {
    PYTHONPATH="$ROOT/kernel/rocknix/tests" python3 -B - "$@" <<'PY'
from pathlib import Path
import sys
from host_wait import wait_until

path, seconds, what = sys.argv[1:]
wait_until(Path(path).exists, what, float(seconds), interval=.01)
PY
}

host_wait_pid() {
    # poll without consuming the child's status; the shell's own wait still
    # returns the exact status. On expiry only signal a verified direct child.
    if PYTHONPATH="$ROOT/kernel/rocknix/tests" python3 -B - "$1" "$$" "$2" "$3" <<'PY'
import os
import signal
import subprocess
import sys
from host_wait import WaitExpired, wait_until

pid, parent, seconds = map(int, sys.argv[1:4])
what = sys.argv[4]

def gone():
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False

try:
    wait_until(gone, what, seconds, interval=.02)
except WaitExpired as error:
    print(f"FAIL: {error}", file=sys.stderr, flush=True)
    # A shell can reap asynchronously. If the numeric PID has been reused,
    # do not signal anything except a child of this exact waiting shell.
    info = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)],
                          capture_output=True, text=True, timeout=5)
    if info.returncode == 0 and info.stdout.strip() == str(parent):
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    sys.exit(124)
PY
    then
        wait "$1"
    else
        # The monitor already reported the named failure. Do not block on
        # reaping an unresponsive child after its deadline.
        return 124
    fi
}
