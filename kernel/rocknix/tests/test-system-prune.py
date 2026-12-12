#!/usr/bin/env python3
"""Host tests for the SYSTEM prune policy, its apply/verify tool and wiring."""

from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
ROCKNIX = ROOT / "kernel/rocknix"
TOOL = ROCKNIX / "system-prune.py"
POLICY = ROCKNIX / "system-prune.tsv"
INVENTORY = ROCKNIX / "inventory-rootfs.py"
RUN_CONTENT = ROCKNIX / "stock-root/run-content.sh"


def fail(message: str) -> None:
    raise SystemExit(f"FAIL: {message}")


def rows(kind: str) -> list[str]:
    out = []
    for line in POLICY.read_text().splitlines():
        if line and not line.startswith("#"):
            k, v = line.split("\t")
            if k == kind:
                out.append(v)
    return out


def run(*args: str, ok: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run([sys.executable, *args], capture_output=True, text=True)
    if ok and result.returncode != 0:
        fail(f"{args[:2]} failed: {result.stderr}")
    if not ok and result.returncode == 0:
        fail(f"{args[:2]} unexpectedly passed")
    return result


def test_kept_cores_are_exactly_the_dispatched_ones() -> None:
    text = RUN_CONTENT.read_text()
    body = text[text.index("rocknix_tuple() {"):]
    body = body[:body.index("\n}\n")]
    dispatched = set(re.findall(r"printf '%s %s %s\\n' \S+ retroarch (\S+) ;;", body))
    if not dispatched:
        fail("could not parse rocknix_tuple")
    kept = set(rows("keep-core"))
    if kept != dispatched:
        fail(f"keep-core differs from run-content.sh: {sorted(kept ^ dispatched)}")


def test_nothing_birdos_uses_is_pruned() -> None:
    prunes = rows("prune") + rows("mask")
    # Configurator packs are things birdOS runs; none may be pruned.
    options = json.loads((ROOT / "configurator/options.json").read_text())
    for pack, prefixes in options["packs"].items():
        for prefix in prefixes:
            for prune in prunes:
                if prefix == prune or prefix.startswith(prune + "/") or prune.startswith(prefix.rstrip("/") + "/"):
                    fail(f"pack {pack} path {prefix} overlaps prune row {prune}")
    # No birdOS-owned runtime file names a pruned path.
    owned = list((ROCKNIX / "stock-root").iterdir()) + [ROOT / "launcher/bird-launcher.c"]
    for path in owned:
        if not path.is_file():
            continue
        text = path.read_text(errors="replace")
        for prune in prunes:
            if "/" + prune in text:
                fail(f"{path.relative_to(ROOT)} references pruned /{prune}")


def build_tree(root: pathlib.Path) -> None:
    def put(rel: str, data: str = "x") -> None:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)
    for core in rows("keep-core"):
        put(f"usr/lib/libretro/{core}_libretro.so", core)
        put(f"usr/lib/libretro/{core}_libretro.info", core)
    put("usr/lib/libretro/mame_libretro.so", "big")
    put("usr/lib/libretro/mame_libretro.info", "big")
    put("usr/lib/libretro/open-source-notices.info")
    for prune in rows("prune"):
        is_file = re.search(r"/s?bin/|\.so|\.hwdb$", prune)
        put(prune if is_file else prune + "/inner", prune)
    put("usr/lib/udev/hwdb.d/20-usb-vendor-model.hwdb")
    for mask in rows("mask"):
        put(mask, "[Mount]\n")
    put("usr/bin/keep", "keep")
    os.link(root / "usr/bin/keep", root / "usr/bin/keep-link")
    os.link(root / "usr/bin/scummvm", root / "usr/bin/a-scummvm-alias")
    os.symlink("scummvm", root / "usr/bin/z-dangles")
    os.symlink("keep", root / "usr/bin/z-fine")
    for dirpath, dirnames, filenames in os.walk(root):
        for name in dirnames + filenames:
            os.utime(os.path.join(dirpath, name), ns=(10**9, 10**9), follow_symlinks=False)
    os.utime(root, ns=(10**9, 10**9))


def inventory(tree: pathlib.Path, out: pathlib.Path) -> None:
    raw = subprocess.check_output([sys.executable, str(INVENTORY), str(tree)], text=True)
    header, *records = raw.splitlines()
    with out.open("w") as fh:
        print(header, file=fh)
        for record in records:
            fields = record.split("\t")
            # SquashFS inputs are root-owned with Linux symlink permissions.
            fields[3:5] = ["0", "0"]
            if fields[1] == "symlink":
                fields[2] = "0777"
            print("\t".join(fields), file=fh)


