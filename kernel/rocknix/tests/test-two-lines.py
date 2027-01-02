#!/usr/bin/env python3
"""The recovery shell opens DATA beside the release check.

Runs the installed hook behind the real release loader with every mount
replaced by a record. The real mounts, /init and the menu are in
tools/cloud/check-two-lines.py.
"""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
STOCK = ROOT/"kernel/rocknix/stock-root"
SEED = "Bird/system/ROCKNIX-STORAGE"
hook = (STOCK/"post-flash.sh").read_text()
mount = (STOCK/"mount-storage.sh").read_text()
# As payload.py leaves them for layout A.
hook = hook.replace("/dev/mmcblk0p6", "/dev/mmcblk0p2").replace("MUOS/runtime/ROCKNIX-STORAGE", SEED)
mount = mount.replace("MUOS/runtime/ROCKNIX-STORAGE", SEED)
SHELL = r'''
BIRD_HOST_TEST_MODE=1 BIRD_FLASH_ROOT=$T/flash BIRD_DATA_DEVICE=/dev/bird-test BIRD_DATA_MOUNT=$T/data
BIRD_SYSTEM_REL=Bird/runtime/dev-current/ROCKNIX-SYSTEM BIRD_STORAGE_REL=Bird/system/ROCKNIX-STORAGE
BIRD_LOADER_FLASH=$T/flash BIRD_LOADER_CMDLINE=$T/cmdline BIRD_LOADER_RELEASE=dev-current BIRD_LOADER_BUSYBOX=
: >"$T/mounts"; : >"$T/calls"
last() { for LAST in "$@"; do :; done; }
mount() {
	last "$@"
	echo "mount $LAST" >>"$T/calls"
	[ "$LAST" != "${FAILS:-}" ] || return 1
	case "$*" in
		*remount*) ;;
		*--move*) sed "\| $2 |d" "$T/mounts" >"$T/moved"; cat "$T/moved" >"$T/mounts"; echo "x $LAST x" >>"$T/mounts" ;;
		*) echo "x $LAST x" >>"$T/mounts" ;;
	esac
}
umount() { echo "umount $1" >>"$T/calls"; sed "\| $1 |d" "$T/mounts" >"$T/left"; cat "$T/left" >"$T/mounts"; }
mkdir() { :; }
sync() { :; }
error() { printf '%s\n' "$2" >"$T/failure"; return 1; }
mount_sysroot() { echo old-sysroot >>"$T/calls"; }
mount_storage() { echo old-storage >>"$T/calls"; }
. "$LOADER" || exit 1
mount_sysroot
mount_storage
'''
digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()


