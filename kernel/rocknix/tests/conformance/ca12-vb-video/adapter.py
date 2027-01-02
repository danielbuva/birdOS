'''Public libretro adapter for a supplied local Virtual Boy core.'''
import ctypes as C
import tempfile
from pathlib import Path

class Game(C.Structure):
    _fields_ = [('path', C.c_char_p), ('data', C.c_void_p), ('size', C.c_size_t), ('meta', C.c_char_p)]
class Variable(C.Structure):
    _fields_ = [('key', C.c_char_p), ('value', C.c_char_p)]
class System(C.Structure):
    _fields_ = [('name', C.c_char_p), ('version', C.c_char_p), ('extensions', C.c_char_p), ('fullpath', C.c_bool), ('block_extract', C.c_bool)]
ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
AUDIO = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
BATCH = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL = C.CFUNCTYPE(None)
INPUT = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)


def run(core, rom, frames=24, audio_frames=0, input_schedule=()):
    with tempfile.TemporaryDirectory(prefix='bird-vb-replay-') as td:
        return _replay(core, rom, frames, Path(td), audio_frames, input_schedule)


def _replay(core, rom, frames, work, audio_frames=0, input_schedule=()):
    lib = C.CDLL(str(core.resolve()))
    captured = []
    held = set()
    samples = []
    pixel = [0]
    options = {b'vb_color_mode': b'black & red', b'vb_anaglyph_preset': b'red & blue'}
    path = str(work).encode()
    log = C.CFUNCTYPE(None, C.c_int, C.c_char_p)(lambda level, fmt: None)
    def env(cmd, data):
        if cmd == 27:  # GET_LOG_INTERFACE
            C.cast(data, C.POINTER(C.c_void_p))[0] = C.cast(log,C.c_void_p)
            return True
        if cmd == 10:
            pixel[0] = C.cast(data, C.POINTER(C.c_uint))[0]
            return pixel[0] in (0,1,2)
        if cmd in (9, 30, 31):
            C.cast(data, C.POINTER(C.c_char_p))[0] = path
            return True
        if cmd == 15:
            v = C.cast(data, C.POINTER(Variable)).contents
            v.value = options.get(v.key)
            return v.value is not None
        if cmd == 3:
            C.cast(data, C.POINTER(C.c_bool))[0] = True
            return True
        if cmd == 17:
            C.cast(data, C.POINTER(C.c_bool))[0] = False
            return True
        return cmd in (11,16,18,35)
    def video(data, w, h, pitch):
        if not data or audio_frames:
            return
        size = 4 if pixel[0] == 1 else 2
        if w != 384 or h != 224 or pitch < w*size:
            captured[:] = [(w,h,None,pixel[0])]
            return
        raw = b''.join(C.string_at(data+y*pitch, w*size) for y in range(h))
        captured[:] = [(w,h,raw,pixel[0])]
    def audio(l, r):
        if audio_frames: samples.extend((l,r))
    def batch(data, n):
        if audio_frames: samples.extend(C.cast(data, C.POINTER(C.c_int16))[:2*n])
        return n
    callbacks = (ENV(env), VIDEO(video), AUDIO(audio), BATCH(batch), POLL(lambda:None), INPUT(lambda port,device,index,button: int(port == 0 and device == 1 and index == 0 and button in held)))
    for name, cb in zip(('environment','video_refresh','audio_sample','audio_sample_batch','input_poll','input_state'), callbacks):
        setter = getattr(lib,'retro_set_'+name)
        setter.argtypes = [type(cb)]
        setter(cb)
    lib.retro_api_version.restype = C.c_uint
    assert lib.retro_api_version() == 1
    lib.retro_get_system_info.argtypes = [C.POINTER(System)]
    info = System()
    lib.retro_get_system_info(C.byref(info))
    lib.retro_load_game.argtypes = [C.POINTER(Game)]
    lib.retro_load_game.restype = C.c_bool
    file = work/'original.vb'
    file.write_bytes(rom)
    raw = C.create_string_buffer(rom)
    game = Game(str(file).encode(), None if info.fullpath else C.cast(raw,C.c_void_p), 0 if info.fullpath else len(rom), None)
    lib.retro_init()
    loaded = False
    try:
        loaded = lib.retro_load_game(C.byref(game))
        assert loaded, 'core rejected original VB cartridge'
        for _ in range(frames):
            lib.retro_run()
        if input_schedule:
            assert not audio_frames
            results = []
            for buttons, duration in input_schedule:
                held.clear()
                held.update(buttons)
                captured.clear()
                for _ in range(duration):
                    lib.retro_run()
                assert captured and captured[0][2] is not None
                results.append(captured[0][2:])
            return results
        if audio_frames:
            samples.clear()
            class Geometry(C.Structure):
                _fields_ = [(k, C.c_uint) for k in ("base_width", "base_height", "max_width", "max_height")] + [("aspect_ratio", C.c_float)]
            class Timing(C.Structure):
                _fields_ = [("fps", C.c_double), ("sample_rate", C.c_double)]
            class AV(C.Structure):
                _fields_ = [("geometry", Geometry), ("timing", Timing)]
            lib.retro_get_system_av_info.argtypes = [C.POINTER(AV)]
            av = AV()
            lib.retro_get_system_av_info(C.byref(av))
            for _ in range(audio_frames):
                lib.retro_run()
            return av.timing.sample_rate, av.timing.fps, samples
        assert captured and captured[0][2] is not None, f'expected uncropped 384x224 anaglyph, got {captured[0][:2] if captured else "no video"}'
        return captured[0][2:]
    finally:
        if loaded:
            lib.retro_unload_game()
        lib.retro_deinit()
