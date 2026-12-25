#!/usr/bin/env python3
"""Read-only RG34XX-SP inventory. Never authorizes a deployment or raw write."""
import sys,os,subprocess as sp,hashlib,json,re,datetime
from pathlib import Path
os.umask(0o077)
home=Path(__file__).resolve().parent
os.chdir(home)
probe=r"""
echo BEGIN
echo os=$(sed -n 's/^ID=//p;s/^OS_NAME=//p' /etc/os-release 2>/dev/null |head -1)
echo release=$(tr ' ' '\n' </proc/cmdline | sed -n 's/^bird_release=//p')
echo kernel=$(uname -r)
echo ram_kib=$(awk '/MemTotal:/{print $2}' /proc/meminfo)
echo memory=$(od -An -tx1 /proc/device-tree/memory*/reg 2>/dev/null |tr -d ' \n')
echo sid=$(od -An -tx1 -N16 /sys/bus/nvmem/devices/*sid*/nvmem 2>/dev/null|tr -d ' \n')
echo card=$(cat /sys/block/mmcblk0/device/cid)
echo sectors=$(cat /sys/block/mmcblk0/size)
echo partitions=$(for f in /sys/block/mmcblk0/mmcblk0p*/start; do cat "$f"; done)
echo input=$(grep '^N:' /proc/bus/input/devices |head -12)
echo framebuffer=$(cat /sys/class/graphics/fb0/virtual_size 2>/dev/null)
echo power=$(ls /sys/class/power_supply/ |tr '\n' ' ')
echo battery=$(cat /sys/class/power_supply/*/capacity 2>/dev/null)
echo wireless=$(cat /sys/bus/mmc/devices/*/device 2>/dev/null)
echo END
"""
def sample(cmd):
    p=sp.run(cmd+[probe],capture_output=True,timeout=14,text=True,errors="replace")
    if p.returncode or 'END' not in p.stdout.splitlines():
        raise ValueError("transport failed: "+p.stderr[:150])
    data=dict(l.split('=',1) for l in p.stdout.splitlines() if re.match('^[a-z_]+=',l))
    for key in ('sid','card'):
        raw=data.get(key,'').lower()
        if not re.fullmatch('[a-f0-9]{32}',raw) or len(set(raw))==1: raise ValueError('missing or ambiguous '+key)
        data[key]=hashlib.sha256(bytes.fromhex(raw)).hexdigest()
    if not data.get('os') and data.get('release'):data['os']='birdOS'
    if len(data['memory'])==32:data['dt_MiB']=int(data['memory'][16:],16)//1048576
    return data

def load(name):
    return json.loads(Path(name+'.json').read_text())

profiles={'A':('muos',1,'usb-A'),'B':('stock',2,'usb-B'),'C':('bird',0,'usb-trial')}
root=home.parents[2]
def target(label,action):
    board,slot,state=profiles[label]
    env=dict(os.environ,BIRD_USB_SLOT=str(slot),BIRD_USB_HOME=str(home/state))
    cmd=[str(root/'bird-usb.sh')]
    data=sample(['env','BIRD_USB_SLOT='+str(slot),'BIRD_USB_HOME='+str(home/state)]+cmd+['run'])
    if action==['identify']:
        matches=[key for key,(name,_,_) in profiles.items() if load(name)['sid']==data['sid']]
        print('USB profile',label,'on handheld',matches or 'unknown',data['release'])
        return
    expected=load(board)
    ref=load('bird')
    for k,value in dict(sid=expected['sid'],sectors='123473920' if label=='B' else expected['sectors'],
                        partitions=ref['partitions'],os=ref['os'],release='v6.23-full' if slot else ref['release']).items():
        if data.get(k)!=value:raise ValueError(f'{label} unexpected {k}')
    cid=home/'B.cid.sha256'
    if label=='B' and not cid.exists():
        if data['card'] in (ref['card'],load('muos')['card']):raise ValueError('wrong card')
        with cid.open('x') as out:out.write(data['card'])
    if data['card']!=(cid.read_text() if label=='B' else expected['card']):raise ValueError('wrong card')
    print(label,data['release'],data.get('dt_MiB'),'MiB',data['ram_kib'],'KiB Linux',flush=True)
    if not action:return
    if action[0]=='bench':cmd=[sys.executable,str(root/'bird-bench.py')];action=action[1:]
    elif action[0] not in ('ssh','run','snapshot','try','logs','status','doctor'):raise ValueError('unsupported lab command')
    os.chdir(root)
    os.execve(cmd[0],cmd+action,env)
if __name__=='__main__':
    failures=0
    for unit in (sys.argv[1:2] or list(profiles)):
        try:target(unit,sys.argv[2:])
        except (ValueError,KeyError,sp.TimeoutExpired,OSError) as e:print(unit,e);failures+=1
    sys.exit(bool(failures))
