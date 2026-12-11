#!/usr/bin/env python3
"""Install the RG34XX-SP's optional screen-off charging policy."""

import argparse
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile


MODEL = Path("/proc/device-tree/model")
PROVIDER = Path("/usr/bin/rocknix-fake-suspend")
PROVIDER_SHA256 = "0cc0e6d9a64fb345ef8e905de1a126fed242bde1816c52b48144728add883142"
MOUNTINFO = Path("/proc/self/mountinfo")
PERSISTENT_HELPER = Path("/storage/.config/bird-screen-off-charge/activate.sh")
PERSISTENT_PROVIDER = PERSISTENT_HELPER.with_name(PROVIDER.name)
PERSISTENT_UNIT = Path("/storage/.config/system.d/bird-screen-off-charge.service")
CHARGE_LIMIT_UNIT = "bird-charge-limit.service"
UNIT = b"""\
[Unit]
Description=Bird screen-off charging support
DefaultDependencies=no
Conflicts=shutdown.target
After=input.service rocknix.target
Before=shutdown.target

[Service]
Type=oneshot
RemainAfterExit=yes
Nice=19
RuntimeDirectory=bird-screen-off-charge
RuntimeDirectoryMode=0700
ExecStart=/usr/bin/busybox sh /storage/.config/bird-screen-off-charge/activate.sh activate
ExecStop=/usr/bin/busybox sh /storage/.config/bird-screen-off-charge/activate.sh deactivate

[Install]
WantedBy=input.service
"""

ACTIVATOR = b"""\
#!/usr/bin/busybox sh
set -eu
umask 077

BB=/usr/bin/busybox
STOCK=/usr/bin/rocknix-fake-suspend
POLICY_DIR=/storage/.config/bird-screen-off-charge
RUNTIME_DIR=/run/bird-screen-off-charge
STORED=$POLICY_DIR/rocknix-fake-suspend
LIVE=$RUNTIME_DIR/rocknix-fake-suspend
BACKLIGHT=/sys/class/backlight/backlight

fail() {
    printf 'bird screen-off charging: %s\\n' "$*" >&2
    exit 1
}

digest() {
    sum=$("$BB" sha256sum "$1") || return 1
    printf '%s\\n' "${sum%% *}"
}

count_mounts() {
    mounts=0
    while IFS=' ' read -r id parent dev root target rest; do
        if [ "$target" = "$STOCK" ]; then
            mounts=$((mounts + 1))
        fi
    done < /proc/self/mountinfo
}

require_private_dir() {
    [ -d "$1" ] && [ ! -L "$1" ] &&
        [ "$("$BB" stat -c '%u:%a' "$1")" = 0:700 ] ||
        fail "unsafe policy directory $1"
}

require_own_mount() {
    [ "$mounts" -eq 1 ] || fail "unexpected stacked mounts on $STOCK"
    [ -f "$LIVE" ] && [ ! -L "$LIVE" ] ||
        fail "the active mount on $STOCK does not belong to this policy"
    live_inode=$("$BB" stat -c '%d:%i' "$LIVE") ||
        fail "unable to inspect the runtime policy"
    stock_inode=$("$BB" stat -c '%d:%i' "$STOCK") ||
        fail "unable to inspect $STOCK"
    [ "$live_inode" = "$stock_inode" ] ||
        fail "the active mount on $STOCK does not belong to this policy"
}

require_awake() {
    [ ! -e /run/power-fake-suspend-active.flag ] &&
        [ ! -e /run/lid-closed.flag ] ||
        fail "wait until the device is awake to activate screen-off charging"
    IFS= read -r panel_power < "$BACKLIGHT/bl_power" &&
        IFS= read -r brightness < "$BACKLIGHT/brightness" ||
        fail "unable to inspect the backlight"
    case "$brightness" in
        ''|*[!0-9]*) fail "unable to inspect the backlight" ;;
    esac
    [ "$panel_power" = 0 ] && [ "$brightness" -gt 0 ] ||
        fail "wait until the display is lit to activate screen-off charging"
}

[ "$("$BB" id -u)" = 0 ] || fail "this helper needs root"
[ "$(digest /proc/device-tree/model)" = @MODEL_SHA@ ] ||
    fail "screen-off charging requires the Anbernic RG34XX-SP"

count_mounts
case "${1:-}" in
    activate)
        [ "$mounts" -eq 0 ] || fail "refusing to bind over an active mount on $STOCK"
        [ -f "$STOCK" ] && [ ! -L "$STOCK" ] &&
            [ "$(digest "$STOCK")" = @STOCK_SHA@ ] ||
            fail "unexpected stock provider digest for $STOCK"
        require_private_dir "$POLICY_DIR"
        [ -f "$STORED" ] && [ ! -L "$STORED" ] &&
            [ "$("$BB" stat -c '%u:%a' "$STORED")" = 0:600 ] ||
            fail "unsafe stored policy $STORED"
        require_private_dir "$RUNTIME_DIR"
        [ ! -e "$LIVE" ] && [ ! -L "$LIVE" ] ||
            fail "unexpected runtime policy at $LIVE"
        (set -C; "$BB" cat "$STORED" > "$LIVE")
        [ "$(digest "$LIVE")" = @DERIVATIVE_SHA@ ] ||
            fail "stored screen-off charging policy failed its digest check"
        "$BB" chmod 0755 "$LIVE"
        count_mounts
        [ "$mounts" -eq 0 ] || fail "refusing to bind over an active mount on $STOCK"
        require_awake
        "$BB" mount -o bind "$LIVE" "$STOCK"
        count_mounts
        require_own_mount
        ;;
    deactivate)
        [ "$mounts" -gt 0 ] || exit 0
        require_private_dir "$RUNTIME_DIR"
        require_own_mount
        # Existing readers can keep their open file through shutdown or wake.
        "$BB" umount -l "$STOCK"
        ;;
    *)
        fail "expected activate or deactivate"
        ;;
esac
"""