def test_apply_and_verify_round_trip() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        tree = tmp / "tree"
        build_tree(tree)
        # The prune leaves usr/bin/z-dangles dangling, so the policy must be
        # refused until that link is declared too.
        inventory(tree, tmp / "before.tsv")
        run(str(TOOL), "apply", str(tree), str(POLICY), "1782889443")
        inventory(tree, tmp / "after.tsv")
        result = run(str(TOOL), "verify", str(tmp / "before.tsv"), str(tmp / "after.tsv"), str(POLICY), ok=False)
        if "dangling" not in result.stderr:
            fail(f"dangling symlink not reported: {result.stderr}")

        policy = tmp / "policy.tsv"
        policy.write_text(POLICY.read_text() + "prune\tusr/bin/z-dangles\n")
        tree2 = tmp / "tree2"
        build_tree(tree2)
        inventory(tree2, tmp / "before2.tsv")
        run(str(TOOL), "apply", str(tree2), str(policy), "1782889443")
        inventory(tree2, tmp / "after2.tsv")
        out = run(str(TOOL), "verify", str(tmp / "before2.tsv"), str(tmp / "after2.tsv"), str(policy)).stdout
        if "verified-mask-targets\t2" not in out or f"verified-kept-cores\t{len(rows('keep-core'))}" not in out:
            fail(f"verification summary wrong: {out}")
        if (tree2 / "usr/lib/libretro/mame_libretro.so").exists():
            fail("unused core survived")
        hwdb = tree2 / "usr/lib/udev/hwdb.d"
        if sorted(p.name for p in hwdb.iterdir()) != ["20-usb-vendor-model.hwdb"]:
            fail("unexpected hardware database after pruning")
        if not (tree2 / "usr/lib/libretro/open-source-notices.info").exists():
            fail("non-core libretro file removed")
        if os.readlink(tree2 / rows("mask")[0]) != "/dev/null":
            fail("mask is not /dev/null")
        if os.lstat(tree2 / "usr/bin").st_mtime_ns != 10**9:
            fail("parent directory mtime not preserved")

        # Any undeclared change is refused.
        lines = (tmp / "after2.tsv").read_text().splitlines()
        tampered = [l.replace("\t0644\t", "\t0755\t") if l.startswith("usr/bin/keep\t") else l
                    for l in lines]
        (tmp / "tampered.tsv").write_text("\n".join(tampered) + "\n")
        result = run(str(TOOL), "verify", str(tmp / "before2.tsv"), str(tmp / "tampered.tsv"), str(policy), ok=False)
        if "undeclared change" not in result.stderr:
            fail(f"tampering not caught: {result.stderr}")

        # A file the policy should have removed but didn't is refused.
        result = run(str(TOOL), "verify", str(tmp / "before2.tsv"), str(tmp / "before2.tsv"), str(policy), ok=False)
        if "removed set differs" not in result.stderr:
            fail(f"unpruned tree accepted: {result.stderr}")


def test_policy_rejects_pruning_a_core_directly() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        policy = pathlib.Path(tmp) / "p.tsv"
        policy.write_text("keep-core\tsnes9x\nprune\tusr/lib/libretro/snes9x_libretro.so\n")
        header = pathlib.Path(tmp) / "i.tsv"
        header.write_text("path\ttype\tmode\tuid\tgid\tmtime_ns\tsize\tcontent\thardlink\txattrs\n")
        run(str(TOOL), "measure", str(header), str(policy), ok=False)


def test_release_wiring() -> None:
    deploy = (ROOT / "build-and-deploy.sh").read_text()
    compat = (ROCKNIX / "build-stock-root-compat.sh").read_text()
    for needle in ("build-pruned-system.sh", "BIRD_PRUNED_SYSTEM_RECORD", "BIRD_SYSTEM_PRUNE"):
        if needle not in deploy:
            fail(f"build-and-deploy.sh lacks {needle}")
    if "BIRD_PRUNED_SYSTEM_RECORD" not in compat:
        fail("compat builder does not accept the pruned SYSTEM record")
    builder = (ROCKNIX / "build-pruned-system.sh").read_text()
    if "-processors 1" not in builder or "system-prune.py verify" not in builder:
        fail("pruned SYSTEM builder is not deterministic or not verified")


def main() -> None:
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print(f"ok {name}")


if __name__ == "__main__":
    main()
