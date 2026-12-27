// Runs one made-up SH-2 program on the Saturn core's two processors, in time slices, and prints
// after every 64 slices a sum of all it could see: registers, cycles, work RAM, and every access
// to a device with its order. Built and run by check-saturn-translator.py.
//
//   host SEED SLICES [TRACE_FROM]
//
// BIRD_SH2_OLD=1: the translator the core comes with. BLOCKS=1: a slice is one block.
// Programs are made of whole pieces and jump only to where a piece starts, so they rarely run
// into data. When one does, both translators have to end at the same place.
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
extern "C" {
#include "sh2core.h"
#include "sh2d.h"
#include "memory.h"
#include "cs0.h"
#include "yabause.h"
}
#include "sh2_dynarec_devmiyax/DynarecSh2.h"
extern "C" {
u32 *SH2DynCyclesAhead(SH2_struct *);
extern SH2Interface_struct SH2Dyn;
SH2Interface_struct *SH2CoreList[] = { &SH2Dyn, NULL };
}

static u64 sum = 0x1234, seed;
static u32 rnd() { seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; return seed >> 16; }
static u32 rnd(u32 n) { return rnd() % n; }
static void note(u64 v) { sum = (sum ^ v) * 0x9e3779b97f4a7c15ull; sum ^= sum >> 29; }

// ---- devices: every address outside RAM and ROM. What is read depends on all accesses before ----
static u32 noise;
static u32 device(u32 a) { a *= 0x9e3779b9u; return a ^ a >> 15 ^ noise; }
static void touched(u32 a, u32 v, int kind)
{
	note((u64)a << 32 | v);
	note(kind);
	noise += 0x1357;
	// Not on a longword write: an exception pushes with one, under the lock that a new interrupt takes
	if (kind < 6 && (device(a) & 31) == 5)
		SH2SendInterrupt(noise & 0x1000 ? SSH2 : CurrentSH2, 64 + (a >> 3 & 7), 1 + (a >> 6 & 15));
}
static u8 read_byte(u32 a) { touched(a, 0, 1); return device(a); }
static u16 read_word(u32 a) { touched(a, 0, 2); return device(a); }
static u32 read_long(u32 a) { touched(a, 0, 3); return device(a) * 5; }
static void write_byte(u32 a, u8 v) { touched(a, v, 4); }
static void write_word(u32 a, u16 v) { touched(a, v, 5); }
static void write_long(u32 a, u32 v) { touched(a, v, 6); }

// The old translator keeps an address in w1 to w6 over its calls into C, which a C compiler does
// not promise. That it works by luck of the build is not asked here: these keep them.
extern "C" { uintptr_t real_call[6]; }
#define KEEPING(n) \
	extern "C" void keeping##n(); \
	__asm__(".text\nkeeping" #n ":\n sub sp,sp,#144\n stp x29,x30,[sp]\n stp x1,x2,[sp,#16]\n stp x3,x4,[sp,#32]\n" \
		" stp x5,x6,[sp,#48]\n stp x7,x8,[sp,#64]\n stp x9,x10,[sp,#80]\n stp x11,x12,[sp,#96]\n stp x13,x14,[sp,#112]\n" \
		" adrp x9,real_call\n add x9,x9,:lo12:real_call\n ldr x9,[x9,#" #n "*8]\n blr x9\n" \
		" ldp x29,x30,[sp]\n ldp x1,x2,[sp,#16]\n ldp x3,x4,[sp,#32]\n ldp x5,x6,[sp,#48]\n ldp x7,x8,[sp,#64]\n" \
		" ldp x9,x10,[sp,#80]\n ldp x11,x12,[sp,#96]\n ldp x13,x14,[sp,#112]\n add sp,sp,#144\n ret\n");
KEEPING(0) KEEPING(1) KEEPING(2) KEEPING(3) KEEPING(4) KEEPING(5)

// ---- programs --------------------------------------------------------------------------------
enum : u32 { CODE = 0x06001000, CODE_END = 0x06003000, STACK = 0x060f0000, POOL = 64 };
static u32 at;                                       // the next free place
static u32 starts[(CODE_END - CODE) / 2];            // where a piece starts
static int starts_n;
struct Branch { u32 at; int kind; };
static Branch branches[(CODE_END - CODE) / 2];
static int branches_n;
static bool sleeps;

