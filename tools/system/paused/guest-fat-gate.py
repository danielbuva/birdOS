"""guest.py seq|IMAGE... : run /init's own check_disks on test cards, new early base, build 13 card."""
import runpy,sys,zlib,tempfile,subprocess,shutil,re
from pathlib import Path
S=Path('/private/tmp/claude-501/s/450336337023/scratchpad')
M=runpy.run_path('/Users/dani/.codex/worktrees/fatgate/birdOS/kernel/rocknix/trim/check-release-boot.py'); g=M['make_overlay'].__globals__; old=g['extract']
def extract(p,name):
    d=p.read_bytes()
    while d:
        o=zlib.decompressobj(31); o.decompress(d); rest=o.unused_data
        with tempfile.NamedTemporaryFile() as t:
            t.write(d[:len(d)-len(rest)]); t.flush()
            try: return old(Path(t.name),name)
            except Exception as e: err=e
        d=rest.lstrip(b'\0')
    raise err
g['extract']=extract
root=S/'seal/root'; shutil.rmtree(S/'seal/root',ignore_errors=True); shutil.copytree('/Users/dani/birdOS/kernel/work/release-main/b13/boot',root/'card'); shutil.copy(root/'card/deploy-manifest.tsv',root)
f=root/'card/bird-initramfs.cpio.gz'; f.chmod(0o644); a=f.read_bytes(); b=(S/'seal/base13.gz').read_bytes(); assert a.startswith(b)
tail=a[len(b):].lstrip(b'\0'); n=(S/'seal/base.gz').read_bytes(); f.write_bytes(n+bytes(-len(n)%512)+tail)
START=b'''
N=100
say() { N=$((N + 1)); echo "GG$N|$*" >/dev/kmsg; }
start() {
    boot=LABEL=BIRD; RUN_FSCK_DISKS=" LABEL=BIRD"; : >/dev/fsck.log
    "$B" sync; echo 3 >/proc/sys/vm/drop_caches
    read -r _ _ before _ </sys/block/loop1/stat
    check_disks
    read -r _ _ after _ </sys/block/loop1/stat
    say "START $1: FSCK_RET=$FSCK_RET sectors=$((after - before))"
    while read -r line; do say "   | $line"; done </dev/fsck.log
}
'''
C=g['CHECK'].replace(b'\nset -e\n',b'\nset -e\n',1)
C=C.replace(b'[ "$(cat /test-panel/brightness)" = 250 ]\n[ "$(cat /test-panel/bl_power)" = 0 ]\n',b'')
i=C.index(b'read -r _ _ before _'); j=C.index(b'if [ -x /lib/ld-musl',i)
def boot(check,img=None):
    g['CHECK']=check; rel,data=M['make_overlay'](root)
    if img:
        data=bytearray(data); r=M['record']; e=r('TRAILER!!!'); k=data.rindex(e); data=data[:k]+r('test2.img',img)+e; data+=bytes(-len(data)%512)
    (S/'seal/i.cpio').write_bytes(data)
    import time
    p=subprocess.Popen(["qemu-system-aarch64","-machine","virt,gic-version=3","-cpu","cortex-a53","-m","1024","-smp","2","-nodefaults","-nographic","-monitor","stdio","-nic","none","-kernel",str(S/'Image13'),"-initrd",str(S/'seal/i.cpio'),"-append","rdinit=/bird-check panic=0 boot=LABEL=BIRD disk=FILE=BIRD-STORAGE bird_release="+rel+" quiet printk.devkmsg=on"],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,text=True)
    time.sleep(25); p.stdin.write('pmemsave 0x40000000 0x40000000 "%s"\n'%(S/'seal/mem.bin')); p.stdin.flush(); time.sleep(6); p.stdin.write('quit\n'); p.stdin.flush(); p.wait(10)
    m=(S/'seal/mem.bin').read_bytes(); seen={}
    for x in re.finditer(rb'GG(\d+)\|([\x20-\x7e]*)',m): seen.setdefault(int(x[1]),x[2].decode())
    print('\n'.join(seen[k] for k in sorted(seen)) or 'NO OUTPUT'); (S/'seal/mem.bin').unlink()
if sys.argv[1]=='seq':
    seq=START+b'''
start "1 fresh card"
start "2 unchanged"
start "3 unchanged"
"$B" mkdir -p /w; "$B" mount -t vfat -o ro /dev/loop1 /w; for f in /w/* /w/*/*; do [ -e "$f" ]; done; "$B" umount /w
start "4 after a read-only mount"
"$B" mount -t vfat /dev/loop1 /w; echo hello >/w/new.txt; "$B" umount /w
start "5 after Linux wrote a file"
start "6 unchanged"
"$B" mount -t vfat /dev/loop1 /w; printf HELLO | "$B" dd of=/w/new.txt conv=notrunc 2>/dev/null; "$B" umount /w
start "7 same size, new contents"
start "8 unchanged"
[ "$FSCK_RET" = 0 ]
'''
    boot(C[:i]+seq+C[j:].replace(b'\nexec "$B" poweroff -f\n',b'\nsay "PASS rest of the start-up checks"\nwhile :; do "$B" sleep 9; done\n'))
else:
    i0=C.index(b'# Populate the second'); 
    for p in sys.argv[1:]:
        img=Path(p).read_bytes().rstrip(b'\0'); img+=bytes(-len(img)%512)
        pre=b'''"$B" dd if=/dev/zero of=/test2.img bs=512 count=1 seek=262143 conv=notrunc 2>/dev/null
"$B" losetup /dev/loop1 /test2.img
[ -e /dev/mmcblk0p1 ] || "$B" ln -s /dev/loop1 /dev/mmcblk0p1
'''
        print('==',Path(p).name); boot(C[:i0]+pre+START+b'start "first look"\nstart "again"\nsay done\nwhile :; do "$B" sleep 9; done\n',img)
