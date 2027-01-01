#!/usr/bin/env python3
"""bird-release-verify must never accept a release the shell checks refuse.

Builds a release folder, damages it in many single ways, and for each runs the
shell-only loader and hook (the authority), the native program alone, and the
loader with the native program in front. A second round does the same to a
release with bird.sqfs (docs/BIRD_PACK.md). Also run both device binaries on
AArch64 Linux or under qemu-user when available. Hashing needs AF_ALG.
"""
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
STOCK = ROOT / "kernel/rocknix/stock-root"
tmp = Path(tempfile.mkdtemp(prefix="bird-release-verify."))
native = tmp / "bird-release-verify"
subprocess.run(["cc", "-O2", "-Wall", "-Wextra", "-Werror", "-DBIRD_RELEASE_VERIFY_HOST",
                str(STOCK / "bird-release-verify.c"), "-o", str(native)], check=True)
indexed = tmp / "indexed"
subprocess.run(["cc", "-O2", "-Wall", "-Wextra", "-Werror", "-DBIRD_RELEASE_VERIFY_HOST", "-DBIRD_NAME_INDEX=1",
                str(STOCK / "bird-release-verify.c"), "-o", str(indexed)], check=True)
ZERO = "0" * 64
INPUTS = """KERNEL dtb.img ROCKNIX-SYSTEM ROCKNIX-STORAGE usr/bin/autostart initramfs/init rocknix-singleadc-joypad.ko
initramfs/busybox PortMaster.zip PortMaster/pugwash PortMaster/PortMaster.sh PortMaster/mod_ROCKNIX.txt
PortMaster/funcs.txt PortMaster/harbourmaster""".split()
PICTURE = Path("bird/launcher-base.xrgb")
flash, release = tmp / "flash", tmp / "flash/bird-releases/dev-current"
data = tmp / "data"

SHELL = r'''
BIRD_HOST_TEST_MODE=1 BIRD_FLASH_ROOT=$FLASH BIRD_DATA_DEVICE=/dev/bird-test BIRD_DATA_MOUNT=$DATA
BIRD_SYSTEM_REL=Bird/runtime/dev-current/ROCKNIX-SYSTEM BIRD_STORAGE_REL=MUOS/runtime/ROCKNIX-STORAGE
BIRD_LOADER_FLASH=$FLASH BIRD_LOADER_CMDLINE=$FLASH/../cmdline BIRD_LOADER_RELEASE=dev-current BIRD_LOADER_BUSYBOX=
mount() { printf '%s\n' "$*" >>"$FLASH/../mounts"; }; umount() { :; }; sync() { :; }
error() { printf '%s\n' "$2" >"$FLASH/../failure"; return 1; }
. "$LOADER"
'''


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture(pack=False):
    """The same release again, whatever the last case did to it."""
    kept = tmp / f"whole-{pack}"
    for folder in (flash, data):
        shutil.rmtree(folder, ignore_errors=True)
    (tmp / "cmdline").write_text("quiet bird_release=dev-current\n")
    if not kept.exists():
        lines = made(pack)
        for folder in (flash, data):
            shutil.copytree(folder, kept / folder.name)
        (kept / "lines").write_text("\n".join(lines))
    else:
        for folder in (flash, data):
            shutil.copytree(kept / folder.name, folder)
    return (kept / "lines").read_text().split("\n")