CHARGING_HEADER = b"check_charging() {\n"
SHUTDOWN_HEADER = b"do_shutdown() {\n"
SHUTDOWN_CHARGING = (
    b"  # Check if charger has been connected while suspended\n"
    b"  check_charging\n"
)
SHUTDOWN_ACTIONS = (
    b"  # Unmute audio - otherwise wireplumber will keep it muted on next boot\n"
)
CHARGE_GUARD = b"""\
charge_guard_online() {
  local USB_ONLINE
  IFS= read -r USB_ONLINE < /sys/class/power_supply/axp20x-usb/online &&
    [[ "${USB_ONLINE}" == "1" ]] &&
    systemctl is-active --quiet bird-charge-limit.service
}

"""
KEEP_SCREEN_OFF = b"""\
  # A suspended session may outlast the stock timeout while USB is powering it.
  # Its own delay flag is removed first when the user wakes the device.
  local CHARGE_GUARD_WAITED=0
  while charge_guard_online; do
    [[ -f "${DELAY_FLAG_FILE}" ]] || return 0
    CHARGE_GUARD_WAITED=1
    sleep 30
  done
  [[ -f "${DELAY_FLAG_FILE}" ]] || return 0
  if [[ ${CHARGE_GUARD_WAITED} -eq 1 ]] && check_hdmi_connected; then
    return 0
  fi

"""


def transform_policy(source: bytes) -> bytes:
    anchors = (CHARGING_HEADER, SHUTDOWN_HEADER, SHUTDOWN_CHARGING, SHUTDOWN_ACTIONS)
    if any(source.count(anchor) != 1 for anchor in anchors):
        raise ValueError("unexpected fake-suspend policy anchors")
    positions = [source.index(anchor) for anchor in anchors]
    if positions != sorted(positions) or b"charge_guard_online" in source:
        raise ValueError("unexpected fake-suspend policy structure")

    source = source.replace(
        CHARGING_HEADER,
        CHARGE_GUARD + CHARGING_HEADER + b"  charge_guard_online && return 0\n\n",
    )
    source = source.replace(SHUTDOWN_CHARGING, KEEP_SCREEN_OFF + SHUTDOWN_CHARGING)
    return source.replace(
        SHUTDOWN_ACTIONS,
        b'  [[ -f "${DELAY_FLAG_FILE}" ]] || return 0\n\n' + SHUTDOWN_ACTIONS,
    )


