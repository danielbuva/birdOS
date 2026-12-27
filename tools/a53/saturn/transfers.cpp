// GPL-2.0-or-later. Link the actual core, with its ordinary memory handlers.
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "cs0.h"
#include "scu.h"
#include "sh2core.h"
#include "vdp1.h"
#include "vdp2.h"

extern std::atomic<int> vdp1_clock;
extern "C" void SucDmaExec(scudmainfo_struct *, int *);
extern "C" void BeforeDmaExec(scudmainfo_struct *, int *);
extern "C" void SucDmaCheck(scudmainfo_struct *, int);

static u32 random_state = 0x446d6101;
static u32 next()
{
   u32 x = random_state;
   x ^= x << 13;
   x ^= x >> 17;
   return random_state = x ^ (x << 5);
}

struct Result {
   scudmainfo_struct dma;
   int ticks, clock;
   u32 notifications, start, size, watch;
   u8 banks[4];
};
static Result seen;
alignas(16) static u8 high[0x100000], low[0x100000], video[2][2][0x80000];
static readwordfunc reader;
static writewordfunc writer;
static unsigned hits[2];

#ifdef CHECK_TRANSFER
extern "C" int __real_MappedMemoryVideoCopy(u32, u32, u32);
extern "C" int __wrap_MappedMemoryVideoCopy(u32 src, u32 dst, u32 bytes)
{
   int copied = __real_MappedMemoryVideoCopy(src, dst, bytes);
   if (copied) hits[(dst >> 21) & 1]++;
   return copied;
}
#endif

static u16 FASTCALL on_read(u32 a)
{
   seen.watch = seen.watch * 33 + a;
   return reader(a) ^ 0x398f;
}
static void FASTCALL on_write(u32 a, u16 v)
{
   seen.watch = seen.watch * 33 + a + v;
   writer(a, v ^ 0x52a8);
}
static void notify(u32 a, u32 n)
{
   seen.start = a;
   seen.size = n;
   seen.notifications++;
}

static void fail(const char *what, unsigned i)
{
   std::fprintf(stderr, "SCU difference in %s, case %u\n", what, i);
   std::exit(1);
}

static void compare_slice(unsigned i)
{
   static const u32 aliases[] = {0, 0x20000000, 0x40000000, 0x80000000};
   static const u32 edges[] = {0, 2, 0xfffc, 0x1fff8, 0x3fff0, 0x5fffe, 0x7f000};
   scudmainfo_struct in = {};
   const unsigned layer = i & 1, mode = i % 29;
   const u32 pos = (i % 5) ? next() % 0x3f800 * 2 : edges[(i / 5) % 7];
   const u32 src = (i % 9) ? next() % 0x7f800 * 2 : 0xffffe;
   in.mode = i % 3;
   in.ReadAddress = (i & 2 ? 0x00200000 : 0x06000000) + src;
   in.ReadAddress |= next() & 0xf0000000;
   in.WriteAddress = (layer ? 0x05e00000 : 0x05c00000) + pos;
   if (mode == 1) in.WriteAddress |= aliases[(i / 29) & 3];
   if (layer && mode == 2) in.WriteAddress |= 0x80000;
   in.ReadAdd = mode == 3 ? 0 : 4;
   if (!in.ReadAdd) in.ReadAddress &= ~3u;
   in.WriteAdd = mode == 4 ? 0 : mode == 5 ? 8 : 2;
   in.TransferNumber = 1 + next() % 997;
   if (mode == 6) in.TransferNumber = 0x7fffffff;
   int ticks = mode == 7 ? 0 : mode == 8 ? 1 : mode == 9 ? 0x7fffffff : 8 + next() % 491;
   // Keep every dispatched access in allocated memory. Odd lengths still write a full word.
   if (mode == 6) ticks = 128;
   const u32 ri = in.ReadAddress >> 16 & 0xfff, wi = in.WriteAddress >> 16 & 0xfff;
   reader = ReadWordList[ri];
   writer = WriteWordList[wi];
   if (mode == 10) ReadWordList[ri] = on_read;
   if (mode == 11) WriteWordList[wi] = on_write;
   ScuReset();
   if (mode == 12) { ScuRegs->D0EN = 0x100; ScuRegs->D0MD = 5; }
   if (mode == 13) { ScuRegs->D1EN = 0x100; ScuRegs->D1MD = 5; }
   if (mode == 14) { ScuRegs->D2EN = 0x100; ScuRegs->D2MD = 5; }
   Result old = {};
   const unsigned before = hits[layer];
   for (int arm = 0; arm < 2; arm++) {
      std::memset(&seen, 0, sizeof seen);
      seen.dma = in;
      seen.ticks = ticks;
      vdp1_clock = 73;
      Vdp1Ram = video[arm][0];
      Vdp2Ram = video[arm][1];
      A0_Updated = i >> 1 & 1;
      A1_Updated = i >> 2 & 1;
      B0_Updated = i >> 3 & 1;
      B1_Updated = i >> 4 & 1;
      (arm ? SucDmaExec : BeforeDmaExec)(&seen.dma, &seen.ticks);
      seen.clock = vdp1_clock.load();
      seen.banks[0] = A0_Updated; seen.banks[1] = A1_Updated;
      seen.banks[2] = B0_Updated; seen.banks[3] = B1_Updated;
      if (!arm) old = seen;
   }
   ReadWordList[ri] = reader;
   WriteWordList[wi] = writer;
   if (std::memcmp(&old, &seen, sizeof old)) fail("slice, clock, banks or callbacks", i);
   if (mode >= 10 && mode <= 14 && hits[layer] != before) fail("watch or sound guard", i);
   if (std::memcmp(video[0][layer] + pos, video[1][layer] + pos, 0x1000))
      fail("video RAM", i);
}

