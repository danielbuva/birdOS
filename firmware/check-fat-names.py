#!/usr/bin/env python3
"""Read-only: report duplicate 8.3 names in any directory of a FAT16/32 image (sector 0 = BPB)."""
import struct,sys
d=open(sys.argv[1],'rb').read()
bps,spc,res,nf,re,ts,_,spf16=struct.unpack_from('<HBHBHHBH',d,11)
ts32,spf32=struct.unpack_from('<I',d,32)[0],struct.unpack_from('<I',d,36)[0]
root=struct.unpack_from('<I',d,44)[0]
spf=spf16 or spf32; fat=res*bps; rootsec=res+nf*spf; rs=(re*32+bps-1)//bps; data=rootsec+rs
n=((ts or ts32)-data)//spc; f32= spf16==0
def nxt(c):
    return struct.unpack_from('<I',d,fat+4*c)[0]&0xfffffff if f32 else struct.unpack_from('<H',d,fat+2*c)[0]
def chain(c):
    o=b'';end=0xffffff8 if f32 else 0xfff8
    while 2<=c<end:
        p=(data+(c-2)*spc)*bps;o+=d[p:p+spc*bps];c=nxt(c)
    return o
bad=dirs=files=0
def walk(buf,path):
    global bad,dirs,files
    dirs+=1;seen={};l=''
    for i in range(0,len(buf),32):
        e=buf[i:i+32]
        if e[0]==0:break
        if e[0]==0xe5:l='';continue
        a=e[11]
        if a==15:
            u=(e[1:11]+e[14:26]+e[28:32]).decode('utf-16le','replace').split('\0')[0];l=u+l;continue
        if a&8:l='';continue
        s=e[:11];name=l or s.decode('latin1');l=''
        if s in (b'.          ',b'..         '):continue
        files+=1
        if s in seen:bad+=1;print('DUP',path,s,seen[s],'|',name)
        seen[s]=name
        c=struct.unpack_from('<H',e,26)[0]|((struct.unpack_from('<H',e,20)[0]<<16) if f32 else 0)
        if a&16:walk(chain(c),path+'/'+name)
walk(chain(root) if f32 else d[rootsec*bps:data*bps],'')
print('fat32' if f32 else 'fat16','dirs',dirs,'entries',files,'dups',bad)
sys.exit(bool(bad))
