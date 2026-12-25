#!/usr/bin/env python3
"""beside.py: puts a build beside the installed one only on the right unit and card, and takes off just that."""
import hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OLD, NEW = "v0.1.0-alpha.1-iold0001", "v0.1.0-alpha.1-inew0002"
SID, CID = "0123456789abcdef0123456789abcdef", "fedcba9876543210fedcba9876543210"
sha = lambda data: hashlib.sha256(data).hexdigest()

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    tree, unit, lab, files = tmp / "tree", tmp / "unit", tmp / "lab", tmp / "files"
    shutil.copytree(ROOT / "kernel/rocknix/provision", tree / "kernel/rocknix/provision", ignore=shutil.ignore_patterns("__pycache__"))
    (tree / "kernel/uboot-fast/jump").mkdir(parents=True)
    tool = tree / "kernel/uboot-fast/jump/beside.py"
    shutil.copy(ROOT / "kernel/uboot-fast/jump/beside.py", tool)
    # The handheld: its commands run here, with its folders under one of ours.
    (tree / "bird-usb.sh").write_text(f"""#!/bin/sh
[ "$BIRD_USB_SLOT" = 1 ] || exit 9
case $2 in *nvmem*) cat {unit}/who; exit;; esac
exec sh -c "$(printf %s "$2" | sed -e 's#/flash#{unit}/flash#g; s#/storage/#{unit}/storage/#g; s#/run/#{unit}/run/#g' \\
    -e 's#mount -o remount,r[ow] [^ ;]*#true#g; s#echo 3 >[^ ]*#true#')"
""")
    (tree / "bird-usb.sh").chmod(0o755)
    for path, text in {f"flash/bird-releases/{OLD}/KERNEL": "old", f"storage/bird-data/Bird/runtime/{OLD}/ROCKNIX-SYSTEM": "old",
                       "storage/bird-data/Saves/a.srm": "save", "run/x": ""}.items():
        (unit / path).parent.mkdir(parents=True, exist_ok=True)
        (unit / path).write_text(text)
    who = lambda sid=SID, cid=CID, runs=OLD, picks=OLD, bird=90000, data=900000: \
        (unit / "who").write_text(f"{sid}\n{cid}\n{runs}\n{picks}\n70\n{bird}\n{data}\n")
    lab.mkdir()
    for known in ("muos.json", "bird.json"):
        (lab / known).write_text(json.dumps(dict(sid=sha(bytes.fromhex(SID)), card=sha(bytes.fromhex(CID)))))
    parts = {"KERNEL": b"new kernel", "SYSTEM": b"", "update/offline.py": b"new",
             "extlinux/extlinux.conf": f"  APPEND boot=LABEL=BIRD bird_release={NEW} quiet\n".encode()}
    for name, data in parts.items():
        (files / "boot" / name).parent.mkdir(parents=True, exist_ok=True)
        (files / "boot" / name).write_bytes(data)
    (files / "runtime").mkdir()
    (files / "runtime/ROCKNIX-SYSTEM").write_bytes(b"new system")
    (files / "boot/.complete").write_text("x")
    (files / "boot/deploy-manifest.tsv").write_text(f"release\t{NEW}\n" + f"input\tROCKNIX-SYSTEM\t644\t10\t{sha(b'new system')}\tx\n"
                                                    + "".join(f"file\t{n}\t644\t{len(d)}\t{sha(d)}\n" for n, d in parts.items()))

    def run(*args, says=None, name="A"):
        done = subprocess.run([sys.executable, "-B", tool, name, lab, *args], capture_output=True, text=True, env=dict(os.environ))
        said = done.stdout + done.stderr
        assert (done.returncode != 0) == (says is not None), said
        assert says is None or says in said, said
        return said

    everything = lambda: {str(p.relative_to(unit)): p.read_bytes() for p in unit.rglob("*") if p.is_file() and p.name != "who"}
    before, out = everything(), tmp / "out"
    # Nothing may be written in any of these.
    for says, wrong in (("this is not A", dict(sid=CID)), ("holds another card", dict(cid=SID)), ("no card number", dict(cid="0" * 32)),
                        ("restart it first", dict(runs=NEW)), ("BIRD has", dict(bird=20000)), ("the data partition has", dict(data=20000))):
        who(**wrong)
        run("put", files, out, says=says)
        assert everything() == before and not out.exists(), says
    who()
    run("put", files, out, says="on the unit", name="C")    # nothing on that cable
    (files / "boot/KERNEL").write_bytes(b"NEW kernel")
    run("put", files, out, says="KERNEL is not the one")
    (files / "boot/KERNEL").write_bytes(b"new kernel")
    run("check", files, out)
    assert everything() == before and not out.exists()

    run("put", files, out)
    now = everything()
    assert {k: v for k, v in now.items() if NEW not in k} == before
    assert now[f"flash/bird-releases/{NEW}/KERNEL"] == b"new kernel"
    assert now[f"storage/bird-data/Bird/runtime/{NEW}/ROCKNIX-SYSTEM"] == b"new system"
    run("put", files, tmp / "again", says="on the card already")
    run("remove", OLD, out, says="this folder says")
    who(runs=NEW, picks=NEW)
    run("remove", NEW, out, says="the installed build")
    who()
    assert everything() == now
    assert "Saves as before" in run("remove", NEW, out)
    assert everything() == before
print("beside.py: right unit, right card, whole files, nothing else touched")
