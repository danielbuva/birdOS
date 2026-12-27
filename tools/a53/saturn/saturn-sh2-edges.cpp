// SPDX-License-Identifier: GPL-2.0-or-later
// Directed checks for the AArch64 Saturn translator. All code and RAM are
// made here. Run this on the base and on each change. No timing is taken.
#include <initializer_list>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
extern "C" {
#include "sh2core.h"
#include "sh2d.h"
#include "memory.h"
#include "cs0.h"
#include "yabause.h"
}
#include "sh2_dynarec_devmiyax/DynarecSh2.h"
extern "C" {
extern SH2Interface_struct SH2Dyn;
SH2Interface_struct *SH2CoreList[] = { &SH2Dyn, NULL };
}

static unsigned checks;
static void expect(const char *what, u32 got, u32 want)
{
	if (got != want) {
		fprintf(stderr, "%s got %08x, expected %08x\n", what, got, want);
		exit(1);
	}
	++checks;
}

enum : u32 {
	HIGH = 0x06000000, LOW = 0x00200000, MIRROR = 0x20000000,
	LOAD = HIGH + 0x1000, STORE = HIGH + 0x1040, DELAY = HIGH + 0x1080,
	MAC = HIGH + 0x10c0, PLAIN = HIGH + 0x1100, PAID = HIGH + 0x1120,
	NEXT = HIGH + 0x1140, HANDLER = HIGH + 0x1160, WAIT = HIGH + 0x40000, RUN = HIGH + 0x40040, DONE = HIGH + 0x1f00,
	STACK = HIGH + 0x80000, VECTOR = 64
};

static void instruction(u32 pc, u16 op) { T2WriteWord(HighWram, pc - HIGH, op); }

// One instruction followed by BRA and its delay slot.
static void block(u32 pc, u16 op, u32 next = DONE)
{
	instruction(pc, op);
	instruction(pc + 2, 0xa000 | (((next - pc - 6) >> 1) & 0xfff));
	instruction(pc + 4, 0x0009);
}

static void program()
{
	for (int width = 0; width < 3; ++width) {
		block(LOAD + width * 8, 0x6210 | width);       // mov.b/w/l @r1,r2
		block(STORE + width * 8, 0x2120 | width);      // mov.b/w/l r2,@r1
	}
	instruction(DELAY, 0x432b);                       // jmp @r3
	instruction(DELAY + 2, 0x6112);                   // mov.l @r1,r1
	block(MAC, 0x012f);                              // mac.l @r2+,@r1+
	block(PLAIN, 0x0009, NEXT);
	block(PAID, 0x6212, NEXT);
	block(NEXT, 0xe331);                             // mov #0x31,r3
	block(HANDLER, 0xe372);                          // mov #0x72,r3
	T2WriteLong(HighWram, VECTOR * 4, HANDLER);
}

// Waits for bit 7 of the byte at r1 + 1, clears it, counts in memory and waits again. It comes back
// with every register as it left, so only the count tells that it was away.
static void waiting_loop(u32 at, u16 idle)
{
	const u16 code[] = {
		0x8411,   // wait: mov.b @(1,r1),r0
		idle,
		0xc880,   //       tst #0x80,r0
		0x89fb,   //       bt wait
		0x2650,   //       mov.b r5,@r6
		0x6082,   //       mov.l @r8,r0
		0x7001,   //       add #1,r0
		0xaff7,   //       bra wait
		0x2802,   //       mov.l r0,@r8
	};
	for (unsigned k = 0; k < sizeof(code) / 2; ++k) instruction(at + k * 2, code[k]);
}

static DynarecSh2 *engine(SH2_struct *cpu) { return (DynarecSh2 *)cpu->ext; }

// Start each case without any debt from the previous case. A nested input
// capture can leave CurrentContext pointing to the other processor.
static u32 run(SH2_struct *cpu, u32 pc, u32 cycles = 1, SH2_struct *current = NULL)
{
	DynarecSh2 *d = engine(cpu);
	CurrentSH2 = cpu;
	d->SET_PC(pc);
	*d->CyclesAhead() = 0;
	if (current) {
		engine(current)->SetCurrentContext();
		d->ExecuteCount(cycles);
		d->SetCurrentContext();
	} else SH2Core->Exec(cpu, cycles);
	expect("overshoot", *d->CyclesAhead(), cpu->cycles - cycles);
	return cpu->cycles;
}

