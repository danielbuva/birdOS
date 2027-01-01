"""Derive disposable, catalog-free payloads from a verified local build."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import components
from layout import STORAGE

ROOT = Path(__file__).resolve().parents[3]
ROCK = ROOT / "kernel/rocknix"
RUNEMU_SHA = "9d654a46b310045788808700597e9c00d99ca5730ed0ca95e426e02c33fc30f5"
sys.path.insert(0, str(ROCK))
from storage_seed import digest, ENV, TREE

# 1 opens the data partition beside the whole release check (two_lines.py). Has run on no handheld.
TWO_LINES = 0
# 1 lets one program do the ordinary way from the menu to PID 1 (early-onward.c).
# Needs early_onward in early.sh and the ordinary script for the way back.
ONWARD = 0
# 1 lets a signed build have bird/ as one file (packed.py, docs/BIRD_PACK.md). Has run on no handheld.
PACK_BIRD = 1


def run(*cmd, **kwargs):
    subprocess.run(cmd, check=True, **kwargs)


def change(file, old, new, count=1):
    text = file.read_text()
    if text.count(old) != count:
        raise ValueError(f"unexpected hook in {file.name}: {old}")
    file.write_text(text.replace(old, new))


def recovery_only(overlay):
    """Keep USB export and FAT checks, omit the unsigned developer writer."""
    mode = (overlay/"bird-card-mode.sh").read_text()
    if ('[ -x "$UPDATE" ] || return 0' not in mode or
            'return_duplicates || finish ejected reboot' not in mode or
            not (overlay/"opt/bird/bird-fat-check").is_file()):
        raise ValueError("unexpected card recovery path")
    for name in ("bird-card-update.sh", "bird-card-apply.sh"):
        (overlay/name).unlink()


def profile_wrapper(card, rows, source=TREE/"usr/bin/runemu.sh"):
    """Keep full-wrapper settings while sharing the direct path's save policy."""
    if source.is_symlink() or digest(source) != RUNEMU_SHA:
        raise ValueError("unexpected ROCKNIX wrapper")
    runner = card/"bird/run-content.sh"
    policy, = re.findall(r"^retroarch_save_profile\(\) \{\n.*?^\}", runner.read_text(), re.M | re.S)
    name = "bird/runemu-profile.sh"
    wrapper = card/name
    if wrapper.exists():
        raise ValueError("duplicate profile wrapper")
    shutil.copyfile(source, wrapper)
    wrapper.chmod(0o755)
    # The local bash 3 syntax checker predates the combined append operator.
    change(wrapper, '&>>${OUTPUT_LOG}', '>>"$OUTPUT_LOG" 2>&1', 2)
    # The vendor wrapper discards adjacent NVRAM on one platform.
    change(wrapper, "rm ${ROMNAME}.nvmem*", ": # retain existing NVRAM")
    change(wrapper, '-L /tmp/cores/${CORE}_libretro.so',
           '-L "${BIRD_PROVIDER_DIR:-/tmp/cores}/${CORE}_libretro.so"')
    change(wrapper, '>${SET_SETTINGS_TMP})', '>${SET_SETTINGS_TMP}) || exit 1')
    marker = "    ### Enable RetroArch Network Control"
    change(wrapper, marker, policy + """
    RAD_DATA=/storage/bird-data
    RAD_ROM=$ROMNAME
    RAD_CORE=$CORE
    RAD_SOURCE=$RETROARCH_APPEND_CONFIG
    RAD_APPEND=$RETROARCH_APPEND_CONFIG.bird
    retroarch_save_profile && mv -f "$RAD_APPEND" "$RAD_SOURCE" || exit 1

""" + marker)
    change(runner, '[ "$RESULT" -ne 64 ] || exec /usr/bin/runemu.sh', '''[ "$RESULT" -eq 64 ] || exit "$RESULT"
    if [ -f "$RAD_ROOT/storage/bird-data/Bird/state/save-profile" ]; then
        exec /bin/bash "$RAD_ROOT/flash/bird/runemu-profile.sh" "$4" "-P$2" "--core=$3" --emulator=retroarch --controllers=""
    fi
    exec /usr/bin/runemu.sh''')
    for path in (runner, wrapper):
        run("bash", "-n", path)
    rows.append(["file", name, "755", str(wrapper.stat().st_size), digest(wrapper)])


