"""Private source test fixture. No signing authority, card access or deployment."""
from pathlib import Path
import json
import os
import runpy
import shutil
import subprocess
import sys
import zlib

ROOT = Path(__file__).resolve().parents[2]
INTEGRATION = ROOT / "kernel/rocknix"
STOCK = INTEGRATION / "stock-root"
# Same v1 transport, separate trust domain. Only SYSTEM and its selection
# decide which providers ship. The early hook has no PortMaster consumer.
# Keep the storage field names used by the offline layout validator.
INPUT_PATHS = {
    "KERNEL": "fixture/card/KERNEL",
    "dtb.img": "fixture/card/dtb.img",
    "ROCKNIX-SYSTEM": "{profile}/SYSTEM",
    "ROCKNIX-STORAGE": "{profile}/STORAGE",
    "bird/bird-autostart": "fixture/card/bird/bird-autostart",
    "initramfs/init": "overlay/build/early-initramfs/payload/init",
    "initramfs/busybox": "early/busybox",
    "linux/config": "linux/config",
    "linux/modules.builtin": "linux/modules.builtin",
    "linux/rocknix-singleadc-joypad.c": "linux/rocknix-singleadc-joypad.c",
}
# Only this isolated module instance knows the private inputs. Never relax
# the installed release verifier or admit a trial kernel authority here.
dev = runpy.run_path(str(INTEGRATION / "release_verify.py"))
dev["EXPECTED_INPUTS"].clear()
dev["EXPECTED_INPUTS"].update(INPUT_PATHS)
dev["OPTIONAL_SOURCE_KERNEL_INPUTS"].clear()
digest = dev["sha256_file"]
# 1 leaves out of dtb.img what Linux only reads to skip it (small_tree.py). Has run on no handheld.
SMALL_TREE = 0
# 1 also ships the tree of the revised screen (docs/UNIT_SETUP.md). A first start
# and L2+R2 then ask the screen which it is. No unit with that screen was tried.
# 2 is a trial for an RG SP only: its tree (no sticks) and start file instead, by their own names.
PANEL2 = 0
# 1 puts START beside KERNEL, the part of the loader that comes with a build (start.sh,
# docs/LOADER_LOCK.md), and says so in the selector. Needs "build.sh start" first. Older
# loaders pass over the file and the word, but can't read a KERNEL in two halves.
START = 1
# 1 ships two start files that differ in one word: the usual one leaves the memory card at 3.3 V, update/fast.conf
# asks for 1.8 V, and the card's owner chooses (docs/CARD_1V8.md). 0: one start file, 3.3 V. START and Linux are the same.
CARD_SPEEDS = 1
# 1 lets START read the kernel before the tree. A build with two trees
# must keep the same arguments in both selectors for earlier updaters.
KERNEL_FIRST = 0


def source_input_header():
    """Immutable C inventory from the same tracked source-build input set."""
    return ("/* generated from card.INPUT_PATHS; do not edit */\n"
            "static const char *const REQUIRED[] = {\n" +
            "".join(f"    {json.dumps(name)},\n" for name in sorted(INPUT_PATHS)) +
            "};\n")


def bind_inputs(hook):
    """Compile the same closed set into the source-only boot hook."""
    text = hook.read_text()
    start = text.index('\t\t\trequired_input["KERNEL"]')
    end = text.index('\n\t\t}', start)
    required = '\n'.join(f'\t\t\trequired_input["{name}"] = 1' for name in sorted(INPUT_PATHS))
    text = text[:start] + required + text[end:]
    for before, after in (
        (' && !($2 in optional_input)', ''),
        ('\t\t\tif ($2 in optional_input) optional_inputs++\n', ''),
        ('inputs != 14 + optional_inputs || optional_inputs > 1', f'inputs != {len(INPUT_PATHS)}'),
    ):
        if text.count(before) != 1:
            raise ValueError("unexpected post-flash inventory check")
        text = text.replace(before, after)
    hook.write_text(text)
    subprocess.run(["bash", "-n", hook], check=True)


