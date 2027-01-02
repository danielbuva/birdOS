# SPDX-License-Identifier: GPL-2.0-or-later
"""Reference decode of original cartridge's straight-line write witness.

Not a CP1610 emulator, interrupt implementation, STIC timing model, or BIOS.
Decode only the documented instructions used by the generated fixture, and
derive its logical picture from decoded words, not from the fixture emitter.
"""
import struct

ROMBASE = 0x5000
W, H = 159, 96


def decode_setup(data):
    assert len(data) == 8192
    rom = struct.unpack(">4096H", data)
    def pointer(index):
        assert rom[index] < 256 and rom[index+1] < 256
        return rom[index] | rom[index+1] << 8
    def body(addr, terminal):
        pos = addr-ROMBASE
        r0 = 0
        writes = []
        reads = []
        assert 0 <= pos < len(rom)
        for _ in range(1024):
            op = rom[pos]
            if op == terminal:
                return writes, reads, pos, r0
            if op == 0x2b8:
                r0 = rom[pos+1]
                pos += 2
            elif op == 0x240:
                writes.append((rom[pos+1], r0))
                pos += 2
            elif op == 0x280:
                reads.append(rom[pos+1])
                pos += 2
            elif op in (2, 3):
                pos += 1
            else:
                raise AssertionError((hex(addr), pos, hex(op)))
        raise AssertionError("fixture did not terminate its straight-line block")
    # Decode the public cartridge header, including its documented split-byte pointers.
    assert rom[12] == 0x3c0
    assert pointer(0) == pointer(2) == pointer(6)
    assert rom[pointer(10)-ROMBASE] == 127
    assert rom[pointer(4)-ROMBASE] == 3
    first, r, end, _ = body(pointer(4), 0x220)
    assert not r and rom[end-1:end+2] == (2, 0x220, 1)
    assert [a for a,v in first[:-2]] == list(range(0x200, 0x2f0))
    assert [a for a,v in first[-2:]] == [0x100, 0x101]
    ptr = first[-2][1] | first[-1][1] << 8
    second, r, _, _ = body(ptr, 0xaf)
    assert [a for a,v in second[-2:]] == [0x100, 0x101]
    third, reads, _, _ = body(second[-2][1] | second[-1][1] << 8, 0xaf)
    assert third == [(0x20, 0)] and not reads
    assert sum(a == 0x20 for a,v in second) == 1
    # Registers are programmed before the display handshake and graphics
    # transfer is afterward. This checks ordering only, not physical timing.
    strobe = next(i for i,(address,_) in enumerate(second) if address==0x20)
    assert all(a < 0x40 for a,v in second[:strobe])
    assert [a for a,v in second[strobe+1:-2]] == list(range(0x3800,0x3820))
    memory = dict(first + second + third)
    fgbg = 0x21 in dict(second)
    assert (not r if fgbg else r == [0x21])
    assert all(memory[a] == 0 for a in (0x30, 0x31, 0x32))
    return memory, fgbg, len(first)+len(second)+len(third)


