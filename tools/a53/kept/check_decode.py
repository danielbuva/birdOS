"""check_decode.py RECORD... : every instruction of the recorded blocks through a64.decode, against Capstone."""
import sys, struct, collections
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
import a64
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM); md.detail = True

def cap_regs(i):
    r, w = i.regs_access()
    def conv(ids):
        out = set()
        for x in ids:
            n = i.reg_name(x)
            if n in ('nzcv',): out.add(('f', 0)); continue
            if n in ('sp', 'wsp'): out.add(('g', 31)); continue
            if n in ('xzr', 'wzr'): continue
            if n == 'fp': n = 'x29'
            if n == 'lr': n = 'x30'
            c = n[0]; num = int(n[1:])
            out.add(('g' if c in 'wx' else 'v', num))
        return out
    return conv(r), conv(w)

def main():
    seen = set(); bad = collections.Counter(); undec = collections.Counter(); total = 0; ok = 0
    for path in sys.argv[1:]:
        for line in open(path):
            f = line.split()
            if f[0] != 'B': continue
            code = bytes.fromhex(f[17]); host = int(f[1], 16); relink = int(f[9])
            for i in md.disasm(code[:relink], host):
                w = struct.unpack('<I', i.bytes)[0]
                if w in seen: continue
                seen.add(w); total += 1
                d = a64.decode(w)
                if d is None:
                    undec[i.mnemonic + ' ' + i.op_str] += 1; continue
                cr, cw = cap_regs(i)
                mr = {(o.cls, o.n) for o in d.ops if o.acc in 'rm' and not (o.cls == 'g' and o.n == 31 and not o.sp)}
                mw = {(o.cls, o.n) for o in d.ops if o.acc in 'wm' and not (o.cls == 'g' and o.n == 31 and not o.sp)}
                if d.reads_flags: mr.add(('f', 0))
                if d.writes_flags: mw.add(('f', 0))
                if d.ctl == 'bl': mw.add(('g', 30))
                if d.ctl == 'blr': mw.add(('g', 30))
                if (cr, cw) != (mr, mw):
                    bad[f'{i.mnemonic} {i.op_str} | capstone r{sorted(cr)} w{sorted(cw)} | mine r{sorted(mr)} w{sorted(mw)} {d.name}'] += 1
                else: ok += 1
    print(f'{total} different instructions, {ok} agree, {sum(bad.values())} differ, {sum(undec.values())} not decoded')
    for k, v in list(bad.items())[:25]: print('DIFF', k)
    for k, v in undec.most_common(40): print('NONE', k)
main()