def made(pack):
    (release / "bird/sub").mkdir(parents=True)
    (flash / "bird").mkdir()
    (data / "Bird/runtime/dev-current").mkdir(parents=True)
    (data / "MUOS/runtime").mkdir(parents=True)
    (data / "Bird/runtime/dev-current/ROCKNIX-SYSTEM").touch()
    (data / "MUOS/runtime/ROCKNIX-STORAGE").touch()
    shutil.copy(STOCK / "post-flash.sh", release / "post-flash.sh")
    (release / "mount-storage.sh").write_text("#!/bin/sh\n:\n")
    (flash / "mount-storage.sh").write_text("#!/bin/sh\n:\n")
    (release / "bird/bird-device-contract.tsv").write_text("contract-fixture\n")
    (release / "bird/tool").write_bytes(os.urandom(70001))
    (release / "bird/empty").write_bytes(b"")
    (release / "bird/sub/deep.bin").write_bytes(os.urandom(4096))
    (release / "bird/launcher-base.xrgb").write_bytes(os.urandom(852848))
    lines = ["schema\tbird-deploy-v1", "release\tdev-current", "target-mode-policy\tfat-capability",
             "source-commit\t" + "0" * 40 + "\tclean",
             "artifact\tdevice-contract\tbird/bird-device-contract.tsv\t" + sha(release / "bird/bird-device-contract.tsv"),
             "artifact\tcatalog\tlauncher/catalog.generated.h\t" + ZERO]
    lines += [f"input\t{name}\t644\t1\t{ZERO}\tfixture" for name in INPUTS]
    lines += ["dir\tbird\t755", "dir\tbird/sub\t755"]
    for name, mode in (("post-flash.sh", "755"), ("mount-storage.sh", "755"), ("bird/bird-device-contract.tsv", "644"),
                       ("bird/tool", "755"), ("bird/empty", "644"), ("bird/sub/deep.bin", "644"),
                       ("bird/launcher-base.xrgb", "644")):
        path = release / name
        lines.append(f"file\t{name}\t{mode}\t{path.stat().st_size}\t{sha(path)}")
    if not pack:
        return lines
    # What packed.make() leaves. No check opens the pack, so any bytes will do.
    for name, body in (("bird.sqfs", os.urandom(50001)), (PICTURE.name, None)):
        if body is None:
            os.replace(release / PICTURE, release / name)
        else:
            (release / name).write_bytes(body)
    shutil.rmtree(release / "bird")
    lines = [re.sub("^file\tbird/", "packed\tbird/", l) for l in lines if not l.startswith(("dir\t", "file\t" + str(PICTURE)))]
    for name in ("bird.sqfs", PICTURE.name):
        path = release / name
        lines.append(f"file\t{name}\t644\t{path.stat().st_size}\t{sha(path)}")
    return lines


def seal(lines, ending="\n"):
    text = ("\n".join(lines) + ending).encode("latin-1")
    (release / "deploy-manifest.tsv").write_bytes(text)
    (release / ".complete").write_text(hashlib.sha256(text).hexdigest() + "\n")


def shell(with_native):
    env = dict(os.environ, FLASH=str(flash), DATA=str(data), LOADER=str(STOCK / "bird-release-loader.sh"))
    if with_native:
        env["BIRD_LOADER_VERIFY"] = str(native)
    (tmp / "failure").unlink(missing_ok=True)
    (tmp / "mounts").unlink(missing_ok=True)
    (flash / "bird-loader-failure.txt").unlink(missing_ok=True)
    done = subprocess.run(["bash", "-c", SHELL], env=env, capture_output=True)
    reason = (tmp / "failure").read_text() if (tmp / "failure").exists() else ""
    return done.returncode == 0, reason


def alone(program=None):
    program = program or [str(native)]
    hook = subprocess.run([*program, "hook", str(release), "dev-current"], capture_output=True, text=True)
    if hook.returncode:
        return False
    size, digest = hook.stdout.split()
    assert (int(size), digest) == ((release / "post-flash.sh").stat().st_size, sha(release / "post-flash.sh"))
    return subprocess.run([*program, "runtime", str(release), "dev-current", size, digest, str(flash / "bird")]).returncode == 0


cases = []
packed = False


def case(name, lines=None, ending="\n", after=None):
    cases.append((name, lines, ending, after, packed))


base = fixture()
case("intact")
case("no newline at the end", ending="")
for i, line in enumerate(base):
    kind = line.split("\t")[0]
    label = f"line {i} ({kind} {line.split(chr(9))[1][:24]})"
    case(f"{label} dropped", base[:i] + base[i+1:])
    case(f"{label} twice", base[:i+1] + base[i:])
    fields = line.split("\t")
    case(f"{label} extra field", base[:i] + [line + "\tx"] + base[i+1:])
    case(f"{label} one field less", base[:i] + ["\t".join(fields[:-1])] + base[i+1:])
    for f in range(1, len(fields)):
        for what, value in (("empty", ""), ("x added", fields[f] + "x"), ("zero in front", "0" + fields[f]),
                            ("dot-dot", "../" + fields[f]), ("upper", fields[f].upper()),
                            ("space", fields[f] + " "), ("first char changed", ("1" if fields[f][:1] != "1" else "2") + fields[f][1:])):
            if value == fields[f]:
                continue
            changed = fields[:f] + [value] + fields[f+1:]
            case(f"{label} field {f} {what}", base[:i] + ["\t".join(changed)] + base[i+1:])
case("blank line", base[:3] + [""] + base[3:])
case("unknown line", base + ["note\thello"])
case("carriage returns", [line + "\r" for line in base])
case("NUL in a line", base[:2] + ["source\0x\ty"] + base[2:])
case("folder as a file", base + ["file\tbird/\t644\t0\t" + hashlib.sha256(b"").hexdigest()])
case("folder as a file 2", base + ["file\tbird/sub\t644\t4096\t" + ZERO])
case("file that is not there", base + ["file\tbird/ghost\t644\t0\t" + hashlib.sha256(b"").hexdigest()])
case("second optional input", base + [f"input\tsource-kernel-parity.tsv\t644\t1\t{ZERO}\tfixture",
                                      f"input\tsource-kernel-trim1-lz4.tsv\t644\t1\t{ZERO}\tfixture"])
