// Dreamcast display lists as a game sends them: bench play|fuzz N [SUM]
struct slock;
extern "C" struct slock *slock_new(void) { return 0; }
extern "C" void slock_free(struct slock *) {}
#include LISTS
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <arm_neon.h>

TA_context *ta_ctx;
tad_context ta_tad;
static u64 sum = 14695981039346656037ull;
static inline void eat(u64 v) { sum = (sum ^ v) * 0x100000001b3ull; }
void asic_RaiseInterrupt(HollyInterruptID n) { eat(n); }
void GenericLog(LogTypes::LOG_LEVELS, LogTypes::LOG_TYPE, const char *, int, const char *, ...) {}
static TA_context context;
static u8 *room;
void SetCurrentTARC(u32 addr)
{
	if (addr != TACTX_NONE) { if (ta_ctx) SetCurrentTARC(TACTX_NONE); ta_ctx = &context; ta_tad = context.tad; }
	else { context.tad = ta_tad; ta_ctx = 0; ta_tad.Reset(0); }
}
u8 pvr_regs[pvr_RegSize];
#include "lut.h"	// the table of ta_vtx.cpp, cut out by check-flycast-fast.py
extern "C" void DYNACALL TAWriteSQ_other(u32 address, u8 *sqb) { eat(address); }
#if OLD
extern "C" NOINLINE void DYNACALL TAWriteSQ(u32 address, u8 *sqb)
{
	u32 address_w = address & 0x01FFFFE0;
	u8 *sq = &sqb[address & 0x20];
	if (likely(address_w < 0x800000)) ta_vtx_data32(sq);
	else TAWriteSQ_other(address, sqb);
}
#endif
static void (*volatile sqw)(u32, u8 *) = TAWriteSQ;
static u64 luck = 88172645463325252ull;
static u32 rnd(u32 n) { luck ^= luck << 13; luck ^= luck >> 7; luck ^= luck << 17; return (luck >> 11) % n; }
static u8 sq[64] __attribute__((aligned(64)));
static u32 where;

// The game fills the store queue word by word, as translated code does, and sends it.
static inline void put(u32 first, u32 more)
{
	u8 *to = sq + (where & 32);
	for (int i = 0; i < 8; i++) { *(volatile u32 *)(to + 28 - 4 * i) = i == 7 ? first : more + i; }
	sqw(0xE0000000 | where, sq);
	where = (where + 32) & 0x7fffe0;
}
static NOINLINE void frame(u32 polygons)
{
	ta_vtx_ListInit();
	for (int list = 0; list < 3; list++) {
		static const u32 type[3] = {0, 2, 4};
		for (u32 p = 0; p < polygons; p++) {
			u32 kind = p % 7 == 0 ? 0x28 : p % 5 == 0 ? 0x08 : 0x0c;	// texture, 64 byte or packed vertices
			put(0x80800000 | type[list] << 24 | kind, p);
			for (u32 v = 0; v < 4 + p % 6; v++) { put(0xe0000000 | (v == 3 + p % 6) << 28, v); }
		}
		put(0, 0);
	}
}
static void look()
{
	u8 *end = ta_tad.End();
	eat(end - room); eat(ta_fsm[2048]); eat(ta_fsm_cl); eat(ta_tad.thd_data - ta_tad.thd_root);
	if (end > room && end <= room + TA_DATA_SIZE) for (u64 *p = (u64 *)room; p < (u64 *)end; p++) eat(*p);
}
int main(int argc, char **argv)
{
	room = (u8 *)aligned_alloc(4096, TA_DATA_SIZE + 4096);
	memset(room, 0, TA_DATA_SIZE);
	context.tad.Reset(room);
	int n = atoi(argv[2]);
	if (!strcmp(argv[1], "play")) {
		for (int i = 0; i < n; i++) frame(700);
		look();
	} else {
		luck += n * 7919;
		for (int i = 0; i < 400000; i++) {
			if (!rnd(3000)) { if (rnd(4)) ta_vtx_ListInit(); else ta_vtx_ListCont(); }
			if (!rnd(20000) && ta_ctx) SetCurrentTARC(TACTX_NONE);
			if (!rnd(9000) && ta_ctx) { look(); if (rnd(2)) ta_tad.thd_data = room + TA_DATA_SIZE - 32 * rnd(6); }
			if (!rnd(9000)) ta_vtx_SoftReset();
			u32 to = rnd(200) ? 0 : rnd(4) << 23;
			u32 first = rnd(4) ? "\0\2\4\5\7\7\7\7"[rnd(8)] << 29 | rnd(8) << 24 | rnd(256) : rnd(256) << 24 | rnd(65536);
			if (!rnd(6)) first &= 0xfffffff;
			if ((first >> 24 & 7) > 4) first &= ~0x04000000;	// lists 5 to 7 don't exist
			for (int k = 0; k < 8; k++) *(u32 *)&sq[(where & 32) + 4 * k] = k ? rnd(1 << 30) : first;
			if (rnd(30)) sqw(0xE0000000 | to | where, sq); else { u32 four[32]; for (u32 &x : four) x = rnd(1 << 26) | rnd(8) << 29; four[0] = first; ta_vtx_data(four, 1 + rnd(4)); }
			where = (where + 32) & 0x7fffe0;
		}
		if (ta_ctx) look();
	}
	printf("%016llx\n", (unsigned long long)sum);
	return argc > 3 && strtoull(argv[3], 0, 16) != sum;
}
