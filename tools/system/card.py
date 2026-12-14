"""Private source test fixture. No signing authority, card access or deployment."""
from hashlib import sha256
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
INTEGRATION = ROOT / "kernel/rocknix"
STOCK = INTEGRATION / "stock-root"
dev = runpy.run_path(str(INTEGRATION / "dev-release-tool.py"))
digest = dev["sha256_file"]


def install(src, dest, executable=False):
    dest.parent.mkdir(exist_ok=True, parents=True)
    shutil.copyfile(src, dest)
    dest.chmod(0o755 if executable else 0o644)


def display(card, dtb, hdmi):
    if hdmi not in ("on", "off"):
        raise ValueError("expected HDMI on or off")
    target = card / "dtb.img"
    # The existing transform checks both input and panel-only hashes.
    subprocess.run([sys.executable, INTEGRATION / "trim/make-hdmi-off-dtb.py", dtb, target], check=True)
    volume = card / "bird/bird-volume.sh"
    marker = "# BIRD_HDMI_ROUTE"
    route = "/usr/bin/hdmi_sense || exit 1"
    script = volume.read_text()
    if script.count(marker) != 1 or route in script:
        raise ValueError("unexpected volume script")
    if hdmi == "on":
        install(dtb, target)
        volume.write_text(script.replace(marker, route))


def compose(work, release, hdmi):
    identity = dev["capture_source_identity"](ROOT)
    card = work / "fixture/card"
    card.mkdir(parents=True)
    bird = card / "bird"
    bird.mkdir()
    for name in (*dev["RUNTIME_FILES"], "bird-hwdb.sh", "portmaster-provider.manifest.tsv"):
        install(STOCK / name, bird / name, name in dev["SCRIPT_RUNTIME_FILES"] or name == "bird-hwdb.sh")
    for name in ("mount-storage.sh", "post-flash.sh"):
        install(STOCK / name, card / name, True)
    for name in ("bird-log-prune.py", "bird-library-index.py", "generate-launcher-catalog.py",
                 "bird-device-contract.tsv"):
        install(ROOT / name, bird / name, name.startswith("bird-") and name.endswith(".py"))
    install(STOCK / "extlinux.conf", card / "extlinux/extlinux.conf")
    selector = card / "extlinux/extlinux.conf"
    selector.write_text(selector.read_text().replace("v6.23", release))
    supervisor = bird / "supervisor.sh"
    default = "RELEASE_ID=v6.23\n"
    if supervisor.read_text().count(default) != 1:
        raise ValueError("unexpected supervisor release")
    supervisor.write_text(supervisor.read_text().replace(default, f"RELEASE_ID={release}\n"))
    dev["verify_selector_for_release"]((card / "extlinux/extlinux.conf").read_bytes(), release)
    for name in ("bird-launcher", "bird-pidwait", "bird-policy-check", "bird-fixed-controls",
                 "bird-powerstate", "bird-input-tester", "bird-mpv-controls"):
        subprocess.run(["sh", INTEGRATION / "build-bird-local-binary.sh", "--build",
                        "final-launcher" if name == "bird-launcher" else name,
                        "--object", work / (name + ".o"), "--output", bird / name], check=True)
        (bird / name).chmod(0o755)
    install(work / "bird-kiosk", bird / "bird-kiosk", True)
    install(work / "overlay/card/bird/boot-frame.contract", bird / "boot-frame.contract")
    install(work / "overlay/build/boot-frame/launcher-base.xrgb", bird / "launcher-base.xrgb")
    dev["verify_boot_frame_static_asset"](bird / "boot-frame.contract", bird / "launcher-base.xrgb")
    install(work / "linux/Image.lz4", card / "KERNEL", True)
    display(card, work / "linux/sun50i-h700-anbernic-rg34xx-sp.dtb", hdmi)
    (card / "SYSTEM").touch()
    base = (work / "early/base.cpio.gz").read_bytes()
    overlay = (work / "overlay/card/bird-initramfs.cpio.gz").read_bytes()
    (card / "bird-initramfs.cpio.gz").write_bytes(base + bytes(-len(base) % 512) + overlay)

    # Keep the legacy verifier's field names. The final column identifies
    # the actual producer, including the built-in driver and new autostart.
    inputs = {
        "KERNEL": card / "KERNEL", "dtb.img": card / "dtb.img",
        "ROCKNIX-SYSTEM": work / "console-full/SYSTEM", "ROCKNIX-STORAGE": work / "console-full/STORAGE",
        "usr/bin/autostart": bird / "bird-autostart", "initramfs/init": work / "init.template",
        "initramfs/busybox": work / "early/busybox",
        "rocknix-singleadc-joypad.ko": work / "linux/rocknix-singleadc-joypad.c",
        "PortMaster.zip": work / "PortMaster.zip",
    }
    lines = ["schema\tbird-deploy-v1", f"release\t{release}", "target-mode-policy\tfat-capability",
             f"source-commit\t{identity.commit}\t{identity.state}",
             "artifact\tdevice-contract\tbird/bird-device-contract.tsv\t" + digest(bird / "bird-device-contract.tsv"),
             "artifact\tcatalog\tlauncher/catalog.generated.h\t" + digest(ROOT / "launcher/catalog.generated.h")]
    with zipfile.ZipFile(inputs["PortMaster.zip"]) as archive:
        for name in sorted(dev["EXPECTED_INPUTS"]):
            if name.startswith("PortMaster/"):
                data = archive.read(name)
                mode = "644" if name.endswith(".txt") else "755"
                fields = [mode, str(len(data)), sha256(data).hexdigest(), "PortMaster.zip/" + name]
            else:
                path = inputs[name]
                fields = [f"{path.stat().st_mode & 0o777:o}", str(path.stat().st_size), digest(path),
                          "source-test/" + str(path.relative_to(work))]
            lines.append("\t".join(["input", name, *fields]))
    for path in sorted(card.rglob("*")):
        if path.is_file():
            lines.append("\t".join(["file", str(path.relative_to(card)), f"{path.stat().st_mode & 0o777:o}",
                                    str(path.stat().st_size), digest(path)]))
    manifest = card / "deploy-manifest.tsv"
    manifest.write_text("\n".join(lines) + "\n")
    (card / ".complete").write_text(digest(manifest) + "\n")
    dev["verify_release"](card, release, False)
    shutil.copyfile(manifest, card.parent / manifest.name)
    print("Verified private runtime", release, digest(manifest))


if __name__ == "__main__":
    compose(Path(sys.argv[1]), "source-test", sys.argv[2])