def decode_picture(memory, fgbg):
    image = bytearray(W*H)
    mask = [False]*(W*H)
    stack = 0
    for index in range(240):
        card = memory[0x200+index]
        cx,cy = (index%20)*8,(index//20)*8
        square = not fgbg and card & 0x1800 == 0x1000
        if square:
            quad = [card & 7, (card>>3)&7, (card>>6)&7, ((card>>9)&3)|((card>>11)&4)]
        else:
            assert card & 0x800 # GRAM, no GROM data
            tile = (card>>3)&0x3f
            foreground = card & 7
            if fgbg:
                background = ((card>>9)&3) | ((card>>11)&4) | ((card>>9)&8)
            else:
                foreground |= (card>>9)&8
                if card & 0x2000:
                    stack = (stack+1)%4
                background = memory[0x28+stack]&15
        for y in range(8):
            for x in range(8):
                if cx+x >= W:
                    continue
                if square:
                    color = quad[(2*(y//4)) + x//4]
                    on = color != 7
                    if not on: color = memory[0x28+stack]&15
                else:
                    row = memory[0x3800+tile*8+y] & 255
                    on = bool(row & (0x80 >> x))
                    color = foreground if on else background
                p = (cy+y)*W+cx+x
                image[p] = color
                mask[p] = on
    # The fixture only uses nonoverlapping objects with ordinary logical
    # 1x vertical scale, no clipping. Reject unsupported object settings.
    for i in reversed(range(8)):
        xr = memory[i]
        if not xr & 0x200:
            continue
        yr, attr = memory[8+i], memory[16+i]
        assert yr & 0x380 == 0x100 and attr & 0x800
        x0,y0=(xr&255)-8,(yr&127)-8
        xscale = 2 if xr&0x400 else 1
        tile=(attr>>3)&0x3f
        color=(attr&7)|((attr>>9)&8)
        for y in range(8):
            row=memory[0x3800+tile*8+(7-y if yr&0x800 else y)]
            for x in range(8):
                if not row & (1 << (x if yr&0x400 else 7-x)):
                    continue
                for k in range(xscale):
                    px,py=x0+x*xscale+k,y0+y
                    assert 0<=px<W and 0<=py<H
                    p=py*W+px
                    if not (attr & 0x2000 and mask[p]):
                        image[p]=color
    return bytes(image)


def native_capture(core, path, count=240, late=4, input_schedule=(), timing_frames=0):
    """Native libretro stand-in, public API only; no core internals/firmware."""
    import ctypes as C
    from pathlib import Path
    class Game(C.Structure):
        _fields_ = [('path', C.c_char_p), ('data', C.c_void_p), ('size', C.c_size_t), ('meta', C.c_char_p)]
    class System(C.Structure):
        _fields_ = [('name', C.c_char_p), ('version', C.c_char_p), ('extensions', C.c_char_p),
                    ('fullpath', C.c_bool), ('block_extract', C.c_bool)]
    ENV=C.CFUNCTYPE(C.c_bool,C.c_uint,C.c_void_p)
    VIDEO=C.CFUNCTYPE(None,C.c_void_p,C.c_uint,C.c_uint,C.c_size_t)
    AUDIO=C.CFUNCTYPE(None,C.c_int16,C.c_int16)
    BATCH=C.CFUNCTYPE(C.c_size_t,C.c_void_p,C.c_size_t)
    POLL=C.CFUNCTYPE(None)
    INPUT=C.CFUNCTYPE(C.c_int16,C.c_uint,C.c_uint,C.c_uint,C.c_uint)
    lib=C.CDLL(str(Path(core).resolve()))
    fmt=[0]
    audio_count=[0]
    captured=[]
    held=[set(),set()]
    selected=[]
    errors=[]
    directory=str(path.parent.resolve()).encode()
    def env(cmd,data):
        if cmd == 10:
            fmt[0]=C.cast(data,C.POINTER(C.c_uint))[0]
            return fmt[0] == 1  # XRGB8888, explicit ivemu geometry contract
        if cmd in (9,30,31):
            C.cast(data,C.POINTER(C.c_char_p))[0]=directory
            return True
        if cmd in (3,17):
            C.cast(data,C.POINTER(C.c_bool))[0]=cmd==3
            return True
        return cmd in (11,16,18,35)
    def video(data,width,height,pitch):
        if not data:
            return
        if (width,height,fmt[0]) != (352,224,1) or pitch < 352*4:
            errors.append((width,height,pitch,fmt[0]))
            return
        # ivemu's published uncropped geometry: 320x192 active inside
        # 16-pixel margins on all sides. Score only 159 logical columns.
        # We capture all four samples for each logical point, not one corner.
        raw = b''.join(C.string_at(data+(16+y)*pitch+16*4,318*4)
                       for y in range(192))
        captured[:] = [raw]
    def audio(*_):
        if timing_frames: audio_count[0]+=1
    def batch(_,n):
        if timing_frames: audio_count[0]+=n
        return n
    callbacks=(ENV(env),VIDEO(video),AUDIO(audio),BATCH(batch),
               POLL(lambda:None),INPUT(lambda port,device,index,button: int(port < 2 and device == 1 and index == 0 and button in held[port])))
    for name, cb in zip(("environment","video_refresh","audio_sample","audio_sample_batch","input_poll","input_state"),callbacks):
        f=getattr(lib,"retro_set_"+name)
        f.argtypes=[type(cb)];f(cb)
    lib.retro_api_version.restype=C.c_uint
    assert lib.retro_api_version()==1
    lib.retro_get_system_info.argtypes=[C.POINTER(System)]
    info=System();lib.retro_get_system_info(C.byref(info))
    raw=path.read_bytes();buf=C.create_string_buffer(raw)
    game=Game(str(path.resolve()).encode(), None if info.fullpath else C.cast(buf,C.c_void_p),
              0 if info.fullpath else len(raw),None)
    lib.retro_load_game.argtypes=[C.POINTER(Game)];lib.retro_load_game.restype=C.c_bool
    lib.retro_init()
    loaded=False
    try:
        loaded=lib.retro_load_game(C.byref(game))
        assert loaded,"stand-in refused original cartridge"
        if timing_frames:
            assert not input_schedule
            class Geometry(C.Structure):
                _fields_=[(k,C.c_uint) for k in ('base_width','base_height','max_width','max_height')]+[('aspect_ratio',C.c_float)]
            class Timing(C.Structure):
                _fields_=[('fps',C.c_double),('sample_rate',C.c_double)]
            class AV(C.Structure):
                _fields_=[('geometry',Geometry),('timing',Timing)]
            lib.retro_get_system_av_info.argtypes=[C.POINTER(AV)]
            av=AV()
            lib.retro_get_system_av_info(C.byref(av))
            for _ in range(count):
                lib.retro_run()
            audio_count[0]=0
            for _ in range(timing_frames):
                captured.clear()
                lib.retro_run()
                assert captured and not errors,errors[:3]
                selected.append((captured[-1],audio_count[0]))
            return av.timing.fps,av.timing.sample_rate,selected
        if input_schedule:
            lib.retro_set_controller_port_device.argtypes=[C.c_uint,C.c_uint]
            for port in range(2):
                lib.retro_set_controller_port_device(port,1)
            for _ in range(count):
                lib.retro_run()
            for buttons, duration in input_schedule:
                held[:] = [set(ids) for ids in buttons]
                captured.clear()
                for _ in range(duration):
                    lib.retro_run()
                assert captured and not errors, errors[:3]
                selected.append(captured[-1])
            return selected
        for frame in range(count):
            lib.retro_run()
            if frame >=count-late:
                assert captured and not errors,errors[:3]
                selected.append(captured[-1])
        assert len(selected)==late
        assert all(x==selected[0] for x in selected), "late static frames differ"
        return selected
    finally:
        if loaded:lib.retro_unload_game()
        lib.retro_deinit()


def compare_native(frame, gold, palette, reverse):
    """One shared bijection across cases and runs; no arbitrary per-case tint."""
    import sys
    assert len(frame)==318*192*4 and len(gold)==W*H
    for y in range(H):
        for x in range(W):
            value=gold[y*W+x]
            for dy in (0,1):
                for dx in (0,1):
                    i=((2*y+dy)*318+2*x+dx)*4
                    pixel=int.from_bytes(frame[i:i+4],sys.byteorder)&0xffffff
                    assert palette.setdefault(value,pixel)==pixel,(x,y,value,pixel)
                    assert reverse.setdefault(pixel,value)==value,(x,y,value,pixel)
    return W*H*4
