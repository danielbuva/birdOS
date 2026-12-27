// GPL-2.0-or-later. Compare these register snapshots with the unmodified core.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "scu.h"
#include "sh2core.h"

extern "C" scudspregs_struct *ScuDsp;
static u32 random_state = 0x60305;
static u32 next()
{
   u32 x = random_state;
   x ^= x << 13;
   x ^= x >> 17;
   return random_state = x ^ (x << 5);
}

static void fail(const char *why)
{
   std::fprintf(stderr, "SCU difference in %s\n", why);
   std::exit(1);
}

static u32 reads, writes, notifications;
static u16 FASTCALL read_word(u32 address)
{
   if (address != 0x06000000 + 2 * reads++ || reads != writes + 1)
      fail("read order");
   return address ^ 0x5a55;
}

static void FASTCALL write_word(u32 address, u16 value)
{
   if (address != 0x05c00000 + 2 * writes || value != ((2 * writes) ^ 0x5a55) ||
       reads != writes + 1)
      fail("write order");
   writes++;
}

static void notify(u32 address, u32 bytes)
{
   if (address + bytes != 0x05c00000 + 2 * writes) fail("notification range");
   notifications++;
}

static void reset()
{
   std::memset(ScuRegs, 0, sizeof *ScuRegs);
   std::memset(ScuDsp, 0, sizeof *ScuDsp);
   ScuReset();
   reads = writes = notifications = 0;
}

static void snapshot()
{
   if (!std::fwrite(ScuRegs, sizeof *ScuRegs, 1, stdout) ||
       !std::fwrite(ScuDsp, sizeof *ScuDsp, 1, stdout)) std::exit(2);
}

int main()
{
   static SH2Interface_struct processor;
   processor.WriteNotify = notify;
   SH2Core = &processor;
   ReadWordList[0x600] = read_word;
   WriteWordList[0x5c0] = write_word;
   if (ScuInit()) return 2;
   for (unsigned i = 0; i < 2048; i++) {
      reset();
      ScuRegs->T1MD = next() & ~1u;
      ScuRegs->timer1_counter = next() & 0xff;
      ScuRegs->dma0.TransferNumber = -(int)(next() & 1);
      ScuRegs->dma1.TransferNumber = -(int)(next() & 3);
      ScuRegs->dma2.TransferNumber = -(int)(next() & 7);
      ScuDsp->ProgControlPort.all = next();
      ScuDsp->ProgControlPort.part.EX = 0;
      ScuDsp->PC = next();
      Scu old = *ScuRegs;
      scudspregs_struct dsp;
      std::memcpy(&dsp, ScuDsp, sizeof dsp);
      ScuExec(next() & 255);
      if (std::memcmp(ScuRegs, &old, sizeof old) || std::memcmp(ScuDsp, &dsp, sizeof dsp) ||
          reads || writes || notifications) fail("idle state");
      snapshot();

      reset();
      u32 ticks = 1 + next() % 128;
      scudmainfo_struct *channels[] = {&ScuRegs->dma0, &ScuRegs->dma1, &ScuRegs->dma2};
      scudmainfo_struct *d = channels[i % 3];
      d->mode = i % 3;
      d->ReadAddress = 0x06000000;
      d->WriteAddress = 0x05c00000;
      d->ReadAdd = 4;
      d->WriteAdd = 2;
      d->TransferNumber = 8192;
      ScuExec(ticks);
      if (d->TransferNumber != 8192 - (int)ticks * 32 || reads != ticks * 16 ||
          reads != writes || notifications != 1) fail("active channel");
      snapshot();
   }
   reset();
   ScuRegs->T0C = 600;
   ScuRegs->T1MD = 1;
   ScuRegs->timer1_counter = 8;
   ScuExec(8);
   if (ScuRegs->timer1_counter != 4 || ScuRegs->IST) fail("active timer");
   snapshot();
   ScuRegs->D1EN = 0x100;
   ScuRegs->D1MD = 4;
   ScuRegs->D1R = 0x06000000;
   ScuRegs->D1W = 0x05c00000;
   ScuRegs->D1C = 1024;
   ScuExec(8);
   if (ScuRegs->IST != 0x10 || ScuRegs->D1EN || ScuRegs->dma1.TransferNumber != 512 ||
       reads != 256 || writes != 256 || notifications != 2) fail("timer starts DMA");
   snapshot();
   reset();
   ScuDsp->ProgramRam[0] = 0xf0000000;
   ScuDsp->jmpaddr = -1;
   ScuDsp->ProgControlPort.part.EX = 1;
   ScuExec(8);
   if (ScuDsp->PC != 1 || ScuDsp->ProgControlPort.part.EX) fail("active DSP");
   snapshot();
   ScuDeInit();
   return std::fflush(stdout) ? 2 : 0;
}
