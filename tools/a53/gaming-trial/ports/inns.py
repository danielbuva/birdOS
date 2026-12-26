# The program that answers Select + Start has mounts of its own since the start, so a mount made here does not reach it. on|off [PROGRAM...]: the same there.
import os, subprocess as sp, sys
pid = sp.check_output(['pidof', 'bird-fixed-controls'], text=True).split()[0]
os.setns(os.open(f'/proc/{pid}/ns/mnt', os.O_RDONLY), os.CLONE_NEWNS); os.chdir('/')
for T in ['/usr/bin/'+x for x in sys.argv[2:] or ['bird-scope']]:
    there = lambda: any(l.split()[4] == T for l in open('/proc/self/mountinfo'))
    if sys.argv[1] == 'on' and not there(): sp.run(['mount', '--bind', '/run/bird-lab/new-scope/'+T[9:], T], check=True)
    while sys.argv[1] == 'off' and there(): sp.run(['umount', T], check=False).returncode and sp.run(['umount', '-l', T], check=True)
    print(T[9:], sp.check_output(['sha256sum', T], text=True)[:16], flush=True)