// The slice ends in the round, and with the cycles over, where running every round ends it. The
// same loop with clrt for nop runs every round: the translator does not know clrt in a waiting loop.
static void waiting(SH2_struct *cpu)
{
	DynarecSh2 *d = engine(cpu);
	u32 *r = d->GetGenRegPtr();
	const u32 count = HIGH + 0x20000;
	waiting_loop(RUN, 0x0008);
	waiting_loop(WAIT, 0x0009);
	for (u32 flag : { HIGH + 0x20011, MIRROR + HIGH + 0x20011, LOW + 0x11, MIRROR + LOW + 0x11, 0xfffffe11u }) {
		const bool chip = flag == 0xfffffe11;
		for (u32 slice : { 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 1000, 1817, 1818, 1819 })
		for (int entry : { 0, 4 }) {
			u32 end[2][8];
			for (int skips = 0; skips < 2; ++skips) {
				for (int k = 0; k < 16; ++k) r[k] = 0;
				r[1] = flag - 1; r[6] = flag; r[8] = count;
				d->SET_SR(0xf0);
				T2WriteLong(HighWram, count - HIGH, 0);
				const u32 at = skips ? WAIT : RUN;
				u32 pc = at + entry, debt = 0, sum = 0;
				// Three slices without, one with the flag, three without
				for (int s = 0; s < 7; ++s) {
					const u8 v = s == 3 ? 0x80 : 0;
					if (chip) cpu->onchip.FTCSR = v; else MappedMemoryWriteByte(flag, v, NULL);
					const u32 want = slice - debt;
					const u32 spent = run(cpu, pc, want);
					pc = d->GET_PC();
					debt = spent - want;
					sum = sum * 31 + spent;
				}
				u32 *e = end[skips];
				e[0] = pc - at; e[1] = debt; e[2] = sum; e[3] = r[0]; e[4] = d->GET_SR();
				e[5] = T2ReadLong(HighWram, count - HIGH); e[6] = r[1]; e[7] = r[8];
			}
			for (int k = 0; k < 8; ++k) expect("waiting loop", end[1][k], end[0][k]);
			expect("one turn", end[1][5], 1);
		}
	}
	cpu->onchip.FTCSR = 0;
}

static void memory(SH2_struct *cpu, SH2_struct *peer)
{
	DynarecSh2 *d = engine(cpu);
	u32 *r = d->GetGenRegPtr();
	for (int w = 0; w < 3; ++w) {
		const u32 value = 0x8192c3d4;
		const u32 signed_value = w == 0 ? (u32)(s8)value : w == 1 ? (u32)(s16)value : value;
		for (u32 offset : { 0u, 0x100000u - (1u << w) }) {
			u32 read_cost = 0, write_cost = 0;
			for (u32 base : { (u32)HIGH, (u32)LOW, MIRROR | HIGH, MIRROR | LOW }) {
				const bool alias = (base & MIRROR) != 0, low = (base & ~MIRROR) == LOW;
				u8 *ram = low ? LowWram : HighWram;
				u8 *other = low ? HighWram : LowWram;
				const u32 start = offset & ~3u;
				alignas(4) u8 expected[4];
				T2WriteLong(other, start, 0x55667788);
				T2WriteLong(ram, start, 0x11223344);
				T2WriteLong(expected, 0, 0x11223344);
				if (w == 0) T2WriteByte(expected, offset & 3, value & 255);
				if (w == 1) T2WriteWord(expected, offset & 3, value & 65535);
				if (w == 2) T2WriteLong(expected, 0, value);
				r[1] = base + offset;
				r[2] = value;
				const u32 written = run(cpu, STORE + w * 8);
				expect("store and neighbors", T2ReadLong(ram, start), T2ReadLong(expected, 0));
				expect("other bank", T2ReadLong(other, start), 0x55667788);
				if (base == HIGH) write_cost = written;
				expect("store charge", written, write_cost + (alias ? low ? 7 : 2 : 0));
				r[2] = 0;
				const u32 loaded = run(cpu, LOAD + w * 8);
				expect("signed load", r[2], signed_value);
				if (base == HIGH) read_cost = loaded;
				const u32 charge = alias ? low ? 4 : 2 : 0;
				expect("load charge", loaded, read_cost + charge);
				if (alias) {
					engine(peer)->memcycle_ = 0;
					r[2] = 0;
					expect("nested load", run(cpu, LOAD + w * 8, 1, peer), read_cost);
					expect("nested data", r[2], signed_value);
					expect("peer charge", engine(peer)->memcycle_, charge);
					engine(peer)->memcycle_ = 0;
					r[2] = value;
					expect("nested store", run(cpu, STORE + w * 8, 1, peer), write_cost);
					expect("peer store charge", engine(peer)->memcycle_, low ? 7 : 2);
					engine(peer)->memcycle_ = 0;
				}
			}
		}
	}
	for (u32 base : { (u32)HIGH, (u32)LOW, MIRROR | HIGH, MIRROR | LOW }) {
		u8 *ram = (base & ~MIRROR) == LOW ? LowWram : HighWram;
		T2WriteLong(ram, 0x10000, 0x86751324);
		r[1] = base + 0x10000;
		r[3] = DONE;
		run(cpu, DELAY);
		expect("delay slot register", r[1], 0x86751324);
		expect("delayed jump", d->GET_PC(), DONE);
		T2WriteLong(ram, 0x10000, 3);
		T2WriteLong(ram, 0x10004, 5);
		r[1] = base + 0x10000;
		r[2] = base + 0x10004;
		d->SET_MACH(0);
		d->SET_MACL(0);
		run(cpu, MAC);
		expect("first operand", r[1], base + 0x10004);
		expect("second operand", r[2], base + 0x10008);
		expect("product", d->GET_MACL(), 15);
		expect("product high", d->GET_MACH(), 0);
	}
}

