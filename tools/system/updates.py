"""Rehearse a source-only transition on temporary layout A directories."""
import argparse
import importlib.util
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

from card import INPUT_PATHS, INTEGRATION, dev, digest

sys.path.insert(0, str(INTEGRATION / "provision"))
import layout
import offline
import payload
import device_model

device_model.adopt(offline, os.environ.get("BIRD_DEVICE"))

without_middle = runpy.run_path(str(payload.ROOT / "tools/kernel-split/middle.py"))["without"]

FULL = "v6.23-fullsource"
SPLIT = "v6.23-source"
NATIVE = "v6.23-native"
KERNEL = "d2f7b709ffefe69df998a83dbdfb2ebf0b274598b4c36f8b28fcca90e44f6931"
SEED = "5abb9fca7fde0d7f95219822f2a2112784fcb9c260714872d3d49e7b7afe5980"


def _isolated(name):
    spec = importlib.util.spec_from_file_location("source_" + name, INTEGRATION / "provision" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def laboratory_delivery(lab):
    """Use one private policy through delivery and activation. No global rebinding."""
    transport = _isolated("delivery")
    transport.u = lab
    return transport


def laboratory(source, target, *, plan=None):
    # Keep this local trust domain separate, including the signed contract.
    # No release tool or installed verifier accepts these lab pairings.
    lab = _isolated("offline")
    lab.INPUT_SETS = (frozenset(INPUT_PATHS),)
    lab.CONTRACT["schema"] = "bird-source-rehearsal-v1"
    if plan is not None:
        if target != NATIVE:
            raise ValueError("a measured image needs the native source rehearsal")
        import admission
        # Recreate the private runner from this trusted checkout, not from
        # the card, staged release or chooser. Bind it before any OS signing.
        with tempfile.TemporaryDirectory() as work:
            runner = Path(work) / "run-content.sh"
            shutil.copyfile(INTEGRATION / "stock-root/run-content.sh", runner)
            bind_native(runner)
            candidate = admission.bind(lab, source / "console-native", NATIVE, plan, offline.record(runner))
    else:
        candidate = digest(source / ("console-packs" if target == SPLIT else "console-native") / "SYSTEM")
    if target == SPLIT:
        lab.SPLIT_SHA = candidate
    lab.FULL_SHA = digest(source / "console-full/SYSTEM")
    if candidate == lab.FULL_SHA:
        raise ValueError("expected two separate source builds")
    lab.PAIRINGS = {(KERNEL, lab.HDMI_OFF, root) for root in (candidate, lab.FULL_SHA)}
    return lab


def bind_native(runner):
    # Use the already resolved emulator and the existing ownership checks.
    # Fail before taking the display. Recheck mutable reader paths at launch.
    script = runner.read_text()
    start = script.index('if [ -x "$KOREADER_NATIVE/luajit" ]')
    end = script.index('; then', start)
    guard = script[start + 3:end]
    fallback = script.index("prepare_portmaster_python_cache", end)
    stop = script.index('return "$KOREADER_RUN_STATUS"', fallback) + len('return "$KOREADER_RUN_STATUS"')
    payload.change(runner, script[fallback:stop], "return 1")
    payload.change(runner, script[start:end], "if bird_reader_available")
    policy = '''bird_reader_available() {
    ''' + guard + '''
}
bird_prepare_provider() {
    case "$SESSION_MODE:${KIND:-}:$BIRD_EMULATOR" in
        content:7:*) bird_reader_available ;;
        content:6:*) return 0 ;;
        content:[1245]:retroarch|content:[1245]:ppsspp|content:[1245]:OpenBOR) return 0 ;;
        *) return 1 ;;
    esac
}
'''
    payload.change(runner, 'run_selected() {', policy + 'run_selected() {')
    payload.change(runner, "&& start_display_and_services; then",
                   "&& bird_prepare_provider && start_display_and_services; then")
    subprocess.run(["bash", "-n", runner], check=True)


def early_base(source):
    """The early base as it lies in front of a card's archive, with its padding, or b"" and that base
    where the kernel's late part brings it (kernel.sh, archive_in_two)."""
    base, said = (source / "early/base.cpio.gz").read_bytes(), source / "linux/names/second-archive"
    if not said.exists():
        return base + bytes(-len(base) % 512), None
    if said.read_text().strip() != digest(source / "early/base.cpio.gz"):
        raise ValueError("the kernel's late part brings another early base")
    return b"", base


def specialize(source, scratch, release, boot, runtime, *, image=None, selection=None, rescue_key=None,
               apps_key=None, release_build=False, pack=False, along=None):
    original = source / "fixture/card"
    dev["verify_release"](original, "source-test", False)
    scratch.mkdir()
    shutil.copytree(original, boot)
    overlay = scratch / "overlay"
    shutil.copytree(source / "overlay/build/early-initramfs/payload", overlay, symlinks=True)
    payload.change(overlay / "bird-release-loader.sh", "BIRD_LOADER_RELEASE=source-test\n",
                   f"BIRD_LOADER_RELEASE={release}\n")
    # Every start file names the release, also the one for the faster card.
    for start in (offline.SELECTOR, *offline.FASTER.values()):
        if start == offline.SELECTOR or (boot / start).exists():
            payload.change(boot / start, "source-test", release, 4)
    payload.change(boot / "bird/supervisor.sh", "RELEASE_ID=source-test\n", f"RELEASE_ID={release}\n")
    rows = [s.split("\t") for s in (boot / "deploy-manifest.tsv").read_text().splitlines()]
    rows[1] = ["release", release]
    root = source / (image or "console-full")
    if release == SPLIT:
        root, selection = source / "console-packs", source / "console-packs/lab/selection"
    if selection is not None:
        shutil.copytree(selection, runtime)
        payload.bind_routes(boot, runtime, release, native_rows=rows)
    else:
        runtime.mkdir(parents=True)
        if release == NATIVE:
            root = source / "console-native"
            bind_native(boot / "bird/run-content.sh")
    system = runtime / offline.SYSTEM
    shutil.copyfile(root / "SYSTEM", system)
    row, = [r for r in rows if r[:2] == ["input", offline.SYSTEM]]
    row[3:] = [str(system.stat().st_size), digest(system), f"source-test/{root.name}/SYSTEM"]
    late, middle = source / "linux/names/late-code", source / "linux/names/middle"
    base, second = early_base(source)
    payload.finalize_layout(scratch, boot, rows, layout.geometry("A", 32 * 1024 * layout.MIB),
                            (original / "bird-initramfs.cpio.gz").stat().st_size,
                            base=base, rescue_key=rescue_key, apps_key=apps_key,
                            release_build=release_build, pack=pack, along=along, late=late if late.exists() else None, second=second,
                            middle=middle if middle.exists() else None)
    dev["verify_release"](boot, release, False)


def boot_target(source, work, card, providers, storage, release):
    """Use only the installed release, with the matched kernel and disposable disks."""
    fixture = work / "fixture"
    fixture.mkdir(parents=True)
    (fixture / "card").symlink_to(card)
    (fixture / "deploy-manifest.tsv").symlink_to(card / "deploy-manifest.tsv")
    (work / "early").symlink_to(source / "early")
    (work / "linux").symlink_to(source / "linux")
    root = work / ("console-packs" if release == SPLIT else "console-native")
    root.mkdir()
    (root / "SYSTEM").symlink_to(providers / offline.SYSTEM)
    (root / "STORAGE").symlink_to(storage)
    if release == SPLIT:
        (work / "selection").symlink_to(providers)
        route = (source / "console-packs/lab/route.sh").read_bytes()
        if (card / "bird/run-content.sh").read_bytes().count(route) != 1:
            raise ValueError("installed runner differs from source selection")
        (work / "route.sh").write_bytes(route)
    else:
        expected = work / "runner"
        shutil.copyfile(source / "fixture/card/bird/run-content.sh", expected)
        bind_native(expected)
        if digest(card / "bird/run-content.sh") != digest(expected):
            raise ValueError("native routing mismatch")
    # The guest appends its hardware substitutions after the signed archives.
    archive, _ = offline.apart((card / "bird-initramfs.cpio.gz").read_bytes())  # The guest's kernel is whole.
    archive = without_middle(archive)
    prefix, _ = early_base(source)
    if not archive.startswith(prefix):
        raise ValueError("unexpected early archive")
    overlay = work / "overlay/card"
    overlay.mkdir(parents=True)
    (overlay / "bird-initramfs.cpio.gz").write_bytes(archive[len(prefix):])
    shutil.copyfile(source / "bird-init-check", work / "bird-init-check")
    subprocess.run([sys.executable, "-B", Path(__file__).with_name("check-system.py"),
                    work, "--handoff", "--packs" if release == SPLIT else "--native"], check=True)


def start_release(source, work, card, runtime, *, storage=None):
    """Start a finished release in the guest: its own early archive, hooks and
    SYSTEM, with STORAGE where a card has it. The other start checks run before
    finalize_layout and cannot see a fault it leaves in these files."""
    release = offline.selected(card / offline.SELECTOR)
    fixture = work / "fixture"
    fixture.mkdir(parents=True)
    (fixture / "card").symlink_to(card.resolve())
    (fixture / "deploy-manifest.tsv").symlink_to((card / "deploy-manifest.tsv").resolve())
    for name in ("early", "linux", "bird-init-check"):
        (work / name).symlink_to((source / name).resolve())
    root = work / "console-multilib"
    root.mkdir()
    (root / "SYSTEM").symlink_to((runtime / offline.SYSTEM).resolve())
    (root / "STORAGE").symlink_to((storage or source / "console-multilib/STORAGE").resolve())
    archive, _ = offline.apart((card / "bird-initramfs.cpio.gz").read_bytes())  # The guest's kernel is whole.
    archive = without_middle(archive)
    prefix, _ = early_base(source)
    if not archive.startswith(prefix):
        raise ValueError("unexpected early archive")
    overlay = work / "overlay/card"
    overlay.mkdir(parents=True)
    (overlay / "bird-initramfs.cpio.gz").write_bytes(archive[len(prefix):])
    # A card with files of its owner's, then the usual one without.
    for card_kind in ([], ["--clean"]):
        subprocess.run([sys.executable, "-B", Path(__file__).with_name("check-system.py"),
                        work, "--handoff", "--multilib", "--release", release, *card_kind], check=True)


def native_boot(source, tmp, *, request=None):
    """Exercise the layout and PID 1 without even constructing full providers."""
    runpy.run_path(str(Path(__file__).with_name("check-boot.py")))["validate"](source)
    measured = None
    if request is not None:
        import admission
        import selection
        measured = admission.measure(source / "console-native", selection.read(request))
    boot, runtime = tmp / "boot", tmp / "runtime"
    seed = source / "console-native/STORAGE"
    if digest(seed) != SEED:
        raise ValueError("native storage seed changed")
    specialize(source, tmp / "layout", NATIVE, boot, runtime)
    if measured is not None and offline.record(runtime / offline.SYSTEM) != measured["system"]:
        raise ValueError("native boot SYSTEM differs from measured selection")
    boot_target(source, tmp / "guest", boot, runtime, seed, NATIVE)
    print("PASS standalone native layout and service handoff")


def rehearse(source, tmp, release, *, request=None):
    import selection
    wanted = selection.read(request) if request is not None else None
    runpy.run_path(str(Path(__file__).with_name("check-boot.py")))["validate"](source)
    lab = laboratory(source, release, plan=wanted)
    flash, data, bundle = (tmp / n for n in ("flash", "data", "bundle"))
    old, runtime = lab.paths(flash, data, FULL)
    specialize(source, tmp / "first", FULL, old, runtime)
    specialize(source, tmp / "second", release, bundle / "boot", bundle / "runtime")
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
    # Carry the independent chooser request through actual ZIP assembly,
    # verified extraction and activation. Never derive it from the received ZIP.
    options = ["music", "sys-gb"] if release == SPLIT else []
    if release == SPLIT:
        wanted = dict(schema=selection.SCHEMA, profile="packs", options=options, languages="all")
        request = tmp / "bird-selection.json"
        request.write_bytes(lab.encode(wanted))
    transport = laboratory_delivery(lab)
    with tempfile.TemporaryDirectory(dir=tmp) as assets:
        asset = transport.pack(bundle, pub, Path(assets), selection=request)
        bundle = tmp / "received"
        with asset.open("rb") as stream:
            transport.unpack(stream, pub, lab.current(flash, data), bundle, {}, plan=wanted)
    # This local round trip verifies the OS signature. Remote and removable
    # delivery additionally authenticate the ZIP itself with TUF.
    # Force a signed-content mismatch before staging anything.
    choice = bundle / ("runtime/components.json" if release == SPLIT else "boot/bird/run-content.sh")
    plan = choice.read_bytes()
    choice.write_bytes(plan + b" ")
    if release == NATIVE:
        # Test the local deploy manifest on our own deliberately damaged
        # build. The download verifier must reject unsigned bytes earlier.
        try:
            lab.validate(bundle / "boot", bundle / "runtime")
        except ValueError as exc:
            if str(exc) != "payload inventory mismatch":
                raise
        else:
            raise ValueError("damaged runner accepted")
        try:
            lab.verify(bundle, pub)
        except ValueError as exc:
            if str(exc) != "altered bundle":
                raise
        else:
            raise ValueError("changed runner matched signature")
        # Even a consistent local file inventory cannot authorize a change
        # to the signed provider policy.
        manifest = bundle / "boot/deploy-manifest.tsv"
        original = manifest.read_bytes()
        rows = [line.split("\t") for line in original.decode().splitlines()]
        row, = [r for r in rows if r[:2] == ["file", "bird/run-content.sh"]]
        row[3:] = [str(choice.stat().st_size), digest(choice)]
        manifest.write_text("".join("\t".join(r) + "\n" for r in rows))
        marker = bundle / "boot/.complete"
        before = marker.read_bytes()
        marker.write_text(digest(manifest) + "\n")
    try:
        lab.install(flash, data, bundle, pub)
    except ValueError as exc:
        if "altered bundle" not in str(exc):
            raise
    else:
        raise ValueError("changed provider selection accepted")
    choice.write_bytes(plan)
    if release == NATIVE:
        manifest.write_bytes(original)
        marker.write_bytes(before)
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
            lab.install(*args, plan=wanted, checkpoint=stop)
        except Stop:
            expected = release if label == "activated" else FULL
            if lab.current(flash, data)["release"] != expected:
                raise ValueError("unexpected active selector")
        else:
            raise ValueError(f"missing interruption point {label}")

    lab.revert(*args)
    lab.install(*args, plan=wanted)
    target, providers = lab.paths(flash, data, release)
    (providers / ("packs/mpv.birdpack" if release == SPLIT else offline.SYSTEM)).write_bytes(b"damaged")
    lab.restore(*args, release)
    (flash / lab.SELECTOR).unlink()
    lab.repair(*args, release)
    boot_target(source, tmp / "guest", target, providers, data / layout.STORAGE, release)
    lab.install(*args, accept=True)
    if (old.exists() or runtime.exists() or lab.current(flash, data)["options"] != options
            or sentinel.read_bytes() != b"preserve me\n" or digest(data / layout.STORAGE) != SEED):
        raise ValueError("acceptance or preservation failure")
    if release == NATIVE:
        back = tmp / "restore-full"
        specialize(source, tmp / "third", FULL, back / "boot", back / "runtime")
        lab.sign(flash, data, back, key)
        lab.install(flash, data, back, pub)
        if (lab.current(flash, data)["release"] != FULL
                or digest(old / "bird/run-content.sh") != digest(source / "fixture/card/bird/run-content.sh")
                or digest(runtime / offline.SYSTEM) != lab.FULL_SHA
                or sentinel.read_bytes() != b"preserve me\n" or digest(data / layout.STORAGE) != SEED):
            raise ValueError("failed to restore full providers")
        print("PASS signed reinstallation of full providers")
    print("PASS signed source transition, five restart points, revert, restore, selector repair and retirement")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--native", action="store_true")
    modes.add_argument("--native-boot", action="store_true")
    parser.add_argument("--selection", type=Path, help="independent plan for native image readback")
    args = parser.parse_args()
    if args.selection is not None and not (args.native or args.native_boot):
        parser.error("--selection requires --native or --native-boot")
    with tempfile.TemporaryDirectory() as work:
        if args.native_boot:
            native_boot(args.source, Path(work), request=args.selection)
        else:
            rehearse(args.source, Path(work), NATIVE if args.native else SPLIT, request=args.selection)
