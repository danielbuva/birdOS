"""Rehearse a source-only transition on temporary layout A directories."""
import importlib.util
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

from card import INTEGRATION, dev, digest

sys.path.insert(0, str(INTEGRATION / "provision"))
import layout
import offline
import payload

FULL = "v6.23-fullsource"
SPLIT = "v6.23-source"
KERNEL = "1f2a41dcb38eefebf7bf51fbb7d4b8721fadf98c35e7b4f5e8c25dfaae8a42c6"
SEED = "95763881326f21b34cec3d6f500049f6c10ab10fec7113272dd9d92c0b69aa6b"


def laboratory(source):
    # Keep this local trust domain separate, including the signed contract.
    # No release tool or installed verifier accepts these lab pairings.
    spec = importlib.util.spec_from_file_location("source_lab", offline.__file__)
    lab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lab)
    lab.CONTRACT["schema"] = "bird-source-rehearsal-v1"
    lab.SPLIT_SHA = digest(source / "console-packs/SYSTEM")
    lab.FULL_SHA = digest(source / "console-full/SYSTEM")
    if lab.SPLIT_SHA == lab.FULL_SHA:
        raise ValueError("expected two separate source builds")
    lab.PAIRINGS = {(KERNEL, lab.HDMI_OFF, root) for root in (lab.SPLIT_SHA, lab.FULL_SHA)}
    return lab


def specialize(source, scratch, release, boot, runtime):
    original = source / "fixture/card"
    dev["verify_release"](original, "source-test", False)
    scratch.mkdir()
    shutil.copytree(original, boot)
    overlay = scratch / "overlay"
    shutil.copytree(source / "overlay/build/early-initramfs/payload", overlay, symlinks=True)
    payload.change(overlay / "bird-release-loader.sh", "BIRD_LOADER_RELEASE=source-test\n",
                   f"BIRD_LOADER_RELEASE={release}\n")
    payload.change(boot / offline.SELECTOR, "source-test", release, 4)
    payload.change(boot / "bird/supervisor.sh", "RELEASE_ID=source-test\n", f"RELEASE_ID={release}\n")
    rows = [s.split("\t") for s in (boot / "deploy-manifest.tsv").read_text().splitlines()]
    rows[1] = ["release", release]
    full = source / "console-full"
    payload.profile_wrapper(boot, rows, full / "rocknix/sources/scripts/runemu.sh")
    root = full
    if release == SPLIT:
        root = source / "console-packs"
        shutil.copytree(root / "lab/selection", runtime)
        payload.bind_routes(boot, runtime, release)
    else:
        runtime.mkdir(parents=True)
    system = runtime / offline.SYSTEM
    shutil.copyfile(root / "SYSTEM", system)
    row, = [r for r in rows if r[:2] == ["input", offline.SYSTEM]]
    row[3:] = [str(system.stat().st_size), digest(system), f"source-test/{root.name}/SYSTEM"]
    payload.finalize_layout(scratch, boot, rows, layout.geometry("A", 32 * 1024 * layout.MIB),
                            (original / "bird-initramfs.cpio.gz").stat().st_size,
                            base=(source / "early/base.cpio.gz").read_bytes())
    dev["verify_release"](boot, release, False)


def boot_target(source, work, card, providers, storage):
    """Use only the installed release, with the matched kernel and disposable disks."""
    fixture = work / "fixture"
    fixture.mkdir(parents=True)
    (fixture / "card").symlink_to(card)
    (fixture / "deploy-manifest.tsv").symlink_to(card / "deploy-manifest.tsv")
    (work / "selection").symlink_to(providers)
    (work / "early").symlink_to(source / "early")
    (work / "linux").symlink_to(source / "linux")
    root = work / "console-packs"
    root.mkdir()
    (root / "SYSTEM").symlink_to(providers / offline.SYSTEM)
    (root / "STORAGE").symlink_to(storage)
    route = (source / "console-packs/lab/route.sh").read_bytes()
    if (card / "bird/run-content.sh").read_bytes().count(route) != 1:
        raise ValueError("installed runner differs from source selection")
    (work / "route.sh").write_bytes(route)
    # The guest appends its hardware substitutions after the signed archives.
    archive = (card / "bird-initramfs.cpio.gz").read_bytes()
    base = (source / "early/base.cpio.gz").read_bytes()
    prefix = base + bytes(-len(base) % 512)
    if not archive.startswith(prefix):
        raise ValueError("unexpected early archive")
    overlay = work / "overlay/card"
    overlay.mkdir(parents=True)
    (overlay / "bird-initramfs.cpio.gz").write_bytes(archive[len(prefix):])
    subprocess.run([sys.executable, "-B", Path(__file__).with_name("check-system.py"),
                    work, "--handoff", "--packs"], check=True)


