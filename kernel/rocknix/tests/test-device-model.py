#!/usr/bin/env python3
"""Another handheld's build says so in the updater's contract, and an RG34XX-SP refuses it."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
PROVISION = ROOT/"kernel/rocknix/provision"
sys.path.insert(0, str(PROVISION))
import device_model
import offline


def copy(text, folder):
    path = Path(folder)/"offline.py"
    path.write_text(text)
    spec = importlib.util.spec_from_file_location("sp_offline", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shipped = (PROVISION/"offline.py").read_text()
assert offline.CONTRACT["model"] == device_model.OURS
# No handheld named: nothing changes, not a byte.
assert device_model.updater(shipped, None) == shipped
assert device_model.lines(None) == (ROOT/"bird-device-contract.tsv").read_text()
assert device_model.model("rg35xxsp") == "anbernic,rg35xx-sp"
assert device_model.model("rg35xxh") == "anbernic,rg35xx-h"
assert device_model.model("rgcubexx") == "anbernic,rgcubexx"
assert device_model.model("rg28xx") == "anbernic,rg28xx"
with tempfile.TemporaryDirectory() as folder:
    other = copy(device_model.updater(shipped, "rg35xxsp"), folder)
assert other.CONTRACT == dict(offline.CONTRACT, model="anbernic,rg35xx-sp")
changed = [(a, b) for a, b in zip(shipped.splitlines(), device_model.updater(shipped, "rg35xxsp").splitlines()) if a != b]
assert len(changed) == 2 and len(shipped.splitlines()) == len(device_model.updater(shipped, "rg35xxsp").splitlines())
with tempfile.TemporaryDirectory() as folder:
    other = copy(device_model.updater(shipped, "rg35xxsp"), folder)
    other.BOARD = Path(folder)/"compatible"
    other.BOARD.write_bytes(b"anbernic,rg35xx-sp\0allwinner,sun50i-h700\0")
    assert other.on_handheld()
    offline.BOARD = other.BOARD
    assert not offline.on_handheld()

    # A description of one is refused by the other, also with a key it trusts.
    for build, reader in ((other, offline), (offline, other)):
        body, signature = Path(folder)/"body", Path(folder)/"signature"
        body.write_bytes(build.encode(dict(schema=build.BUILD_SCHEMA, contract=build.build_contract(),
                                           release="v1.0.0", build=1, follows=0, loaders=[], boot={},
                                           runtime={}, options=[])))
        signature.write_bytes(b"x")
        reader.check_signature = lambda *a: None
        try:
            reader.read_description(body, signature, None)
        except ValueError as error:
            assert "incompatible" in str(error), error
        else:
            raise AssertionError("another handheld's build was taken")

assert {line.split("\t")[0]: line for line in device_model.lines("rg35xxsp").splitlines()}[
    "framebuffer.width"] == "framebuffer.width\tu32\t640"
# The computer's two tools: the image maker checks, and the USB updater sends, that model.
for name, needed in (("kernel/rocknix/provision/image.py", 'device_model.adopt(offline, os.environ.get("BIRD_DEVICE"))'),
                     ("bird-update.py", "device_model.updater(")):
    assert needed in (ROOT/name).read_text(), name

# bird-update.py over USB: what lands as the handheld's offline.py.
spec = importlib.util.spec_from_file_location("bird_update", ROOT/"bird-update.py")
usb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(usb)
for device, wanted in ((None, None), ("rg35xxsp", device_model.updater(shipped, "rg35xxsp").encode())):
    sent = {}
    usb.os.environ.pop("BIRD_DEVICE", None)
    if device:
        usb.os.environ["BIRD_DEVICE"] = device
    def ssh(command, **kwargs):
        if hasattr(kwargs.get("stdin"), "read"):
            kwargs["stdin"].read()  # As SSH would: tar waits until its pipe is read.
        sent[command[-1]] = kwargs.get("input")
    real, usb.subprocess.run = usb.subprocess.run, ssh
    with tempfile.NamedTemporaryFile() as key:
        usb.host("accept", key.name)
    usb.subprocess.run = real
    assert sent.get("cat >/run/bird-update/tool/offline.py") == wanted, device
usb.os.environ.pop("BIRD_DEVICE", None)
print("PASS another handheld's model is in its contract, and neither takes the other's build")