case("one optional input", base + [f"input\tsource-kernel-parity.tsv\t644\t1\t{ZERO}\tfixture"])
case("unknown input", base + [f"input\tother.tsv\t644\t1\t{ZERO}\tfixture"])
case("file outside bird", base + ["file\tKERNEL\t644\t5\t" + ZERO])
case("release with another name", [l.replace("release\tdev-current", "release\tdev-other") for l in base])


def damage(name, change):
    case(name, after=change)


for name in ("post-flash.sh", "mount-storage.sh", "bird/bird-device-contract.tsv", "bird/tool", "bird/sub/deep.bin", str(PICTURE)):
    def flip(path=name):
        blob = bytearray((release / path).read_bytes())
        blob[len(blob)//2] ^= 1
        (release / path).write_bytes(blob)
    damage(f"{name}: one bit", flip)
    damage(f"{name}: one byte more", lambda path=name: (release / path).open("ab").write(b"\n"))
    damage(f"{name}: cut short", lambda path=name: (release / path).write_bytes((release / path).read_bytes()[:-1]))
    damage(f"{name}: missing", lambda path=name: (release / path).unlink())
    def folder(path=name):
        (release / path).unlink()
        (release / path).mkdir()
    damage(f"{name}: a folder", folder)
damage("bird/empty: no longer empty", lambda: (release / "bird/empty").write_bytes(b"x"))
damage("extra file in bird (not in the manifest)", lambda: (release / "bird/extra").write_bytes(b"x"))
damage("manifest: one bit, not resealed", lambda: (release / "deploy-manifest.tsv").write_bytes(
    (release / "deploy-manifest.tsv").read_bytes().replace(b"clean", b"cleam")))
damage("manifest missing", lambda: (release / "deploy-manifest.tsv").unlink())
for name, text in (("empty", ""), ("upper case", None), ("two newlines", "\n\n"), ("space after", " \n"),
                   ("carriage return", "\r\n"), ("wrong", "0" * 64 + "\n"), ("short", "abc\n"), ("no newline", "")):
    def marker(name=name, text=text):
        good = (release / ".complete").read_text().strip()
        (release / ".complete").write_text({"empty": "", "upper case": good.upper() + "\n", "wrong": text,
                                            "short": text}.get(name, good + (text or "")))
    damage(f".complete: {name}", marker)
damage(".complete missing", lambda: (release / ".complete").unlink())
damage("selector names another release", lambda: (tmp / "cmdline").write_text("bird_release=dev-other\n"))

# The same for a release with one pack. What the two forms share is done above.
packed = True
plain, base = base, fixture(True)
zero = f"644\t1\t{ZERO}"
case("pack: intact")
for i, line in enumerate(base):
    kind, name = line.split("\t")[:2]
    if kind not in ("file", "packed"):
        continue
    label = f"pack: line {i} ({kind} {name})"
    case(f"{label} dropped", base[:i] + base[i+1:])
    case(f"{label} twice", base[:i+1] + base[i:])
    case(f"{label} as the other kind", base[:i] + [line.replace(kind, {"file": "packed", "packed": "file"}[kind], 1)] + base[i+1:])
    for f, value in ((1, "../x"), (1, "bird/"), (1, "other"), (2, "9"), (3, "01"), (3, "x"), (4, "0" * 63), (4, "X" * 64)):
        fields = line.split("\t")
        case(f"{label} field {f} {value[:8]}", base[:i] + ["\t".join(fields[:f] + [value] + fields[f+1:])] + base[i+1:])
    case(f"{label} other digest", base[:i] + [line[:-1] + ("0" if line[-1] != "0" else "1")] + base[i+1:])
# Same length and last character. Every name is different until
# the oldest is repeated. A group must never stand for a single file.
group = [f"packed\tbird/sample-{i:04d}.txt\t{zero}" for i in range(100)]
case("pack: names in one group", base + group)
case("pack: repeat the first of many names", base + group + group[:1])
case("pack: rows of a folder", plain)
case("pack: a file beside it", base + [f"file\tbird/x\t{zero}"])
case("pack: background inside", base + [f"packed\t{PICTURE}\t{zero}"])
case("pack: no packed rows", [l for l in base if not l.startswith("packed")])
damage("pack: a folder beside it", lambda: (release / "bird").mkdir())
for name in ("bird.sqfs", PICTURE.name):
    def flip(path=name):
        blob = bytearray((release / path).read_bytes())
        blob[len(blob)//2] ^= 1
        (release / path).write_bytes(blob)
    damage(f"pack: {name}: one bit", flip)
    damage(f"pack: {name}: one byte more", lambda path=name: (release / path).open("ab").write(b"\n"))
    damage(f"pack: {name}: cut short", lambda path=name: (release / path).write_bytes((release / path).read_bytes()[:-1]))
    damage(f"pack: {name}: missing", lambda path=name: (release / path).unlink())
packed = False
case("folder: rows of a pack", base)

HARMLESS = ("extra file in bird (not in the manifest)", ".complete: no newline", ".complete: two newlines",
            "pack: a folder beside it")
accepted = stricter = 0
for name, lines, ending, after, pack in cases:
    results = []
    for run in (lambda: shell(False), lambda: (alone(), ""), lambda: shell(True)):
        fresh = fixture(pack)
        seal(fresh if lines is None else lines, ending)
        if after:
            after()
        results.append(run())
        if len(results) == 2 and alone([str(indexed)]) != results[-1][0]:
            sys.exit(f"FAIL: {name}: grouping names changed the result")
        mounts = (tmp / "mounts").read_text() if (tmp / "mounts").exists() else ""
        # Whoever checked the pack has mounted it, and nobody mounts one twice.
        if pack and results[-1][0] and len(results) != 2:
            tried = f"{release}/bird.sqfs {flash}/bird\n" in mounts
            if tried != (len(results) == 1 or not results[1][0]):
                sys.exit(f"FAIL: {name}: the pack is mounted {'twice' if tried else 'never'}")
    (authority, reason), (fast, _), (combined, combined_reason) = results
    if name == "selector names another release":
        fast = False  # The loader settles the selector before it calls the program.
    if fast and not authority:
        sys.exit(f"FAIL: {name}: the native check accepted what the shell refuses ({reason.strip()})")
    if (combined, combined_reason) != (authority, reason):
        sys.exit(f"FAIL: {name}: with the native check in front the start {'passed' if combined else 'stopped'} "
                 f"({combined_reason.strip()}), the shell alone {'passed' if authority else 'stopped'} ({reason.strip()})")
    # Only the background may differ, at its right size: that is found later.
    if after and authority != (name == f"{PICTURE}: one bit" or name == f"pack: {PICTURE.name}: one bit" or name in HARMLESS):
        sys.exit(f"FAIL: {name}: the start {'passed' if authority else 'stopped'}")
    accepted += authority
    if authority and not fast:
        stricter += 1
        print(f"note - shell accepts, native leaves it to the shell: {name}")
if accepted < 4:
    sys.exit(f"FAIL: only {accepted} cases passed the shell, the fixture is wrong")

# The device build refuses before any hashing when it cannot reach the kernel's SHA-256.
FLAGS = ("-Os -ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables -fno-pic -no-pie "
         "-static -nostdlib -Wall -Wextra -Werror -Wl,--build-id=none,-z,noexecstack,-e,_start").split()
cross, user = shutil.which("aarch64-linux-gnu-gcc"), shutil.which("qemu-aarch64")
arm = sys.platform == "linux" and platform.machine() == "aarch64"
if arm or (cross and user):
    for index in (0, 1):
        program = ([user] if not arm else []) + [str(tmp / "device")]
        subprocess.run([cross or "cc", *FLAGS, f"-DBIRD_NAME_INDEX={index}", str(STOCK / "bird-release-verify.c"),
                        "-o", program[-1]], check=True)
        seal(fixture())
        code = subprocess.run([*program, "hook", str(release), "dev-current"], capture_output=True)
        if code.returncode == 0:
            if not alone(program):
                sys.exit(f"FAIL: device build {index} refuses the intact release")
            (release / "bird/tool").open("ab").write(b"x")
            if alone(program):
                sys.exit(f"FAIL: device build {index} accepts a changed file")
            print(f"device build {index}: intact accepted, changed file refused")
        elif code.returncode == 77 and not code.stdout:
            print(f"skip - device build {index} hashing (needs AF_ALG), left to the shell with status 77")
        else:
            sys.exit(f"FAIL: device build {index} status {code.returncode}, output {code.stdout!r}")
else:
    print("skip - device builds (need AArch64 Linux or aarch64-linux-gnu-gcc and qemu-aarch64)")

shutil.rmtree(tmp)
print(f"PASS: {len(cases)} cases, {accepted} accepted by the shell, {stricter} of those left to the shell by the native check")
