"""Optional pinned local core adapter via the public libretro ABI."""
import ctypes as c
import hashlib
from pathlib import Path
import struct


class GameInfo(c.Structure):
    _fields_ = [('path', c.c_char_p), ('data', c.c_void_p),
                ('size', c.c_size_t), ('meta', c.c_char_p)]


class SystemInfo(c.Structure):
    _fields_ = [('library_name', c.c_char_p), ('library_version', c.c_char_p),
                ('valid_extensions', c.c_char_p), ('need_fullpath', c.c_bool),
                ('block_extract', c.c_bool)]


class Geometry(c.Structure):
    _fields_ = [(name, c.c_uint) for name in ('base_width','base_height','max_width','max_height')] + [('aspect_ratio', c.c_float)]


class Timing(c.Structure):
    _fields_ = [('fps', c.c_double), ('sample_rate', c.c_double)]


class AVInfo(c.Structure):
    _fields_ = [('geometry', Geometry), ('timing', Timing)]


def normalize(data, width, height, pitch, mode):
    if width != 256 or height != 224:
        raise ValueError(f"expected 256x224, observed {width}x{height}")
    bpp = 4 if mode == 1 else 2
    if pitch < width*bpp:
        raise ValueError("frame pitch smaller than row")
    rgb = bytearray()
    for y in range(height):
        for x in range(width):
            pos = y*pitch+x*bpp
            if mode == 1:
                value = struct.unpack_from('=I', data, pos)[0]
                rgb.extend((((value >> 19) & 31)*255//31,
                            ((value >> 11) & 31)*255//31,
                            ((value >> 3) & 31)*255//31))
            else:
                value = struct.unpack_from('=H', data, pos)[0]
                if mode == 2:
                    r, g, b = value >> 11, (value >> 6) & 31, value & 31
                    rgb.extend((r*255//31, g*255//31, b*255//31))
                else:
                    r, g, b = (value >> 10) & 31, (value >> 5) & 31, value & 31
                    rgb.extend((r*255//31, g*255//31, b*255//31))
    return bytes(rgb)


def run(core, pin, rom_path, expected, inputs=None, checkpoints=None, frames=120):
    if hashlib.sha256(Path(core).read_bytes()).hexdigest() != pin:
        raise ValueError("core SHA256 does not match supplied pin")
    library = c.CDLL(str(Path(core).resolve()))
    if library.retro_api_version() != 1:
        raise RuntimeError("unsupported libretro API")
    ENV = c.CFUNCTYPE(c.c_bool, c.c_uint, c.c_void_p)
    VIDEO = c.CFUNCTYPE(None, c.c_void_p, c.c_uint, c.c_uint, c.c_size_t)
    AUDIO = c.CFUNCTYPE(None, c.c_int16, c.c_int16)
    BATCH = c.CFUNCTYPE(c.c_size_t, c.POINTER(c.c_int16), c.c_size_t)
    POLL = c.CFUNCTYPE(None)
    INPUT = c.CFUNCTYPE(c.c_int16, c.c_uint, c.c_uint, c.c_uint, c.c_uint)
    mode = 0
    last = None
    observed = None
    callbacks = 0
    active = set()
    selected = []

    @ENV
    def env(cmd, data):
        nonlocal mode
        if cmd == 10 and data:
            fmt = c.cast(data, c.POINTER(c.c_int))[0]
            if fmt in (0, 1, 2):
                mode = fmt
                return True
        if cmd == 3 and data:
            c.cast(data, c.POINTER(c.c_bool))[0] = True
            return True
        return False

    @VIDEO
    def video(data, w, h, pitch):
        nonlocal last, observed, callbacks
        callbacks += 1
        if data:
            # Initialization pictures may have different geometry; retain only
            # the current frame for the comparison after startup.
            observed = (int(w), int(h), int(pitch))
            last = None
            if (w, h) == (256, 224) and pitch >= w*(4 if mode == 1 else 2):
                last = (c.string_at(data, h*pitch), w, h, pitch, mode)

    @AUDIO
    def audio(l, r):
        pass

    @BATCH
    def batch(samples, frames):
        return frames

    @POLL
    def poll():
        pass

    @INPUT
    def input_state(port, device, index, ident):
        return int(port == 0 and device == 1 and index == 0 and ident in active)

    for name, fn, kind in (
        ('environment', env, ENV), ('video_refresh', video, VIDEO),
        ('audio_sample', audio, AUDIO), ('audio_sample_batch', batch, BATCH),
        ('input_poll', poll, POLL), ('input_state', input_state, INPUT)
    ):
        setup = getattr(library, 'retro_set_' + name)
        setup.argtypes = [kind]
        setup.restype = None
        setup(fn)
    library.retro_get_system_info.argtypes = [c.POINTER(SystemInfo)]
    library.retro_load_game.argtypes = [c.POINTER(GameInfo)]
    library.retro_load_game.restype = c.c_bool
    library.retro_init()
    loaded = False
    try:
        info = SystemInfo()
        library.retro_get_system_info(c.byref(info))
        bytes_rom = Path(rom_path).read_bytes()
        rom = c.create_string_buffer(bytes_rom)
        game = GameInfo(str(Path(rom_path).resolve()).encode(),
                        None if info.need_fullpath else c.cast(rom, c.c_void_p),
                        0 if info.need_fullpath else len(bytes_rom), None)
        if not library.retro_load_game(c.byref(game)):
            raise RuntimeError("core declined original cartridge")
        loaded = True
        # Required frontend AV query: this core negotiates pixel format here.
        library.retro_get_system_av_info.argtypes = [c.POINTER(AVInfo)]
        library.retro_get_system_av_info.restype = None
        av = AVInfo()
        library.retro_get_system_av_info(c.byref(av))
        if inputs is not None:
            library.retro_set_controller_port_device.argtypes = [c.c_uint, c.c_uint]
            library.retro_set_controller_port_device(0, 1)
        for n in range(frames):
            active = set(inputs(n)) if inputs is not None else set()
            before = callbacks
            library.retro_run()
            if checkpoints is not None and n in checkpoints:
                if callbacks == before or last is None:
                    raise RuntimeError(f"missing full image at frame {n+1}; geometry {observed}")
                selected.append(normalize(*last))
            if expected is not None and n >= frames-4:
                if callbacks == before:
                    raise RuntimeError("missing video callback")
                if last is None:
                    raise RuntimeError(f"no 256x224 frame; geometry {observed}")
                got = normalize(*last)
                if got != expected:
                    different = sum(got[i:i+3] != expected[i:i+3]
                                    for i in range(0, len(expected), 3))
                    raise AssertionError(f"frame {n+1}: {different} wrong pixels")
        if checkpoints is not None:
            return selected
        return info.library_name.decode(errors='replace'), 4
    finally:
        if loaded:
            library.retro_unload_game()
        library.retro_deinit()
