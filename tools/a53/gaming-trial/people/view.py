#!/usr/bin/env python3
# view.py on | off, on the unit after aside.sh on. bird-fixed-controls has a mount view of its own, made at start, so it never sees aside.sh's covers.
# This lays the copy of Bird/state and the folders with the counting games into that view alone. off before aside.sh off. A restart undoes it too.
import os, subprocess as sp, sys
S = '/run/bird-shadow/'; pid = sp.run(['pidof', 'bird-fixed-controls'], capture_output=True, text=True).stdout.split()[0]
pairs = [(S+'Bird/state', '/storage/bird-data/Bird/state')]+[(S+'games/'+n, '/storage/roms/'+n) for n in ('GB', 'SNES', 'GBA')]
fd = os.open(f'/proc/{pid}/ns/mnt', os.O_RDONLY); assert os.readlink(f'/proc/{pid}/ns/mnt') != os.readlink('/proc/self/ns/mnt'), 'it shares our view'
os.setns(fd, os.CLONE_NEWNS); have = [l.split()[4] for l in open('/proc/self/mountinfo') if '/bird-shadow/' in l.split()[3]]
if sys.argv[1] == 'on':
    assert not have, have
    for a, b in pairs: assert os.path.isdir(a), a; sp.run(['mount', '--bind', a, b], check=True)
else:
    for b in reversed(have): sp.run(['umount', b], check=True)
print('view', sys.argv[1], [l.split()[4] for l in open('/proc/self/mountinfo') if '/bird-shadow/' in l.split()[3]])
