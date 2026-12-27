#!/usr/bin/env python3
"""check-card.py QEMU: the emulated card that takes its time, against what was measured on the handhelds.

QEMU has h700-qemu.patch. A small program without Linux asks the card at 50 MHz on four lines, by the
controller's DMA, and times it. Wanted: every time within 2% (or 60 microseconds) of docs/EMULATED_CARD.md,
the wait after power on, every fault as the controller tells it, the bytes in RAM right, and a card without
H700_CARD as quick as before. Needs aarch64-linux-gnu-gcc (or CC). About ten seconds.
"""
import os, random, struct, subprocess, sys, tempfile
from pathlib import Path

PROGRAM = r'''
typedef unsigned u32; typedef unsigned long u64;
#define REG(a) (*(volatile u32 *)(a))
#define R(o) REG(0x04020000UL + (o))
#define OUT ((volatile u64 *)0x48ff0000UL)
#define LIST ((volatile u32 *)0x4c200000UL)
#define TO 0x50000000UL
__asm__(".section .text.begin\n.globl begin\nbegin: msr daifset, #15\nldr x0, =0x4c100000\nmov sp, x0\nbl run\n.text\n");
static u64 ticks(void) { u64 t; __asm__ volatile("isb; mrs %0, cntpct_el0" : "=r" (t)); return t; }
static void us(u32 n) { u64 t = ticks(); while (ticks() - t < n * 24ul); }
static u32 command(u32 n, u32 arg, u32 flags)
{
	R(0x38) = ~0u; R(0x1c) = arg; R(0x18) = 0x80000000u | flags | n;
	while (!(R(0x38) & 0xbfc6));
	return R(0x38);
}
static void clock(u32 source)
{
	R(4) = 0; R(0x18) = 0x80202000u; while (R(0x18) >> 31);
	REG(0x3001830) = source;
	R(4) = 1u << 16; R(0x18) = 0x80202000u; while (R(0x18) >> 31);
}
/* Ticks from the command to the end, errors in the upper half. */
static u64 read(u32 sector, u32 bytes)
{
	u32 i, n = (bytes + 65535) / 65536, end = bytes > 512 ? 1u << 14 : 1u << 3, seen; u64 t;
	for (i = 0; i < n; i++) {
		LIST[4 * i] = 1u << 31 | 1u << 4 | (i ? 0 : 8) | (i == n - 1 ? 0x24 : 2);
		LIST[4 * i + 1] = (i == n - 1 ? bytes - i * 65536 : 65536) & 0xffff;
		LIST[4 * i + 2] = (TO + i * 65536) >> 2;
		LIST[4 * i + 3] = i == n - 1 ? 0 : (u64)&LIST[4 * i + 4] >> 2;
	}
	R(0) = 1u << 5 | 6; R(0x80) = 1; R(0x88) = R(0x88); R(0x84) = (u64)LIST >> 2; R(0x80) = 0x82;
	R(0x10) = 512; R(0x14) = bytes;
	R(0x38) = ~0u; R(0x1c) = sector;
	t = ticks();
	R(0x18) = bytes > 512 ? 0x80003340u | 18 : 0x80002340u | 17;
	do seen = R(0x38); while (!(seen & 0xbfc2) && !((seen & end) && (seen & 4)));
	t = ticks() - t;
	if (seen & 0xbfc2) {		/* as a driver does: stop the card, reset the controller */
		command(12, 0, 0x4140);
		R(0) = 7; while (R(0) & 7);
	}
	return (u64)(seen & 0xbfc2) << 32 | t;
}
void run(void)
{
	static const u32 sizes[] = { 4096, 16384, 65536, 131072 };
	u32 n = 0, i, answer, at = 65536; u64 t;

	R(0) = 7; while (R(0) & 7);
	R(8) = 1000000u << 8 | 0x40;	/* 20 ms at 50 MHz */
	R(0xc) = 0; clock(0x8000020e);
	command(0, 0, 1u << 15);
	command(8, 0x1aa, 0x140);
	do { us(200); command(55, 0, 0x140); command(41, 0x40300000, 0x40); answer = R(0x20); } while (!(answer >> 31));
	OUT[n++] = ticks();
	command(2, 0, 0x1c0); command(3, 0, 0x140); answer = R(0x20) & 0xffff0000u;
	t = ticks(); command(13, answer, 0x140); OUT[n++] = ticks() - t;
	OUT[n++] = R(0x20);
	command(7, answer, 0x140); command(55, answer, 0x140); command(6, 2, 0x140);
	R(0xc) = 1; clock(0x8100000b);
	read(131072, 4 << 20);			/* memory this computer has touched before */
	read(at, 512); at++;
	/* The quickest of five each: this computer may be busy with something else. */
	for (i = 0; i < 4; i++, n += 2) {
		OUT[n] = OUT[n + 1] = ~0ul;
		for (answer = 0; answer < 5; answer++) {
			t = read(at, sizes[i]); at += sizes[i] / 512;		/* in a row */
			if (t < OUT[n]) OUT[n] = t;
			t = read(at + 4000, sizes[i]); at += 4000 + sizes[i] / 512;	/* elsewhere */
			if (t < OUT[n + 1]) OUT[n + 1] = t;
		}
	}
	OUT[n++] = read(131072, 4 << 20);
	R(0xc) = 0;			/* the card sends on four lines, the controller hears one */
	OUT[23] = read(131072, 4096);
	R(0xc) = 1;
	for (i = 0; i < 3; i++) {
		OUT[n++] = read(262144, 131072);	/* the faults lie here */
		OUT[n++] = REG(TO) ^ REG(TO + 65532); OUT[n++] = REG(TO + 65536) ^ REG(TO + 131068);
		REG(TO + 65536) = REG(TO + 131068) = 0; REG(TO) = 0;
	}
	/* The same by the processor's own hand. */
	R(0) = 1u << 31 | 2; R(0x10) = 512; R(0x14) = 4096; t = ticks();
	command(18, 393216, 0x3340);
	for (i = 0; i < 1024 && !(R(0x38) & 0xbbc2);)
		if (!(R(0x3c) & 4)) { REG(TO + 4 * i) = R(0x200); i++; }
	OUT[n++] = (u64)(R(0x38) & 0xbbc2) << 32 | (ticks() - t); OUT[n++] = i;
	OUT[63] = 0x43415244;
	__asm__("dsb sy"); REG(0x030090b4) = 1; REG(0x030090b8) = 1; REG(0x030090b0) = 0x14af;
	for (;;);
}
'''
CRC, TIMEOUT, SILENT, ANSWER = 1 << 7, 1 << 9, 1 << 1, 1 << 6
KIB = {'onn': 43.026, 'kioxia': 42.307, 'sdu1': 42.367}
WAKE = {'onn': 18.0, 'kioxia': 66.0, 'sdu1': 120.0}
FIRST = {'onn': (210, 360), 'kioxia': (131, 224), 'sdu1': (165, 270)}
PAUSE = {'kioxia': (240, 160)}     # once in a read of more than 8 KiB


