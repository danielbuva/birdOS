# On B. argv: GAME LABEL   Volume message, RetroArch menu, pause, fast forward, and a state in a spare slot, during play. A picture after each step.
import gzip, hashlib, json, os, subprocess as sp, sys, time
game, label = sys.argv[1:3]; sys.argv = ['pace2.py', game, '1', 'f1416']; sys.path.insert(0, '/run/bird-lab')
import pace2 as p, grab
n = 0; tr = []
def shot(k):
    f = p.L+f'a-{game}-{label}-{k}'; e = grab.grab(f); d = open(f, 'rb').read(); open(f+'.gz', 'wb').write(gzip.compress(d, 1)); os.unlink(f); h = hashlib.sha256(d.split(b'\n', 1)[1]).hexdigest()[:12]; tr.append((k, h)); return h
def body(out):
    out['presses'] = []; time.sleep(5)
    pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]; out['ra'] = hashlib.sha256(open(f'/proc/{pid}/exe', 'rb').read()).hexdigest()[:6]
    shot('0-play')
    for i in range(3): p.udp(b'SHOW_MSG Volume %d%%\n' % (30+i*10)); time.sleep(.35); shot(f'1-volume{i}')
    time.sleep(6); shot('2-gone')
    p.udp(b'MENU_TOGGLE\n'); time.sleep(1.2); shot('3-menu'); p.udp(b'MENU_TOGGLE\n'); time.sleep(.5); shot('4-back'); time.sleep(5); shot('5-back')
    p.udp(b'PAUSE_TOGGLE\n'); time.sleep(.6); shot('6-paused'); time.sleep(.5); shot('6-paused2'); p.udp(b'PAUSE_TOGGLE\n'); time.sleep(4)
    p.udp(b'FAST_FORWARD\n'); time.sleep(2); shot('7-ff'); p.udp(b'FAST_FORWARD\n'); time.sleep(4); shot('7-after')
    p.udp(b'SAVE_STATE_SLOT 971\n'); time.sleep(3); shot('8-saved'); p.key(p.START, 1); time.sleep(.1); p.key(p.START, 0); time.sleep(3); shot('8-start')
    p.udp(b'LOAD_STATE_SLOT 971\n'); time.sleep(.25); shot('9-loaded'); time.sleep(5); shot('9-later')
o = p.session('f1416', body); log = p.r('/storage/bird-data/Bird/log/stock-root-content-latest.log')
print(json.dumps(dict(game=game, label=label, ra=o['ra'], shots=tr, errors=[l[-150:] for l in log.splitlines() if 'ERROR' in l][:5])), flush=True)
