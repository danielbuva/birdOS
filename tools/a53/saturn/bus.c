/* Compare every width, the two halves of a long and every chip access.
 * The 68000 always uses the SCSP bus in this build. GPL-2.0-or-later. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "memory.h"
#include "m68kmusashi.c"

static u8 *SoundRam;
static u16 ram[2][0x40000];
struct Events {
   u32 count;
   u32 rows[2][3];
};
static struct Events events;

static void event(u32 kind, u32 address, u32 value)
{
   unsigned n = events.count++;
   if (n < 2) {
      events.rows[n][0] = kind;
      events.rows[n][1] = address;
      events.rows[n][2] = value;
   }
}

static u8 FASTCALL scsp_r_b(u32 a) { event(1, a, 0); return a ^ 0x56; }
static u16 FASTCALL scsp_r_w(u32 a) { event(2, a, 0); return a ^ 0x9876; }
static void FASTCALL scsp_w_b(u32 a, u8 d) { event(3, a, d); }
static void FASTCALL scsp_w_w(u32 a, u16 d) { event(4, a, d); }
#include "bus-source.h"

static u32 draw(void)
{
   static u32 x = 676;
   x ^= x << 13;
   x ^= x >> 17;
   x ^= x << 5;
   return x;
}

static u32 before(unsigned op, u32 a, u32 v)
{
   switch (op) {
      case 0: return rw_funcs.r_8(a);
      case 1: return rw_funcs.r_16(a);
      case 2: {
         u32 hi = rw_funcs.r_16(a);
         return (hi << 16) | rw_funcs.r_16(a + 2);
      }
      case 3: rw_funcs.w_8(a, v); break;
      case 4: rw_funcs.w_16(a, v); break;
      case 5:
         rw_funcs.w_16(a, v >> 16);
         rw_funcs.w_16(a + 2, v & 0xffff);
         break;
   }
   return 0;
}

static u32 after(unsigned op, u32 a, u32 v)
{
   switch (op) {
      case 0: return m68k_read_memory_8(a);
      case 1: return m68k_read_memory_16(a);
      case 2: return m68k_read_memory_32(a);
      case 3: m68k_write_memory_8(a, v); break;
      case 4: m68k_write_memory_16(a, v); break;
      case 5: m68k_write_memory_32(a, v); break;
   }
   return 0;
}

int main(void)
{
   static const u32 edges[] = {
      0, 1, 2, 0x3fffe, 0x40000, 0x7fffc, 0x7fffe, 0x7ffff, 0x80000,
      0xffffe, 0xfffff, 0x100000, 0x100800, 0x100ec0, 0xfffffe
   };
   M68KMusashiSetReadB(c68k_byte_read);
   M68KMusashiSetReadW(c68k_word_read);
   M68KMusashiSetWriteB(c68k_byte_write);
   M68KMusashiSetWriteW(c68k_word_write);
   for (unsigned i = 0; i < 0x40000; ++i) ram[0][i] = ram[1][i] = draw();
   for (unsigned i = 0; i < 65536; ++i) {
      unsigned op = i % 6;
      u32 a = i/6 < sizeof edges/sizeof *edges ? edges[i/6] : draw() & (i%5 ? 0xfffff : 0xffffff);
      if (op%3) a &= ~1u;
      u32 v = draw();
      memset(&events, 0, sizeof events);
      SoundRam = (u8 *)ram[0];
      u32 expected = before(op, a, v);
      struct Events wanted = events;
      memset(&events, 0, sizeof events);
      SoundRam = (u8 *)ram[1];
      u32 actual = after(op, a, v);
      if (expected != actual || memcmp(&events, &wanted, sizeof events) ||
          ((i % 256 == 255 || i < 96) && memcmp(ram[0], ram[1], sizeof ram[0]))) {
         fprintf(stderr, "transaction %u operation %u address %08x differs\n", i, op, a);
         return 1;
      }
   }
   puts("65536 matching 68000 bus transactions, including RAM and register order");
   return 0;
}
