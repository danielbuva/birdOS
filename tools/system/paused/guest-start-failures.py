"""init.py CASE [CARD_DIR]: run the packaged init whole, from its first line to switch_root, with one storage fault."""
import sys,subprocess,time,re,gzip
from pathlib import Path
S=Path('/private/tmp/claude-501/s/450336337023/scratchpad'); case=sys.argv[1]
src=(S/'seal/guest.py').read_text().split("START=b'''")[0]
if len(sys.argv)>2: src=src.replace("'/Users/dani/birdOS/kernel/work/release-main/b13/boot'",repr(sys.argv[2])).replace("f=root/'card/bird-initramfs.cpio.gz'","f=None\nif 0: f=root")
exec(src) if len(sys.argv)<=2 else exec(src.split('root=S/')[0])
if len(sys.argv)>2:
    root=S/'seal/root'; shutil.rmtree(S/'seal/root',ignore_errors=True); shutil.copytree(sys.argv[2],root/'card'); shutil.copy(root/'card/deploy-manifest.tsv',root)
init=extract(root/'card/bird-initramfs.cpio.gz','init'); pre,rest=init.split(b'# main boot sequence\n')
C=g['CHECK']; pop=C[C.index(b'# Populate the second'):C.index(b'if [ -x /lib/ld-musl')]
path='Bird/runtime/storage.ext4'
make={'ok':'"$B" gunzip -c /good.gz >$D/'+path,'missing':':','damaged':'"$B" dd if=/dev/urandom of=$D/'+path+' bs=65536 count=64 2>/dev/null','hang':':'}[case]
mnt=b'"$B" mount -t ext4 -o loop /data.ext4 $D' if case=='hang' else b'"$B" mount -t tmpfs -o size=600m tmpfs $D'
setup=b'''
B=/usr/bin/busybox
say() { echo "GG$1|$2" >/dev/kmsg; }
'''+pop+b'''
"$B" umount /tmp/seed
mount() {
    case "$*" in
        '-t exfat '*' /birddata')
            D=/birddata; '''+mnt+b''' || return 1
            "$B" mkdir -p $D/Bird/log $D/Bird/runtime $D/ROMS $D/MEDIA
            "$B" cp -r /birdseed/. $D/
            printf 'revision\\tbird-canonical-namespace-v1\\nstate\\tcommitted\\n' >$D/Bird/namespace-v1.tsv
            '''+make.encode()+b''' ;;
        *storage.ext4*|*ROCKNIX-STORAGE*)
            say 201 "storage mount asked: $*"
            '''+(b'''/freeze /birddata; say 202 "card stopped answering, freeze=$?"; while :; do "$B" sleep 1000; done;;''' if case=='hang' else b'"$B" mount "$@" ;;')+b'''
        *) "$B" mount "$@" ;;
    esac
}
: >/dev/fb0
( while :; do [ "$("$B" wc -c </dev/fb0)" -lt 1382400 ] || break; "$B" sleep 1; done; read -r a b </proc/uptime; say 250 "message on the screen at $a s" ) &
( n=600; while :; do for l in /run/bird/boot-watchdog-*.log; do while read -r x; do case "$x" in status=*|capture=*|deadline*) say $n "$l: $x"; n=$((n+1));; esac; done <$l; done; "$B" sleep 8; done ) &
( while :; do for l in /birddata/Bird/log/boot-watchdog* /flash/bird-watchdog-failure.txt; do [ -s "$l" ] && { say 350 "kept: $l $("$B" wc -c <"$l") bytes"; }; done; "$B" sleep 4; done ) 2>/dev/null &
( "$B" sleep 55; say 300 "still up at 55 s"; for p in /proc/[0-9]*; do read -r c <$p/comm && k="$k $c"; done; say 301 "processes:$k"; for f in /birddata /run/bird-data /sysroot/storage/bird-data /storage/bird-data; do for l in $f/Bird/log/*; do [ -f "$l" ] && { n=400; while read -r x; do n=$((n+1)); [ $n -lt 460 ] && say $n "$l: $x"; done <$l; }; done; done ) &
'''
M2=M['make_overlay']; g['CHECK']=b''
rel,data=M2(root); ack=b'''#!/usr/bin/sh
echo "$$" >/run/bird/started
read -r signal </run/bird/bird-storage-ready
[ -d /sysroot/storage/roms ] || exec /usr/bin/busybox sleep 1000
echo ready >/run/bird/bird-storage-anchor-ready
exec /usr/bin/busybox sleep 1000
'''; r=M['record']; e=r('TRAILER!!!'); data=bytearray(data); data=data[:data.rindex(e)]
data=bytearray(re.sub(rb'birddata/Bird/runtime',rb'birddata/Bird/runtime',bytes(data)))
sq=(S/'dead/sys.sqfs').read_bytes()
for d in ('birdseed','birdseed/Bird','birdseed/Bird/runtime','birdseed/Bird/runtime/'+rel): data+=r(d,mode=0o40755)
data+=r('birdseed/Bird/runtime/'+rel+'/ROCKNIX-SYSTEM',sq)
if (S/'dead/good.gz').exists(): data+=r('good.gz',(S/'dead/good.gz').read_bytes())
data+=r('opt/bird/bird-launcher',ack,0o100755)
data+=r('freeze',(S/'dead/freeze').read_bytes(),0o100755)+(r('data.ext4',(S/'dead/data.ext4').read_bytes()) if case=='hang' else b'')
data+=r('bird-check',pre+setup+b'# main boot sequence\n'+rest,0o100755)+e; data+=bytes(-len(data)%512)
(S/'dead/i.cpio').write_bytes(data)
p=subprocess.Popen(["qemu-system-aarch64","-machine","virt,gic-version=3","-cpu","cortex-a53","-m","1024","-smp","4","-no-shutdown","-nodefaults","-nographic","-monitor","stdio","-nic","none","-kernel",str(S/'Image13'),"-initrd",str(S/'dead/i.cpio'),"-append","rdinit=/bird-check panic=0 boot=LABEL=BIRD disk=FILE=BIRD-STORAGE bird_release="+rel+" quiet printk.devkmsg=on"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
t=time.time(); import os,fcntl
fcntl.fcntl(p.stdout,fcntl.F_SETFL,os.O_NONBLOCK); off=None
while time.time()-t<66 and off is None:
    time.sleep(1); p.stdin.write('info status\n'); p.stdin.flush()
    try: 
        if 'shutdown' in (p.stdout.read() or '').replace('no-shutdown',''): off=time.time()-t
    except (BlockingIOError,TypeError): pass
p.stdin.write('pmemsave 0x40000000 0x40000000 "%s"\n'%(S/'dead/mem.bin')); p.stdin.flush(); time.sleep(6); p.stdin.write('quit\n'); p.stdin.flush(); p.wait(10)
m=(S/'dead/mem.bin').read_bytes(); seen={}
for x in re.finditer(rb'GG(\d{3})\|([\x20-\x7e]*)',m): seen.setdefault(int(x[1]),x[2].decode())
print(case,'OFF after %.0f s'%off if off else 'NOT OFF after 66 s'); print('\n'.join(seen[k] for k in sorted(seen)) or 'NO OUTPUT')
i=m.find(b'bird-init step=load_modules'); steps=[]; [steps.append(x) for x in re.findall(rb'bird(?:-init step=| mount_storage| release-loader)[\x20-\x7e]*',m) if x not in steps]; steps=[x for x in steps if b"\\n" not in x and b"%s" not in x]; print(b' / '.join(steps).decode()[:900]); (S/'dead/mem.bin').unlink()