// A partial slice can cross from one descriptor into the next. Keep
// its high bit until the final word, then raise exactly one interrupt.
static void chain()
{
   ScuReset();
   std::memset(&seen, 0, sizeof seen);
   Vdp1Ram = video[1][0];
   Vdp2Ram = video[1][1];
   std::memset(Vdp1Ram, 0, 20);
   std::memset(Vdp2Ram + 0x40000, 0, 26);
   vdp1_clock = 4;
   A0_Updated = A1_Updated = B0_Updated = B1_Updated = 0;
   T2WriteLong(high, 0x6000, 24);
   T2WriteLong(high, 0x6004, 0x05e40000);
   T2WriteLong(high, 0x6008, 0x86002000);
   scudmainfo_struct d = {};
   d.ReadAddress = 0x06001000;
   d.WriteAddress = 0x05c00000;
   d.ReadAdd = 4;
   d.WriteAdd = 2;
   d.TransferNumber = 17;
   d.ModeAddressUpdate = 0x1000000;
   d.InDirectAdress = 0x06006000;
   SucDmaCheck(&d, 17);
   if (d.TransferNumber != 8 || d.InDirectAdress != 0x0600600c ||
       d.ReadAddress != 0x86002010 || d.WriteAddress != 0x05e40010 ||
       ScuRegs->IST || ScuRegs->NumberOfInterrupts ||
       seen.notifications != 2 || seen.start != 0x05e40000 || seen.size != 16 ||
       vdp1_clock.load() || A0_Updated || A1_Updated || !B0_Updated || B1_Updated ||
       T1ReadWord(Vdp1Ram, 18) || T1ReadWord(Vdp2Ram, 0x40010))
      fail("partial descriptor", 12001);
   for (unsigned j = 0; j < 18; j += 2)
      if (T1ReadWord(Vdp1Ram, j) != T2ReadWord(high, 0x1000 + j))
         fail("first descriptor data", 12001);
   for (unsigned j = 0; j < 16; j += 2)
      if (T1ReadWord(Vdp2Ram, 0x40000 + j) != T2ReadWord(high, 0x2000 + j))
         fail("partial descriptor data", 12001);
   SucDmaCheck(&d, 4);
   if (d.TransferNumber || d.ReadAddress != 0x86002018 || d.WriteAddress != 0x05e40018 ||
       ScuRegs->IST != 0x800 || ScuRegs->NumberOfInterrupts != 1 ||
       ScuRegs->interrupts[0].vector != 0x4b || seen.notifications != 3 ||
       seen.start != 0x05e40010 || seen.size != 8 || T1ReadWord(Vdp2Ram, 0x40018))
      fail("descriptor end", 12002);
   for (unsigned j = 0; j < 24; j += 2)
      if (T1ReadWord(Vdp2Ram, 0x40000 + j) != T2ReadWord(high, 0x2000 + j))
         fail("last descriptor data", 12002);
}

int main()
{
   static cartridge_struct cart;
   static SH2Interface_struct processor;
   processor.WriteNotify = notify;
   SH2Core = &processor;
   CartridgeArea = &cart;
   HighWram = high;
   LowWram = low;
   for (unsigned i = 0; i < sizeof high; i++) { high[i] = next(); low[i] = next(); }
   MappedMemoryInit();
   if (ScuInit()) return 2;
   for (unsigned i = 0; i < 12000; i++) compare_slice(i);
   if (std::memcmp(video[0], video[1], sizeof video[0])) fail("whole video RAM", 12000);
   chain();
#ifdef CHECK_TRANSFER
   if (MappedMemoryVideoCopy(0x06000001, 0x05c00000, 16) ||
       MappedMemoryVideoCopy(0x06000000, 0x05e00001, 16) ||
       MappedMemoryVideoCopy(0x06000000, 0x05e00000, 17) ||
       MappedMemoryVideoCopy(0x06000000, 0x05c00000, 0) ||
       MappedMemoryVideoCopy(0x0600fff2, 0x05c00000, 16) ||
       MappedMemoryVideoCopy(0x06000000, 0x05e1fff2, 16) ||
       MappedMemoryVideoCopy(0x06000000, 0x05c80000, 16) ||
       MappedMemoryVideoCopy(0x05c00000, 0x05e00000, 16))
      fail("address guard", 12003);
   if (!hits[0] || !hits[1]) fail("shortcut not exercised", 12000);
   std::printf("SCU shortcuts to VDP1 %u and VDP2 %u\n", hits[0], hits[1]);
#endif
   ScuDeInit();
   std::puts("12000 SCU slices matched");
}