def run(qemu, tmp, disk, body, card='', bad=''):
    ram = tmp / 'ram'
    ram.unlink(missing_ok=True)
    done = subprocess.run([qemu, '-M', 'h700,memory-backend=ram', '-m', '2G', '-object', f'memory-backend-file,id=ram,size=2G,mem-path={ram},share=on',
                           '-display', 'none', '-monitor', 'none', '-serial', 'none', '-no-reboot', '-drive', f'if=sd,index=0,format=raw,file={disk}',
                           '-device', f'loader,file={tmp}/program.bin,addr=0x4a000000,force-raw=on', '-device', 'loader,addr=0x4a000000,cpu-num=0'],
                          env={'PATH': os.environ['PATH'], 'H700_CARD': card, 'H700_CARD_BAD': bad}, capture_output=True, text=True, timeout=60)
    with ram.open('rb') as f:
        f.seek(0x08ff0000)
        out = struct.unpack('<64Q', f.read(512))
    if out[63] != 0x43415244:
        sys.exit(f'FAIL {card or "no card"} {bad}: the program did not end\n{done.stderr}')
    return out, done.stderr


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    faults = 0

    def want(name, good, text=''):
        nonlocal faults
        faults += not good
        print(f"{'ok  ' if good else 'FAIL'} {name}{': ' * bool(text)}{text}", flush=True)

    def near(name, got, wanted):
        want(name, abs(got - wanted) <= max(60, wanted * .02), f'{got:.0f} us, wanted {wanted:.0f}')

    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        (tmp / 'p.c').write_text(PROGRAM)
        (tmp / 'p.ld').write_text('ENTRY(begin)\nSECTIONS { . = 0x4a000000; .text : { *(.text.begin) *(.text*) *(.rodata*) } .data : { *(.data*) *(.bss*) } /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }\n')
        cc = os.environ.get('CC', 'aarch64-linux-gnu-gcc')
        subprocess.run([cc, '-O2', '-ffreestanding', '-nostdlib', '-static', '-mgeneral-regs-only', '-mstrict-align', '-fno-stack-protector', '-fno-pic', '-no-pie',
                        '-T', tmp / 'p.ld', '-Wl,--build-id=none,--no-warn-rwx-segments', '-o', tmp / 'p', tmp / 'p.c'], check=True)
        subprocess.run([cc.removesuffix('gcc') + 'objcopy', '-O', 'binary', tmp / 'p', tmp / 'program.bin'], check=True)
        disk, body = tmp / 'card', random.Random(1).randbytes(256 << 20)
        disk.write_bytes(body)
        subprocess.run(['truncate', '-s', '4G', disk], check=True)

        def words(sector, at):
            return struct.unpack_from('<I', body, sector * 512 + at)[0]
        whole = [words(262144, 0) ^ words(262144, 65532), words(262144, 65536) ^ words(262144, 131068)]

        for card in WAKE:
            out, said = run(sys.argv[1], tmp, disk, body, card)
            us = [(v & 0xffffffff) / 24 for v in out]
            want(f'{card} ready after power', 0 <= us[0] / 1000 - WAKE[card] < 3, f'{us[0] / 1000:.1f} ms, wanted {WAKE[card]:.0f}')
            want(f'{card} a command at the slow clock', 520 <= us[1] < 650, f'{us[1]:.0f} us, wanted 520')
            want(f'{card} first answer', out[2] >> 23 & 1 == (card == 'kioxia'), f'{out[2]:08x}')
            row, far = FIRST[card]
            row_pause, far_pause = PAUSE.get(card, (0, 0))
            for i, size in enumerate((4, 16, 64, 128)):
                near(f'{card} {size} KB in a row', us[3 + 2 * i], row + (size > 8) * row_pause + size * KIB[card])
                near(f'{card} {size} KB elsewhere', us[4 + 2 * i], far + (size > 8) * far_pause + size * KIB[card])
            near(f'{card} 4 MB', us[11], far + far_pause + 4096 * KIB[card])
            # The processor's own hand is slower here than any card.
            want(f'{card} 4 KB without DMA', us[21] >= far + 4 * KIB[card], f'{us[21]:.0f} us')
            want(f'{card} bytes and no errors', not any(v >> 32 for v in out[3:13]) and [out[13], out[14]] == whole and out[22] == 1024)
            want(f'{card} on another number of lines', out[23] >> 32 == CRC, f'{out[23] >> 32:x}')
            want(f'{card} says nothing', not said, said)

        plain, said = run(sys.argv[1], tmp, disk, body)
        want('no H700_CARD: ready at once, silent, the bytes right', plain[0] / 24000 < 5 and not said and [plain[13], plain[14]] == whole, f'{plain[0] / 24000:.1f} ms')

        # The second 64 KB of three reads of 128: first the fault, then again, then again.
        for card in ('', 'onn'):
            for bad, bits, first_half in (('late:100', 0, True), ('none', SILENT, False), ('answer', ANSWER, None), ('crc', CRC, True), ('stop', TIMEOUT, True)):
                for times in (1, 2):
                    out, said = run(sys.argv[1], tmp, disk, body, card, f'{bad}@262300x{times}')
                    reads = [out[12 + 3 * i:15 + 3 * i] for i in range(3)]
                    good = said.count(f'card: {bad} at sector 262300') == times
                    for i, (end, one, two) in enumerate(reads):
                        ms = (end & 0xffffffff) / 24000
                        if i >= times or bad.startswith('late'):
                            good &= not end >> 32 and [one, two] == whole and (100 if i < times else 0) <= ms < (100 if i < times else 0) + 30
                        else:
                            good &= end >> 32 == bits and two != whole[1] and (first_half is None or (one == whole[0]) == first_half)
                            good &= 20 <= ms < 40 if bad == 'stop' else ms < 20
                    want(f'{card or "no timing"}, {bad}, {times} time{"s" * (times > 1)}', good, '' if good else str([[hex(v) for v in r] for r in reads]) + said)
        for bad, bits, n in (('crc', CRC, 256), ('stop', TIMEOUT, 256)):
            out, _ = run(sys.argv[1], tmp, disk, body, 'onn', f'{bad}@393218')
            want(f'without DMA, {bad}', out[21] >> 32 == bits and out[22] == n, f'{out[21] >> 32:x}, {out[22]} words')
        for name in ('H700_CARD', 'H700_CARD_BAD'):
            code = subprocess.run([sys.argv[1], '-M', 'h700', '-m', '2G', '-display', 'none', '-serial', 'none', '-monitor', 'none', '-drive', f'if=sd,index=0,format=raw,file={disk}',
                                   '-device', f'loader,file={tmp}/program.bin,addr=0x4a000000,force-raw=on', '-device', 'loader,addr=0x4a000000,cpu-num=0'],
                                  env={'PATH': os.environ['PATH'], name: 'nonsense@5'}, capture_output=True, timeout=60).returncode
            want(f'a wrong {name} is refused', code == 2)
    print('PASS' if not faults else f'{faults} failed')
    sys.exit(bool(faults))


if __name__ == '__main__':
    main()