def start(damage=False, fails="", missing=None, clicks=False):
    """Whether the hook passed, the calls it made and what stays mounted."""
    with tempfile.TemporaryDirectory(prefix="bird-two-lines.", dir="/tmp") as folder:
        t = Path(folder)
        release = t/"flash/bird-releases/dev-current"
        (release/"bird").mkdir(parents=True)
        (t/"flash/bird").mkdir()
        (t/"run").mkdir()
        copy = t/"flash/bird/bird-click"
        copy.write_text('#!/bin/sh\nprintf "%s %s\\n" "$$" "$1" >"$T/started"\n')
        copy.chmod(0o755)
        for part in ("data", "run/bird-data"):
            state = t/part/"Bird/state"
            state.mkdir(parents=True)
            if clicks:
                (state/"click-level").write_text("2\n")
        (t/"flash/mount-storage.sh").touch()
        (t/"cmdline").write_text("quiet bird_release=dev-current\n")
        for name in ("Bird/runtime/dev-current/ROCKNIX-SYSTEM", SEED):
            (t/"data"/name).parent.mkdir(parents=True, exist_ok=True)
            if name != missing:
                (t/"data"/name).touch()
        (t/"namespace").write_text("revision\tbird-canonical-namespace-v1\nstate\tcommitted\n")
        # Only names that a test cannot use change.
        (release/"post-flash.sh").write_text(hook.replace("/proc/mounts", str(t/"mounts")).replace(">/dev/kmsg", ">/dev/null")
                                             .replace("/run/bird-data/Bird/state", f"{t}/run/bird-data/Bird/state")
                                             .replace("/run/bird-click", f"{t}/run/bird-click")
                                             .replace("/birddata/Bird/namespace-v1.tsv", str(t/"namespace"))
                                             .replace("mount --move /birddata", f"mount --move {t}/data"))
        (release/"mount-storage.sh").write_text(mount)
        (release/"bird/bird-device-contract.tsv").write_text("contract\n")
        zero = "0"*64
        rows = ["schema\tbird-deploy-v1", "release\tdev-current", "target-mode-policy\tfat-capability",
                "source-commit\t"+"0"*40+"\tclean",
                "artifact\tdevice-contract\tbird/bird-device-contract.tsv\t"+digest(release/"bird/bird-device-contract.tsv"),
                "artifact\tcatalog\tlauncher/catalog.generated.h\t"+zero]
        names = [line.split('"')[1] for line in hook.splitlines() if "\trequired_input[" in line]
        rows += [f"input\t{name}\t644\t1\t{zero}\ttest" for name in names]
        for name in ("post-flash.sh", "mount-storage.sh", "bird/bird-device-contract.tsv"):
            rows.append(f"file\t{name}\t755\t{(release/name).stat().st_size}\t{digest(release/name)}")
        (release/"deploy-manifest.tsv").write_text("\n".join(rows)+"\n")
        (release/".complete").write_text(digest(release/"deploy-manifest.tsv")+"\n")
        if damage:
            (release/"bird/bird-device-contract.tsv").write_text("contracT\n")
        done = subprocess.run(["bash", "-c", SHELL], capture_output=True, text=True,
                              env=dict(os.environ, T=folder, LOADER=str(STOCK/"bird-release-loader.sh"),
                                       FAILS=fails.replace("$T", folder)))
        clean = lambda name: (t/name).read_text().replace(folder, "").splitlines()
        pid = t/"run/bird-click.pid"
        if clicks and done.returncode == 0:
            # The copy runs in the background. Its number is written before the hook returns.
            number = int(pid.read_text())
            for _ in range(200):
                if (t/"started").exists() and (t/"started").read_text().endswith("\n"):
                    break
                time.sleep(.01)
            source = "/data"
            assert clean("started") == [f"{number} {source}/Bird/state"]
        else:
            assert not pid.exists() and not (t/"started").exists() and not (t/"run/bird-click").exists()
        why = clean("failure")[0] if (t/"failure").exists() else done.stderr
        return done.returncode == 0, clean("calls"), [x.split()[1] for x in clean("mounts")], why


# The shell must finish both checks before binding any input. /init
# mounts the two images only when this hook has returned successfully.
passed, calls, left, why = start(clicks=True)
assert passed, why
expected = ["/data", "/flash/bird", "/flash/mount-storage.sh", "/flash/SYSTEM"]
assert calls == ["mount " + path for path in expected] + ["old-sysroot", "old-storage"], calls
assert left == expected, left
passed, calls, left, why = start(damage=True, clicks=True)
assert not passed and not left and "Release verification failed" in why, (calls, left, why)
# The recovery log remounts the boot filesystem read-write and read-only.
assert calls == ["mount /data", "umount /data", "mount /flash", "mount /flash"], calls
for index, target in enumerate(expected[1:], 1):
    passed, calls, left, why = start(fails="$T" + target, clicks=True)
    assert not passed and not left, (target, calls, left, why)
    assert [c for c in calls if c.startswith("umount ")] == ["umount " + path for path in reversed(expected[:index])], calls

for name, reason in (("Bird/runtime/dev-current/ROCKNIX-SYSTEM", "bird-system: Missing"), (SEED, "bird-storage: Missing")):
    passed, calls, left, why = start(missing=name)
    assert not passed and not left and reason in why, (name, calls, left, why)
passed, calls, left, why = start(fails="$T/data")
assert not passed and not left and "Could not mount /dev/bird-test" in why, (calls, left, why)
print("two lines tests passed")