static u32 some_start() { return starts[rnd(starts_n)]; }
static u32 some_data()
{
	static const u32 base[] = {
		0x06010000, 0x06010000, 0x06010000, 0x06010000, 0x26010000, 0x060ff800,      // work RAM, its uncached mirror
		0x00210000, 0x20210000, 0x02000000, 0x00000400,                              // the slower RAM, the cartridge, the ROM
		0x05c00000, 0x25e00000, 0x25a00000,                                          // pictures and sound
	};
	return base[rnd(sizeof(base) / sizeof(*base))] + rnd(0x200) * 4;
}
static void put(u32 a, u16 v) { MappedMemoryWriteWord(a, v, NULL); }
static void op(u16 v) { put(at, v); at += 2; }
static bool room(int n) { return (at & 511) + 2 * n < 512 - POOL - 2; }

static u16 any_instruction()
{
	static const u16 list[] = {
		0x0008, 0x0009, 0x0018, 0x0019, 0x0028, 0x0029, 0x0002, 0x0012, 0x000a, 0x001a, 0x0004, 0x0005, 0x0006, 0x0007, 0x000c, 0x000d, 0x000e, 0x000f,
		0x1000, 0x1000, 0x2000, 0x2001, 0x2002, 0x2004, 0x2005, 0x2006, 0x2007, 0x2008, 0x2009, 0x200a, 0x200b, 0x200c, 0x200d, 0x200e, 0x200f,
		0x3000, 0x3002, 0x3003, 0x3004, 0x3004, 0x3005, 0x3006, 0x3007, 0x3008, 0x300a, 0x300b, 0x300c, 0x300d, 0x300e, 0x300f,
		0x4000, 0x4001, 0x4004, 0x4005, 0x4010, 0x4011, 0x4015, 0x4020, 0x4021, 0x4024, 0x4024, 0x4025, 0x4008, 0x4018, 0x4028, 0x4009, 0x4019, 0x4029, 0x401b,
		0x4002, 0x4012, 0x4022, 0x4003, 0x4013, 0x4023, 0x4006, 0x4016, 0x4007, 0x400a, 0x401a, 0x400e, 0x400f, 0x400f,
		0x5000, 0x5000, 0x5000, 0x6000, 0x6001, 0x6002, 0x6003, 0x6004, 0x6005, 0x6006, 0x6007, 0x6008, 0x6009, 0x600a, 0x600b, 0x600c, 0x600d, 0x600e, 0x600f,
		0x7000, 0x7000, 0x8000, 0x8100, 0x8400, 0x8500, 0x8800, 0x9000, 0xc000, 0xc100, 0xc200, 0xc400, 0xc500, 0xc600, 0xc800, 0xc900, 0xca00, 0xcb00, 0xcc00, 0xcd00, 0xce00, 0xcf00,
		0xe000, 0xe000,
	};
	const u16 o = list[rnd(sizeof(list) / sizeof(*list))];
	const u16 n = rnd(16) << 8, m = rnd(16) << 4, d = rnd(256);
	switch (o >> 12)
	{
	case 0x0:
		if ((o & 15) == 8 || (o & 15) == 9) return o == 0x0029 ? o | n : o;
		return (o & 15) == 2 || (o & 15) == 10 ? o | n : o | n | m;
	case 0x1: case 0x5: return o | n | m | rnd(16);
	case 0x2: case 0x3: case 0x6: return o | n | m;
	case 0x4: return (o & 15) == 15 ? o | n | m : o | n;
	case 0x7: case 0xe: return o | n | d;
	case 0x9: return o | n | (8 + rnd(60));
	default: return o | d;
	}
}
// mov.l @(disp,pc),Rn from the end of every 512 bytes: eight places to jump to, seven of data, a stack
static void load(int r, bool start)
{
	const u32 pool = (at & ~511u) + 512 - POOL, base = (at + 4) & ~3u;
	op(0xd000 | r << 8 | ((pool - base) / 4 + (start ? rnd(8) : r == 15 ? 15 : 8 + rnd(7))));
}
static void forget(int r) { op(0xe000 | r << 8 | rnd(256)); }     // nothing writes to the program by its own address
static void jump()
{
	const int r = rnd(15);
	switch (rnd(6))
	{
	case 0: load(r, true); op(0x400b | r << 8); forget(r); break;                       // jsr
	case 1: load(r, true); op(0x402b | r << 8); forget(r); break;                       // jmp
	case 2: load(r, true); op(0x402a | r << 8); forget(r); op(0x000b); op(any_instruction()); break;       // lds, rts
	case 3: load(15, false); load(r, true); op(0x2f06); op(0x2f06 | r << 4); op(0x002b); forget(r); break; // rte
	case 4: load(15, false); load(r, true); op(0x2f06 | r << 4); op(0x4f26); forget(r); op(0x000b); op(any_instruction()); break;
	case 5: op(0xc340); break;                                                          // trapa
	}
}
static void branch(int kind, u16 o) { branches[branches_n++] = { at, kind }; op(o); }
// A loop that waits for a byte, in RAM or at a device
static void wait_for_byte()
{
	static const u16 list[] = { 0xc800, 0xc800, 0x2008, 0x8800, 0x600c, 0xc900, 0x4000, 0x4024, 0xe100, 0x0009, 0x3000 };
	const int r = 1 + rnd(14), n = 1 + rnd(3);
	load(r, false);
	op(0x8400 | r << 4 | rnd(16));
	for (int k = 0; k < n; k++)
	{
		const u16 o = list[rnd(sizeof(list) / sizeof(*list))];
		op((o >> 12) >= 8 ? o | rnd(256) : o);
	}
	op(0x8900 | rnd(2) << 9 | (0x100 - n - 3));
}
static void piece()
{
	const u32 k = rnd(100);
	const int r = rnd(15);
	if (!room(10)) { starts[starts_n++] = at; op(any_instruction()); return; }
	starts[starts_n++] = at;
	if (k < 62) op(any_instruction());
	else if (k < 79) load(rnd(16), false);
	else if (k < 80) { op((rnd(2) ? 0x002a : 0x0022) | r << 8); op(0x2f06 | r << 4); forget(r); }       // sts pr, stc vbr
	else if (k < 81) { op(0xc700 | rnd(256)); op(0x6002 | r << 8); forget(0); }                         // mova
	else if (k < 86) branch(0, 0x8900 | rnd(2) << 9);                                                   // bt, bf
	else if (k < 91) { branch(0, 0x8d00 | rnd(2) << 9); op(any_instruction()); }                        // bt/s, bf/s
	else if (k < 93) { branch(1, 0xa000); op(any_instruction()); }                                      // bra
	else if (k < 94) { branch(1, 0xb000); op(any_instruction()); }                                      // bsr
	else if (k < 95) { branch(2, 0xe000 | r << 8); op((rnd(2) ? 0x0003 : 0x0023) | r << 8); op(any_instruction()); } // bsrf, braf
	else if (k < 97) jump();
	else if (k < 98) wait_for_byte();
	else if (sleeps && rnd(3) == 0) op(0x001b);
	else op((rnd(2) ? 0x401e : 0x4017) | rnd(16) << 8);                                                 // ldc gbr
}
static void program()
{
	u32 pools[(CODE_END - CODE) / 512];
	int pools_n = 0;
	starts_n = branches_n = 0;
	for (at = CODE; at < CODE_END;)
	{
		if ((at & 511) < 512 - POOL - 4) { piece(); continue; }
		if (at + 512 > CODE_END) branch(1, 0xa000); else op(0xa000 | POOL / 2);
		op(any_instruction());
		pools[pools_n++] = at;
		at += POOL;
	}
	for (int k = 0; k < pools_n; k++)
	{
		at = pools[k];
		for (int i = 0; i < POOL / 4; i++)
		{
			const u32 v = i < 8 ? some_start() : i < 15 ? some_data() : STACK + rnd(0x800) * 4;
			op(v >> 16); op(v);
		}
	}
	for (int k = 0; k < branches_n;)
	{
		const Branch &b = branches[k];
		const int to = (int)some_start() - (int)(b.at + (b.kind == 2 ? 6 : 4));
		if (b.kind == 0 ? to < -200 || to > 200 : b.kind == 1 ? to < -500 || to > 500 : to < -128 || to > 127) continue;
		const u16 o = MappedMemoryReadWord(b.at, NULL);
		put(b.at, b.kind == 0 ? o | (to >> 1 & 255) : b.kind == 1 ? o | (to >> 1 & 0xfff) : o | (to & 255));
		k++;
	}
	for (u32 a = 0; a < 0x400; a += 4) { const u32 v = some_start(); T2WriteLong(BiosRom, a, v); T2WriteLong(HighWram, a, v); }
	for (u32 a = 0x10000; a < 0x10900; a += 4) { T2WriteLong(HighWram, a, rnd(3) ? rnd() : some_data()); T2WriteLong(LowWram, a, rnd()); }
}