// A store into the first instruction must evict the translated block.
// Exercise each position in the bitmap byte, including the second half
// of an aligned long store with no code in the first half.
static void dirty(SH2_struct *cpu)
{
	u32 *r = engine(cpu)->GetGenRegPtr();
	for (u32 mirror : { 0u, (u32)MIRROR })
	for (int w = 0; w < 3; ++w) for (int bit = 0; bit < 8; ++bit) {
		if (w == 2 && !(bit & 1)) continue;
		const u32 pc = HIGH + (mirror ? 0x3000 : 0x1200) + cpu->isslave * 0x400 + w * 0x100 + bit * 34;
		block(pc, 0xe501, pc + 8);
		run(cpu, pc);
		expect("first instruction", r[5], 1);
		r[1] = mirror | (w == 0 ? pc + 1 : w == 1 ? pc : pc - 2);
		r[2] = 0x0009e53f;
		run(cpu, STORE + w * 8);
		expect("changed instruction", T2ReadWord(HighWram, pc - HIGH), 0xe53f);
		run(cpu, pc);
		expect("new translation", r[5], 0x3f);
	}
}

// Translate two overlapping blocks. Replace their shared delay slot
// through the other alias. Try both translators, both processors and
// both sides of a reset, up to the last halfword of high RAM.
static void owners(SH2_struct *cpu, int pass)
{
	CompileBlocks *c = CompileBlocks::getInstance();
	u32 *r = engine(cpu)->GetGenRegPtr();
	for (u32 offset : {0x400u, 0x10100u, 0x80100u, 0xfff00u, 0xffffcu})
	for (u32 alias : {0u, (u32)MIRROR}) {
		// Use fresh addresses for each pair. The original core can reuse
		// an old block number during setup after a reset, before the write.
		const u32 base = (HIGH + offset - 4) ^ ((2 * pass + cpu->isslave) << 13);
		const u32 pc = base | alias;
		const u32 other = base ^ 0x20000;
		SH2WriteNotify(base, 8);
		SH2WriteNotify(other, 8);
		// Same offsets, another page. Its block must survive this write.
		instruction(other, 0xe501);
		instruction(other + 2, 0xe602);
		instruction(other + 4, 0xa000);
		instruction(other + 6, 0xe715);
		run(cpu, other | alias);
		expect("other delay slot", r[7], 0x15);
		Block *saved = c->LookupTable[adress_mask(other)];
		instruction(base, 0xe521);                    // mov #0x21,r5
		instruction(base + 2, 0xe632);                // mov #0x32,r6
		instruction(base + 4, 0xa000);                // bra
		instruction(base + 6, 0xe743);                // mov #0x43,r7
		r[7] = 0;
		run(cpu, pc);
		expect("first delay slot", r[7], 0x43);
		r[7] = 0;
		run(cpu, pc + 2);
		expect("shared delay slot", r[7], 0x43);
		Block **entries = c->LookupTable + adress_mask(pc);
		expect("two owners", entries[0] && entries[1], 1);
		expect("translator", !!(entries[0]->flags & BLOCK_OLD), !!alias);
		expect("unrelated block live", saved && c->LookupTable[adress_mask(other)] == saved, 1);
		instruction(base + 6, 0xe754);
		SH2WriteNotify((pc + 6) ^ MIRROR, 2);
		expect("both owners removed", !entries[0] && !entries[1], 1);
		expect("unchanged owner", saved && c->LookupTable[adress_mask(other)] == saved, 1);
		u32 count = c->compile_count_;
		run(cpu, other | alias);
		expect("no extra translation", c->compile_count_, count);
		run(cpu, pc + 2);
		expect("changed shared slot", r[7], 0x54);
		r[7] = 0;
		run(cpu, pc);
		expect("changed first slot", r[7], 0x54);
	}
}

