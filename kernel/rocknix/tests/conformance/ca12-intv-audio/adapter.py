# SPDX-License-Identifier: GPL-2.0-or-later
"""Fresh libretro audio process, no emulator internals or commercial firmware."""
import ctypes as C
from pathlib import Path
from array import array

class Game(C.Structure):
    _fields_=[('path',C.c_char_p),('data',C.c_void_p),('size',C.c_size_t),('meta',C.c_char_p)]
class System(C.Structure):
    _fields_=[('name',C.c_char_p),('version',C.c_char_p),('extensions',C.c_char_p),('fullpath',C.c_bool),('block_extract',C.c_bool)]
class Geometry(C.Structure):
    _fields_=[(k,C.c_uint) for k in ('base_width','base_height','max_width','max_height')]+[('aspect_ratio',C.c_float)]
class Timing(C.Structure):
    _fields_=[('fps',C.c_double),('sample_rate',C.c_double)]
class AV(C.Structure):
    _fields_=[('geometry',Geometry),('timing',Timing)]
ENV=C.CFUNCTYPE(C.c_bool,C.c_uint,C.c_void_p)
VIDEO=C.CFUNCTYPE(None,C.c_void_p,C.c_uint,C.c_uint,C.c_size_t)
AUDIO=C.CFUNCTYPE(None,C.c_int16,C.c_int16)
BATCH=C.CFUNCTYPE(C.c_size_t,C.POINTER(C.c_int16),C.c_size_t)
POLL=C.CFUNCTYPE(None)
INPUT=C.CFUNCTYPE(C.c_int16,C.c_uint,C.c_uint,C.c_uint,C.c_uint)


def capture(core,path,warm=60,frames=120):
    lib=C.CDLL(str(Path(core).resolve()));directory=str(path.parent.resolve()).encode();samples=array('h')
    def env(cmd,data):
        if cmd==10:return C.cast(data,C.POINTER(C.c_uint))[0] in (0,1,2)
        if cmd in (9,30,31):C.cast(data,C.POINTER(C.c_char_p))[0]=directory;return True
        if cmd in (3,17):C.cast(data,C.POINTER(C.c_bool))[0]=cmd==3;return True
        return cmd in (11,16,18,35)
    def audio(left,right):samples.extend((left,right))
    def batch(data,n):samples.extend(data[:2*n]);return n
    callbacks=(ENV(env),VIDEO(lambda *_:None),AUDIO(audio),BATCH(batch),POLL(lambda:None),INPUT(lambda *_:0))
    for name,cb in zip(('environment','video_refresh','audio_sample','audio_sample_batch','input_poll','input_state'),callbacks):
        fn=getattr(lib,'retro_set_'+name);fn.argtypes=[type(cb)];fn(cb)
    lib.retro_api_version.restype=C.c_uint;assert lib.retro_api_version()==1
    lib.retro_get_system_info.argtypes=[C.POINTER(System)]
    info=System();lib.retro_get_system_info(C.byref(info))
    raw=path.read_bytes();buf=C.create_string_buffer(raw)
    game=Game(str(path.resolve()).encode(),None if info.fullpath else C.cast(buf,C.c_void_p),0 if info.fullpath else len(raw),None)
    lib.retro_load_game.argtypes=[C.POINTER(Game)];lib.retro_load_game.restype=C.c_bool
    lib.retro_get_system_av_info.argtypes=[C.POINTER(AV)]
    lib.retro_init();loaded=False
    try:
        loaded=lib.retro_load_game(C.byref(game));assert loaded,'stand-in refused original cartridge'
        av=AV();lib.retro_get_system_av_info(C.byref(av))
        for _ in range(warm):lib.retro_run()
        del samples[:]
        for _ in range(frames):lib.retro_run()
        assert len(samples)%2==0 and samples
        return av.timing.sample_rate,av.timing.fps,samples
    finally:
        if loaded:lib.retro_unload_game()
        lib.retro_deinit()
