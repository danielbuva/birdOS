"""Rehearse every profile change around the two-ABI image on disposable directories.

Full to multilib, fewer languages, split packs, one pack set removed, the same
set restored, then multilib again. Each step is signed, packed, received,
interrupted, reverted, damaged, repaired and accepted.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "kernel/rocknix/provision"))
import components
import selection

MULTILIB = "console-multilib"
REGIONAL = "console-multilib-regional"
LANGUAGES = "en,es,fr"
MANAGED = ("gambatte", "mgba")
# Release, image, split options. Accepted releases are retired, so the last
# one may reuse its first name: that is a reinstallation.
STEPS = (
    ("v6.23-multilib", MULTILIB, None),
    ("v6.23-regional", REGIONAL, None),
    ("v6.23-packs1", "console-packs", ["music", "sys-gb"]),
    ("v6.23-packs2", "console-packs", ["sys-gb"]),
    ("v6.23-packs3", "console-packs", ["music", "sys-gb"]),
    ("v6.23-multilib", MULTILIB, None),
)
# Synthetic bytes. Nothing here is a game, an account or a real save.
OWNER = {
    "ROMS/GB/Trial.gb": b"game", "ROMS/bios/owner.bin": b"bios",
    "Saves/GB/Trial.gb/Trial.srm": b"legacy battery",
    "States/gambatte/GB/Trial.gb/Trial.state1": b"legacy snapshot",
    "Bird/state/save-profile": b"bird-saves-v1\n",
    "Bird/state/favorites.txt": b"/storage/roms/GB/Trial.gb\n",
    "Bird/Config/user-language.txt": b"custom translation",
    "Bird/Themes/Owner/art.png": b"personal",
    "MEDIA/READ/Book.sdr/metadata.epub.lua": b"page 16",
    "Unknown/.bird-write": b"not updater scratch",
}


def prepare(work, out):
    """In the builder: repack the same leaves under later release names."""
    import packs
    import runpy
    writer = runpy.run_path(str(PROJECT / "configurator/build-packs.py"))["build_pack"]
    source = work / "console-packs/packs"
    out.mkdir()
    for release, image, options in STEPS:
        if options is None:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / "packs"
            stage.mkdir()
            records = {}
            for pack in components.resolve(options)[1]:
                root = Path(tmp) / pack
                subprocess.run(["unsquashfs", "-quiet", "-no-progress", "-d", root,
                                source / (pack + ".birdpack")], check=True)
                (root / "pack.tsv").unlink()
                leaves = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if not p.is_dir())
                records[pack] = writer(pack, leaves, root, {}, release, stage, "mksquashfs")
            (stage / "packs-manifest.json").write_text(json.dumps(dict(schema=1, release=release, packs=records)))
            packs.select(stage, out / release, release, options)
    # The pair that owns each managed save, as every image reports it.
    owners = {}
    for image in ("console-full", MULTILIB, REGIONAL):
        owners[image] = {core: subprocess.check_output(
            ["unsquashfs", "-cat", work / image / "SYSTEM", "usr/lib/bird/core-id/" + core], text=True).strip()
            for core in MANAGED}
    owners["console-packs"] = {}
    (out / "cores").mkdir()
    for core in MANAGED:
        pair = []
        for ext in ("so", "info"):
            leaf = f"{core}_libretro.{ext}"
            data = subprocess.check_output(["unsquashfs", "-cat", source / f"core-{core}.birdpack",
                                            "usr/lib/libretro/" + leaf])
            (out / "cores" / leaf).write_bytes(data)
            pair.append(components.hashlib.sha256(data).hexdigest())
        owners["console-packs"][core] = "_".join(pair)
    (out / "owners.json").write_text(json.dumps(owners))
    # An installed profile is never the blank seed. Change it once.
    storage, setting = out / "STORAGE", out / "owner.cfg"
    shutil.copyfile(work / MULTILIB / "STORAGE", storage)
    setting.write_bytes(b"unknown.option=keep\n")
    subprocess.run(["debugfs", "-w", "-R", f"write {setting} owner.cfg", storage], check=True)
    if subprocess.check_output(["debugfs", "-R", "cat owner.cfg", storage]) != setting.read_bytes():
        raise ValueError("could not prepare the installed profile")
    setting.unlink()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def rejected(reason, action):
    try:
        action()
    except ValueError as error:
        require(reason in str(error), f"expected {reason!r}, got {error!r}")
    else:
        raise ValueError("accepted: " + reason)


class Rehearsal:
    def __init__(self, source, tmp):
        import updates
        self.up, self.source, self.tmp = updates, source, tmp
        self.offline, self.layout = updates.offline, updates.layout
        self.digest = updates.digest
        images = {name: self.digest(source / name / "SYSTEM")
                  for name in ("console-full", MULTILIB, REGIONAL, "console-packs")}
        require(len(set(images.values())) == 4, "expected four separate images")
        self.lab = lab = updates._isolated("offline")
        lab.INPUT_SETS = (frozenset(updates.INPUT_PATHS),)
        lab.CONTRACT["schema"] = "bird-source-rehearsal-v1"
        lab.SPLIT_SHA, lab.FULL_SHA = images["console-packs"], images["console-full"]
        lab.PAIRINGS = {(updates.KERNEL, lab.HDMI_OFF, root) for root in images.values()}
        # The builder that made an image says what it contains. A plan or a
        # received ZIP can only ask for it.
        fixed = {images[MULTILIB]: ("multilib", "all"), images[REGIONAL]: ("multilib", LANGUAGES)}
        split = lab.match_selection

        def match(plan, target):
            identity = fixed.get(target["runtime"][lab.SYSTEM][1])
            if identity is None:
                return split(plan, target)
            selection.validate(plan)
            lab.require((plan["profile"], plan["languages"]) == identity and target["options"] == [],
                        "signed update differs from requested image")
        lab.match_selection = match
        self.transport = updates.laboratory_delivery(lab)
        self.owners = json.loads((source / "selections/owners.json").read_text())
        self.flash, self.data = tmp / "flash", tmp / "data"
        self.plays = 0

    def plan(self, image, options):
        profile = "packs" if options is not None else "multilib"
        return dict(schema=selection.SCHEMA, profile=profile, options=options or [],
                    languages=LANGUAGES if image == REGIONAL else "all")

    def install_base(self):
        up, lab = self.up, self.lab
        old, runtime = lab.paths(self.flash, self.data, up.FULL)
        up.specialize(self.source, self.tmp / "base", up.FULL, old, runtime)
        shutil.copytree(old / "extlinux", self.flash / "extlinux")
        (self.data / "Bird/layout").write_text(lab.CONTRACT["layout"] + "\n")
        shutil.copyfile(self.source / "selections/STORAGE", self.data / self.layout.STORAGE)
        self.storage = self.digest(self.data / self.layout.STORAGE)
        require(self.storage != up.SEED, "expected an installed profile, not the seed")
        for name, value in OWNER.items():
            path = self.data / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)
        self.key, self.pub = self.tmp / "key", self.tmp / "pub"
        for command in (["genrsa", "-out", self.key, "2048"], ["rsa", "-in", self.key, "-pubout", "-out", self.pub]):
            subprocess.run(["openssl", *command], check=True, stderr=subprocess.PIPE)

    def saves(self, image, core="gambatte"):
        """Ask the installed runner where this image keeps one game's progress."""
        script = (PROJECT / "kernel/rocknix/stock-root/run-content.sh").read_text()
        start = script.index("retroarch_save_profile() {")
        script = script[start:script.index("\n}", start) + 2]
        out = subprocess.check_output(
            ["bash", "-euc", script + '''
RAD_DATA=$1 RAD_CORE=$2 RAD_ROM=/storage/roms/GB/Trial.gb
retroarch_save_profile paths
printf '%s\\n' "$RAD_SAVE" "$RAD_STATE"''', "bash", self.data, core], text=True,
            env=dict(PATH="/usr/bin:/bin", BIRD_PROVIDER_DIR="/usr/lib/libretro", BIRD_PROVIDER_CORE=core,
                     BIRD_PROVIDER_ID=self.owners[image][core]))
        save, state = map(Path, out.splitlines())
        return save / "Trial.srm", state / "Trial.state.auto"

    def migrate(self, image):
        """Copy the legacy battery save to its managed owner and keep the original."""
        from import_save import import_save
        core = self.source / "selections/cores/gambatte_libretro.so"
        sha = self.digest
        args = (self.data, "GB/Trial.gb", self.data / "Saves/GB/Trial.gb/Trial.srm")
        hashes = sha(self.data / "ROMS/GB/Trial.gb"), sha(args[2])
        target = dict(core_file=core, core_sha=sha(core), info_sha=sha(core.with_suffix(".info")))
        wrong = dict(target, core_sha="0" * 64)
        rejected("different core build", lambda: import_save(*args, *hashes, **wrong, apply=True))
        dest = import_save(*args, *hashes, **target, apply=True)
        require(dest == self.saves(image)[0] and dest.read_bytes() == OWNER["Saves/GB/Trial.gb/Trial.srm"],
                "migrated save is not where the image reads it")

    def play(self, image):
        self.plays += 1
        for path in self.saves(image):
            path.write_bytes(b"progress %d" % self.plays)
        (self.data / "Bird/state/recent.txt").write_bytes(b"session %d" % self.plays)

    def check_owner(self, image):
        for name, value in OWNER.items():
            require((self.data / name).read_bytes() == value, "changed owner file " + name)
        if self.plays:
            require(all(p.read_bytes() == b"progress %d" % self.plays for p in self.saves(image)),
                    "progress does not follow the image")
        require(self.digest(self.data / self.layout.STORAGE) == self.storage, "changed installed profile")

    def guest(self, work, release, image, options, *, spare=None):
        """Boot the restored release from its installed files through to services."""
        if options is not None and "music" not in options:
            return  # the guest's pack check plays media
        up, lab = self.up, self.lab
        card, runtime = lab.paths(self.flash, self.data, release)
        source = self.source
        fixture = work / "fixture"
        fixture.mkdir(parents=True)
        (fixture / "card").symlink_to(card)
        (fixture / "deploy-manifest.tsv").symlink_to(card / "deploy-manifest.tsv")
        for name in ("early", "linux", "probe32"):
            (work / name).symlink_to(source / name)
        root = work / ("console-packs" if options is not None else MULTILIB)
        root.mkdir()
        (root / "SYSTEM").symlink_to(runtime / lab.SYSTEM)
        (root / "STORAGE").symlink_to(self.data / self.layout.STORAGE)
        runner = (card / "bird/run-content.sh").read_bytes()
        if options is not None:
            (work / "selection").symlink_to(runtime)
            route = (source / "selections" / release / "route.sh").read_bytes()
            require(runner.count(route) == 1, "installed runner differs from the selection")
            (work / "route.sh").write_bytes(route)
        else:
            require(runner == (source / "fixture/card/bird/run-content.sh").read_bytes(), "unexpected runner")
        archive = (card / "bird-initramfs.cpio.gz").read_bytes()
        base = (source / "early/base.cpio.gz").read_bytes()
        prefix = base + bytes(-len(base) % 512)
        require(archive.startswith(prefix), "unexpected early archive")
        overlay = work / "overlay/card"
        overlay.mkdir(parents=True)
        (overlay / "bird-initramfs.cpio.gz").write_bytes(archive[len(prefix):])
        command = [sys.executable, "-B", Path(__file__).with_name("check-system.py"), work, "--handoff",
                   "--release", release, "--packs" if options is not None else "--multilib"]
        if spare:
            command.extend(["--spare", spare[0], str(spare[1])])
        subprocess.run(command, check=True)

    def step(self, number, release, image, options, before, spare=None):
        lab, flash, data, pub = self.lab, self.flash, self.data, self.pub
        with tempfile.TemporaryDirectory(dir=self.tmp) as directory:
            work = Path(directory)
            built = work / "built"
            chosen = None if options is None else self.source / "selections" / release / "selection"
            self.up.specialize(self.source, work / "special", release, built / "boot", built / "runtime",
                               image=image, selection=chosen)
            shutil.rmtree(work / "special")
            lab.sign(flash, data, built, self.key)
            wanted = self.plan(image, options)
            request = work / "bird-selection.json"
            request.write_bytes(lab.encode(wanted))
            (work / "assets").mkdir()
            asset = self.transport.pack(built, pub, work / "assets", selection=request)
            shutil.rmtree(built)
            bundle = work / "received"
            other = self.plan(MULTILIB if image == REGIONAL else REGIONAL, None)
            if options is not None:
                other = self.plan(image, ["sys-gb"] if "music" in options else ["music", "sys-gb"])
            with asset.open("rb") as stream:
                rejected("", lambda: self.transport.unpack(stream, pub, lab.current(flash, data),
                                                           work / "refused", {}, plan=other))
            with asset.open("rb") as stream:
                self.transport.unpack(stream, pub, lab.current(flash, data), bundle, {}, plan=wanted)
            asset.unlink()
            args = flash, data, bundle, pub
            rejected("signed update differs", lambda: lab.install(*args, plan=other))
            # Damage one received file, then put it back.
            path = bundle / "boot/bird/run-content.sh"
            good = path.read_bytes()
            path.write_bytes(good + b" ")
            rejected("altered bundle", lambda: lab.install(*args, plan=wanted))
            path.write_bytes(good)
            rejected("incompatible update", lambda: self.offline.signed_transition(bundle, pub))

            class Stop(Exception):
                pass

            previous = lab.current(flash, data)["release"]
            for label in ("preflight", "file", "runtime", "boot", "verified", "activated"):
                def stop(step):
                    if step == label:
                        raise Stop
                try:
                    lab.install(*args, plan=wanted, checkpoint=stop)
                except Stop:
                    active = lab.current(flash, data)["release"]
                    require(active == (release if label == "activated" else previous), "unexpected selector")
                    self.check_owner(before if label != "activated" else image)
                else:
                    raise ValueError("missing interruption point " + label)
            # Progress made on the new system survives going back, and the reverse.
            self.play(image)
            lab.revert(*args)
            require(lab.current(flash, data)["release"] == previous, "failed to revert")
            self.check_owner(before)
            self.play(before)
            lab.install(*args, plan=wanted)
            self.check_owner(image)
            target, runtime = lab.paths(flash, data, release)
            for damaged in (target / "KERNEL", runtime / lab.SYSTEM,
                            *sorted((runtime / "packs").glob("*.birdpack"))[:1]):
                damaged.write_bytes(b"damaged")
                rejected("", lambda: lab.current(flash, data))
                lab.restore(*args, release)
            (flash / lab.SELECTOR).unlink()
            lab.repair(*args, release)
            self.guest(work / "guest", release, image, options)
            lab.install(*args, accept=True)
            require(not any(p.exists() for p in lab.paths(flash, data, previous)), "previous release remains")
            current = lab.current(flash, data)
            require(current["release"] == release and current["options"] == (options or []), "wrong final release")
            packs = {p.name for p in (runtime / "packs").glob("*")} if options is not None else set()
            require(packs == {n + ".birdpack" for n in components.resolve(options or [])[1]}, "wrong final packs")
            self.check_owner(image)
            if spare:
                signed = lab.verify(bundle, pub, plan=wanted)
                require(current == signed["target"] and image == MULTILIB, "wrong spare payload")
                self.spare_image(*spare, signed)
        print(f"PASS {number}/{len(STEPS)} {previous} -> {release}", options or wanted["languages"], flush=True)

    def spare_image(self, capture, output, signed):
        """Use the restored release with fresh DATA. Never copy the owner's trial profile."""
        import image
        import trial_update
        sys.path.insert(0, str(PROJECT / "kernel/uboot-fast"))
        import headroom

        lab, target = self.lab, signed["target"]
        release = target["release"]
        card, runtime = lab.paths(self.flash, self.data, release)
        seed = self.source / "console-full/STORAGE"
        require(self.digest(seed) == self.up.SEED, "wrong initial profile")
        prefix, loader, parts = trial_update.spare_prefix(capture, signed["contract"]["bootloader"])
        fit = headroom.fit.parse_fit(loader[headroom.direct.SLOT:])
        env = headroom.one.lz4.parse_environment(fit["/images/uboot"]["data"])
        frame = (card / "KERNEL").read_bytes()
        require(0 < len(frame) <= env["kernel_comp_size"], "kernel exceeds loader input buffer")
        decoded = headroom.one.lz4.parse_lz4_frame(frame, output_limit=headroom.WINDOW).output
        headroom.one.validate_image(decoded, headroom.direct.STAGING)
        require(decoded == (self.source / "linux/Image").read_bytes(), "decoded kernel differs")
        for ram in (512, 1024, 2048):
            headroom.check_map(env, ram, dtb=(card / "dtb.img").stat().st_size,
                               initrd=(card / "bird-initramfs.cpio.gz").stat().st_size,
                               selector=(card / lab.SELECTOR).stat().st_size)
        with tempfile.TemporaryDirectory(dir=output.parent) as directory:
            work = Path(directory).resolve()
            flash, data = work / "boot", image.empty_data(work, "A")
            boot, root = lab.paths(flash, data, release)
            shutil.copytree(card, boot)
            shutil.copytree(runtime, root)
            shutil.copytree(boot / "extlinux", flash / "extlinux")
            (flash / "bird").mkdir()
            for name in ("mount-storage.sh", "SYSTEM"):
                (flash / name).touch()
            shutil.copyfile(seed, data / self.layout.STORAGE)
            (data / "Bird/state/battery-policy").write_bytes(b"B1" + bytes((70, 0)))
            require(lab.current(flash, data) == target, "spare differs from signed update")
            (work / "uboot.bin").write_bytes(loader)
            staged = work / "assembled.img"
            size = image.assemble_files(work, parts, staged, expected_prefix=prefix)
            self.guest(work / "first", release, MULTILIB, None, spare=(staged, size))
            os.link(staged, output)
            print("PASS private layout A file", release, output.stat().st_size // 512, "sectors,", size, "populated bytes")

    def run(self, spare=None):
        self.install_base()
        image = "console-full"
        self.migrate(image)
        self.play(image)
        for number, (release, following, options) in enumerate(STEPS, 1):
            self.step(number, release, following, options, image, spare if number == len(STEPS) else None)
            image = following
        print("PASS profile changes, languages, pack removal and return, reinstallation, "
              "save migration and owner data")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?")
    parser.add_argument("--selections", type=Path, help="builder only: prepare later pack releases")
    parser.add_argument("--spare", type=Path, nargs=2, metavar=("PREFIX", "OUTPUT"),
                        help="check a control loader capture and create a new sparse lab image")
    args = parser.parse_args()
    if args.spare and args.selections:
        parser.error("--spare needs the completed source build")
    if (args.source is None) == (args.selections is None):
        parser.error("give a source directory or --selections")
    if args.selections is not None:
        prepare(Path("/work"), args.selections)
    else:
        with tempfile.TemporaryDirectory() as work:
            Rehearsal(args.source, Path(work)).run(args.spare)
