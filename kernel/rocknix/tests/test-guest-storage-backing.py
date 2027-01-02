#!/usr/bin/env python3
"""AA6: ordinary matched virtual storage observations, not latency or V4 gates."""
from pathlib import Path
import os, subprocess, tempfile, shutil, hashlib, re, lzma

storage_tools = os.environ.get("BIRD_STORAGE_TOOLS")
if not storage_tools:
    print("SKIP: pinned storage tools require BIRD_STORAGE_TOOLS")
    raise SystemExit(77)
t = Path(storage_tools).resolve()
modules = {
    "virtio_mmio": ("drivers/virtio", "15987e9be92b5a5c2135eb9ae2c054d26599ed65066b077cc221eb1bd7f703ed"),
    "virtio_blk": ("drivers/block", "58b268f86b37bdd8a7745c5e3fbe8d3422b8d990f15aeff26551d73d47440935"),
    "squashfs": ("fs/squashfs", "693884042f7865415b60e7b592d4e82843191b345ea8c811e12ee864abe4422e"),
}
for name, sha in {
    "usr/sbin/mke2fs": "14d64b707e37214aff4568470bb4d908232370684c7eff05465d78116c2c9c67",
    "usr/sbin/dumpe2fs": "d5f2ecf4b1c07e77a7940cf8c92329276125de9ad505dc1815ffd84f924958c1",
    "usr/bin/mksquashfs": "ea9ac9b6697186082d68b88cb20a747bc981bfbb6cf383233eb22532bf53d0ec",
}.items():
    assert hashlib.sha256((t/"root"/name).read_bytes()).hexdigest() == sha, name

