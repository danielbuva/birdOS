#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""One isolated libretro diagnostic. Test-specific author oracles, not game playback."""
import argparse
import ctypes as C
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import zlib

from PIL import Image
from wide import gambatte_fields, mooneye_status, samesuite_status, holy_status, pad_mask, md_pad_sample, pad_status

ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
SAMPLE = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
BATCH = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL = C.CFUNCTYPE(None)
INPUT = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)
LOG = C.CFUNCTYPE(None, C.c_int, C.c_char_p)


class Var(C.Structure):
    _fields_ = [("key", C.c_char_p), ("value", C.c_void_p)]


class Game(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p), ("size", C.c_size_t),
                ("meta", C.c_char_p)]


class Info(C.Structure):
    _fields_ = [("name", C.c_char_p), ("ver", C.c_char_p), ("ext", C.c_char_p),
                ("fullpath", C.c_bool), ("block", C.c_bool)]


def result(status, detail):
    return {"status": status, "detail": detail}


def rgb_frame(frame):
    w, h, fmt, raw = frame
    if fmt == 1:
        return Image.frombytes("RGB", (w, h), raw, "raw", "BGRX")
    rgb = bytearray()
    for (p,) in struct.iter_unpack("=H", raw):
        if fmt == 2:
            rgb.extend(((p >> 11) * 255 // 31, (p >> 5 & 63) * 255 // 63,
                        (p & 31) * 255 // 31))
        else:
            rgb.extend(((p >> 10 & 31) * 255 // 31, (p >> 5 & 31) * 255 // 31,
                        (p & 31) * 255 // 31))
    return Image.frombytes("RGB", (w, h), bytes(rgb))


def compare_reference(image, reference):
    if image.size != reference.size:
        return result("UNRESOLVED", "unexpected image size")
    # Compare original 5-bit components, not host RGB565 green padding or
    # 8-bit rescaling. Inverse of the author's (r << 3) | (r >> 2).
    actual = [tuple(c >> 3 for c in px) for px in image.convert("RGB").getdata()]
    expected = [tuple(c >> 3 for c in px) for px in reference.convert("RGB").getdata()]
    wrong = sum(x != y for x, y in zip(actual, expected))
    detail = f"{wrong}/{len(actual)} different pixels (RGB5)"
    if wrong and len(set(expected)) == 4 and all(r == g == b for r, g, b in expected):
        # Separate palette representation from spatial placement. Do not
        # turn a differently colored image into a reference PASS.
        pairs = set(zip(actual, expected))
        if len(pairs) == len(set(actual)) == len(set(expected)) == 4:
            detail += "; four-shade spatial bijection"
    return result("PASS" if wrong == 0 else "FAIL", detail)


def gba_glyphs(path):
    # Tonclib glyph data supplied by the pinned author's archive; not copied
    # into this repo. 2 little-endian 32-bit words -> 8 rows, low bit first.
    words = [int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{8})", path.read_text())]
    if len(words) != 192:
        raise ValueError("unexpected GBA glyph table")
    return {chr(i + 32): [int((word >> bit) & 1)
                          for word in words[i * 2:i * 2 + 2] for bit in range(32)]
            for i in range(96)}


def snes_glyphs(path):
    # Author supplied SNES BG mode 0 font: tile index = ASCII, 2bpp.
    font = path.read_bytes()
    if len(font) != 2048:
        raise ValueError("unexpected SNES font")
    return {chr(i): [int(bool((font[i * 16 + y * 2] |
                               font[i * 16 + y * 2 + 1]) & (128 >> x)))
                     for y in range(8) for x in range(8)] for i in range(128)}


def text_mask(text, glyphs):
    return [bit for y in range(8) for c in text for bit in glyphs[c][y * 8:y * 8 + 8]]


def match_text(image, x, y, text, glyphs, dark=False):
    w = 8 * len(text)
    if x < 0 or y < 0 or x + w > image.width or y + 8 > image.height:
        return False
    pixels = image.crop((x, y, x + w, y + 8)).convert("RGB")
    expected = text_mask(text, glyphs)
    # Exact bit pattern, no OCR or threshold on the count of matching pixels.
    observed = [int(max(p) < 128 if dark else min(p) >= 128)
                for p in pixels.getdata()]
    return observed == expected


def gba_status(image, glyphs):
    if image.size != (240, 160):
        return None
    if match_text(image, 56, 76, "All tests passed", glyphs, dark=True):
        return result("PASS", "All tests passed")
    if match_text(image, 60, 76, "Failed test ", glyphs, dark=True):
        digits = []
        for i in range(3):
            chars = [c for c in "0123456789"
                     if match_text(image, 60 + 8 * (12 + i), 76, c, glyphs, dark=True)]
            digits.append(chars[0] if len(chars) == 1 else "?")
        return result("FAIL", "Failed test " + "".join(digits))
    return None


def snes_status(image, ram, glyphs, final, num_offset=0x10):
    if len(ram) < num_offset+2 or image.width != 256:
        return None
    num = int.from_bytes(ram[num_offset:num_offset+2], "little")
    # Author write_text writes at word address $32 (tile column18, row1).
    # Different frontend overscan may shift the origin by a line.
    for y in range(0, 17):
        if match_text(image, 144, y, "Success", glyphs):
            if num == final:
                return result("PASS", f"Success after test {num:04x}")
            return result("UNRESOLVED", f"Success marker but unexpected test index {num:04x}")
        if match_text(image, 144, y, "Failed", glyphs):
            return result("FAIL", f"Failed test {num:04x}")
    return None


def nes_status(ram, running):
    # calcwatch/mmc5_multiplier_check.s ZEROPAGE layout:
    # mask(1), pointer(2), sum(2), product(2), hex_temp(1), status(1).
    if len(ram) != 2048 or not running:
        return None
    status = ram[8]
    expected = int.from_bytes(ram[3:5], "little")
    actual = int.from_bytes(ram[5:7], "little")
    if status == 2:
        if expected == actual == 0xfe01:
            return result("PASS", "all 65536 MMC5 products; final ff*ff=fe01")
        return result("UNRESOLVED", f"passed flag / unexpected final {expected:04x}/{actual:04x}")
    if status == 3:
        return result("FAIL", f"expected {expected:04x}, got {actual:04x}")
    return None


def md_status(image, ram):
    # Genesis Plus GX work_ram is native word order on little-endian hosts;
    # source core/macros.h implements READ_BYTE(BASE,ADDR) as BASE[ADDR^1].
    if len(ram) != 0x10000 or image.size != (320, 224):
        return None
    if sys.byteorder == "little":
        buf = bytearray(len(ram))
        buf[0::2], buf[1::2] = ram[1::2], ram[0::2]
        ram = bytes(buf)
    # Test waits for input after both CRCs. Its status tiles #1027,#1031
    # are on row25 (40 columns), each solid green (pass) or red (fail).
    # Neither a short read nor an unfinished tile pattern is a result.
    tiles = []
    for x in (216, 248):
        pixels = list(image.crop((x, 200, x + 8, 208)).getdata())
        if len(set(pixels)) != 1:
            return None
        r, g, b = pixels[0]
        if g > 128 and r < 32 and b < 32:
            tiles.append("PASS")
        elif r > 128 and g < 32 and b < 32:
            tiles.append("FAIL")
        else:
            return None
    crc = [zlib.crc32(ram[:0x8000]), zlib.crc32(ram[0x8000:0xa000])]
    want = [0x5c6da501, 0x20ac2324]
    checked = ["PASS" if v == w else "FAIL" for v, w in zip(crc, want)]
    if tiles != checked or ram[0xa000] != 0xff:
        return result("UNRESOLVED", "tile/CRC/stage disagreement")
    return result("PASS" if "FAIL" not in checked else "FAIL",
                  "opcode CRC %08x/%08x, skip CRC %08x/%08x" %
                  (crc[0], want[0], crc[1], want[1]))


def observe(core_path, spec, assets, output, checkpoint=None, restore=None,
            audio_checkpoint=None, capture_restore=False, video_checkpoint=None):
    fmt = 0
    picture = None
    errors = []
    requested = spec.get("options", {})
    offered = {}
    looked_up = set()
    values = {}
    running = False
    marker = None
    received = 0
    active_mask = 0
    with tempfile.TemporaryDirectory(prefix="accuracy-core-") as d:
        work = Path(d)
        for dirname in ("system", "save"):
            (work / dirname).mkdir()
        if spec.get("dmg_palette"):
            # Author's exact four shades. Gambatte's documented custom
            # palette convention, not a BIOS or a user file.
            palette = work / "system/palettes"
            palette.mkdir()
            values_text = []
            for label in ("Background", "Sprite%201", "Sprite%202"):
                for i, gray in enumerate((255, 170, 85, 0)):
                    values_text.append(f"{label}{i}={gray * 0x010101}")
            (palette / "default.pal").write_text("\n".join(values_text) + "\n")
        content = assets / spec["rom"]
        dirs = {9: C.create_string_buffer(str(work / "system").encode()),
                30: C.create_string_buffer(str(assets).encode()),
                31: C.create_string_buffer(str(work / "save").encode())}
        logger = LOG(lambda level, message: None)

        def env(cmd, data):
            nonlocal fmt
            cmd &= 0xffff
            try:
                if cmd in dirs:
                    C.cast(data, C.POINTER(C.c_void_p))[0] = C.addressof(dirs[cmd])
                    return True
                if cmd == 27:
                    C.cast(data, C.POINTER(C.c_void_p))[0] = C.cast(logger, C.c_void_p).value
                    return True
                if cmd == 10:
                    fmt = C.cast(data, C.POINTER(C.c_int))[0]
                    return fmt in (0, 1, 2)
                if cmd == 16:
                    if not data:
                        return False
                    items = C.cast(data, C.POINTER(Var))
                    for i in range(4096):
                        if not items[i].key:
                            return True
                        key = items[i].key.decode()
                        allowed = C.string_at(items[i].value).decode().split("; ", 1)[-1].split("|")
                        value = requested.get(key, allowed[0])
                        offered[key] = allowed
                        values[key] = C.create_string_buffer((value if value in allowed else allowed[0]).encode())
                    errors.append("too many core options")
                    return False
                if cmd == 15:
                    item = C.cast(data, C.POINTER(Var))
                    key = item[0].key.decode()
                    looked_up.add(key)
                    if key not in values:
                        return False
                    item[0].value = C.addressof(values[key])
                    return True
                if cmd == 3 or cmd == 17:
                    C.cast(data, C.POINTER(C.c_bool))[0] = cmd == 3
                    return True
                if cmd in (39, 52, 59):
                    C.cast(data, C.POINTER(C.c_uint))[0] = 0
                    return True
                if cmd == 47:
                    C.cast(data, C.POINTER(C.c_int))[0] = 3  # audio+video
                    return True
                if cmd in (11, 18, 35, 37, 51):
                    return True
                return False
            except Exception as exc:
                errors.append(f"environment {cmd}: {exc}")
                return False

        def video(data, width, height, pitch):
            nonlocal picture, received
            if not data or data == C.c_void_p(-1).value:
                return
            step = 4 if fmt == 1 else 2
            if not (0 < width <= 1024 and 0 < height <= 1024 and
                    width * step <= pitch <= 65536 and pitch * height <= (64 << 20)):
                errors.append("invalid software frame")
                return
            picture = (width, height, fmt, b"".join(
                C.string_at(data + y * pitch, width * step) for y in range(height)))
            received += 1

        core = C.CDLL(str(core_path.resolve(strict=True)))
        def input_state(port, dev, idx, ident):
            if port != 0 or dev != 1 or idx != 0:
                return 0
            if ident == 256:
                return active_mask
            return int(0 <= ident < 16 and bool(active_mask & (1 << ident)))
        captured_audio = bytearray()
        def sample(l, r):
            if audio_checkpoint is not None:
                captured_audio.extend(struct.pack("=hh", l, r))
        def batch(data, frames):
            if audio_checkpoint is not None:
                if frames > 1 << 20 or (frames and not data):
                    errors.append("invalid audio batch")
                elif frames:
                    captured_audio.extend(C.string_at(data, 4 * frames))
            return frames
        callbacks = [ENV(env), VIDEO(video), SAMPLE(sample),
                     BATCH(batch), POLL(lambda: None),
                     INPUT(input_state)]
        for name, cb in zip(("environment", "video_refresh", "audio_sample",
                             "audio_sample_batch", "input_poll", "input_state"), callbacks):
            getattr(core, "retro_set_" + name)(cb)
        info = Info()
        core.retro_get_system_info(C.byref(info))
        core.retro_init()
        core.retro_load_game.restype = C.c_bool
        core.retro_get_memory_size.argtypes = [C.c_uint]
        core.retro_get_memory_size.restype = C.c_size_t
        core.retro_get_memory_data.argtypes = [C.c_uint]
        core.retro_get_memory_data.restype = C.c_void_p
        raw = None
        game = Game(str(content.resolve()).encode(), None, 0, None)
        if not info.fullpath:
            raw = C.create_string_buffer(content.read_bytes())
            game.data, game.size = C.cast(raw, C.c_void_p), content.stat().st_size
        if not core.retro_load_game(C.byref(game)):
            core.retro_deinit()
            return result("BLOCKED", "core refused test ROM")
        core.retro_set_controller_port_device(0, 1)

        def memory():
            size = core.retro_get_memory_size(2)  # RETRO_MEMORY_SYSTEM_RAM
            ptr = core.retro_get_memory_data(2)
            return C.string_at(ptr, size) if ptr and 0 < size <= 1048576 else b""

        # Optional review-only state lifecycle witness, with the same frontend
        # negotiation and actual core API. Normal author oracles never use it.
        if checkpoint is not None or restore is not None:
            core.retro_serialize_size.restype = C.c_size_t
            core.retro_serialize.argtypes = [C.c_void_p, C.c_size_t]
            core.retro_serialize.restype = C.c_bool
            core.retro_unserialize.argtypes = [C.c_void_p, C.c_size_t]
            core.retro_unserialize.restype = C.c_bool
            if restore is not None:
                if not 0 < len(restore) <= 8 << 20:
                    raise ValueError("invalid state review length")
                state = C.create_string_buffer(restore, len(restore))
                if not core.retro_unserialize(state, len(restore)):
                    raise RuntimeError("core refused saved state")
            def snapshot():
                size = core.retro_serialize_size()
                if not 0 < size <= 8 << 20:
                    raise RuntimeError("invalid state review size")
                state = C.create_string_buffer(size)
                if not core.retro_serialize(state, size):
                    raise RuntimeError("core refused state capture")
                return state.raw

        if capture_restore:
            if restore is None or checkpoint is None:
                raise ValueError("restore capture requires supplied state and checkpoint")
            checkpoint(0, snapshot(), memory(), None)
        captured_audio.clear()

        method = spec["oracle"]
        pad_test = method in ("md-pad", "pce-pad")
        samples = {}
        previous = None
        rom = content.read_bytes() if method in ("mooneye", "samesuite", "holy") else None
        symbols = (assets / spec["symbols"]).read_text() if method == "mooneye" else None
        if method in ("mooneye", "samesuite"):
            core.retro_serialize_size.restype = C.c_size_t
            core.retro_serialize.argtypes = [C.c_void_p, C.c_size_t]
            core.retro_serialize.restype = C.c_bool
        glyphs = (gba_glyphs(assets / spec["glyphs"]) if method == "gba" else
                  snes_glyphs(assets / spec["glyphs"]) if method == "snes" else None)
        ref = Image.open(assets / spec["reference"]).convert("RGB") if method == "reference" else None
        image = None
        frame = -1
        for frame in range(spec["frames"]):
            if pad_test:
                stage, active_mask = pad_mask(method, frame)
            core.retro_run()
            if audio_checkpoint is not None:
                audio_checkpoint(frame + 1, bytes(captured_audio))
                captured_audio.clear()
            if checkpoint is not None:
                checkpoint(frame + 1, snapshot(), memory(), picture)
            # This independent observer does not request state or RAM. The
            # original state checkpoint still runs (with its guard) if set.
            if video_checkpoint is not None:
                video_checkpoint(frame + 1, picture)
            if pad_test:
                ram = memory()
                sample = None
                settled = frame >= 32 and (stage == 0 or (frame - 40) % 12 >= 8)
                if method == "md-pad" and settled and picture:
                    sample = md_pad_sample(rgb_frame(picture), ram, stage)
                elif method == "pce-pad" and len(ram) >= 8192:
                    if settled and previous is not None:
                        sample = (ram[0] - previous) & 255
                    previous = ram[0]
                if sample is not None:
                    samples.setdefault(stage, []).append(sample)
                if frame == spec["frames"] - 1:
                    marker = pad_status(method, samples)
                continue
            if method in ("mooneye", "samesuite") and frame % 20 == 19:
                size = core.retro_serialize_size()
                if 0 < size <= 8 << 20:
                    state = C.create_string_buffer(size)
                    if core.retro_serialize(state, size):
                        if method == "mooneye":
                            if len(memory()) == 8192:
                                marker = mooneye_status(gambatte_fields(state.raw), rom, symbols)
                        else:
                            marker = samesuite_status(gambatte_fields(state.raw, include_halt=True), memory(), rom)
                if marker: break
            if method == "nes":
                ram = memory()
                running |= len(ram) == 2048 and ram[8] == 1
                marker = nes_status(ram, running)
                if marker:
                    # Allow two ordinary vblanks for the terminal status to render.
                    core.retro_run()
                    core.retro_run()
                    break
            if frame % 20 != 19 or not picture:
                continue
            image = rgb_frame(picture)
            if method == "gba":
                marker = gba_status(image, glyphs)
            elif method == "snes":
                marker = snes_status(image, memory(), glyphs, spec["final"], spec.get("num_offset", 0x10))
            elif method == "md":
                marker = md_status(image, memory())
            elif method == "holy":
                marker = holy_status(image, memory(), rom)
            if marker:
                break
        if picture:
            image = rgb_frame(picture)
        if method == "reference" and image is not None:
            marker = compare_reference(image, ref)
        if not marker:
            marker = result("UNRESOLVED", "no author terminal marker within bounded run")
        unmatched = {key: value for key, value in requested.items()
                     if value not in offered.get(key, []) or key not in looked_up}
        if errors or unmatched or not received:
            marker = result("UNRESOLVED", f"frontend errors={errors}; missing options={unmatched}; frames={received}")
        if image is not None:
            image.save(output)
            marker["picture_sha256"] = hashlib.sha256(image.tobytes()).hexdigest()
            marker["picture_size"] = list(image.size)
        marker["runs"] = frame + 1
        marker["options"] = {k: requested[k] for k in sorted(requested) if k not in unmatched}
        core.retro_unload_game()
        core.retro_deinit()
        return marker


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("core", type=Path)
    p.add_argument("spec", type=Path)
    p.add_argument("assets", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    print(json.dumps(observe(a.core, json.loads(a.spec.read_text()), a.assets, a.output),
                     sort_keys=True), flush=True)
