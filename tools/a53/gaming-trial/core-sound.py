# Host. OLD.core.pcm NEW.core.pcm SECOND...   Is a sound missing in one core? Both files hold what the core handed to RetroArch (many.py with SNDREC=1),
# so their clock is the game's own and slow stretches don't shift them. Around each second (of OLD's clock) the two are laid on each other by their loudness,
# then: loudness in dB in steps of 100 ms for both, and for the second where OLD plays and NEW is most silent, the loudest frequencies of both.
import array, cmath, math, struct, sys
def read(name):   # loudness of each 100 ms, and where a second begins: (rate, samples as mono)
    d = open(name, 'rb').read(); at = 0; mono = array.array('f'); clock = []; rate = 0
    while at+16 <= len(d):
        ns, n, now = struct.unpack_from('<QII', d, at); at += 16; x = array.array('h', d[at:at+min(n*4, (len(d)-at)//4*4)]); at += n*4
        if now and rate and now != rate: print(f'{name}: the rate changes from {rate} to {now} at {len(mono)/rate:.1f} s. The clock after it is not exact')
        rate = rate or now or 44100; clock.append((len(mono), ns/1e9)); mono.extend((l+r)/2 for l, r in zip(x[::2], x[1::2]))
    step = rate/10; loud = []
    for i in range(int(len(mono)/step)): v = mono[int(i*step):int((i+1)*step)]; loud.append(max(-99, 10*math.log10(max(sum(s*s for s in v)/len(v), 1e-12)/32768**2)))
    return rate, mono, clock, loud
def fft(x):
    n = len(x)
    if n == 1: return x
    a, b = fft(x[::2]), fft(x[1::2]); w = [cmath.exp(-2j*math.pi*k/n)*b[k] for k in range(n//2)]; return [p+q for p, q in zip(a, w)]+[p-q for p, q in zip(a, w)]
def tones(rate, mono, tenth):
    n = 1 << int(math.log2(rate)); v = mono[int(tenth*rate/10):][:n]; w = [abs(c) for c in fft([s*(.5-.5*math.cos(2*math.pi*i/n)) for i, s in enumerate(v)]+[0]*(n-len(v)))[:n//2]]; o = []; w[0] = w[1] = 0
    for _ in range(6):
        i = max(range(n//2), key=w.__getitem__)
        if w[i] < n/4*3: break   # under 3 of 32768
        o.append(f'{i*rate/n:.0f} Hz {20*math.log10(w[i]/(n/4)/32768):.0f} dB'); lo = max(0, i-12*n//rate-3); w[lo:i+12*n//rate+4] = [0]*(min(n//2, i+12*n//rate+4)-lo)
    return ', '.join(o) or 'nothing'
A, B = read(sys.argv[1]), read(sys.argv[2]); la, lb = A[3], B[3]
def real(S, s): c = [t for g, t in S[2] if g <= s*S[0]]; return (c or [S[2][0][1]])[-1]-S[2][0][1]
print('sound handed over: '+', '.join(f'{len(S[1])/S[0]:.1f} s in {S[2][-1][1]-S[2][0][1]:.1f} s ({S[0]} Hz, {sum(x < -60 for x in S[3])} of {len(S[3])} steps below -60 dB)' for S in (A, B)))
for s in map(float, sys.argv[3:]):
    i = int(s*10); lo, hi = max(0, i-150), min(len(la), i+150); best = None   # 30 s of loudness decide the place
    for k in range(-200, 201):
        if lo+k < 0 or hi+k > len(lb) or hi <= lo: continue
        e = sum(abs(max(x, -60)-max(y, -60)) for x, y in zip(la[lo:hi], lb[lo+k:hi+k]))/(hi-lo)
        if best is None or e < best[0]: best = e, k
    if best is None: print(s, 'no room to compare'); continue
    e, k = best; print(f'\nround {s:.0f} s (OLD at {real(A, s):.1f} s of its run, NEW {k/10:+.1f} s, at {real(B, s+k/10):.1f} s): loudness differs by {e:.1f} dB on average' + ('  THE TWO DO NOT FIT, another scene?' if e > 9 else ''))
    r = [(j, la[j], lb[j+k]) for j in range(max(0, i-50), min(len(la), i+50)) if 0 <= j+k < len(lb)]
    for j in range(0, len(r), 10): c = r[j:j+10]; print(f'{c[0][0]/10:6.1f}  OLD '+' '.join(f'{x:4.0f}' for _, x, _ in c)+'   NEW '+' '.join(f'{y:4.0f}' for _, _, y in c))
    g = [sum(x-max(y, -70) if x > -50 else 0 for _, x, y in r[j:j+10]) for j in range(max(1, len(r)-9))]; j = max(range(len(g)), key=g.__getitem__); t = r[j][0]
    if g[j] < 60: print('  no second in which OLD plays and NEW is clearly quieter'); continue
    print(f'  one second from {t/10:.1f} s   OLD: {tones(A[0], A[1], t)}\n{"":28}NEW: {tones(B[0], B[1], t+k)}')
