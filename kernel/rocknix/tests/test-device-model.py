#!/usr/bin/env python3
"""Another handheld's build says so in the updater's contract, and an RG34XX-SP refuses it."""
import importlib.util
import json
import runpy
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
PROVISION = ROOT/"kernel/rocknix/provision"
sys.path.insert(0, str(PROVISION))
import device_model
import offline
sys.path.insert(0, str(ROOT/"firmware"))
import launcher_theme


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


# Both the USB tool and the copy in the card need the same width. No
# display setup (or opening a device) is needed to render these pictures.
assert not device_model.display_tools(None)
assert "device_model.display_tools(other)" in (ROOT/"tools/system/card.py").read_text()
for device, size in (("rg35xxsp", (640, 480)), ("rg35xxh", (640, 480)), ("rgcubexx", (720, 720))):
    tools = device_model.display_tools(device)
    assert set(tools) == {"handheld.py", "themes.py"}
    with tempfile.TemporaryDirectory() as folder:
        app, picture = (Path(folder)/name for name in ("handheld.py", "themes.py"))
        for path in (app, picture):
            path.write_text(tools[path.name])
        h = runpy.run_path(str(app))
        t = runpy.run_path(str(picture))
        w, height = size
        assert (h["WIDTH"], h["HEIGHT"]) == t["SCREEN"] == size
        message = ("OPEN YOUR PHOTO AND PRESS SELECT TO CHOOSE IT", "", "A  USE IT", "B  CANCEL")
        assert h["wrapped"](message)[-1] == "B  CANCEL"
        assert all(len(line)*18 <= w for line in h["wrapped"](message))
        # The low-space question has two version lines. Two system names
        # wrap on the narrow panel. The final Cancel button must still fit.
        names = {"core-a5200": "Atari 5200", "core-beetle-pce-fast": "PC Engine and PC Engine CD"}
        stubs = {"running_build": lambda card: {}, "unasked": lambda card, desc: [],
                 "titles": lambda archive, desc: names}
        lines = []
        card = SimpleNamespace(data=None, console=SimpleNamespace(ask=lambda *rows: lines.extend(rows)))
        with patch.dict(h["ask_install"].__globals__, stubs), patch.object(h["u"], "new_packs", return_value=list(names)):
            assert h["ask_install"](card, {"release": "v6.23-i3fca818"}, None,
                                    "INSTALL THIS VERSION?", lambda new: False) is None
        shown = h["wrapped"](lines)
        assert shown[-2:] == ["A  INSTALL", "B  CANCEL"]
        assert "NO ROOM TO ADD THEM" in shown and len(shown) <= height//44
        assert "Atari 5200 - PC Engine and PC Engine CD" in " ".join(shown)
        # Write to an ordinary file with a guard following the framebuffer.
        fb = Path(folder)/"frame"
        fb.write_bytes(bytes(w*height*4)+b"guard")
        h["Console"](str(fb), Path(folder)/"no-inputs").show(*message)
        assert fb.read_bytes() == h["frame"](message)+b"guard"
        assert len(h["frame"](message)) == w*height*4
        # Compare with the exact offsets and row padding in the launcher's
        # generated header, including the three-row shadow and help line.
        header = (ROOT/"devices"/device/"theme.generated.h").read_text()
        assert f'#define STATIC_BASE_BYTES {t["BASE_BYTES"]}UL' in header
        rgb = (bytes(range(256)) * (w*height*3//256+1))[:w*height*3]
        x, y, fw, fh = t["FOOTER"]
        assert (x, y, fw, fh) == ((w-400)//2, height-76, 400, 76)
        raw = bytearray(w*height*4)
        raw[0::4], raw[1::4], raw[2::4] = rgb[2::3], rgb[1::3], rgb[0::3]
        half = bytes(v//2 for v in range(256))
        for row in range(y, height):
            at = (row*w+x)*4
            raw[at:at+fw*4] = raw[at:at+fw*4].translate(half)
        at = 0
        for i, (left, top, width, rows) in enumerate(t["REGIONS"]):
            assert f"#define STATIC_BASE_{i} {at}UL" in header
            stride = ((width+1)//2)*8
            assert f"copy({left}U, {top}U, {width}U, {rows}U, STATIC_BASE_{i}, {stride}U)" in header
            at += rows*stride
        base = t["wallpaper"](rgb)
        assert len(base) == at == t["BASE_BYTES"]
        assert base == launcher_theme.pack(bytes(raw), t["REGIONS"], w)
        original = t["packed"]([t["entry"](t["WALL"], 0o100644, bytes(at))])
        changed = t["with_picture"](original, base)
        assert list(t["entries"](t["pieces"](changed)[0][1])) == [(t["WALL"], t["entry"](t["WALL"], 0o100644, base))]
        try:
            t["wallpaper"](bytes(720*480*3))
        except ValueError:
            pass
        else:
            raise AssertionError("a photo of the wrong size was accepted")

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
    for name in ("handheld.py", "themes.py"):
        target = f"cat >/run/bird-update/tool/{name}"
        if device:
            assert sent[target] == device_model.display_tools(device)[name].encode()
        else:
            assert target not in sent
usb.os.environ.pop("BIRD_DEVICE", None)
print("PASS another handheld's model is in its contract, and neither takes the other's build")
