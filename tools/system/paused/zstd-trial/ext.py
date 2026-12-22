import fcntl,struct,os
p='/run/bird-data/Bird/lab/z.img'; f=open(p,'rb'); n=os.fstat(f.fileno()).st_size; bs=struct.unpack('i',fcntl.ioctl(f,2,b'\0'*4))[0]
b=[struct.unpack('i',fcntl.ioctl(f,1,struct.pack('i',i)))[0] for i in range(n//bs)]
one=all(y==x+1 for x,y in zip(b,b[1:])); lba=294912+b[0]*(bs//512); print(bs,b[0],'one piece',one,'lba',lba)
import hashlib
r=open('/dev/mmcblk0','rb'); r.seek(lba*512); h=hashlib.sha256()
left=n
while left: c=r.read(min(left,1<<20)); h.update(c); left-=len(c)
print('raw',h.hexdigest())
