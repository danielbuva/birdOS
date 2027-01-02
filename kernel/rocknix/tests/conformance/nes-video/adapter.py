"""Optional standard libretro boundary for an explicitly supplied local NES core."""
import ctypes as C
import sys
import tempfile
from pathlib import Path

VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
AUDIO = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
BATCH = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL = C.CFUNCTYPE(None)
INPUT = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)
ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)


class Game(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p), ("size", C.c_size_t),
                ("meta", C.c_char_p)]


class System(C.Structure):
    _fields_ = [("library_name", C.c_char_p), ("library_version", C.c_char_p),
                ("valid_extensions", C.c_char_p), ("need_fullpath", C.c_bool),
                ("block_extract", C.c_bool)]


class Variable(C.Structure):
    _fields_ = [("key", C.c_char_p), ("value", C.c_char_p)]


class Geometry(C.Structure):
    _fields_ = [(name,C.c_uint) for name in ('base_width','base_height','max_width','max_height')] + [('aspect_ratio',C.c_float)]

class Timing(C.Structure):
    _fields_ = [('fps',C.c_double),('sample_rate',C.c_double)]

class AV(C.Structure):
    _fields_ = [('geometry',Geometry),('timing',Timing)]


def run(core, rom, options, frames=24, inputs=None, checkpoints=None, with_av=False):
    with tempfile.TemporaryDirectory(prefix="nes-video-") as tmp:
        return _run(core, rom, options, frames, Path(tmp), inputs, checkpoints, with_av)


def _run(core, rom, options, frames, tmp, inputs=None, checkpoints=None, with_av=False):
    library = C.CDLL(str(core.resolve()))
    pixel_format, captured = [0], []
    active=set(); selected=[]
    directory = str(tmp).encode()
    values = {key.encode(): value.encode() for key, value in options.items()}

    def environment(cmd, data):
        if cmd == 10:  # SET_PIXEL_FORMAT
            value = C.cast(data, C.POINTER(C.c_uint))[0]
            if value not in (0, 1, 2):
                return False
            pixel_format[0] = value
            return True
        if cmd in (9, 30, 31):  # SYSTEM, CORE_ASSETS, SAVE_DIRECTORY
            C.cast(data, C.POINTER(C.c_char_p))[0] = directory
            return True
        if cmd == 3:  # GET_CAN_DUPE
            C.cast(data, C.POINTER(C.c_bool))[0] = True
            return True
        if cmd == 15:  # GET_VARIABLE
            var = C.cast(data, C.POINTER(Variable)).contents
            var.value = values.get(var.key)
            return var.value is not None
        if cmd == 17:  # GET_VARIABLE_UPDATE
            C.cast(data, C.POINTER(C.c_bool))[0] = False
            return True
        # Accept core registration of static variables; query requested values only.
        return cmd in (11, 16, 18, 35)

    def video(data, width, height, pitch):
        if not data:
            return
        if width != 256 or height != 240:
            captured[:] = [(width, height, None)]
            return
        size = 4 if pixel_format[0] == 1 else 2
        mask = 0xffffff if size == 4 else (0x7fff if pixel_format[0] == 0 else 0xffff)
        if pitch < width * size:
            captured[:] = [(width, height, None)]
            return
        rgba = tuple(int.from_bytes(raw[x:x+size], sys.byteorder) & mask
                     for y in range(height)
                     for raw in (C.string_at(data + y * pitch, width * size),)
                     for x in range(0, len(raw), size))
        captured[:] = [(width, height, rgba)]

    callbacks = (ENV(environment), VIDEO(video), AUDIO(lambda l, r: None),
                 BATCH(lambda samples, count: count), POLL(lambda: None),
                 INPUT(lambda port, device, index, key: int(port==0 and device==1 and index==0 and key in active)))
    for name, callback in zip(("environment", "video_refresh", "audio_sample",
                               "audio_sample_batch", "input_poll", "input_state"), callbacks):
        setter = getattr(library, "retro_set_" + name)
        setter.argtypes = [type(callback)]
        setter(callback)
    library.retro_api_version.restype = C.c_uint
    if library.retro_api_version() != 1:
        raise RuntimeError("requires standard libretro API v1")
    library.retro_get_system_info.argtypes = [C.POINTER(System)]
    library.retro_load_game.argtypes = [C.POINTER(Game)]
    library.retro_load_game.restype = C.c_bool
    info = System()
    library.retro_get_system_info(C.byref(info))
    name = str(tmp / "original.nes").encode()
    (tmp / "original.nes").write_bytes(rom)
    content = C.create_string_buffer(rom)
    game = Game(name, None if info.need_fullpath else C.cast(content, C.c_void_p),
                0 if info.need_fullpath else len(rom), None)
    library.retro_init()
    loaded = False
    try:
        loaded = library.retro_load_game(C.byref(game))
        if not loaded:
            raise RuntimeError("core rejected original NROM")
        if with_av:
            av=AV();library.retro_get_system_av_info.argtypes=[C.POINTER(AV)]
            library.retro_get_system_av_info.restype=None;library.retro_get_system_av_info(C.byref(av))
        for n in range(frames):
            active=set(inputs(n)) if inputs is not None else set()
            library.retro_run()
            if checkpoints is not None and n in checkpoints:
                if not captured or captured[-1][2] is None: raise RuntimeError("missing full frame at checkpoint")
                selected.append(captured[-1][2])
        if not captured:
            raise RuntimeError("core produced no video frame")
        last = captured[-1]
        if last[2] is None:
            raise RuntimeError(f"core produced {last[0]}x{last[1]}; require uncropped 256x240")
        observed=selected if checkpoints is not None else last[2]
        return (observed,av.timing.fps) if with_av else observed
    finally:
        if loaded:
            library.retro_unload_game()
        library.retro_deinit()