def install(src, dest, executable=False):
    dest.parent.mkdir(exist_ok=True, parents=True)
    shutil.copyfile(src, dest)
    dest.chmod(0o755 if executable else 0o644)


def display(target, dtb, hdmi):
    if hdmi not in ("on", "off"):
        raise ValueError("expected HDMI on or off")
    # The existing transform checks both input and panel-only hashes.
    subprocess.run([sys.executable, INTEGRATION / "trim/make-hdmi-off-dtb.py", dtb, target], check=True)
    # The audio session routes HDMI sound itself (docs/HDMI.md).
    if hdmi == "on":
        install(dtb, target)
    if SMALL_TREE:
        import small_tree
        target.write_bytes(small_tree.shrink(target.read_bytes())[0])


def no_sticks(path):
    """The RG35XX SP has no sticks, yet its tree names their input (io-channels), and the pad
    driver goes by that: the empty input reads as a tilted stick (devices/README.md)."""
    blob = bytearray(path.read_bytes())
    at, strings = int.from_bytes(blob[8:12], "big"), int.from_bytes(blob[12:16], "big")
    nodes, taken = [], 0
    while (word := int.from_bytes(blob[at:at+4], "big")) != 9:
        start = at
        at += 4
        if word == 1:
            end = blob.index(0, at)
            nodes.append(bytes(blob[at:end]))
            at = (end + 4) & ~3
        elif word == 2:
            nodes.pop()
        elif word == 3:
            size, name = (int.from_bytes(blob[at+i:at+i+4], "big") for i in (0, 4))
            at += 8 + ((size + 3) & ~3)
            name = blob[strings+name:blob.index(0, strings+name)]
            if nodes[-1:] == [b"rocknix-singleadc-joypad"] and name in (b"io-channels", b"io-channel-names"):
                blob[start:at] = (4).to_bytes(4, "big") * ((at - start) // 4)  # FDT_NOP
                taken += 1
    if taken != 2:
        raise ValueError("this tree names no stick input")
    path.write_bytes(blob)


def native_player(path):
    """The independent MPV owns position handling in its existing player loop."""
    script = path.read_text()
    adapter = "--watch-later-dir=/dev/null --script=/flash/bird/mpv-pos.so"
    if script.count(adapter) != 1:
        raise ValueError("unexpected MPV player wrapper")
    path.write_text(script.replace(adapter, "--bird-positions"))


def manifest_rows(work, release, profile, identity):
    """Manifest rows after composition; also used by ordinary host fixtures."""
    card = work / "fixture/card"
    bird = card / "bird"
    lines = ["schema\tbird-deploy-v1", f"release\t{release}", "target-mode-policy\tfat-capability",
             f"source-commit\t{identity.commit}\t{identity.state}",
             "artifact\tdevice-contract\tbird/bird-device-contract.tsv\t" + digest(bird / "bird-device-contract.tsv"),
             "artifact\tcatalog\tlauncher/catalog.generated.h\t" + digest(ROOT / "launcher/catalog.generated.h")]
    for name, template in sorted(INPUT_PATHS.items()):
        path = work / template.format(profile=profile)
        dev["require_regular"](path, name)
        fields = [f"{path.stat().st_mode & 0o777:o}", str(path.stat().st_size), digest(path),
                  "source-test/" + str(path.relative_to(work))]
        lines.append("\t".join(["input", name, *fields]))
    for path in sorted(card.rglob("*")):
        if path.is_file():
            lines.append("\t".join(["file", str(path.relative_to(card)), f"{path.stat().st_mode & 0o777:o}",
                                    str(path.stat().st_size), digest(path)]))
    return lines

def start_part(work, card, selector):
    """The loader's part of this build, and the word that tells the locked part it is there."""
    import offline
    body = (work / "start/START").read_bytes()
    if body[:4] != b"STRT" or int.from_bytes(body[4:8], "little") != zlib.crc32(body[8:]):
        raise ValueError("damaged START")
    # With two kernels (both_kernels in kernel.sh) START has to know so, or it would leave FAST alone and nobody would notice.
    name = offline.check_kernels(card, {p.name for p in card.iterdir()}, body)
    with (card / name).open("rb") as src:
        kernel = src.read(68)
    offline.check_frames(body, kernel)
    # Version 2 brings the other cores. Without FAST, check the decoder of the two halves too.
    shared, zstd = kernel[:16] in (offline.HALVES, offline.FRAMED), bytes.fromhex("28b52ffd")
    if (int.from_bytes(body[8:12], "little") > 1) != shared or shared and name == "KERNEL" and (zstd in body) != (kernel[64:] == zstd):
        raise ValueError("START and KERNEL don't belong together")
    if offline.middle(kernel) and b"bird,middle\0" not in body:
        raise ValueError("this START leaves out KERNEL's middle part")
    install(work / "start/START", card / "START")
    text = selector.read_text()
    if text.count(" bird.unfinished=1 ") != 1:
        raise ValueError("a build with a START has to say when it runs")
    # Only one that start.sh made with CARD18 knows the fast mode (docs/CARD_1V8.md). A card starts
    # without it unless its owner chose it: speeds() writes the other start file last.
    speed = " bird.card18=off" if CARD_SPEEDS and offline.CARD_FAST + b"\0" in body else ""
    selector.write_text(text.replace(" bird.unfinished=1 ", f" bird.unfinished=1 bird.start=1{speed} "))


def speeds(card, selector):
    """The start files for the card's fast mode, last: each is another one but for a word."""
    import offline
    if offline.CARD_USUAL in selector.read_bytes().split():
        for start, fast in offline.FASTER.items():
            if (card / start).exists():
                (card / fast).write_bytes(offline.faster((card / start).read_bytes()))


def kernel_first(card, selector, release):
    """Name the screen only after the last change to the tree it starts."""
    import offline
    if not START or PANEL2:
        raise ValueError("reading the kernel first needs START and one device tree")
    word = b"bird.panel=original"
    if word+b"\0" not in (card/"START").read_bytes():
        raise ValueError("START does not know the panel word")
    text = selector.read_bytes()
    if text.count(b" bird.start=1 ") != 1:
        raise ValueError("invalid selector for START")
    text = text.replace(b" bird.start=1 ", b" bird.start=1 "+word+b" ")
    offline.check_panel(text, release, lambda: offline.read_board(card))
    selector.write_bytes(text)


def compose(work, release, hdmi, profile="console-full"):
    if os.environ.get("BIRD_DEVICE") == "rg28xx":  # Its panel is mounted sideways (devices/README.md).
        raise SystemExit("No card for rg28xx: nothing turns the picture yet")
    if profile not in ("console-full", "console-native", "console-multilib"):
        raise ValueError("unknown boot fixture")
    identity = dev["capture_source_identity"](ROOT)
    card = work / "fixture/card"
    card.mkdir(parents=True)
    bird = card / "bird"
    bird.mkdir()
    for name in (*dev["RUNTIME_FILES"], "portmaster-provider.manifest.tsv"):
        install(STOCK / name, bird / name, name in dev["SCRIPT_RUNTIME_FILES"])
    native_player(bird / "bird-mpv-player.sh")
    for name in ("mount-storage.sh", "post-flash.sh"):
        install(STOCK / name, card / name, True)
    bind_inputs(card / "post-flash.sh")
    for name in ("bird-log-prune.py", "bird-port-notice.py", "bird-library-index.py", "bird-second-card.py",
                 "generate-launcher-catalog.py", "bird-device-contract.tsv"):
        install(ROOT / name, bird / name, name.startswith("bird-") and name.endswith(".py"))
    # Tools > Update. Outside bird/, so no boot reads or hashes it.
    (card / "update").mkdir()
    sys.path.insert(0, str(INTEGRATION / "provision"))
    import device_model
    import handheld
    for name, source in handheld.parts().items():
        install(source, card / "update" / name)
    # Another handheld's card says which it is, to the updater and in the contract.
    other = os.environ.get("BIRD_DEVICE")
    if other:
        updater = card / "update/offline.py"
        updater.write_text(device_model.updater(updater.read_text(), other))
        (bird / "bird-device-contract.tsv").write_text(device_model.lines(other))
        for name, text in device_model.display_tools(other).items():
            (card / "update" / name).write_text(text)
    install(work / "linux/names/KERNEL", card / "KERNEL", True)
    if (work / "linux/names/FAST").exists():
        install(work / "linux/names/FAST", card / "FAST", True)
    install(STOCK / "extlinux.conf", card / "extlinux/extlinux.conf")
    selector = card / "extlinux/extlinux.conf"
    selector.write_text(selector.read_text().replace("v0.0.0-unbuilt", release))
    if START and os.environ.get("BIRD_DEVICE") in (None, "", "rg35xxsp"):  # Panels START knows.
        start_part(work, card, selector)
    supervisor = bird / "supervisor.sh"
    default = "RELEASE_ID=v0.0.0-unbuilt\n"
    if supervisor.read_text().count(default) != 1:
        raise ValueError("unexpected supervisor release")
    supervisor.write_text(supervisor.read_text().replace(default, f"RELEASE_ID={release}\n"))
    for name in ("bird-launcher", "bird-pidwait", "bird-fixed-controls",
                 "bird-powerstate", "bird-input-tester", "bird-mpv-controls", "bird-click"):
        subprocess.run(["sh", INTEGRATION / "build-bird-local-binary.sh", "--build",
                        "final-launcher" if name == "bird-launcher" else name,
                        "--object", work / (name + ".o"), "--output", bird / name], check=True)
        (bird / name).chmod(0o755)
    install(work / "bird-kiosk", bird / "bird-kiosk", True)
    install(work / "overlay/card/bird/boot-frame.contract", bird / "boot-frame.contract")
    install(work / "overlay/build/boot-frame/launcher-base.xrgb", bird / "launcher-base.xrgb")
    dev["verify_boot_frame_static_asset"](bird / "boot-frame.contract", bird / "launcher-base.xrgb")
    # Another handheld (devices/README.md) starts with its own tree under the same name.
    board = {None: "rg34xx-sp", "rg35xxsp": "rg35xx-sp-v2-panel",
             "rg35xxh": "rg35xx-h", "rgcubexx": "rgcubexx", "rg28xx": "rg28xx"}[os.environ.get("BIRD_DEVICE") or None]
    display(card / "dtb.img", work / f"linux/sun50i-h700-anbernic-{board}.dtb", hdmi)
    if board.startswith("rg35xx-sp"):
        no_sticks(card / "dtb.img")
    if KERNEL_FIRST:
        kernel_first(card, selector, release)
    dev["verify_selector_for_release"](selector.read_bytes(), release)
    if PANEL2:
        import offline
        start, tree = {1: (offline.PANEL2, "anbernic-rg34xx-sp-v2-panel"), 2: (offline.RG_SP, "bird-rg-sp")}[PANEL2]
        display(card / offline.OTHER_STARTS[start], work / f"linux/sun50i-h700-{tree}.dtb", hdmi)
        (card / start).write_bytes(offline.second_panel(selector.read_bytes(), release, start))
    speeds(card, selector)
    (card / "SYSTEM").touch()
    base = (work / "early/base.cpio.gz").read_bytes()
    overlay = (work / "overlay/card/bird-initramfs.cpio.gz").read_bytes()
    (card / "bird-initramfs.cpio.gz").write_bytes(base + bytes(-len(base) % 512) + overlay)

    lines = manifest_rows(work, release, profile, identity)
    manifest = card / "deploy-manifest.tsv"
    manifest.write_text("\n".join(lines) + "\n")
    (card / ".complete").write_text(digest(manifest) + "\n")
    dev["verify_release"](card, release, False)
    shutil.copyfile(manifest, card.parent / manifest.name)
    print("Verified private runtime", release, digest(manifest))


if __name__ == "__main__":
    if sys.argv[1:] == ["--input-header"]:
        print(source_input_header(), end="")
    else:
        compose(Path(sys.argv[1]), "source-test", *sys.argv[2:])
