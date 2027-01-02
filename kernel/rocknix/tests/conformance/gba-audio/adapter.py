"""Audio capture at the libretro public ABI, with no emulator internals."""
import ctypes as C
import tempfile
from pathlib import Path

ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
AUDIO = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
BATCH = C.CFUNCTYPE(C.c_size_t, C.POINTER(C.c_int16), C.c_size_t)
POLL = C.CFUNCTYPE(None)
INPUT = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)


class Game(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p), ("size", C.c_size_t), ("meta", C.c_char_p)]


class Variable(C.Structure):
    _fields_ = [("key", C.c_char_p), ("value", C.c_char_p)]


class Geometry(C.Structure):
    _fields_ = [(k, C.c_uint) for k in ("base_width", "base_height", "max_width", "max_height")] + [("aspect_ratio", C.c_float)]


class Timing(C.Structure):
    _fields_ = [("fps", C.c_double), ("sample_rate", C.c_double)]


class AV(C.Structure):
    _fields_ = [("geometry", Geometry), ("timing", Timing)]


def run(core, rom):
    with tempfile.TemporaryDirectory(prefix="gba-audio-") as tmp:
        directory = tmp.encode()
        name = str(Path(tmp) / "generated.gba").encode()
        Path(name.decode()).write_bytes(rom)
        lib = C.CDLL(str(core.resolve()))
        samples = []
        def env(cmd, data):
            if cmd == 10:
                return C.cast(data, C.POINTER(C.c_uint))[0] in (0, 1, 2)
            if cmd in (9, 30, 31):
                C.cast(data, C.POINTER(C.c_char_p))[0] = directory
                return True
            if cmd == 15:
                var = C.cast(data, C.POINTER(Variable)).contents
                vals = {b"mgba_use_bios":b"OFF", b"mgba_skip_bios":b"ON"}
                var.value = vals.get(var.key)
                return var.value is not None
            if cmd in (3, 17):
                C.cast(data, C.POINTER(C.c_bool))[0] = cmd == 3
                return True
            return cmd in (11, 16, 18, 35)
        def batch(data, n):
            samples.extend(data[:2*n])
            return n
        callbacks = (ENV(env), VIDEO(lambda *_: None),
                     AUDIO(lambda l,r: samples.extend((l,r))), BATCH(batch),
                     POLL(lambda: None), INPUT(lambda *_: 0))
        for name_, callback in zip(("environment","video_refresh","audio_sample",
                                   "audio_sample_batch","input_poll","input_state"), callbacks):
            f = getattr(lib, "retro_set_" + name_)
            f.argtypes = [type(callback)]
            f(callback)
        lib.retro_api_version.restype = C.c_uint
        assert lib.retro_api_version() == 1
        lib.retro_get_system_av_info.argtypes = [C.POINTER(AV)]
        lib.retro_load_game.argtypes = [C.POINTER(Game)]
        lib.retro_load_game.restype = C.c_bool
        data = C.create_string_buffer(rom)
        game = Game(name, C.cast(data, C.c_void_p), len(rom), None)
        lib.retro_init()
        loaded = False
        try:
            loaded = lib.retro_load_game(C.byref(game))
            assert loaded, "core rejected original audio ROM"
            av = AV()
            lib.retro_get_system_av_info(C.byref(av))
            for _ in range(24):
                lib.retro_run()
            samples.clear()
            for _ in range(120):
                lib.retro_run()
            return av.timing.sample_rate, av.timing.fps, samples
        finally:
            if loaded:
                lib.retro_unload_game()
            lib.retro_deinit()
