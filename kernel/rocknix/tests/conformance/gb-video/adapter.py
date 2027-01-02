# SPDX-License-Identifier: GPL-2.0-or-later
"""External libretro video adapter; only the public callback ABI is used."""
import ctypes as C
import sys
from pathlib import Path


class Game(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p),
                ("size", C.c_size_t), ("meta", C.c_char_p)]


class System(C.Structure):
    _fields_ = [('name', C.c_char_p), ('version', C.c_char_p),
                ('extensions', C.c_char_p), ('fullpath', C.c_bool),
                ('block_extract', C.c_bool)]


class Geometry(C.Structure):
    _fields_ = [(name,C.c_uint) for name in ('base_width','base_height','max_width','max_height')] + [('aspect_ratio',C.c_float)]


class Timing(C.Structure):
    _fields_ = [('fps',C.c_double),('sample_rate',C.c_double)]


class AV(C.Structure):
    _fields_ = [('geometry',Geometry),('timing',Timing)]


class Variable(C.Structure):
    _fields_ = [("key", C.c_char_p), ("value", C.c_char_p)]


ENV=C.CFUNCTYPE(C.c_bool,C.c_uint,C.c_void_p)
VIDEO=C.CFUNCTYPE(None,C.c_void_p,C.c_uint,C.c_uint,C.c_size_t)
AUDIO=C.CFUNCTYPE(None,C.c_int16,C.c_int16)
BATCH=C.CFUNCTYPE(C.c_size_t,C.c_void_p,C.c_size_t)
POLL=C.CFUNCTYPE(None)
INPUT=C.CFUNCTYPE(C.c_int16,C.c_uint,C.c_uint,C.c_uint,C.c_uint)