def rehearse(source, tmp):
    runpy.run_path(str(Path(__file__).with_name("check-boot.py")))["validate"](source)
    lab = laboratory(source)
    flash, data, bundle = (tmp / n for n in ("flash", "data", "bundle"))
    old, runtime = lab.paths(flash, data, FULL)
    specialize(source, tmp / "first", FULL, old, runtime)
    specialize(source, tmp / "second", SPLIT, bundle / "boot", bundle / "runtime")
    shutil.copytree(old / "extlinux", flash / "extlinux")
    (data / "Bird/layout").write_text(lab.CONTRACT["layout"] + "\n")
    shutil.copyfile(source / "console-full/STORAGE", data / layout.STORAGE)
    sentinel = data / "Bird/state/save-profile"
    sentinel.parent.mkdir()
    sentinel.write_bytes(b"preserve me\n")
    key, pub = tmp / "key", tmp / "pub"
    subprocess.run(["openssl", "genrsa", "-out", key, "2048"], check=True, stderr=subprocess.PIPE)
    subprocess.run(["openssl", "rsa", "-in", key, "-pubout", "-out", pub], check=True, stderr=subprocess.PIPE)
    lab.sign(flash, data, bundle, key)
    lab.verify(bundle, pub)
    # Force a signed-content mismatch before staging anything.
    choice = bundle / "runtime/components.json"
    plan = choice.read_bytes()
    choice.write_bytes(plan + b" ")
    try:
        lab.install(flash, data, bundle, pub)
    except ValueError as exc:
        if "altered bundle" not in str(exc):
            raise
    else:
        raise ValueError("changed provider selection accepted")
    choice.write_bytes(plan)
    try:
        offline.signed_transition(bundle, pub)
    except ValueError as exc:
        if "incompatible update" not in str(exc):
            raise
    else:
        raise ValueError("laboratory signature crossed the reference boundary")
    args = flash, data, bundle, pub

    class Stop(Exception):
        pass

    for label in ("file", "runtime", "boot", "verified", "activated"):
        def stop(step):
            if step == label:
                raise Stop
        try:
            lab.install(*args, checkpoint=stop)
        except Stop:
            expected = SPLIT if label == "activated" else FULL
            if lab.current(flash, data)["release"] != expected:
                raise ValueError("unexpected active selector")
        else:
            raise ValueError(f"missing interruption point {label}")

    lab.revert(*args)
    lab.install(*args)
    target, providers = lab.paths(flash, data, SPLIT)
    (providers / "packs/mpv.birdpack").write_bytes(b"damaged")
    lab.restore(*args, SPLIT)
    (flash / lab.SELECTOR).unlink()
    lab.repair(*args, SPLIT)
    boot_target(source, tmp / "guest", target, providers, data / layout.STORAGE)
    lab.install(*args, accept=True)
    if (old.exists() or runtime.exists() or lab.current(flash, data)["options"] != ["music", "sys-gb"]
            or sentinel.read_bytes() != b"preserve me\n" or digest(data / layout.STORAGE) != SEED):
        raise ValueError("acceptance or preservation failure")
    print("PASS signed source transition, five restart points, revert, pack restore, selector repair and retirement")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        rehearse(Path(sys.argv[1]), Path(work))
