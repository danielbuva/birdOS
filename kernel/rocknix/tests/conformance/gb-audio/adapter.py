# SPDX-License-Identifier: GPL-2.0-or-later
"""Audio capture through the public libretro ABI in disposable directories."""
import ctypes as C
from pathlib import Path
import tempfile


class Game(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p),
                ("size", C.c_size_t), ("meta", C.c_char_p)]


class Geometry(C.Structure):
    _fields_ = [(p, C.c_uint) for p in (
        "base_width", "base_height", "max_width", "max_height")] + [
        ("aspect_ratio", C.c_float)]


class Timing(C.Structure):
    _fields_ = [("fps", C.c_double), ("sample_rate", C.c_double)]


class AV(C.Structure):
    _fields_ = [("geometry", Geometry), ("timing", Timing)]

ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
AUDIO = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
BATCH = C.CFUNCTYPE(C.c_size_t, C.POINTER(C.c_int16), C.c_size_t)
POLL = C.CFUNCTYPE(None)
INPUT = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)


def capture(path, rom, system):
    with tempfile.TemporaryDirectory(prefix="bird-gb-audio-") as tmp:
        directory = tmp.encode()
        content = Path(tmp) / ("original.gbc" if system == "cgb" else "original.gb")
        content.write_bytes(rom)
        name = str(content).encode()
        lib = C.CDLL(str(path.resolve()))
        samples = []
        def environment(cmd, ptr):
            if cmd == 10:
                return C.cast(ptr, C.POINTER(C.c_uint))[0] in (0, 1, 2)
            if cmd in (9, 30, 31):  # SYSTEM, CORE_ASSETS, SAVE_DIRECTORY
                C.cast(ptr, C.POINTER(C.c_char_p))[0] = directory
                return True
            if cmd in (3, 17):
                C.cast(ptr, C.POINTER(C.c_bool))[0] = cmd == 3
                return True
            return cmd in (11, 16, 18, 35)
        def batch(ptr, count):
            samples.extend(ptr[:2*count])
            return count
        callbacks = (ENV(environment), VIDEO(lambda *_: None),
                     AUDIO(lambda l, r: samples.extend((l, r))), BATCH(batch),
                     POLL(lambda: None), INPUT(lambda *_: 0))
        for key, callback in zip(
                ("environment", "video_refresh", "audio_sample", "audio_sample_batch",
                 "input_poll", "input_state"), callbacks):
            setter = getattr(lib, "retro_set_" + key)
            setter.argtypes = [type(callback)]
            setter.restype = None
            setter(callback)
        lib.retro_api_version.restype = C.c_uint
        assert lib.retro_api_version() == 1
        lib.retro_get_system_av_info.argtypes = [C.POINTER(AV)]
        lib.retro_get_system_av_info.restype = None
        lib.retro_load_game.argtypes = [C.POINTER(Game)]
        lib.retro_load_game.restype = C.c_bool
        for function in (lib.retro_init, lib.retro_deinit,
                         lib.retro_run, lib.retro_unload_game):
            function.argtypes = []
            function.restype = None
        data = C.create_string_buffer(rom)
        game = Game(name, C.cast(data, C.c_void_p), len(rom), None)
        lib.retro_init()
        loaded = False
        try:
            loaded = lib.retro_load_game(C.byref(game))
            assert loaded, "core rejected original cartridge"
            av = AV()
            lib.retro_get_system_av_info(C.byref(av))
            for _ in range(24):
                lib.retro_run()
            samples.clear()
            for _ in range(180):
                lib.retro_run()
            return av.timing.sample_rate, av.timing.fps, samples
        finally:
            if loaded:
                lib.retro_unload_game()
            lib.retro_deinit()