def pack_overlay(overlay, archive):
    # Rebuilding the launcher and removing the development scripts changed
    # c_mtime on every card, splitting otherwise identical signed bases.
    epoch = 1767225600  # 2026-01-01 UTC, as in the early initramfs builder.
    names = ["."] + sorted("./"+str(p.relative_to(overlay)) for p in overlay.rglob("*"))
    for name in names:
        os.utime(overlay/name, (epoch, epoch), follow_symlinks=False)
    with archive.open("wb") as out:
        run("cpio", "-o", "--format", "newc", "--owner", "0:0", cwd=overlay,
            input=("\n".join(names)+"\n").encode(), stdout=out)
    run(sys.executable, ROOT/"firmware/normalize-newc.py", archive)


def stage_source_loader(source, expected_sha, target, bird_start):
    """Stage an explicitly selected, hash-identified standalone loader file."""
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
        raise ValueError("expected a full lowercase loader SHA-256")
    if source.is_symlink() or not source.is_file():
        raise ValueError(f"no loader file at {source}. The repository has none, so it can't make a "
                         "complete card by itself: see docs/BUILDING.md")
    if not 0 < source.stat().st_size <= (bird_start - 16)*512:
        raise ValueError("loader does not fit before BIRD")
    if digest(source) != expected_sha:
        raise ValueError("source loader SHA-256 differs")
    with source.open("rb") as src, target.open("xb") as out:
        shutil.copyfileobj(src, out)
    if digest(target) != expected_sha:
        target.unlink()
        raise ValueError("staged loader SHA-256 differs")


def prepare(build, system, seed, work, parts, *, alternate=False, providers=None,
            fresh_loader=None, rescue_key=None):
    if alternate and "inactive" not in parts:
        raise ValueError("only layout C has a second SYSTEM slot")
    rows = [line.split("\t") for line in (build/"deploy-manifest.tsv").read_text().splitlines()]
    release, = [r[1] for r in rows if r[0] == "release"]
    if not components.valid_release(release):
        raise ValueError("expected local versioned release")
    inputs = {"ROCKNIX-SYSTEM": system, "ROCKNIX-STORAGE": seed}
    files = {}
    for row in rows:
        if row[0] == "file":
            path = build/"card"/row[1]
            if ".." in Path(row[1]).parts or Path(row[1]).is_absolute() or row[1] in files:
                raise ValueError("invalid inventory")
            files[row[1]] = path
        elif row[0] == "input" and row[1] in inputs:
            path = inputs.pop(row[1])
        else:
            continue
        if path.is_symlink() or path.stat().st_size != int(row[3]) or digest(path) != row[4]:
            raise ValueError(f"manifest mismatch {row[1]}")
    if inputs or digest(seed) != "9f42705173771952f13a839e491497c8df9c5d3a26d61eadea0504df0726acde":
        raise ValueError("clean storage and SYSTEM inputs required")
    boot = work/"boot"
    card = boot/"bird-releases"/release
    for name, src in files.items():
        (card/name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, card/name)
    if "ROOTFS" not in parts:
        profile_wrapper(card, rows)
    if providers is not None:
        if "SYSTEM" in parts or "ROOTFS" in parts:
            raise ValueError("provider trial requires layout A")
        from offline import SYSTEM
        split = providers/"SYSTEM"
        if split.is_symlink() or digest(split) != components.SPLIT_SHA:
            raise ValueError("unverified split SYSTEM")
        selection = providers/"selection"
        bind_routes(card, selection, release)
        for row in rows:
            if row[:2] == ["input", SYSTEM]:
                row[3:] = [str(split.stat().st_size), components.SPLIT_SHA,
                           "bird-source-trim1:split-core-mpv-v1"]
    overlay = work/"overlay"
    overlay.mkdir()
    gz = card/"bird-initramfs.cpio.gz"
    run("cpio", "-idm", cwd=overlay, input=subprocess.check_output(["gzip", "-dc", gz]))
    finalize_layout(work, card, rows, parts, gz.stat().st_size, alternate=alternate, rescue_key=rescue_key)
    (boot/"bird").mkdir()
    for name in ("mount-storage.sh", "SYSTEM"):
        (boot/name).touch()
    shutil.copytree(card/"extlinux", boot/"extlinux")
    loader = work/"uboot.bin"
    if fresh_loader is None:
        from offline import LOADER
        fresh_loader = ROOT/"kernel/work/loader/loader.bin", LOADER
    path, expected_sha = fresh_loader
    stage_source_loader(path, expected_sha, loader, parts["BIRD"].start)
    return release


