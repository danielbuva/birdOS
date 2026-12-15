#!/bin/sh
# Host regression for low-end brightness preservation across the retained
# ROCKNIX fake-suspend provider.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
SOURCE=$ROOT/kernel/rocknix/stock-root/bird-suspend.sh
EARLY_SOURCE=$ROOT/kernel/rocknix/stock-root/bird-early.sh
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-brightness.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

BACKLIGHT=$TMP/backlight
STATE=$TMP/state/pre-suspend
LOG=$TMP/suspend.log
PROVIDER=$TMP/provider.sh
SETTLE=$TMP/settle.sh
SETTLE_LOG=$TMP/settle.log
RESUME_READY=$TMP/run/resume-ready
UPTIME=$TMP/uptime
ORDER_LOG=$TMP/order.log
mkdir -p "$BACKLIGHT"
printf '2499\n' >"$BACKLIGHT/max_brightness"
printf '0\n' >"$BACKLIGHT/brightness"
printf '4\n' >"$BACKLIGHT/bl_power"
printf '123.45 67.89\n' >"$UPTIME"

# Linux may register the inherited cold-boot backlight as blanked. Early init
# stores the proven ten-percent starting level before unblanking it, without
# replaying the timed resume strike.
EARLY_FUNCTION=$TMP/early-brightness-function.sh
python3 - "$EARLY_SOURCE" "$EARLY_FUNCTION" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("set_early_brightness() {")
end = source.index("\n}\n\ncase ", start) + 2
Path(sys.argv[2]).write_text(source[start:end] + "\n")
PY
sh -n "$EARLY_FUNCTION"
(
	. "$EARLY_FUNCTION"
	set_early_brightness
) >"$TMP/early.log"
[ "$(cat "$BACKLIGHT/bl_power")" = 0 ]
[ "$(cat "$BACKLIGHT/brightness")" = 250 ]
[ ! -s "$TMP/early.log" ]
! grep -Eq 'STRIKE|usleep' "$EARLY_FUNCTION"
python3 - "$EARLY_FUNCTION" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
brightness = source.index('"$RAW" >"$BACKLIGHT/brightness"')
unblank = source.index('0 >"$BACKLIGHT/bl_power"')
if brightness >= unblank:
    raise SystemExit("cold backlight was unblanked before target storage")
if source.count('>"$BACKLIGHT/brightness"') != 1:
    raise SystemExit("cold brightness must be written exactly once")
PY
grep -Fq 'IFS= read -r MAX <"$BACKLIGHT/max_brightness"' "$EARLY_SOURCE"
! grep -Fq '$BUSYBOX cat "$BACKLIGHT/max_brightness"' "$EARLY_SOURCE"

# Normal start must dispatch the launcher without probing diagnostic LEDs.
# LED inspection and verbose uptime evidence remain failure-only.
! grep -q 'Bird early-init start uptime' "$EARLY_SOURCE"
! grep -q 'log_leds start' "$EARLY_SOURCE"
! grep -q 'early_storage_fifo=%s' "$EARLY_SOURCE"
! grep -q 'early_input_module=loaded' "$EARLY_SOURCE"
grep -Fq "'early_storage_fifo=failed'" "$EARLY_SOURCE"
grep -Fq "'early_input_module=failed'" "$EARLY_SOURCE"
! grep -q 'log_leds root-ready' "$EARLY_SOURCE"
! grep -Eq 'log_leds handoff([[:space:]]|$)' "$EARLY_SOURCE"
[ "$(grep -c 'log_leds root-timeout' "$EARLY_SOURCE")" = 1 ]
[ "$(grep -c 'log_leds handoff-missing' "$EARLY_SOURCE")" = 1 ]
grep -Fq 'storage-failed)' "$EARLY_SOURCE"
grep -Fq 'shutdown_countdown_s=3' "$EARLY_SOURCE"
grep -Fq '$BUSYBOX poweroff -f' "$EARLY_SOURCE"
grep -Fq '$BUSYBOX sync' "$EARLY_SOURCE"
[ "$(grep -c '\$BUSYBOX poweroff -f' "$EARLY_SOURCE")" = 1 ]
! grep -q 'final-root storage signalled' "$EARLY_SOURCE"
! grep -q 'storage anchor acknowledged' "$EARLY_SOURCE"
! grep -q 'persistent-owner uptime' "$EARLY_SOURCE"
# Additional reads exist only inside the storage-failure shutdown recorder.
[ "$(grep -c '/proc/uptime' "$EARLY_SOURCE")" = 4 ]

