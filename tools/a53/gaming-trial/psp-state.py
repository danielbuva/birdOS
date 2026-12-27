#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""What a PPSSPP state says about sound. Prints fields of the sound, timer and thread
sections only, nothing of the game's memory.   python3 -I psp-state.py FILE..."""
import struct, subprocess, sys

def u(d, at, n=1): return struct.unpack_from("<%dI" % n, d, at)

def load(name):
    raw = open(name, "rb").read()
    rev, comp, size, full = struct.unpack_from("<iiII", raw)
    print(f"\n== {name.rsplit('/', 1)[-1]}: revision {rev}, compression {comp}, made by {raw[16:48].split(bytes(1))[0].decode(errors='replace')!r}")
    body = raw[48:]
    if rev >= 5:
        print("   title:", body[:128].split(bytes(1))[0].decode(errors="replace")[:40])
        body = body[128:]
    body = body[:size]
    if comp == 2:
        body = subprocess.run(["zstd", "-dcq", "--no-check"], input=body, stdout=subprocess.PIPE).stdout
    elif comp:
        sys.exit("   compression not known here")
    print("   bytes:", len(body), "of", full)
    return body

def section(d, title, start=0):
    mark = title.encode()[:16].ljust(16, b"\0")
    at = d.find(mark, start)
    while at >= 0:
        v = u(d, at + 16)[0]
        if 0 < v < 32: return at + 20, v
        at = d.find(mark, at + 1)
    return None, 0

for name in sys.argv[1:]:
    d = load(name)
    # Timers: is the sound's own timer in the queue?
    at, v = section(d, "CoreTiming")
    types = u(d, at)[0]; at += 4
    queue = []
    while d[at]:                       # a linked list: u8 1, then the event
        at += 1
        when, data, kind = struct.unpack_from("<qQi", d, at)
        queue.append((kind, when)); at += 20
    print(f"   CoreTiming v{v}: {types} kinds of timer, queue (kind, tick):", queue)
    at, v = section(d, "sceAudio")
    print(f"   sceAudio v{v}: timers {u(d, at, 2)}, mix {u(d, at + 8)[0]} Hz" + (f", source {u(d, at + 12)[0]} Hz" if v >= 2 else ""))
    print("   sound timer waits in the queue:", u(d, at)[0] in [k for k, _ in queue])
    p = at
    for i in range(9):
        p, v = section(d, "AudioChannel", p)
        if p is None or i == 8 and p - at > 40 << 20: break
        reserved = d[p]; f = u(d, p + 1, 5); rest = ""
        if v >= 4: rest = " remaining %d waiting thread %d, address %#x, volume %d %d" % struct.unpack_from("<IiIii", d, p + 21)
        print(f"   channel {i} v{v}: reserved {reserved} address {f[0]:#x} samples {f[1]} volume {f[2]:#x} {f[3]:#x} format {f[4]:#x}{rest}")
    p, v = section(d, "AudioSRCChannel", at)
    if p: print(f"   SRC v{v}: reserved {d[p]} samples, volumes, format, buffers {u(d, p + 1, 5)} address/samples {u(d, p + 21, 4)} played, frac {u(d, p + 37, 2)} completion {d[p + 45]} waiting {u(d, p + 46)[0]}")
    p, v = section(d, "sceSas", at)
    if not p: p, v = section(d, "sceSas")
    if p:
        q, w = section(d, "SasInstance", p)
        if q: print(f"   sound chip: piece {u(d, q)[0]}, voices {u(d, q + 4)[0]}, {u(d, q + 8)[0]} Hz, output mode {u(d, q + 12)[0]}")
        voices = []
        for i in range(32):
            q, w = section(d, "SasVoice", q or p)
            if not q: break
            at = q + 3 + 4 * (9 if w >= 2 else 8)
            left, right = struct.unpack_from("<ii", d, at + 4 + 1 + 4)
            voices.append((d[q], d[q + 1], d[q + 2], left, right))
        print("   voices playing", sum(v[0] for v in voices), "paused", sum(v[1] for v in voices), "key on", sum(v[2] for v in voices),
              "and heard (left, right):", [v[3:] for v in voices if v[0] and (v[3] or v[4])])
    p = 0; n = 0
    while True:
        p, v = section(d, "Thread", p)
        if p is None: break
        nt = d[p:p + 4 + 32 + 4 * 14]
        w = struct.unpack_from("<14I", nt, 36)
        print(f"   thread {nt[4:36].split(bytes(1))[0].decode(errors='replace')!r}: status {w[1]:#x} priority {w[7]} waits for {w[8]} id {w[9]}, woken {w[10]}")
        n += 1
        if n > 60: break
