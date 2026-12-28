/* The Saturn core without a frontend, a picture or Sega's code. It runs a ROM from
 * check-saturn.py and prints checksums of what was heard and of what the sound
 * chip and the SH-2s hold after every frame.
 *
 *   check ROM step|follow|batch|batch-step FRAMES [save FRAME FILE | load FILE |
 *         back FRAME FILE | marks FILE | marked FILE]
 *
 * load opens a state in a new session, back in the middle of a running one. marks
 * saves a machine whose rarely used parts hold known values, marked prints them.
 *
 * follow is today's thread, batch the one from saturn-sound.patch. step holds the
 * SH-2s until the chip has caught up, at every step: the one order today's thread
 * aims at, and the only one it can repeat.
 *
 * follow-rest is today's thread, looked at twice while it should stand still for a
 * state. It prints how often it didn't and the longest pause anybody asked for.
 *
 * QUIET=1 prints times and sleeps instead. SLOW=N makes the game take N ns more a
 * step (2630 steps a frame). PAL=1, RESET=FRAME and INTERPRETER=1 as they say. */
#include <pthread.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <dirent.h>
#include "cdbase.h"
#include "cs0.h"
#include "cs2.h"
#include "m68kcore.h"
#include "memory.h"
#include "osdcore.h"
#include "peripheral.h"
#include "scsp.h"
#include "sh2core.h"
#include "sh2int.h"
#include "threads.h"
#include "vdp1.h"
#include "vdp2.h"
#include "yabause.h"
#include "yui.h"

static u32 crc32(u32 sum, const void *data, size_t size)
{
   static u32 table[256];
   const unsigned char *p = data;
   for (u32 i = 0; !table[255] && i < 256; i++)
   {
      u32 v = i;
      for (int bit = 0; bit < 8; bit++) v = v & 1 ? v >> 1 ^ 0xEDB88320 : v >> 1;
      table[i] = v;
   }
   for (sum = ~sum; size--; p++) sum = table[(sum ^ *p) & 255] ^ sum >> 8;
   return ~sum;
}

static int step, batch, slow, clocked;
static u32 sound, sounds, cut;
static _Atomic u64 reached;
extern YabEventQueue *q_scsp_finish;
int YaGetQueueSize(YabEventQueue *);
void __real_setM68kCounter(u64), __real_setM68kDoneCounter(u64);
static int started;

void __wrap_setM68kDoneCounter(u64 n) { atomic_store(&reached, n); __real_setM68kDoneCounter(n); }
void __wrap_setM68kCounter(u64 n)
{
   atomic_store(&reached, ~0ull);
   __real_setM68kCounter(n);
   while (step && !batch && started && clocked && n >> SCSP_FRACTIONAL_BITS &&
          atomic_load(&reached) != n >> SCSP_FRACTIONAL_BITS && !YaGetQueueSize(q_scsp_finish)) {}
}
void __real_ScspClock(u64);
void __wrap_ScspClock(u64 n)
{
   if (slow)
   {
      struct timespec a, b;
      clock_gettime(CLOCK_MONOTONIC, &a);
      do clock_gettime(CLOCK_MONOTONIC, &b);
      while ((b.tv_sec - a.tv_sec) * 1000000000l + b.tv_nsec - a.tv_nsec < slow);
   }
   clocked = 1;
   __real_ScspClock(n);
   clocked = 0;
   if (step && batch) ScspLockThread();
}
int __real_YabThreadStart(unsigned, void *(*)(void *), void *);
int __wrap_YabThreadStart(unsigned id, void *(*f)(void *), void *arg)
{
   if (id == YAB_THREAD_SCSP) started = 1;
   return __real_YabThreadStart(id, f, arg);
}

/* In place of the C library's */
static _Atomic unsigned longest;
int usleep(useconds_t us)
{
   for (unsigned n = atomic_load(&longest); us > n && !atomic_compare_exchange_weak(&longest, &n, us);) {}
   return nanosleep(&(struct timespec){us / 1000000, us % 1000000 * 1000}, NULL);
}

