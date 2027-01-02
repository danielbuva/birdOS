#!/usr/bin/env python3
"""Audit pinned sources using the production recipe's source preparation.

Kernel, console, application and core patch slices. No download, SDK, kernel build or device.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
RECIPE = ROOT / "tools/system"
sys.path.insert(0, str(RECIPE))
from release_inputs import cache_matches, locks, records

APP_INPUTS = {"mpv": ("mpv.tgz",), "frontend": ("source.tgz", "patches.tgz")}

PROFILES = {
    "default": ("0", "0", "0"),
    "panel-rates": ("1", "0", "0"),
    "panel-doubled": ("2", "0", "0"),
    "panel-light": ("0", "1", "0"),
    "panel-early": ("0", "0", "1"),
    "tv": ("0", "0", "1", "1"),
    "tv-plain": ("0", "0", "0", "1"),
    "tv-light": ("0", "1", "0", "1"),
    "tv-rates": ("1", "0", "1", "1"),
    "tv-doubled": ("2", "0", "1", "1"),
}


def verify_cache(inputs, records):
    """Fail closed before handing a pinned archive to source preparation."""
    status = cache_matches({"top_level_archives": records}, [inputs])
    bad = [f"{name}: {result}" for name, result in status.items()
           if result != "verified"]
    if bad:
        raise ValueError("source cache: " + ", ".join(bad))


def audit_kernel(inputs, parent, profiles):
    by_file, _, _ = locks()
    records = [by_file[name] for name in ("boot/linux.tar.xz", "patches.tgz")]
    verify_cache(inputs, records)
    env = dict(os.environ, LC_ALL="C.UTF-8", LANG="C.UTF-8", TZ="UTC")
    parent.mkdir(parents=True, exist_ok=True)
    for profile in profiles:
        start = time.monotonic()
        print(f"Kernel {profile}: source preparation", flush=True)
        # All writable output is disposable, including the host-side driver
        # check binaries. The shared archive cache is only read.
        with tempfile.TemporaryDirectory(prefix="recipe-kernel-", dir=parent) as work:
            subprocess.run(["bash", RECIPE / "kernel.sh", "--prepare-only",
                            inputs, work, *PROFILES[profile]], env=env,
                           check=True)
        print(f"Kernel {profile}: pass ({time.monotonic() - start:.1f}s)", flush=True)



def stage_console(inputs, work, env):
    """The three vendor script inputs, at image.sh's extraction paths."""
    vendor, target = work / "vendor", work / "target"
    vendor.mkdir()
    (target / "etc/profile.d").mkdir(parents=True)
    (target / "usr/bin").mkdir(parents=True)
    prefix = "*/projects/ROCKNIX/packages/rocknix/"
    subprocess.run(["tar", "-xf", inputs / "patches.tgz", "--strip-components=4",
                    "-C", vendor, "--wildcards",
                    *(prefix + name for name in ("profile.d/001-functions",
                                                  "sources/scripts/runemu.sh",
                                                  "sources/scripts/setsettings.sh"))],
                   check=True, env=env)
    rocknix = vendor / "rocknix"
    subprocess.run(["install", "-m644", rocknix / "profile.d/001-functions",
                    target / "etc/profile.d/"], check=True, env=env)
    subprocess.run(["install", "-m755", rocknix / "sources/scripts/runemu.sh",
                    rocknix / "sources/scripts/setsettings.sh", target / "usr/bin/"],
                   check=True, env=env)
    return target


def audit_console(inputs, parent):
    by_file, _, _ = locks()
    verify_cache(inputs, [by_file["patches.tgz"]])
    env = dict(os.environ, LC_ALL="C.UTF-8", LANG="C.UTF-8", TZ="UTC")
    parent.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    print("Console script source preparation", flush=True)
    with tempfile.TemporaryDirectory(prefix="recipe-console-", dir=parent) as work:
        target = stage_console(inputs, Path(work), env)
        # The real build checks the compiled DTB alongside these two hashes.
        # Here only the source script checks can be claimed; wrapper.py also
        # verifies the exact vendor runemu input itself.
        subprocess.run(["bash", "-euo", "pipefail", "-c",
                        'source "$1/console.sh"; '
                        'console_script_hashes | sha256sum -c -; '
                        'console_prepare_scripts "$1" "$2" "$3"',
                        "console-audit", RECIPE, ROOT / "kernel/rocknix/stock-root/run-content.sh",
                        ROOT / "launcher/bird-device-contract.h"],
                       cwd=target, env=env, check=True)
    print(f"Console scripts: pass ({time.monotonic() - start:.1f}s)", flush=True)