// Warm two consecutive entries. A long store invalidates both. A byte or
// word changes only the first entry and must leave its neighbor alone.
static void low_slots(SH2_struct *cpu)
{
	u32 *r = engine(cpu)->GetGenRegPtr();
	for (u32 mirror : { 0u, (u32)MIRROR }) for (int w = 0; w < 3; ++w) {
		const u32 start = 0x2000 + (mirror ? 0x200 : 0) + cpu->isslave * 0x100 + w * 16;
		const u32 pc = LOW + start;
		T2WriteWord(LowWram, start, 0xe501);
		T2WriteWord(LowWram, start + 2, 0xe602);
		T2WriteWord(LowWram, start + 4, 0xa000);
		T2WriteWord(LowWram, start + 6, 0x0009);
		run(cpu, pc);
		run(cpu, pc + 2);
		Block **slots = CompileBlocks::getInstance()->LookupTableLow + start / 2;
		Block *other = slots[1];
		expect("low code present", slots[0] && other, 1);
		r[1] = mirror | (pc + (w == 0));
		r[2] = w == 2 ? 0xe54de633 : 0xe54d;
		run(cpu, STORE + w * 8);
		expect("first low slot", slots[0] == NULL, 1);
		expect("second low slot", slots[1] == (w == 2 ? NULL : other), 1);
		run(cpu, pc + 2);
		expect("second low instruction", r[6], w == 2 ? 0x33 : 2);
		run(cpu, pc);
		expect("first low instruction", r[5], 0x4d);
	}
}

static void exits(SH2_struct *cpu)
{
	DynarecSh2 *d = engine(cpu);
	u32 *r = d->GetGenRegPtr();
	d->SET_VBR(HIGH);
	run(cpu, NEXT);                   // allow a chain on the first trial
	run(cpu, HANDLER);
	for (u32 pc : { PLAIN, PAID }) {
		r[1] = MIRROR | LOW | 0x10000;
		const u32 cost = run(cpu, pc);
		expect("first target", d->GET_PC(), NEXT);
		if (cost < 2) exit(2);
		for (int level : { 0, 4, 5, 6, 16 }) for (int extra : { -1, 0, 1 }) {
			r[3] = 0;
			r[15] = STACK;
			d->SET_SR(0x51);
			if (level) SH2SendInterrupt(cpu, VECTOR, level);
			const u32 spent = run(cpu, pc, cost + extra);
			const bool taken = level > 5, more = extra > 0;
			expect("next block", r[3], more ? taken ? 0x72 : 0x31 : 0);
			expect("exit PC", d->GET_PC(), more ? DONE : taken ? HANDLER : NEXT);
			expect("stack", r[15], STACK - (taken ? 8 : 0));
			if (!more) expect("first block cycles", spent, cost);
			if (taken) {
				expect("interrupted PC", T2ReadLong(HighWram, STACK - HIGH - 8), NEXT);
				expect("interrupted SR", T2ReadLong(HighWram, STACK - HIGH - 4), 0x51);
			}
			if (level) SH2RemoveInterrupt(cpu, VECTOR, level);
		}
	}
}

int main()
{
	if (SH2Init(3)) return 2;
	BiosRom = T2MemoryInit(0x80000);
	BupRam = T1MemoryInit(0x10000);
	CartInit(NULL, CART_NONE);
	yabsys.emulatebios = 0;
	yabsys.extend_backup = 0;
	yabsys.LineCount = 1;
	yabsys.VBlankLineCount = 0;
	for (int pass = 0; pass < 2; ++pass) {
		u8 *old_high = HighWram, *old_low = LowWram;
		HighWram = T2MemoryInit(0x100000);
		LowWram = T2MemoryInit(0x100000);
		if (!HighWram || !LowWram || !BiosRom || !BupRam) return 2;
		MappedMemoryInit();
		program();
		SH2Reset(MSH2);
		SH2Reset(SSH2);
		if (pass == 0) {
			CompileBlocks *c = CompileBlocks::getInstance();
			for (u32 op = 0; op < 65536; ++op)
				expect("decode", c->dsh2_instructions[op], c->opcodeIndex(op));
		}
		for (SH2_struct *cpu : { MSH2, SSH2 }) {
			memory(cpu, cpu == MSH2 ? SSH2 : MSH2);
			dirty(cpu);
			low_slots(cpu);
			exits(cpu);
			owners(cpu, pass);
			waiting(cpu);
		}
		if (old_high) T2MemoryDeInit(old_high);
		if (old_low) T2MemoryDeInit(old_low);
	}
	printf("%u SH-2 checks passed\n", checks);
	return 0;
}
