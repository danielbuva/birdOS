"""play.py CORE.so ROM SAVEDIR FRAMES RAMOUT  - one session, saves handled as RetroArch does (birdArch's bird-pair rules left out)."""
import ctypes as C, os, sys, json
core=C.CDLL(sys.argv[1]); rom=sys.argv[2]; sd=sys.argv[3]; frames=int(sys.argv[4]); opts=json.loads(os.environ.get('OPTS','{}'))
ENV=C.CFUNCTYPE(C.c_bool,C.c_uint,C.c_void_p); VID=C.CFUNCTYPE(None,C.c_void_p,C.c_uint,C.c_uint,C.c_size_t)
AUD=C.CFUNCTYPE(None,C.c_int16,C.c_int16); BAT=C.CFUNCTYPE(C.c_size_t,C.c_void_p,C.c_size_t)
POLL=C.CFUNCTYPE(None); INP=C.CFUNCTYPE(C.c_int16,C.c_uint,C.c_uint,C.c_uint,C.c_uint)
class Var(C.Structure): _fields_=[('key',C.c_char_p),('value',C.c_void_p)]
class Info(C.Structure): _fields_=[('path',C.c_char_p),('data',C.c_void_p),('size',C.c_size_t),('meta',C.c_char_p)]
class Sys(C.Structure): _fields_=[('n',C.c_char_p),('v',C.c_char_p),('e',C.c_char_p),('full',C.c_bool),('blk',C.c_bool)]
d={}; keep=[C.create_string_buffer(os.environ.get('SYS','/tmp/w/t/sys').encode()),C.create_string_buffer(sd.encode())]
def env(cmd,data):
    cmd&=0xffff
    if cmd==16:
        p=C.cast(data,C.POINTER(Var)); i=0
        while p[i].key:
            k=p[i].key; v=C.string_at(p[i].value).split(b'; ',1)[1].split(b'|')[0]
            d[k]=C.create_string_buffer(opts.get(k.decode(),v.decode()).encode()); i+=1
        return True
    if cmd==15:
        v=C.cast(data,C.POINTER(Var))
        if v[0].key in d: v[0].value=C.addressof(d[v[0].key]); return True
        return False
    if cmd==9: C.cast(data,C.POINTER(C.c_void_p))[0]=C.addressof(keep[0]); return True
    if cmd==31: C.cast(data,C.POINTER(C.c_void_p))[0]=C.addressof(keep[1]); return True
    if cmd==10: return True
    if cmd==3: C.cast(data,C.POINTER(C.c_bool))[0]=True; return True
    return False
cb=[ENV(env),VID(lambda *a:None),AUD(lambda *a:None),BAT(lambda p,n:n),POLL(lambda:None),INP(lambda *a:0)]
for n,c in zip(('environment','video_refresh','audio_sample','audio_sample_batch','input_poll','input_state'),cb): getattr(core,'retro_set_'+n)(c)
core.retro_get_memory_data.restype=C.c_void_p; core.retro_get_memory_size.restype=C.c_size_t
core.retro_init(); s=Sys(); core.retro_get_system_info(C.byref(s))
blob=open(rom,'rb').read(); buf=C.create_string_buffer(blob,len(blob))
i=Info(rom.encode(),None if s.full else C.addressof(buf),0 if s.full else len(blob),None)
core.retro_load_game.restype=C.c_bool; assert core.retro_load_game(C.byref(i)),'load'
stem=os.path.join(sd,os.path.splitext(os.path.basename(rom))[0]); log={}
for kind,ext in ((0,'.srm'),(1,'.rtc')):
    p=core.retro_get_memory_data(kind); n=core.retro_get_memory_size(kind); log['at_load'+ext]=n
    if p and n and os.path.exists(stem+ext):
        b=open(stem+ext,'rb').read()[:n]; C.memmove(p,b,len(b))
for f in range(frames):
    core.retro_run()
    if f%8==7:
        q=core.retro_get_memory_data(2)
        if q and C.string_at(q,16)[int(os.environ.get('DONE','2'))]==0x77: break
for _ in range(90): core.retro_run()
w=core.retro_get_memory_data(2); open(sys.argv[5],'wb').write(C.string_at(w,core.retro_get_memory_size(2) or 0x2000))
for kind,ext in ((0,'.srm'),(1,'.rtc')):
    p=core.retro_get_memory_data(kind); n=core.retro_get_memory_size(kind); log['at_save'+ext]=n
    if p and n: open(stem+ext,'wb').write(C.string_at(p,n))
core.retro_unload_game(); core.retro_deinit(); print(json.dumps(log)); sys.stdout.flush(); os._exit(0)
