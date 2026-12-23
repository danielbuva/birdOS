#!/usr/bin/env python3
"""Ordinary source-built manifest inventory regression, host only."""
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
STOCK = ROOT / "kernel/rocknix/stock-root"
card = runpy.run_path(str(ROOT / "tools/system/card.py"))
INPUTS = card["INPUT_PATHS"]
release_id = "source-test"
profile = "console-multilib"

SHELL = r'''
BIRD_HOST_TEST_MODE=1 BIRD_FLASH_ROOT=$FLASH BIRD_DATA_DEVICE=/dev/bird-test BIRD_DATA_MOUNT=$DATA
BIRD_SYSTEM_REL=Bird/runtime/source-test/ROCKNIX-SYSTEM BIRD_STORAGE_REL=MUOS/runtime/ROCKNIX-STORAGE
BIRD_LOADER_FLASH=$FLASH BIRD_LOADER_CMDLINE=$FLASH/../cmdline BIRD_LOADER_RELEASE=source-test BIRD_LOADER_BUSYBOX=
mount() { :; }; umount() { :; }; sync() { :; }
error() { return 1; }
. "$LOADER"
'''


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest_rows(work):
    # Exercise the actual source recipe's rows, not another copied list.
    for name, template in INPUTS.items():
        path = work / template.format(profile=profile)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"ordinary build fixture: {name}\n")
    folder = work / "fixture/card"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "bird").mkdir(exist_ok=True)
    shutil.copyfile(STOCK / "post-flash.sh", folder / "post-flash.sh")
    card["bind_inputs"](folder / "post-flash.sh")
    (folder / "post-flash.sh").chmod(0o755)
    (folder / "mount-storage.sh").write_text("#!/bin/sh\n:\n")
    (folder / "mount-storage.sh").chmod(0o755)
    (folder / "bird/bird-device-contract.tsv").write_text("source-contract-fixture\n")
    (folder / "bird/tool").write_text("ordinary runtime fixture\n")
    rows = card["manifest_rows"](work, release_id, profile,
                                 SimpleNamespace(commit="b" * 40, state="clean"))
    assert {row.split("\t")[1] for row in rows if row.startswith("input\t")} == set(INPUTS)
    return rows


with tempfile.TemporaryDirectory(prefix="bird-source-inventory-") as directory:
    tmp = Path(directory)
    header = tmp / "inventory.h"
    with header.open("wb") as out:
        subprocess.run(["python3", "-B", str(ROOT / "tools/system/card.py"), "--input-header"],
                       stdout=out, check=True)
    assert header.read_text() == card["source_input_header"]()
    native = tmp / "native"
    subprocess.run(["cc", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-DBIRD_RELEASE_VERIFY_HOST", "-DBIRD_RELEASE_SOURCE_INPUTS",
                    "-include", header, STOCK / "bird-release-verify.c",
                    "-o", native], check=True)
    rows = manifest_rows(tmp / "work")
    flash, data = tmp / "flash", tmp / "data"
    release = flash / "bird-releases" / release_id
    release.parent.mkdir(parents=True)
    shutil.copytree(tmp / "work/fixture/card", release)
    (flash / "bird").mkdir()
    (data / "Bird/runtime/source-test").mkdir(parents=True)
    (data / "MUOS/runtime").mkdir(parents=True)
    (data / "Bird/runtime/source-test/ROCKNIX-SYSTEM").touch()
    (data / "MUOS/runtime/ROCKNIX-STORAGE").touch()
    (flash / "mount-storage.sh").write_text("#!/bin/sh\n:\n")
    (tmp / "cmdline").write_text("quiet bird_release=source-test\n")
    manifest = release / "deploy-manifest.tsv"

    def seal(lines):
        manifest.write_text("\n".join(lines) + "\n")
        (release / ".complete").write_text(sha(manifest) + "\n")

    def check_native():
        hook = subprocess.run([native, "hook", release, release_id], text=True, capture_output=True)
        if hook.returncode:
            return False
        size, digest = hook.stdout.split()
        assert (int(size), digest) == ((release / "post-flash.sh").stat().st_size,
                                         sha(release / "post-flash.sh"))
        return subprocess.run([native, "runtime", release, release_id, size, digest],
                              capture_output=True).returncode == 0

    # Track only which stage returned successfully, without changing the
    # native arguments or any verification logic.
    trace = tmp / "native-steps"
    wrapper = tmp / "native-observer"
    wrapper.write_text(f'#!/bin/sh\n"{native}" "$@"\nrc=$?\nprintf "%s %s\\n" "$1" "$rc" >>"{trace}"\nexit "$rc"\n')
    wrapper.chmod(0o755)

    def check_shell(fast):
        env = dict(os.environ, FLASH=str(flash), DATA=str(data),
                   LOADER=str(STOCK / "bird-release-loader.sh"))
        env.pop("BIRD_LOADER_VERIFY", None)
        if fast:
            env["BIRD_LOADER_VERIFY"] = str(wrapper)
        trace.unlink(missing_ok=True)
        (flash / "bird-loader-failure.txt").unlink(missing_ok=True)
        result = subprocess.run(["bash", "-c", SHELL], env=env, text=True, capture_output=True)
        return result.returncode == 0, trace.read_text().splitlines() if trace.exists() else []

    seal(rows)
    card["dev"]["parse_manifest"](manifest, release_id)
    assert check_native(), "source shape should use native path"
    assert check_shell(False)[0], "ordinary source shape should pass shell"
    ok, observed = check_shell(True)
    assert ok and "hook 0" in observed and "runtime 0" in observed, observed
    for name in sorted(INPUTS):
        seal([row for row in rows if not row.startswith(f"input\t{name}\t")])
        assert not check_native(), f"missing required build input: {name}"
        assert not check_shell(False)[0], f"shell missing input: {name}"
        assert not check_shell(True)[0], f"combined missing input: {name}"
    print(f"PASS: ordinary source-shape manifest and {len(INPUTS)} omitted-input refusals; native hook/runtime both selected")