printf '0\n' >"$BACKLIGHT/bl_power"

apply_suspend() {
	BIRD_BACKLIGHT=$BACKLIGHT \
	BIRD_SUSPEND_STATE=$STATE \
	BIRD_SUSPEND_LOG=$LOG \
	BIRD_SUSPEND_PROVIDER=$PROVIDER \
	BIRD_SUSPEND_SETTLE=$SETTLE \
	BIRD_SUSPEND_RESUME_READY=$RESUME_READY \
	BIRD_SUSPEND_UPTIME=$UPTIME \
	BIRD_TEST_ORDER_LOG=$ORDER_LOG \
	BIRD_TEST_SETTLE_LOG=$SETTLE_LOG \
		"$SOURCE" lid "$1"
}

printf '%s\n' \
	'#!/bin/sh' \
	'case "$2" in' \
	'  close) printf "4\n" >"$BIRD_BACKLIGHT/bl_power"; printf "0\n" >"$BIRD_BACKLIGHT/brightness" ;;' \
	'  open) printf "0\n" >"$BIRD_BACKLIGHT/bl_power"; printf "0\n" >"$BIRD_BACKLIGHT/brightness" ;;' \
	'esac' \
	'printf "provider-return\n" >>"$BIRD_TEST_ORDER_LOG"' >"$PROVIDER"
printf '%s\n' \
	'#!/bin/sh' \
	'printf "%s:%s\n" "$1" "$(cat "$BIRD_BACKLIGHT/brightness")" >>"$BIRD_TEST_SETTLE_LOG"' >"$SETTLE"
chmod 0755 "$PROVIDER" "$SETTLE"

printf '25\n' >"$BACKLIGHT/brightness"
: >"$ORDER_LOG"
apply_suspend close
[ "$(cat "$STATE")" = 25 ]
[ "$(cat "$BACKLIGHT/brightness")" = 0 ]
[ "$(cat "$BACKLIGHT/bl_power")" = 4 ]
apply_suspend open
[ -e "$RESUME_READY" ]
[ ! -e "$STATE" ]
[ "$(cat "$BACKLIGHT/brightness")" = 25 ]
[ "$(cat "$BACKLIGHT/bl_power")" = 0 ]
[ "$(cat "$SETTLE_LOG")" = 50000:250 ]
grep -q 'stage=wake-strike raw=250 bl_power=0' "$LOG"
grep -q 'stage=restored raw=25 bl_power=0' "$LOG"
grep -q 'stage=provider-return raw=0 bl_power=0 boottime_s=123.45' "$LOG"
[ "$(grep -c 'boottime_s=123.45' "$LOG")" -eq 5 ]
python3 - "$SOURCE" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
snapshot = source.index('snapshot_brightness\n\tPROVIDER_RAW=$RAW')
restore = source.index('log_brightness restored', snapshot)
ready = source.index(': >"$RESUME_READY"', restore)
emit = source.index('emit_brightness provider-return', ready)
if not snapshot < restore < ready < emit:
    raise SystemExit("provider-return evidence entered the restore/ready path")
PY

# If close observes the display-off sentinel, never persist zero as the wake
# target. The stable one-percent floor for max 2499 is raw 25.
: >"$SETTLE_LOG"
printf '0\n' >"$BACKLIGHT/brightness"
printf '0\n' >"$BACKLIGHT/bl_power"
apply_suspend close
[ "$(cat "$STATE")" = 25 ]
apply_suspend open
[ -e "$RESUME_READY" ]
[ "$(cat "$BACKLIGHT/brightness")" = 25 ]
[ "$(cat "$BACKLIGHT/bl_power")" = 0 ]
[ "$(cat "$SETTLE_LOG")" = 50000:250 ]

sh -n "$SOURCE"

# Reproduce a lid dispatch before the optional USB policy's late bind.
# The two fixture scripts have the same basename, as required by resume.
python3 - "$SOURCE" "$TMP" <<'PY'
import hashlib
from pathlib import Path
import subprocess
import sys