from guest_memory_runner import guest_tools,prepare_guest,HERE,KIT
cc,qemu,kernel,busybox,cpio,data=guest_tools()
flags=['-std=gnu11','-O1','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-I',KIT,'-static','-fno-pie','-no-pie','-DBIRD_FIRST_PICTURE','-DBIRD_GUEST_PEAK_RSS','-DBIRD_GUEST_CAPACITY']
with tempfile.TemporaryDirectory(prefix='bird-storage-compare-') as temp:
 work=Path(temp); source=work/'files';source.mkdir()
 exe=source/'calculator'
 subprocess.run([*cc,*flags,HERE/'calculator-first-picture-host.c',KIT/'bird-kit.c',KIT/'qrcodegen.c','-o',exe],check=True)
 root=t/'root'; lib=root/'usr/lib/x86_64-linux-gnu'; disk_env={**os.environ,'LD_LIBRARY_PATH':str(lib),'E2FSPROGS_FAKE_TIME':'1760000000'}
 ext=work/'ext4.img';sq=work/'squashfs.img'
 with ext.open('xb') as f:f.truncate(16*1024*1024)
 subprocess.run([root/'usr/sbin/mke2fs','-q','-t','ext4','-F','-b','4096','-m','0','-d',source,ext],env=disk_env,check=True)
 subprocess.run([root/'usr/bin/mksquashfs',source,sq,'-noappend','-processors','1','-comp','xz','-mkfs-time','1760000000','-all-time','1760000000','-no-progress'],env=disk_env,check=True)
 result=subprocess.check_output([root/'usr/sbin/dumpe2fs','-h',ext],env=disk_env,text=True,stderr=subprocess.DEVNULL)
 blocks=int(re.search(r'^Block count:\s*(\d+)',result,re.M)[1]);free=int(re.search(r'^Free blocks:\s*(\d+)',result,re.M)[1])
 print('STORAGE_SIZES',exe.stat().st_size,hashlib.sha256(exe.read_bytes()).hexdigest(),sq.stat().st_size,ext.stat().st_size,(blocks-free)*4096,flush=True)
 common=work/'common';prepare_guest(common,busybox)
 (common/'source').mkdir();(common/'mods').mkdir();(common/'sys').mkdir()
 for name, (folder, sha) in modules.items():
  module = t/"kernel-package/usr/lib/modules/6.12.117+deb13-cloud-arm64/kernel"/folder/f"{name}.ko.xz"
  data_bytes = lzma.decompress(module.read_bytes())
  assert hashlib.sha256(data_bytes).hexdigest() == sha, name
  (common/"mods"/f"{name}.ko").write_bytes(data_bytes)
 initbase='''#!/bin/busybox sh
set -eu
/bin/busybox --install -s /bin
export PATH=/bin LC_ALL=C KIT_WORDS=/fixture/words KIT_LAYOUT=/fixture/layout KIT_LAYOUT_STYLE=/fixture/style KIT_LANGUAGE=en
mount -t devtmpfs dev /dev
mount -t proc proc /proc
mount -t sysfs sysfs /sys
[ "$(uname -m)" = aarch64 ]
[ "$(uname -r)" = 6.12.117+deb13-cloud-arm64 ]
for m in virtio_mmio virtio_blk squashfs; do insmod /mods/$m.ko; done
memory() {
  awk -v stage="$1" '/^(MemTotal|MemAvailable|Cached|Shmem|SReclaimable|Slab):/ {
    sub(/:$/, "", $1); print "memory", stage, $1, $2
  }' /proc/meminfo
}
disk_reads() {
  for node in /sys/block/vd*; do
    # First and third fields: completed reads and 512-byte sectors read.
    awk -v stage="$1" -v disk="$(cat "$node/size")" '{print "reads",stage,disk,$1,$3}' "$node/stat"
  done
}
memory before_mount
disk_reads before_mount
for node in /sys/block/vd*; do
  echo "DISK ${node##*/} $(cat "$node/size")"
done
'''
 output='''[ -x /source/calculator ]
memory after_mount
disk_reads after_mount
for rep in 1 2 3; do
  echo "REP $rep"
  /source/calculator /out/frame.raw
  [ "$(wc -c </out/frame.raw)" = 1382400 ]
  sha256sum /out/frame.raw
  rm /out/frame.raw
  memory after_exit
  disk_reads "after_$rep"
done
echo STORAGE_OK
poweroff -f
'''
 observed=[]
 for mib in (1024,2048):
  for mode in ('ram','ext4','squashfs'):
   print(f'ARM {mib} {mode}',flush=True)
   r=work/'root';shutil.copytree(common,r)
   setup=''
   if mode=='ram':shutil.copy(exe,r/'source/calculator')
   elif mode=='ext4':
    setup=f'for node in /sys/block/vd*; do if [ "$(cat "$node/size")" = "{ext.stat().st_size//512}" ]; then mount -t ext4 -o ro,noload /dev/${{node##*/}} /source; fi; done\n'
   else:
    setup=f'for node in /sys/block/vd*; do if [ "$(cat "$node/size")" = "{sq.stat().st_size//512}" ]; then mount -t squashfs -o ro /dev/${{node##*/}} /source; fi; done\n'
   (r/'init').write_text(initbase+setup+output);(r/'init').chmod(0o755)
   initrd=work/'initrd'
   with initrd.open('wb') as out:
    subprocess.run([cpio,'-0o','-H','newc','--quiet','--owner=0:0'],cwd=r,input=subprocess.check_output(['find','.','-print0'],cwd=r),stdout=out,check=True)
   run=subprocess.run([qemu,'-L',data,'-M','virt','-accel','tcg','-cpu','cortex-a53','-smp','1','-m',str(mib),'-nic','none','-nographic','-no-reboot','-kernel',kernel,'-initrd',initrd,'-append','console=ttyAMA0 quiet panic=-1',
    '-drive',f'file={ext},if=none,format=raw,readonly=on,id=ext','-device','virtio-blk-device,drive=ext',
    '-drive',f'file={sq},if=none,format=raw,readonly=on,id=sq','-device','virtio-blk-device,drive=sq'],stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=180)
   print(run.stdout,flush=True)
   assert run.returncode==0 and 'STORAGE_OK' in run.stdout,(run.returncode,run.stderr)
   digests=re.findall(r'^([0-9a-f]{64})  /out/frame.raw\r?$',run.stdout,re.M)
   assert len(digests)==3 and len(set(digests))==1
   assert digests[0] == next(row.split("\t")[3] for row in
                            (HERE/"first-picture-guest-memory.tsv").read_text().splitlines()
                            if row.startswith("calculator\t720x480\t"))
   fields = {}
   for scope, key, value in re.findall(r"^capacity (process|system) (\w+) (\d+)\r?$", run.stdout, re.M):
    fields.setdefault((scope, key), []).append(int(value))
   for scope, keys in (("process", ("Rss","Pss","Pss_Anon","Pss_File","Pss_Shmem","Private_Clean","Private_Dirty","Swap")),
                       ("system", ("MemTotal","MemAvailable","Cached","Shmem","SReclaimable","Slab"))):
    assert all(len(fields.get((scope,key), [])) == 3 for key in keys), (scope, fields)
   assert fields["process","Swap"] == [0,0,0]
   assert all(x > 0 for x in fields["process","Pss"])
   observed.append(digests[0])
   shutil.rmtree(r)
 assert len(set(observed))==1
 print('PASS six matched fresh guest runs, three exact pictures per arm',observed[0])
