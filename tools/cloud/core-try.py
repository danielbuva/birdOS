#!/usr/bin/env python3
"""Start one libretro core with one file on a PC and keep its busiest picture.

    python3 tools/cloud/core-try.py CORE.so CONTENT PICTURE.png FRAMES

SYS names the BIOS folder. A core built with the host compiler from its
cores.lock revision is enough to show that it loads and draws; it says nothing
about speed or sound on the handheld. Cores that need the GPU only load.
Start and A are tapped now and then, to get past title screens.
"""
import ctypes as C, os, struct, sys, tempfile, zlib
core=C.CDLL(os.path.abspath(sys.argv[1])); path=sys.argv[2]; out=sys.argv[3]; frames=int(sys.argv[4])
ENV=C.CFUNCTYPE(C.c_bool,C.c_uint,C.c_void_p); VID=C.CFUNCTYPE(None,C.c_void_p,C.c_uint,C.c_uint,C.c_size_t)
AUD=C.CFUNCTYPE(None,C.c_int16,C.c_int16); BAT=C.CFUNCTYPE(C.c_size_t,C.c_void_p,C.c_size_t)
POLL=C.CFUNCTYPE(None); INP=C.CFUNCTYPE(C.c_int16,C.c_uint,C.c_uint,C.c_uint,C.c_uint)
LOG=C.CFUNCTYPE(None,C.c_int,C.c_char_p,C.c_void_p,C.c_void_p,C.c_void_p)
def log(level,fmt,a,b,c):
    if level<2: return
    text=fmt
    for v in (a,b,c)[:fmt.count(b'%s')]: text=text.replace(b'%s',C.string_at(v) if v else b'',1)
    print('LOG',level,text.decode(errors='replace').strip(),flush=True)
logger=LOG(log)
class LogCb(C.Structure): _fields_=[('log',LOG)]
class Var(C.Structure): _fields_=[('key',C.c_char_p),('value',C.c_void_p)]
defaults={}
keep=[C.create_string_buffer(os.environ.get('SYS',tempfile.gettempdir()).encode()),C.create_string_buffer(tempfile.mkdtemp().encode())]
sysdir,savedir=(C.addressof(b) for b in keep)
fmt=[0]; state={'n':0,'best':(0,None,None),'sound':0}
def env(cmd,data):
    cmd&=0xffff
    if cmd==16:
        p=C.cast(data,C.POINTER(Var)); i=0
        while p[i].key:
            defaults[p[i].key]=C.create_string_buffer(C.string_at(p[i].value).split(b'; ',1)[1].split(b'|')[0]); i+=1
        return True
    if cmd==15:
        v=C.cast(data,C.POINTER(Var))
        if v[0].key in defaults: v[0].value=C.addressof(defaults[v[0].key]); return True
        return False
    if cmd==27: C.cast(data,C.POINTER(LogCb))[0].log=logger; return True
    if cmd in (9,30): C.cast(data,C.POINTER(C.c_void_p))[0]=sysdir; return True
    if cmd==31: C.cast(data,C.POINTER(C.c_void_p))[0]=savedir; return True
    if cmd==10: fmt[0]=C.cast(data,C.POINTER(C.c_int))[0]; return True
    if cmd==3: C.cast(data,C.POINTER(C.c_bool))[0]=True; return True
    return False
def video(d,w,h,pitch):
    if not d or d==C.c_void_p(-1).value or not pitch or state['n']%20: return
    buf=C.string_at(d,pitch*h); step=4 if fmt[0]==1 else 2
    n=len({buf[y*pitch+x*step:y*pitch+x*step+step] for y in range(0,h,4) for x in range(0,w,4)})
    if n>=state['best'][0]: state['best']=(n,(buf,w,h,pitch),state['n'])
def batch(d,f):
    if not state['sound'] and any(C.string_at(d,f*4)): state['sound']=state['n'] or 1
    return f
def inp(port,dev,idx,ident):
    # Start and A tapped now and then, to get past title screens.
    n=state['n']
    return 1 if port==0 and dev==1 and ident in (3,8) and n>200 and n%180<8 else 0
cbs=[ENV(env),VID(video),AUD(lambda l,r:None),BAT(batch),POLL(lambda:None),INP(inp)]
for name,cb in zip(('environment','video_refresh','audio_sample','audio_sample_batch','input_poll','input_state'),cbs):
    getattr(core,'retro_set_'+name)(cb)
class Game(C.Structure): _fields_=[('path',C.c_char_p),('data',C.c_void_p),('size',C.c_size_t),('meta',C.c_char_p)]
class Info(C.Structure): _fields_=[('name',C.c_char_p),('ver',C.c_char_p),('ext',C.c_char_p),('fullpath',C.c_bool),('block',C.c_bool)]
info=Info(); core.retro_get_system_info(C.byref(info))
core.retro_init(); core.retro_load_game.restype=C.c_bool
raw=None; g=Game(path.encode(),None,0,None)
if not info.fullpath:
    raw=C.create_string_buffer(open(path,'rb').read(), os.path.getsize(path)); g=Game(path.encode(),C.cast(raw,C.c_void_p),len(raw),None)
ok=core.retro_load_game(C.byref(g)); print('loaded',ok,flush=True)
if not ok: sys.exit(2)
for i in range(frames):
    state['n']=i; core.retro_run()
n,frame,at=state['best']
print('colours',n,'at frame',at,'first sound',state['sound'])
if frame:
    buf,w,h,pitch=frame; rows=bytearray()
    for y in range(h):
        rows.append(0)
        if fmt[0]==1:
            line=buf[y*pitch:y*pitch+w*4]
            for x in range(w): rows+=bytes((line[x*4+2],line[x*4+1],line[x*4]))
        else:
            for p in struct.unpack_from('<%dH'%w,buf,y*pitch):
                rows+=bytes(((p>>11)<<3,((p>>5)&63)<<2,(p&31)<<3)) if fmt[0]==2 else bytes(((p>>10&31)<<3,(p>>5&31)<<3,(p&31)<<3))
    def chunk(t,d): return struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d))
    open(out,'wb').write(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(bytes(rows)))+chunk(b'IEND',b''))
