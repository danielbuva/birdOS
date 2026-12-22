import runpy,struct
from pathlib import Path
S=Path('/private/tmp/claude-501/s/450336337023/scratchpad'); B=Path('/Users/dani/birdOS/kernel/work/release-main/b13/boot')
Z=Path('/Users/dani/.claude/projects/-Users-dani-birdOS/72beaf66-ba3a-4fe8-8408-005e869efe3c/tool-results/mcp-hearthbot-blob-1797947425923-6t7ewj.bin')
f=runpy.run_path('/Users/dani/birdOS/kernel/rocknix/trim/check-release-boot.py')['fat32_prefix']
d=f(b'BIRDLAB',cluster=2); res,fs=32,1016; root=res+2*fs; nxt=3
append=[l for l in (B/'extlinux/extlinux.conf').read_text().splitlines() if 'APPEND' in l][0]
conf=lambda k:f'LABEL BIRD\n  LINUX /{k}\n  INITRD /INITRD\n  FDT /BOARD.DTB\n{append}\n'.encode()
def put(data):
    global nxt
    n=max(1,(len(data)+1023)//1024); first=nxt; nxt+=n
    for i in range(first,first+n):
        for t in (res,res+fs): struct.pack_into('<I',d,t*512+4*i,i+1 if i<first+n-1 else 0xfffffff)
    off=(root+(first-2)*2)*512
    d.extend(bytes(max(0,off+n*1024-len(d)))); d[off:off+len(data)]=data; return first
def ent(name,first,size,attr=0x20): return struct.pack('<11sB8xH4xHI',name,attr,first>>16,first&0xffff,size)
ex=put(bytes(1024)); files=[(b'ZSTD       ',Z.read_bytes()),(b'LZ4        ',(B/'KERNEL').read_bytes()),(b'INITRD     ',(B/'bird-initramfs.cpio.gz').read_bytes()),(b'BOARD   DTB',(B/'dtb.img').read_bytes())]
rows=b''.join(ent(n,put(b),len(b)) for n,b in files)+ent(b'EXTLINUX   ',ex,0,0x10)
d[root*512+32:root*512+32+len(rows)]=rows
sub=ent(b'.          ',ex,0,0x10)+ent(b'..         ',0,0,0x10)
for n,k in ((b'ARMZ    CON','ZSTD'),(b'ARML    CON','LZ4')): c=conf(k); sub+=ent(n,put(c),len(c))
o=(root+(ex-2)*2)*512; d[o:o+len(sub)]=sub
(S/'z/lab.img').write_bytes(d); print(len(d),nxt)