wrapper, temp = map(Path, sys.argv[1:])
source = wrapper.read_text()
script = source[source.index("bb=/usr/bin/busybox"):source.index('mkdir -p "${LOG%/*}"')]
script += 'exec "$STOCK" "$@"\n'
ready = temp / "application-contract-ready"
ready.touch()
config = temp / ".config"
unit = config / "system.d/bird-screen-off-charge.service"
enabled = unit.parent / "input.service.wants" / unit.name
enabled.parent.mkdir(parents=True)
unit.touch()
stock = temp / "rocknix-fake-suspend"
policy = config / "bird-screen-off-charge" / stock.name
policy.parent.mkdir()
early = temp / "early-charge" / stock.name
live = temp / "live" / stock.name
live.parent.mkdir()
for path, label in [(stock, "stock"), (policy, "protected")]:
    path.write_text('#!/bin/sh\necho ' + label + ' "${0##*/}" "$@"\n')
stock.chmod(0o700)
policy.chmod(0o600)
busybox = temp / "busybox"
busybox.write_text("""#!/bin/sh
case "$1" in
    install) mkdir -p "${6%/*}" && exec install -m "$4" "$5" "$6" ;;
    mkdir|sed|chmod|mv) exec "$@" ;;
    sha256sum) if [ "$2" != -cs ]; then
        shift
        if command -v sha256sum >/dev/null; then exec sha256sum "$@"; fi
        exec shasum -a 256 "$@"
    fi
    if command -v sha256sum >/dev/null; then
        exec sha256sum -c --status
    else
        exec shasum -a 256 -c --status
    fi ;;
    *) exit 1 ;;
esac
""")
busybox.chmod(0o700)
worker = temp / "bird-standby"
for name, path in [("stock_sha", stock), ("policy_sha", policy)]:
    pin = script.split(name+"=", 1)[1].splitlines()[0]
    assert len(bytes.fromhex(pin)) == 32
    script = script.replace(pin, hashlib.sha256(path.read_bytes()).hexdigest())
script = (script.replace("/storage/.config", str(config))
          .replace("/usr/lib/bird/early-suspend", str(temp / "prepared"))
          .replace("/run/bird/early-charge", str(early.parent))
          .replace("/run/bird-screen-off-charge", str(live.parent))
          .replace("/usr/bin/busybox", str(busybox))
          .replace("/usr/bin/bird-standby", str(worker))
          .replace("/run/shutdown-delay.flag.", str(temp / "shutdown-delay.flag."))
          .replace("/usr/bin/rocknix-fake-suspend", str(stock))
          .replace("/run/bird/", str(temp)+"/"))

def check(label):
    response = subprocess.check_output(["sh", "-c", script, "wrapper", "lid", "close"],
                                       env={"STOCK": str(stock)}, text=True)
    assert response.strip() == label + " rocknix-fake-suspend lid close", response

check("stock")
enabled.symlink_to(unit)
live.hardlink_to(stock)
check("stock")
assert not early.exists()
live.unlink()
check("protected")
check("protected")
early.write_text("#!/bin/sh\nexit 1\n")
check("stock")
early.unlink()
early.parent.rmdir()
policy.write_text("#!/bin/sh\nexit 1\n")
check("stock")
# The stock or USB helper can arrive before tmpfiles and the audio sink.
# Execute the exact startup transform, including wake during the wait.
enabled.unlink()
ready.unlink()
original = stock.read_bytes()
fake = b"""#!/bin/bash
DELAY_FLAG_FILE=/var/run/shutdown-delay.flag.$$
block_input() { echo blocked; }
display_off() { echo blank; }
timeout() {
    case "$*" in
        "5 head -c 1 /dev/random") touch "$FLAG.read" ;;
        "2 pactl set-sink-mute @DEFAULT_SINK@ true") echo mute "$PULSE_SERVER" ;;
        *) exit 1 ;;
    esac
}
mute_audio() {
  pactl set-sink-mute @DEFAULT_SINK@ true
}
sleep() {
    echo waiting
    if [[ $MODE = cancel ]]; then rm "$DELAY_FLAG_FILE"
    elif [[ $MODE = timeout ]]; then :
    elif [[ $MODE = pending && -f $READY ]]; then rm "${READY%/*}/boot-volume-pending"
    else touch "$READY"; fi
}
do_suspend_actions() {
  mute_audio
  block_input
  display_off
  echo parked
}
echo "$DELAY_FLAG_FILE"
DELAY_FLAG_FILE=$FLAG
touch "$FLAG"
do_suspend_actions
"""
script = script.replace(hashlib.sha256(original).hexdigest(), hashlib.sha256(fake).hexdigest())
stock.write_bytes(fake)
for mode in ("cancel", "pending", "ready", "timeout"):
    flag = temp / mode
    pending = temp / "boot-volume-pending"
    if mode == "pending":
        pending.touch()
    ready.unlink(missing_ok=True)
    result = subprocess.check_output(["sh", "-c", script], env={
        "STOCK": str(stock), "READY": str(ready), "MODE": mode, "FLAG": str(flag)
    }, text=True).splitlines()
    assert Path(str(flag)+".read").is_file()
    assert result[0].startswith("/run/shutdown-delay.flag."), result
    expected = ["blocked", "blank", "waiting"]
    if mode == "pending":
        expected.append("waiting")
        assert not pending.exists()
    if mode == "timeout":
        expected.extend(["waiting"] * 49)
    if mode != "cancel":
        expected.extend(["mute unix:/run/0-runtime-dir/pulse/native", "parked"])
    assert result[1:] == expected, result
