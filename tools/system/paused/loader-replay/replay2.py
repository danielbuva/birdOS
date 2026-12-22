import sys,os,fcntl,struct
from pathlib import Path
sys.path.insert(0,'/p'); import offline as u
flash=Path('/m'); rel=flash/'bird-releases'; print(os.listdir(rel))
def frag(p):
    f=open(p,'rb'); n=os.fstat(f.fileno()).st_size; bs=struct.unpack('i',fcntl.ioctl(f,2,b'\0'*4))[0]; last=None; runs=[]
    for i in range((n+bs-1)//bs):
        b=struct.unpack('i',fcntl.ioctl(f,1,struct.pack('i',i)))[0]
        if last is None or b!=last+1: runs.append([b,0])
        runs[-1][1]+=1; last=b
    return len(runs),runs[:12]
for r in sorted(rel.iterdir()):
    for n in ('KERNEL','bird-initramfs.cpio.gz','dtb.img'): print(r.name,n,*frag(r/n))
new=u.inventory(Path('/t'),managed=None)
import shutil
shutil.rmtree(rel/'v0.1.0-alpha.1-if50566a',ignore_errors=True); u.sync_volume(flash)
name=[l.split('\t')[1] for l in open('/t/deploy-manifest.tsv').read().splitlines() if l.startswith('release')][0]
if os.environ.get('CHOP'):
    z=flash/'zz'; z.mkdir(); k=0
    try:
        while 1: (z/f'{k:05}').write_bytes(b'x'*131072); k+=1
    except OSError: pass
    os.sync()
    for i in range(0,k,2): (z/f'{i:05}').unlink()
    u.sync_volume(flash); print('chopped',k)
u.stage(Path('/t'),rel/name,new,lambda s:None)
u.publish(rel/name/u.SELECTOR,flash/u.SELECTOR,new[u.SELECTOR],flash/'extlinux'/u.SCRATCH)
for n in ('KERNEL','bird-initramfs.cpio.gz','dtb.img','extlinux/extlinux.conf','bird-rescue'): print('NEW',n,*frag(rel/name/n))
print('sel',*frag(flash/u.SELECTOR)); print(open(flash/u.SELECTOR).read()[:200])