// A program that ran into data met something the core can't translate
static void ended(int)
{
	char t[64];
	if (write(1, t, snprintf(t, sizeof(t), "ended, sum %016llx\n", (unsigned long long)sum)) < 0) _exit(2);
	_exit(0);
}

int main(int argc, char **argv)
{
	if (argc < 3) return 2;
	seed = strtoull(argv[1], 0, 0) * 0x2545f4914f6cdd1dull + 99;
	sleeps = strtoull(argv[1], 0, 0) % 16 == 0;
	const int slices = atoi(argv[2]), trace = argc > 3 ? atoi(argv[3]) : 1 << 30;
	const bool blocks = getenv("BLOCKS") != NULL;
	setvbuf(stdout, NULL, _IOLBF, 1 << 16);
	const int ends[] = { SIGSEGV, SIGBUS, SIGILL, SIGABRT };
	for (int k : ends) signal(k, ended);

	if (SH2Init(3)) return 2;
	BiosRom = T2MemoryInit(0x80000); HighWram = T2MemoryInit(0x100000); LowWram = T2MemoryInit(0x100000); BupRam = T1MemoryInit(0x10000);
	CartInit(NULL, CART_NONE);
	MappedMemoryInit();
	for (int i = 8; i < 0x1000; i++)
	{
		if ((i & 0xff0) == 0x600 || (i & 0xff0) == 0x020) continue;
		ReadByteList[i] = read_byte; ReadWordList[i] = read_word; ReadLongList[i] = read_long;
		WriteByteList[i] = write_byte; WriteWordList[i] = write_word; WriteLongList[i] = write_long;
	}
	yabsys.emulatebios = 0; yabsys.extend_backup = 0;
	yabsys.LineCount = 1; yabsys.VBlankLineCount = 0;
	program();

	SH2_struct *const cpu[2] = { MSH2, SSH2 };
	tagSH2 *state[2];
	for (int i = 0; i < 2; i++)
	{
		SH2Reset(cpu[i]);
		tagSH2 *t = state[i] = ((DynarecSh2 *)cpu[i]->ext)->getDynaSh();
		uintptr_t *call = &t->getmembyte;
		void (*const keeping[])() = { keeping0, keeping1, keeping2, keeping3, keeping4, keeping5 };
		for (int k = 0; k < 6; k++) { real_call[k] = call[k]; call[k] = (uintptr_t)keeping[k]; }
		for (int k = 0; k < 15; k++) t->GenReg[k] = rnd(3) ? some_data() : rnd();
		t->GenReg[15] = STACK + i * 0x4000;
		t->CtrlReg[0] = rnd(2) ? 0xf0 : 0; t->CtrlReg[1] = some_data(); t->CtrlReg[2] = 0x06000000;
		t->SysReg[3] = some_start(); t->SysReg[2] = some_start();
	}
	for (int s = 0; s < slices; s++)
	{
		for (int i = 0; i < 2; i++)
		{
			tagSH2 *t = state[i];
			CurrentSH2 = cpu[i];
			if (rnd(40) == 0) SH2SendInterrupt(cpu[i], 64 + rnd(8), 1 + rnd(15));
			const u32 n = blocks ? 1 : 2 + rnd(rnd(10) ? 170 : 3000), from = t->SysReg[3];
			SH2Core->Exec(cpu[i], n);
			for (int k = 0; k < 16; k++) note(t->GenReg[k]);
			for (int k = 0; k < 3; k++) note(t->CtrlReg[k]);
			for (int k = 0; k < 4; k++) note(t->SysReg[k]);
			const u32 pc = t->SysReg[3];
			if (!(pc & 1)) { note(cpu[i]->cycles); note(*SH2DynCyclesAhead(cpu[i])); }     // odd: see below
			if (s >= trace)
			{
				printf("%d.%d from %08x for %u: pc %08x sr %x gbr %x vbr %x mach %x macl %x pr %x cycles %u ahead %u sum %016llx\n  ", s, i, from, n, pc,
					t->CtrlReg[0], t->CtrlReg[1], t->CtrlReg[2], t->SysReg[0], t->SysReg[1], t->SysReg[2], cpu[i]->cycles, *SH2DynCyclesAhead(cpu[i]), (unsigned long long)sum);
				for (int k = 0; k < 16; k++) printf(" %08x", t->GenReg[k]);
				puts("");
			}
			// A real processor stops at an odd address. The old translator runs the code beside it.
			if (pc & 1) ended(0);
			if (rnd(24) == 0 || pc < CODE || pc >= CODE_END)
			{
				t->SysReg[3] = some_start(); t->CtrlReg[2] = 0x06000000;
				for (int k = 0; k < 15; k++) if (rnd(3)) t->GenReg[k] = some_data();
				t->GenReg[15] = STACK + i * 0x4000;
			}
		}
		if (s % 256 == 255) program();       // over the old one: its translations have to go
		if (s % 64 == 63 || s + 1 == slices)
		{
			for (int k = 0; k < 0x100000; k += 8) note(*(u64 *)(HighWram + k));
			for (int k = 0; k < 0x100000; k += 8) note(*(u64 *)(LowWram + k));
			printf("%d %016llx\n", s, (unsigned long long)sum);
		}
	}
	fflush(stdout);
	exit(0);       // the core's counts are printed on the way out
}