assert stock.read_bytes() == fake
# Select each prepared startup script only for its verified input. Use the
# same transformed bytes produced by the fallback, and never run real power
# commands. Preserve cancellation coverage above for images without a cache.
dynamic = temp / "early-suspend" / stock.name
probe = script.replace('exec "$STOCK" "$@"', 'printf "%s\\n" "$STOCK"')
def selected():
    return Path(subprocess.check_output(["sh", "-c", probe],
                                       env={"STOCK": str(stock)}, text=True).strip())

def prepare(name, payload):
    global probe
    pin = probe.split('"$'+name+'") prepared=', 1)[1].split()[0]
    assert len(bytes.fromhex(pin)) == 32
    digest = hashlib.sha256(payload).hexdigest()
    probe = probe.replace(pin, digest)
    dest = temp / "prepared" / digest / stock.name
    dest.parent.mkdir(parents=True)
    dest.write_bytes(payload)
    dest.chmod(0o755)
    return dest

ready.unlink(missing_ok=True)
plain = prepare("stock_sha", dynamic.read_bytes())
dynamic.unlink()
assert selected() == plain and not dynamic.exists()
plain.write_bytes(b"corrupt")
assert selected() == dynamic and dynamic.read_bytes() != b"corrupt"
plain.unlink()
plain.symlink_to(dynamic)
assert selected() == dynamic
policy.write_text('#!/bin/sh\necho protected "${0##*/}" "$@"\n')
early.unlink(missing_ok=True)
enabled.symlink_to(unit)
assert selected() == dynamic
assert b"protected" in dynamic.read_bytes()
usb = prepare("policy_sha", dynamic.read_bytes())
dynamic.unlink()
assert selected() == usb and not dynamic.exists()
early.unlink()
policy.write_text("#!/bin/sh\necho native\n")
pin = probe.split("native_sha=", 1)[1].splitlines()[0]
assert len(bytes.fromhex(pin)) == 32
probe = probe.replace(pin, hashlib.sha256(policy.read_bytes()).hexdigest())
assert selected() == dynamic and b"echo native" in dynamic.read_bytes()
native = prepare("native_sha", dynamic.read_bytes())
dynamic.unlink()
assert selected() == native and not dynamic.exists()
ready.touch()
assert selected() == early
enabled.unlink()
assert selected() == stock

# Source worker selection must preserve all three policies, a provider
# override, and an in-flight transaction from either generation.
worker.write_text('#!/bin/sh\necho "worker $*"\n')
worker.chmod(0o700)
def dispatch(*args, **env):
    return subprocess.check_output(["sh", "-c", probe, "wrapper", *args],
                                   env=dict(STOCK=str(stock), **env), text=True).strip()

assert dispatch("power") == "worker stock power"
assert dispatch("lid", "open", BIRD_SUSPEND_PROVIDER=str(stock)) == str(stock)
enabled.symlink_to(unit)
assert dispatch("lid", "close") == "worker native lid close"
early.unlink()
policy.write_text('#!/bin/sh\necho protected "${0##*/}" "$@"\n')
assert dispatch("lid", "close") == "worker guard lid close"
old = temp / "shutdown-delay.flag.123"
old.touch()
assert dispatch("lid", "open") == str(early)
old.unlink()
stock.write_text("unknown\n")
assert dispatch("lid", "close") == str(stock)
(temp / "standby.state").touch()
assert dispatch("lid", "open") == "worker stock lid open"
print("ok - early suspend verifies USB policy, handles missing audio and cancels on wake")
PY
echo 'stock-root brightness tests: PASS'
