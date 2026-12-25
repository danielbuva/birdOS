"""Check the exact known source-built Image and paired output as inert bytes."""
from pathlib import Path
import ctypes,hashlib,runpy,struct,sys
recipe,image,packed=map(Path,sys.argv[1:])
expected=image.read_bytes(); data=packed.read_bytes()
pair=runpy.run_path(str(recipe/'pair.py')); branch=runpy.run_path(str(recipe/'branch.py'))
assert data[:16]==pair['MARK'] and len(data)>=64
size,cut,n0,n1=struct.unpack_from('<4I',data,16)
checks=struct.unpack_from('<4Q',data,32)
assert size==len(expected) and 0<cut<size and cut%4==0
assert n0>0 and n1>0 and n0+n1==len(data)-64
turn=pair['TURN']; even=min(n0,n1)//turn*turn
parts=[bytearray(),bytearray()]; pos=64
for _ in range(even//turn):
 for p in parts:p.extend(data[pos:pos+turn]);pos+=turn
parts[0].extend(data[pos:pos+n0-even]);pos+=n0-even
parts[1].extend(data[pos:pos+n1-even]);pos+=n1-even
assert pos==len(data) and tuple(map(len,parts))==(n0,n1)
assert [pair['xxh64'](data[:32]+p) for p in parts]==list(checks[:2])
lib=ctypes.CDLL('libbrotlidec.so.1')
fn=lib.BrotliDecoderDecompress
fn.argtypes=[ctypes.c_size_t,ctypes.c_void_p,ctypes.POINTER(ctypes.c_size_t),ctypes.c_void_p]
fn.restype=ctypes.c_int
output=[]
for p,n in zip(parts,(cut,size-cut)):
 room=ctypes.c_size_t(n);out=ctypes.create_string_buffer(n)
 inp=ctypes.create_string_buffer(bytes(p),len(p))
 assert fn(len(p),inp,ctypes.byref(room),out)==1 and room.value==n
 output.append(out.raw)
decoded=branch['change'](b''.join(output),-1)
assert decoded==expected
print('equal bytes',len(decoded),'sha256',hashlib.sha256(decoded).hexdigest(),'packed bytes',len(data),'pieces',n0,n1,'cut',cut,'diff',abs(n0-n1))