def convert(raw, fmt, width, height, pitch):
    out=bytearray()
    for y in range(height):
        at=y*pitch
        for x in range(width):
            if fmt==1:
                px=int.from_bytes(raw[at:at+4],sys.byteorder)
                out.extend(((px>>16)&255,(px>>8)&255,px&255))
                at+=4
            else:
                px=int.from_bytes(raw[at:at+2],sys.byteorder)
                at+=2
                if fmt==2:
                    vals=((px>>11)&31,(px>>5)&63,px&31)
                    maxs=(31,63,31)
                else:
                    vals=((px>>10)&31,(px>>5)&31,px&31)
                    maxs=(31,31,31)
                out.extend((v*255+m//2)//m for v,m in zip(vals,maxs))
    return bytes(out)


def capture(core_path, rom_path, frames, options, geometry=(160,144), inputs=None, checkpoints=None, directories=None, fullpath_contract=False, expected_format=None, timing=None):
    """Native host, isolated caller-provided working directory.

    directories explicitly opts into isolated system/assets/save directory
    callbacks. fullpath_contract opts into system-info, AV negotiation and
    explicit joypad device selection on cores needing them.
    timing optionally records nominal AV rates and cumulative stereo audio
    callback frame counts at the supplied video checkpoints. No audio
    sample contents are read or retained. The existing default callback path
    is unchanged.
    """
    core=C.CDLL(str(core_path))
    format_=0
    pictures=[]
    failures=[]
    active=set()
    selected=[]
    audio_count=0
    directory=str(Path(directories).resolve()).encode() if directories is not None else None
    option_bytes={k.encode():v.encode() for k,v in options.items()}

    @ENV
    def environment(cmd,arg):
        nonlocal format_
        if directory is not None and cmd in (9,30,31):
            C.cast(arg,C.POINTER(C.c_char_p))[0]=directory
            return True
        if fullpath_contract and cmd in (11,16,18,35):
            return True
        if cmd==10:  # SET_PIXEL_FORMAT
            format_=C.cast(arg,C.POINTER(C.c_int))[0]
            return format_ in (0,1,2)
        if cmd==15:  # GET_VARIABLE (only caller-approved display options)
            variable=C.cast(arg,C.POINTER(Variable)).contents
            variable.value=option_bytes.get(variable.key)
            return variable.value is not None
        if cmd==17:  # GET_VARIABLE_UPDATE
            C.cast(arg,C.POINTER(C.c_bool))[0]=False
            return True
        if cmd==3:  # GET_CAN_DUPE
            C.cast(arg,C.POINTER(C.c_bool))[0]=True
            return True
        return False

    @VIDEO
    def video(data,width,height,pitch):
        if data is None:
            if not pictures:
                failures.append("duplicate frame before initial picture")
            else:
                pictures.append(pictures[-1])
            return
        if expected_format is not None and format_ != expected_format:
            failures.append(f"unexpected negotiated pixel format {format_}, expected {expected_format}")
            return
        if (width,height)!=geometry or pitch<width*(4 if format_==1 else 2):
            failures.append(f"unexpected video geometry {width}x{height}, pitch {pitch}")
            return
        pictures.append(convert(C.string_at(data,pitch*height),format_,width,height,pitch))

    @AUDIO
    def audio(left,right):
        nonlocal audio_count
        if timing is not None:audio_count+=1

    @BATCH
    def batch(ptr,count):
        nonlocal audio_count
        if timing is not None:audio_count+=count
        return count

    @POLL
    def poll():
        pass

    @INPUT
    def input_state(port,dev,index,ident):
        return int(port==0 and dev==1 and index==0 and ident in active)

    callbacks=[("retro_set_environment",ENV,environment),("retro_set_video_refresh",VIDEO,video),
               ("retro_set_audio_sample",AUDIO,audio),("retro_set_audio_sample_batch",BATCH,batch),
               ("retro_set_input_poll",POLL,poll),("retro_set_input_state",INPUT,input_state)]
    for name,kind,func in callbacks:
        method=getattr(core,name)
        method.argtypes=[kind]
        method.restype=None
        method(func)
    core.retro_api_version.restype=C.c_uint
    if core.retro_api_version()!=1:
        raise RuntimeError("libretro ABI version must be 1")
    for method in (core.retro_init,core.retro_deinit,core.retro_run,core.retro_unload_game):
        method.argtypes=[]
        method.restype=None
    core.retro_load_game.argtypes=[C.POINTER(Game)]
    core.retro_load_game.restype=C.c_bool
    core.retro_init()
    rom=rom_path.read_bytes()
    block=C.create_string_buffer(rom)
    fullpath=False
    if fullpath_contract:
        system=System()
        core.retro_get_system_info.argtypes=[C.POINTER(System)]
        core.retro_get_system_info.restype=None
        core.retro_get_system_info(C.byref(system))
        fullpath=system.fullpath
    info=Game(str(rom_path).encode(),None if fullpath else C.cast(block,C.c_void_p),
              0 if fullpath else len(rom),None)
    if not core.retro_load_game(C.byref(info)):
        core.retro_deinit()
        raise RuntimeError("core refused the original cartridge")
    try:
        if fullpath_contract or timing is not None:
            av=AV()
            core.retro_get_system_av_info.argtypes=[C.POINTER(AV)]
            core.retro_get_system_av_info.restype=None
            core.retro_get_system_av_info(C.byref(av))
            if timing is not None:
                timing.update(fps=av.timing.fps,sample_rate=av.timing.sample_rate,audio_counts=[])
        if fullpath_contract:
            core.retro_set_controller_port_device.argtypes=[C.c_uint,C.c_uint]
            core.retro_set_controller_port_device.restype=None
            core.retro_set_controller_port_device(0,1)
        for frame in range(frames):
            active=set(inputs(frame)) if inputs is not None else set()
            core.retro_run()
            if checkpoints is not None and frame in checkpoints:
                if not pictures: raise RuntimeError(f"no picture for requested checkpoint: {failures[:8]}")
                selected.append(pictures[-1])
                if timing is not None:timing["audio_counts"].append(audio_count)
    finally:
        core.retro_unload_game()
        core.retro_deinit()
    if failures or len(pictures)<8:
        raise RuntimeError(f"unexpected frontend output: {failures[:3]}, {len(pictures)} pictures")
    return selected if checkpoints is not None else pictures[-8:]


def canonical_dmg(rgb):
    # DMG hardware returns shade indices, not sRGB; rank exactly four
    # colors by luminance. A palette can be tinted but must remain ordered.
    colors=set(zip(rgb[::3],rgb[1::3],rgb[2::3]))
    if len(colors)!=4:
        raise RuntimeError(f"expected four rendered DMG shades, got {len(colors)}")
    ranked=sorted(colors,key=lambda c:299*c[0]+587*c[1]+114*c[2])
    lumas=[299*c[0]+587*c[1]+114*c[2] for c in ranked]
    if len(set(lumas))!=4:
        raise RuntimeError("DMG output palette has ambiguous shade ordering")
    lut={color:bytes((i*85,)*3) for i,color in enumerate(ranked)}
    return b"".join(lut[c] for c in zip(rgb[::3],rgb[1::3],rgb[2::3]))
