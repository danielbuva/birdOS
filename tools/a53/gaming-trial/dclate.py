# On the unit, as late.py, for a Dreamcast game: argv GAME=ARM,ARM,... of on and off, DC Crazy Taxi or DC2 Soulcalibur. From the press to the picture with Flycast's
# synchronous_rendering on or off. The option is written into Flycast.opt in memory (shadow.sh on) for one launch at a time and put back after it. Lay the core over the installed one before.
import re
L = '/run/bird-lab/'; F = '/storage/.config/retroarch/config/Flycast/Flycast.opt'
assert re.search(r'bird-shadow\S* /storage/.config/retroarch ', open('/proc/self/mountinfo').read()), 'the settings are not in memory'
S = open(L+'late.py').read(); a = 'p.OV.update(ARMS)\n'; assert S.count(a) == 1
S = S.replace(a, '''p.OV.update(on='', off='')
real, was = p.session, open(F).read(); assert len(re.findall('^flycast2021_synchronous_rendering = ', was, re.M)) == 1
def session(mode, body):
    try:
        open(F, 'w').write(re.sub('(?m)^flycast2021_synchronous_rendering = .*', 'flycast2021_synchronous_rendering = "%s"' % dict(on='enabled', off='disabled')[mode], was)); o = real(mode, body)
        o['option'] = re.search('(?m)^flycast2021_synchronous_rendering = .*', open(F).read())[0]; return o
    finally: open(F, 'w').write(was)
p.session = session
''')
exec(compile(S, L+'late.py', 'exec'))