def require_device() -> None:
    if os.geteuid() != 0:
        raise ValueError("the screen-off charging helper needs root")
    if MODEL.read_bytes().removesuffix(b"\0") != b"Anbernic RG34XX-SP":
        raise ValueError("screen-off charging requires the Anbernic RG34XX-SP")


def read_owned_file(path: Path) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError(f"unsafe policy file {path}")
        return stream.read()


def require_owned_directory(path: Path) -> None:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise ValueError(f"unsafe policy directory {path}")


def matches_existing(path: Path, expected: bytes) -> bool:
    try:
        contents = read_owned_file(path)
    except FileNotFoundError:
        return False
    if contents != expected:
        raise ValueError(f"refusing to replace a different policy at {path}")
    return True


def publish(path: Path, content: bytes, mode: int) -> None:
    if matches_existing(path, content):
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".bird-new-", delete=False) as stage:
        staged_path = Path(stage.name)
        try:
            stage.write(content)
            stage.flush()
            os.fchmod(stage.fileno(), mode)
            os.fsync(stage.fileno())
            try:
                os.link(staged_path, path)
            except FileExistsError:
                if not matches_existing(path, content):
                    raise
        finally:
            staged_path.unlink()


def provider_mount_count() -> int:
    target = os.fsencode(PROVIDER)
    return sum(
        len(fields) > 4 and fields[4] == target
        for line in MOUNTINFO.read_bytes().splitlines()
        if (fields := line.split())
    )


def verified_derivative() -> bytes:
    source = read_owned_file(PROVIDER)
    if hashlib.sha256(source).hexdigest() != PROVIDER_SHA256:
        raise ValueError(f"unexpected stock provider digest for {PROVIDER}")
    derivative = transform_policy(source)
    subprocess.run(["/bin/bash", "-n"], input=derivative, check=True)
    return derivative


def render_activator(derivative: bytes) -> bytes:
    return (
        ACTIVATOR.replace(b"@MODEL_SHA@", hashlib.sha256(b"Anbernic RG34XX-SP\0").hexdigest().encode())
        .replace(b"@STOCK_SHA@", PROVIDER_SHA256.encode())
        .replace(b"@DERIVATIVE_SHA@", hashlib.sha256(derivative).hexdigest().encode())
    )


def install() -> None:
    require_device()
    for query in ("is-active", "is-enabled"):
        if subprocess.run(["systemctl", query, "--quiet", CHARGE_LIMIT_UNIT]).returncode:
            raise ValueError(f"{CHARGE_LIMIT_UNIT} must be active and enabled")

    for directory in (Path("/storage"), PERSISTENT_HELPER.parent.parent, PERSISTENT_UNIT.parent):
        require_owned_directory(directory)
    if PERSISTENT_HELPER.parent.exists() or PERSISTENT_HELPER.parent.is_symlink():
        require_owned_directory(PERSISTENT_HELPER.parent)

    upload = Path(__file__).absolute()
    if upload.parent.parent != Path("/run") or not upload.parent.name.startswith(
        "bird-screen-off-install."
    ) or upload.name != "activate.py":
        raise ValueError("install must run from the screen-off charging USB upload directory")
    require_owned_directory(upload.parent)
    read_owned_file(upload)
    if provider_mount_count():
        raise ValueError(f"refusing to install over an active mount on {PROVIDER}")
    derivative = verified_derivative()
    helper = render_activator(derivative)
    matches_existing(PERSISTENT_HELPER, helper)
    matches_existing(PERSISTENT_PROVIDER, derivative)
    matches_existing(PERSISTENT_UNIT, UNIT)

    PERSISTENT_HELPER.parent.mkdir(mode=0o700, exist_ok=True)
    require_owned_directory(PERSISTENT_HELPER.parent)
    publish(PERSISTENT_PROVIDER, derivative, 0o600)
    publish(PERSISTENT_HELPER, helper, 0o600)
    publish(PERSISTENT_UNIT, UNIT, 0o644)
    subprocess.run(["systemctl", "enable", PERSISTENT_UNIT.name], check=True)
    print("Screen-off charging is enabled for the next boot.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("install",))
    parser.parse_args()
    try:
        install()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"bird screen-off charging: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