static int zero(void) { return 0; }
static void none(void) {}
static u32 space(void) { return 1 << 20; }
static int format(int hz) { (void)hz; return 0; }
static void volume(int v) { (void)v; }
static void play(u32 *left, u32 *right, u32 count)
{
   sound = crc32(sound, left, count * 4);
   sound = crc32(sound, right, count * 4);
   for (u32 i = 0; i < count; i++) sounds += left[i] != 0;
   u32 last = count;
   while (last && !left[last - 1] && !right[last - 1]) last--;
   cut += last && count - last > 100;
}
static SoundInterface_struct SNDTest = {9, "test", zero, none, zero, format, play, space, none, none, volume};
SoundInterface_struct *SNDCoreList[] = {&SNDTest, NULL};

static int cdinit(const char *name) { (void)name; return 0; }
static s32 toc(u32 *t)
{
   memset(t, 0xFF, 102 * 4);
   t[0] = 0x01000096; t[99] = t[100] = 0x01010000; t[101] = 0x01000000 | 300000;
   return 102 * 4;
}
static int sector(u32 fad, void *buffer)
{
   u32 x = fad * 2654435761u | 1;
   for (int i = 0; i < 2352 / 4; i++) { x ^= x << 13; x ^= x >> 17; x ^= x << 5; ((u32 *)buffer)[i] = x; }
   return 1;
}
static void ahead(u32 fad) { (void)fad; }
static void status(int s) { (void)s; }
static CDInterface CDTest = {9, "test", cdinit, none, zero, toc, sector, ahead, status};
CDInterface *CDCoreList[] = {&CDTest, NULL};

static void anything(void) {}
static void size(int *w, int *h) { *w = 320; *h = 224; }
static void native(int *w, int *h, int *i) { size(w, h); *i = 0; }
static VideoInterface_struct VIDTest;
VideoInterface_struct *VIDCoreList[] = {&VIDTest, NULL};
M68K_struct *M68KCoreList[] = {&M68KDummy, &M68KMusashi, NULL};
SH2Interface_struct *SH2CoreList[] = {&SH2Interpreter, &SH2DebugInterpreter,
#ifdef DYNAREC_DEVMIYAX
   &SH2Dyn,
#endif
   NULL};
PerInterface_struct *PERCoreList[] = {&PERDummy, NULL};
void YuiMsg(const char *f, ...) { (void)f; }
void YuiErrorMsg(const char *s) { fprintf(stderr, "%s\n", s); exit(1); }
void YuiSwapBuffers(void) {}
int YuiUseOGLOnThisThread(void) { return 0; }
int YuiRevokeOGLOnThisThread(void) { return 0; }
int YuiGetFB(void) { return 0; }

/* The state writer leaves one byte of each slot unset. */
static __attribute__((noinline)) void clean(void)
{
   volatile char stack[4096];
   for (size_t i = 0; i < sizeof stack; i++) stack[i] = 0;
}

static u32 chip(void)
{
   static char data[1 << 20];
   m68kregs_struct regs;
   FILE *f = fmemopen(data, sizeof data, "wb+");
   long size, cpu;

   setvbuf(f, NULL, _IOFBF, sizeof data);
   M68K->SaveState(f);
   cpu = ftell(f);
   rewind(f);
   clean();
   size = SoundSaveState(f);
   fclose(f);
   if (size < 1 << 19) { fprintf(stderr, "short sound state\n"); exit(1); }
   /* The 68000's own block holds pointers. Its registers stand in for it. */
   M68KGetRegisters(&regs);
   return crc32(crc32(crc32(0, data, 17), &regs, sizeof regs), data + 17 + cpu, size - 17 - cpu);
}

/* What the SH-2s hold and know, and the clocks a state could lose. */
static u32 work(void)
{
   sh2regs_struct regs[2];
   u32 sum;
   memset(regs, 0, sizeof regs);
   SH2GetRegisters(MSH2, &regs[0]);
   SH2GetRegisters(SSH2, &regs[1]);
   sum = crc32(crc32(0, HighWram, 0x100000), regs, sizeof regs);
   sum = crc32(crc32(sum, &yabsys.SH2CycleFrac, 4), &yabsys.UsecFrac, 4);
   sum = crc32(crc32(sum, &Cs2Area->_statuscycles, 4), &Cs2Area->_periodiccycles, 4);
   return crc32(crc32(sum, &Cs2Area->reg, sizeof Cs2Area->reg), &Cs2Area->FAD, 4);
}