def bind_routes(card, selection, release, *, native_rows=None):
    from offline import inventory
    items = inventory(selection)
    plan = json.loads((selection/"components.json").read_bytes())
    options, packs = components.resolve(plan["options"])
    if (plan != dict(schema=1, release=release, options=options, packs=packs)
            or set(items) != {"components.json", *(f"packs/{p}.birdpack" for p in packs)}):
        raise ValueError("incorrect provider selection")
    hashes = {p:items[f"packs/{p}.birdpack"][1] for p in packs}
    route = components.render(release, options, hashes)
    if native_rows is not None:
        facts = {}
        for pack in packs:
            if not pack.startswith("core-"):
                continue
            header, leaves = components.read_core_pack(selection/"packs"/(pack+".birdpack"), pack)
            expected = ["birdpack\t1", "id\t"+pack, "release\t"+release]
            if (header[:3] != expected or sorted(header[3:]) !=
                    sorted(f"{path}\t{size}\t{sha}" for path, (size, sha) in leaves.items())):
                raise ValueError("native route pack header differs from verified leaves")
            facts[pack] = {path: sha for path, (_, sha) in leaves.items()}
        name = "bird/core-routes.tsv"
        with (card/name).open("x", encoding="ascii", newline="") as out:
            out.write(components.render_native(release, options, hashes, facts))
        # finalize_layout fills the exact byte count and hash alongside the runner.
        native_rows.append(["file", name, "644", "", ""])
    runner = card/"bird/run-content.sh"
    change(runner, "run_selected() {", route+"\nrun_selected() {")
    change(runner, "&& start_display_and_services; then",
           "&& bird_prepare_provider && start_display_and_services; then")
    run("bash", "-n", runner)


def trust_updates(public, card, rows):
    """The keys Tools > Update accepts, the same ones the rescue tool does."""
    from offline import public_keys
    public_keys(public)  # Refuses anything else in the file.
    name = "update/trust.pubs"
    (card/"update").mkdir(exist_ok=True)
    shutil.copyfile(public, card/name)
    rows.append(["file", name, "644", str((card/name).stat().st_size), digest(card/name)])


def trust_apps(public, card, rows):
    """The keys the app store accepts, never those of a build (docs/APPS.md)."""
    from offline import public_keys
    if set(public_keys(card/"update/trust.pubs")) & set(public_keys(public)):
        raise ValueError("apps need keys of their own")
    name = "update/apps.pubs"
    shutil.copyfile(public, card/name)
    rows.append(["file", name, "644", str((card/name).stat().st_size), digest(card/name)])


# Where a release build looks for a newer one, once a person asks it to
# (docs/ONE_BUILD_UPDATE.md#over-wi-fi). pages.yml puts the file there.
NEWEST = "https://danielbuva.github.io/birdOS/update/newest"


def look_online(card, rows):
    """A development build has no such file, so its Updates page never asks."""
    name = "update/newest"
    (card/name).write_text(NEWEST+"\n")
    rows.append(["file", name, "644", str((card/name).stat().st_size), digest(card/name)])


def come_along(folder, card, rows):
    """The looks and languages made with the build. Only their
    list is on BIRD: an update takes the ones a card has (handheld.to_bring)."""
    import handheld
    target = card/handheld.ALONG_LIST
    target.write_bytes(handheld.list_along(folder))
    target.chmod(0o644)
    rows.append(["file", handheld.ALONG_LIST, "644", str(target.stat().st_size), digest(target)])