def private_source_env(work):
    env = dict(os.environ, LC_ALL="C.UTF-8", LANG="C.UTF-8", TZ="UTC")
    # Extracted source directories in the canonical builder have no outer
    # Git checkout. Stop discovery here even when the audit's temporary
    # directory lives inside kernel/work in a checkout.
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                 "GIT_PREFIX", "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS"):
        env.pop(name, None)
    env.update(GIT_CEILING_DIRECTORIES=str(work.resolve()),
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return env


def stage_app(inputs, work, component, recipe, contract, bird):
    if component == "frontend":
        steps = ('apps_prepare_frontend_inputs "$2"; cd retroarch; '
                 'apps_patch_frontend "$1" "$3"')
    elif component == "mpv":
        steps = 'apps_prepare_mpv_sources "$2" "$1" "$4"; apps_prepare_mpv_lua'
    else:
        raise ValueError(f"unexpected application component: {component}")
    subprocess.run(["bash", "-euo", "pipefail", "-c",
                    'source "$1/apps.sh"; ' + steps,
                    "apps-audit", recipe, inputs, contract, bird],
                   check=True, env=private_source_env(work), cwd=work)


def audit_apps(inputs, parent, components):
    by_file, _, _ = locks()
    names = dict.fromkeys(name for component in components for name in APP_INPUTS[component])
    verify_cache(inputs, [by_file[name] for name in names])
    parent.mkdir(parents=True, exist_ok=True)
    for component in components:
        start = time.monotonic()
        print(f"Apps {component}: source preparation", flush=True)
        with tempfile.TemporaryDirectory(prefix="recipe-apps-", dir=parent) as work:
            stage_app(inputs, Path(work), component, RECIPE,
                      ROOT / "launcher", ROOT / "kernel/rocknix/stock-root")
        print(f"Apps {component}: pass ({time.monotonic() - start:.1f}s)", flush=True)



def core_selection(owners):
    by_file, _, cores = locks()
    # Same root-row ordering as cores.sh's default invocation.
    selected = list(owners) if owners else [row[1] for row in records(RECIPE / "cores.lock") if row[3] == "."]
    if len(selected) != len(set(selected)) or not selected or any(owner not in cores for owner in selected):
        raise ValueError("expected distinct locked core owners")
    names = ["patches.tgz"]
    for owner in selected:
        names.extend(cores[owner].values())
    return selected, [by_file[name] for name in names]


def stage_core_vendor(inputs, vendor, recipe):
    subprocess.run(["bash", "-euo", "pipefail", "-c",
                    'source "$1/cores.sh"; '
                    'cores_vendor_inputs "$2"',
                    "core-vendor-audit", recipe, inputs], cwd=vendor,
                   env=private_source_env(vendor), check=True)


def stage_core(inputs, work, vendor, core, recipe):
    subprocess.run(["bash", "-euo", "pipefail", "-c",
                    'source "$1/cores.sh"; '
                    'cores_prepare_source "$2" "$1" "$3" "$4" aarch64; '
                    'cores_build_source_edits "$4"',
                    "core-audit", recipe, inputs, vendor, core], cwd=work,
                   env=private_source_env(work), check=True)


def audit_cores(inputs, parent, owners):
    selected, required = core_selection(owners)
    verify_cache(inputs, required)
    parent.mkdir(parents=True, exist_ok=True)
    # Vendor patches are shared, each source tree is extracted in lock slot
    # order and retired before the next core to keep scratch space bounded.
    with tempfile.TemporaryDirectory(prefix="recipe-cores-", dir=parent) as folder:
        vendor = Path(folder)
        stage_core_vendor(inputs, vendor, RECIPE)
        for core in selected:
            start = time.monotonic()
            print(f"Core {core}: source preparation", flush=True)
            with tempfile.TemporaryDirectory(prefix=f"src-{core}-", dir=vendor) as work:
                stage_core(inputs, Path(work), vendor, core, RECIPE)
            print(f"Core {core}: pass ({time.monotonic() - start:.1f}s)", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True, help="verified locked source cache")
    parser.add_argument("--work-parent", type=Path, default=ROOT / "kernel/work")
    parser.add_argument("--scope", choices=("all", "kernel", "console", "apps", "cores"), default="all")
    parser.add_argument("--kernel-profile", choices=("all", *PROFILES), default="all")
    parser.add_argument("--app-component", choices=("all", *APP_INPUTS), default="all")
    parser.add_argument("--core", action="append", help="repeat to audit selected locked cores; default all")
    args = parser.parse_args()
    if args.core and args.scope not in ("all", "cores"):
        parser.error("--core requires --scope cores or all")
    if args.kernel_profile != "all" and args.scope not in ("all", "kernel"):
        parser.error("--kernel-profile requires --scope kernel or all")
    if args.app_component != "all" and args.scope not in ("all", "apps"):
        parser.error("--app-component requires --scope apps or all")
    inputs = args.inputs.resolve(strict=True)
    if not inputs.is_dir():
        raise ValueError("expected source cache directory")
    profiles = PROFILES if args.kernel_profile == "all" else (args.kernel_profile,)
    components = APP_INPUTS if args.app_component == "all" else (args.app_component,)
    if args.scope == "all":
        # Fail before any writable tree if a later selected scope lacks an
        # exact pinned input. Per-scope verification remains in place.
        by_file, _, _ = locks()
        _, core_inputs = core_selection(args.core)
        required = {name: by_file[name] for name in ("boot/linux.tar.xz", "patches.tgz")}
        for component in components:
            required.update((name, by_file[name]) for name in APP_INPUTS[component])
        required.update((record["file"], record) for record in core_inputs)
        verify_cache(inputs, list(required.values()))
    if args.scope in ("all", "kernel"):
        audit_kernel(inputs, args.work_parent.resolve(), profiles)
    if args.scope in ("all", "console"):
        audit_console(inputs, args.work_parent.resolve())
    if args.scope in ("all", "apps"):
        audit_apps(inputs, args.work_parent.resolve(), components)
    if args.scope in ("all", "cores"):
        audit_cores(inputs, args.work_parent.resolve(), args.core)
    print("Source preparation only; full system, SDK and target compile checks not covered")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Recipe audit failed: {error}")