/* Parts of a state that the ROMs don't reach: a disc transfer, the watchdog timers
 * and interrupts that wait. */
static void marks(void)
{
   Cs2Area->datatranspartitionnum = 5;
   Cs2Area->datatranspartition = Cs2Area->partition + 5;
   Cs2Area->outconcddev = NULL;
   Cs2Area->outconhost = Cs2Area->filter + 7;
   Cs2Area->outconhostnum = 7;
   for (size_t i = 0; i < sizeof Cs2Area->workblock; i++) ((u8 *)&Cs2Area->workblock)[i] = i * 7;
   Cs2Area->curdirsize = 11; Cs2Area->curdirfidoffset = 12; Cs2Area->numfiles = 13;
   Cs2Area->_delay_irq = 14; Cs2Area->_periodictiming = 15001;
   for (int i = 0; i < 2; i++)
   {
      SH2_struct *cpu = i ? SSH2 : MSH2;
      cpu->wdt.isenable = 32; cpu->wdt.isinterval = 64; cpu->wdt.leftover = 3 + i; cpu->wdt.shift = 6;
      SH2SetRegisters(cpu, &(sh2regs_struct){.SR.all = 0xF0, .PC = 0x06000000});
      SH2SendInterrupt(cpu, 0x41, 14); SH2SendInterrupt(cpu, 0x45, 10 + i);
   }
}

static void marked(void)
{
   printf("disc %d %d %d %08x %u %u %u %d %u\n",
          Cs2Area->datatranspartition ? (int)(Cs2Area->datatranspartition - Cs2Area->partition) : -1,
          Cs2Area->outconcddev ? (int)(Cs2Area->outconcddev - Cs2Area->filter) : -1,
          Cs2Area->outconhost ? (int)(Cs2Area->outconhost - Cs2Area->filter) : -1,
          crc32(0, &Cs2Area->workblock, sizeof Cs2Area->workblock), Cs2Area->curdirsize,
          Cs2Area->curdirfidoffset, Cs2Area->numfiles, Cs2Area->_delay_irq, Cs2Area->_periodictiming);
   for (int i = 0; i < 2; i++)
   {
      SH2_struct *cpu = i ? SSH2 : MSH2;
      interrupt_struct list[MAX_INTERRUPTS];
      cpu->NumberOfInterrupts = SH2Core->GetInterrupts(cpu, list);
      printf("sh2 %d %d %u %u,", cpu->wdt.isenable, cpu->wdt.isinterval, cpu->wdt.leftover, cpu->wdt.shift);
      for (u32 n = 0; n < cpu->NumberOfInterrupts; n++) printf(" %02x:%d", list[n].vector, list[n].level);
      printf("\n");
   }
}

static void cost(int frames)
{
   DIR *dir = opendir("/proc/self/task");
   struct dirent *e;
   while ((e = readdir(dir)))
   {
      char path[64], line[256]; unsigned long long ran = 0; long slept = 0;
      if (e->d_name[0] == '.') continue;
      snprintf(path, sizeof path, "/proc/self/task/%s/schedstat", e->d_name);
      FILE *f = fopen(path, "r");
      if (f) { if (fscanf(f, "%llu", &ran) != 1) ran = 0; fclose(f); }
      snprintf(path, sizeof path, "/proc/self/task/%s/status", e->d_name);
      f = fopen(path, "r");
      while (f && fgets(line, sizeof line, f)) sscanf(line, "voluntary_ctxt_switches: %ld", &slept);
      if (f) fclose(f);
      fprintf(stderr, "%s: %.3f ms and %.1f sleeps a frame. ", atoi(e->d_name) == getpid() ? "main" : "sound",
              ran / 1e6 / frames, (double)slept / frames);
   }
   closedir(dir);
}