def finalize_layout(work, card, rows, parts, limit, *, alternate=False, base=b"", rescue_key=None, apps_key=None,
                    release_build=False, pack=False, along=None, late=None, second=None, middle=None):
    """Specialize both launchers and the verified hooks. Never touch a loader.

    rescue_key is a PEM file of the public keys (release and offline spare) a
    layout A release trusts for repairs. release_build is for people: it only
    changes what a setting is until someone chooses (Auto sleep), and lets
    Updates look online. pack makes bird/ one file as the last step. late is the
    file with the kernel's late part, where the build has one (offline.apart).
    middle is the file with what goes in front of all archives for such a kernel (tools/kernel-split/middle.py).
    second is the base where that late part brings it, so it isn't written here
    (docs/KERNEL_SPLIT.md#the-archive-in-two)."""
    overlay = work/"overlay"
    init_script = overlay/"bird-init-shell" if (overlay/"bird-init-shell").is_file() else overlay/"init"
    hook, mount = card/"post-flash.sh", card/"mount-storage.sh"
    device = "/dev/mmcblk0p" + str(parts["DATA"].index)
    contract = card/"bird/bird-device-contract.tsv"
    change(hook, "/dev/mmcblk0p6", device, 2)
    if "ROOTFS" not in parts:
        recovery_only(overlay)
        if rescue_key is not None:
            import rescue
            rescue.install(rescue_key, work/"rescue", card, overlay, rows)
            trust_updates(rescue_key, card, rows)
            if apps_key is not None:
                trust_apps(apps_key, card, rows)
            if release_build:
                look_online(card, rows)
            if along is not None:
                come_along(along, card, rows)
    elif rescue_key is not None:
        raise ValueError("the rescue tool supports layout A only")
    change(contract, "/dev/mmcblk0p6", device)
    if "SYSTEM" in parts:
        target = "/dev/mmcblk0p" + str(parts["STORAGE"].index)
        change(contract, "/dev/mmcblk0p5", target)
        slot = parts["inactive" if alternate else "SYSTEM"].index
        change(hook, "SYSTEM_SOURCE=$BIRD_DATA_MOUNT/$BIRD_SYSTEM_REL",
               f"SYSTEM_SOURCE=/dev/mmcblk0p{slot}")
        change(hook, "STORAGE_SOURCE=$BIRD_DATA_MOUNT/$BIRD_STORAGE_REL", "STORAGE_SOURCE=" + target)
        for name in ("SYSTEM", "STORAGE"):
            change(hook, f'[ -f "${name}_SOURCE" ]', f'[ -b "${name}_SOURCE" ]')
        change(mount, "/birddata/MUOS/runtime/ROCKNIX-STORAGE", target)
        change(mount, '"loop,rw,noatime"', '"rw,noatime"')
        # The bind target now names a block device, so skip loop setup.
        change(init_script, '"ro,loop" squashfs', '"ro" squashfs')
    elif "ROOTFS" not in parts:
        change(contract, "/dev/mmcblk0p5", "/birddata/" + STORAGE)
        change(hook, "MUOS/runtime/ROCKNIX-STORAGE", STORAGE, 2)
        change(mount, "MUOS/runtime/ROCKNIX-STORAGE", STORAGE)
    if TWO_LINES and "SYSTEM" not in parts and "ROOTFS" not in parts:
        import two_lines
        two_lines.apply(hook, mount)
    if second is not None:
        import runpy
        tool = runpy.run_path(str(ROOT/"tools/kernel-split/second.py"))
        plain = tool["plain"](second)
    if ONWARD and "SYSTEM" not in parts and "ROOTFS" not in parts:
        import onward
        if TWO_LINES:
            raise ValueError("keep the ordinary storage mount order for the fallback script")
        if second is None or init_script.name != "bird-init-shell":
            raise ValueError("bird-onward needs the native /init, its shell and a second archive")
        onward.check_second(tool["names"](plain))
        run("sh", ROCK/"build-bird-local-binary.sh", "--build", "bird-early-init-onward",
            "--object", work/"onward-init.o", "--output", overlay/"init", env=ENV)
        release, = [r[1] for r in rows if r[0] == "release"]
        (overlay/onward.NAME).write_text(onward.facts(release, onward.layout(hook.read_bytes(), mount.read_bytes())))
    private = work/"launcher"
    private.mkdir()
    # A slot theme build (BIRD_CART_THEME) compiles slot-launcher.c instead.
    for name in ("bird-launcher.c", "slot-launcher.c", "theme.generated.h", "bird-menu-dim.h", "bird-dpad-mode.h",
                 "bird-battery-policy.h", "bird-charger-start.h", "bird-battery-empty.h", "bird-layout.h", "bird-key.h", "menu.generated.h", "bird-menu-tree.h",
                 "bird-pictures.h", "bird-search.h",
                 "bird-choices.h", "emulators.generated.h",
                 "bird-person.h", "bird-menu-extras.h", "bird-ahead.h",
                 "bird-straight.h", "bird-straight-word.h",
                 "bird-collections.h", "bird-home.h", "bird-move.h", "bird-closing.h", "bird-toast.h", "bird-home-style.h", "bird-welcome-first.h", "bird-return-row.h", "bird-page.h", "bird-shelf.h", "bird-covers.h", "bird-look.h", "bird-look-theme.h", "bird-quick.h", "bird-quick-edit.h", "bird-quick-style.h", "bird-marks.h", "bird-link-rows.h", "bird-mark-icons.generated.h", "bird-details.h", "bird-played.h",
                 "bird-goodbye.h", "goodbye-quail.generated.h",
                 "bird-label.h", "bird-words.h", "bird-level.h", "bird-level-draw.h"):
        shutil.copyfile(ROOT/"launcher"/name, private/name)
    shutil.copyfile(ROOT/"apps/scraper/bird-art.h", private/"bird-art.h")
    if release_build:
        change(private/"bird-launcher.c", "#define BIRD_RELEASE_BUILD 0", "#define BIRD_RELEASE_BUILD 1")
    run(sys.executable, ROOT/"generate-device-contract.py", contract, private/"bird-device-contract.h")
    empty = work/"empty"
    empty.mkdir()
    header = private/"catalog.generated.h"
    run(sys.executable, ROOT/"generate-launcher-catalog.py", "--allow-empty",
        "--media-root", empty, "--output", header, empty)
    for variant, output in (("early", overlay/"opt/bird/bird-launcher"), ("final", card/"bird/bird-launcher")):
        run("sh", ROCK/"build-bird-local-binary.sh", "--build", variant+"-launcher",
            "--object", work/(variant+".o"), "--output", output,
            env=dict(ENV, BIRD_LOCAL_LAUNCHER_DIR=str(private)))
    if release_build:
        run("sh", ROCK/"build-bird-local-binary.sh", "--build", "bird-powerstate",
            "--object", work/"powerstate.o", "--output", card/"bird/bird-powerstate",
            env=dict(ENV, BIRD_RELEASE_BUILD="1"))
    for path in (hook, mount, init_script, overlay/"bird-card-mode.sh"):
        run("bash", "-n", path)
    archive = work/"overlay.cpio"
    pack_overlay(overlay, archive)
    if second is not None:
        tool["fit"](archive.read_bytes(), plain)
    gz = card/"bird-initramfs.cpio.gz"
    with gz.open("wb", buffering=0) as out:
        if base:
            out.write(base)
            out.write(bytes(-len(base) % 512))
        run("gzip", "-n", "-9", "-c", archive, stdout=out)
    if gz.stat().st_size > limit:
        raise ValueError("overlay grew past original")
    import offline
    late = late and late.read_bytes()
    # Of two kernels the one beside KERNEL is the split one (kernel/bird-boot/README.md, "Both kernels in one build").
    split = card/"FAST" if (card/"FAST").exists() else card/"KERNEL"
    if not offline.belong(split.read_bytes()[:64], digest(split), late):
        raise ValueError("KERNEL has another late part, or is missing its own")
    middle = middle.read_bytes() if middle else b""
    if len(middle) != offline.middle(split.read_bytes()[:64]):
        raise ValueError("KERNEL has another middle part, or is missing its own")
    gz.write_bytes(offline.together(middle + gz.read_bytes(), late))
    for row in rows:
        if row[0] == "file":
            path = card/row[1]
            row[3:5] = [str(path.stat().st_size), digest(path)]
        elif row[0] == "artifact":
            row[3] = digest(header if row[1] == "catalog" else contract)
    if pack:
        import packed
        packed.make(card, rows, lambda path: (path.stat().st_size, digest(path)))
    manifest = card/"deploy-manifest.tsv"
    manifest.write_text("".join("\t".join(r)+"\n" for r in rows))
    (card/".complete").write_text(digest(manifest)+"\n")