int main(int argc, char **argv)
{
   yabauseinit_struct init = {0};
   int frames = atoi(argv[3]), quiet = getenv("QUIET") != NULL, rest = strstr(argv[2], "rest") != NULL, moved = 0;
   int reset = getenv("RESET") ? atoi(getenv("RESET")) : 0;
   char backup[] = "/tmp/saturn-backup.XXXXXX";

   for (size_t i = 0; i < sizeof VIDTest / sizeof(void *); i++) ((void (**)(void))&VIDTest)[i] = anything;
   VIDTest.id = 9; VIDTest.Name = "test"; VIDTest.Init = zero; VIDTest.Vdp1Reset = VIDTest.Vdp2Reset = zero;
   slow = getenv("SLOW") ? atoi(getenv("SLOW")) : 0;
   VIDTest.GetGlSize = size; VIDTest.GetNativeResolution = native;
   step = strstr(argv[2], "step") != NULL;
   batch = strstr(argv[2], "batch") != NULL;
   close(mkstemp(backup));
   init.vidcoretype = 9; init.sndcoretype = 9; init.cdcoretype = 9;
   init.percoretype = PERCORE_DUMMY; init.m68kcoretype = M68KCORE_MUSASHI; init.carttype = CART_NONE;
#ifdef DYNAREC_DEVMIYAX
   init.sh2coretype = getenv("INTERPRETER") ? SH2CORE_INTERPRETER : 3;
#else
   init.sh2coretype = SH2CORE_INTERPRETER;
#endif
   init.biospath = argv[1]; init.buppath = backup; init.regionid = 1;
   init.clocksync = 1; init.basetime = 1;
   init.use_new_scsp = 1; init.scsp_sync_count_per_frame = 1;
   init.scsp_main_mode = batch ? 2 : 0;
   init.videoformattype = getenv("PAL") ? VIDEOFORMATTYPE_PAL : VIDEOFORMATTYPE_NTSC;
   if (YabauseInit(&init)) return 1;
   OSDChangeCore(OSDCORE_DUMMY);
   if (argc > 5 && !strcmp(argv[4], "load") && YabLoadState(argv[5])) return 2;
   if (argc > 5 && !strncmp(argv[4], "mark", 4))
   {
      if (strcmp(argv[4], "marks")) { if (YabLoadState(argv[5])) return 2; }
      else { marks(); if (YabSaveState(argv[5])) return 3; }
      marked();
      return 0;
   }
   struct timespec from, to;
   for (int i = 0; i < frames; i++)
   {
      if (i && i == reset) YabauseReset();
      if (argc > 6 && !strcmp(argv[4], "back") && i == atoi(argv[5]) && YabLoadState(argv[6])) return 2;
      YabauseExec();
      if (!i) clock_gettime(CLOCK_MONOTONIC, &from);
      if (quiet) continue;
      if (rest)
      {
         ScspLockThread();
         u32 before = chip();
         nanosleep(&(struct timespec){0, 300000}, NULL);
         moved += before != chip();
         ScspUnLockThread();
         continue;
      }
      if (batch) ScspLockThread();
      printf("sound %08x chip %08x work %08x\n", sound, chip(), work());
      sound = 0;
      if (batch) ScspUnLockThread();
      if (argc > 6 && !strcmp(argv[4], "save") && i == atoi(argv[5]) && YabSaveState(argv[6])) return 3;
   }
   clock_gettime(CLOCK_MONOTONIC, &to);
   if (rest) printf("moved %d longest %u\n", moved, atomic_load(&longest));
   if (quiet) fprintf(stderr, "%.3f ms a frame, ", ((to.tv_sec - from.tv_sec) * 1e3 + (to.tv_nsec - from.tv_nsec) / 1e6) / (frames - 1));
   if (quiet) cost(frames);
   fprintf(stderr, "%u samples with sound, %u pictures without it at their end\n", sounds, cut);
   YabauseDeInit();
   unlink(backup);
   return 0;
}
