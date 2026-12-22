#!/usr/bin/env python3
"""The Saturn core's sound chip in batches (tools/system/saturn-sound.patch).

The batching is built from the patch text around a pretend chip, whose state
depends on the order of everything that touches it, and compared with a chip run
in step with the game. The real core has its own check, check-saturn.py, which
the core's recipe runs on every build."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "tools/system"
patch = (SYSTEM / "saturn-sound.patch").read_text()
recipe = (SYSTEM / "cores.sh").read_text()
new = "\n".join(l[1:] for l in patch.splitlines() if l[:1] == "+" and l[:3] != "+++")

# Today's thread is the default until B has shown the other one.
assert '"Sound Chip Thread (restart); follow|batch"' in new
assert "static int g_sound_thread = 0;" in new
prep = (SYSTEM / "cores.sh").read_text()
assert prep.index('$recipe/saturn-sound.patch') < prep.index('$recipe/saturn-state.patch')
assert recipe.index('cores_prepare_source /inputs /recipe') < recipe.index("/recipe/check-saturn.py")

# Whatever the SH-2s, the CD block or a reset touch first catches up.
for way in ("SoundRamReadByte", "SoundRamReadWord", "SoundRamReadLong", "SoundRamWriteByte",
            "SoundRamWriteWord", "SoundRamWriteLong", "M68KStart", "M68KStop", "ScspReceiveCDDA",
            "ScspReset", "ScspLockThread"):
    at = patch.index(f"\n {way} (") if f"\n {way} (" in patch else patch.index(f"{way}(")
    body = patch[at:at + 260]
    assert "+  ScspCatchUp();" in body or "ScspSettle();" in body, way
for way in ("ReadByte", "ReadWord", "ReadLong", "WriteByte", "WriteWord", "WriteLong"):
    assert f"&ScspSh2{way}" in new and f" ScspSh2{way}(u32 a" in new, way

start = new.index("#define BATCH_FRAME")
batch = new[start:new.index("#else\nstatic void ScspSettle(void) {}")]

HOST = r"""
#include <pthread.h>
#include <semaphore.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
typedef uint32_t u32; typedef int32_t s32; typedef uint64_t u64;
#define min(a, b) ((a) < (b) ? (a) : (b))
#define SCSP_FRACTIONAL_BITS 20
static int g_scsp_main_mode = 2, use_new_scsp = 1;
static volatile int thread_running = 1;
static struct { u32 mcieb; } scsp;
static u32 scsplines = 263;
static struct { u32 scsptiming1, scsptiming2; } vars, *ScspInternalVars = &vars;
static sem_t finished, *q_scsp_finish = &finished;
static void YabAddEventQueue(sem_t *queue, int code) { (void)code; sem_post(queue); }
static void setM68kCounter(u64 n) { (void)n; }
static void new_scsp_exec(s32 cycles);
static void scsp_update_timer(u32 n) { (void)n; }
void ScspExecAsync(void);
""" + batch + r"""
/* A chip whose state shows the order of everything that touched it. */
static u64 chip, heard, sent;
static int frames_sent, inside_calls;
static u64 mix(u64 a, u64 b) { a = (a ^ b) * 0x9E3779B97F4A7C15ull; return a ^ a >> 29; }
void MM68KExec(s32 cycles)
{
   chip = mix(chip, cycles);
   for (volatile int i = 0; i < 60; i++) {}
   if (chip % 97 == 0) { inside_calls++; ScspCatchUp(); } /* its own DMA comes back in */
}
static void new_scsp_exec(s32 cycles) { chip = mix(chip, cycles); heard = mix(heard, chip); }
void ScspExecAsync(void) { sent = mix(sent, heard); frames_sent++; }

int main(int argc, char **argv)
{
   const u64 step = ((u64)188160 << 20) / 2630, top = (u64)188160 << 20;
   u64 want = 0, want_heard = 0, want_sent = 0, seen = 0, want_seen = 0;
   u32 random = atoi(argv[1]);
   int follow = argc > 2, frames = 60;
   pthread_t thread;

   sem_init(&finished, 0, 0);
   ScspBatchInit();
   pthread_create(&thread, NULL, (void *(*)(void *))ScspAsynMainBatch, NULL);
   for (int frame = 0; frame < frames; frame++)
   {
      u32 ran = 0;
      int busy = random >> 7 & 63; /* how often this frame's game touches the chip */
      for (int i = 0; i <= 2630; i++)
      {
         u64 clock = i == 2630 ? top : i * step;
         random ^= random << 13; random ^= random >> 17; random ^= random << 5;
         ScspClock(clock);
         for (; ran < (clock >> 28) && ran < 735; ran++)
         {
            want = mix(mix(want, 256), 512);
            want_heard = mix(want_heard, want);
         }
         for (volatile u32 n = random >> 24; n; n--) {}
         if (follow)
         {
            /* Its interrupt on and off. Nothing is exact then, but no frame is lost. */
            if (random % 500 == 0) *(volatile u32 *)&scsp.mcieb ^= 0x20;
            /* A save or a reset runs the rest itself, up to the frame's last sample. */
            if (random % 64 == 1 || i == 2630) ScspSettle();
            continue;
         }
         if (random % 512 > busy) continue;
         ScspCatchUp();
         if (random & 1 << 20) { chip = mix(chip, random); want = mix(want, random); }
         seen = mix(seen, chip); want_seen = mix(want_seen, want);
      }
      while (sem_wait(&finished)) {}
      want_sent = mix(want_sent, want_heard);
      ScspBatchFrame();
   }
   thread_running = 0;
   ScspBatchWake();
   pthread_join(thread, NULL);
   if (frames_sent != frames || !inside_calls ||
       (!follow && (chip != want || heard != want_heard || sent != want_sent || seen != want_seen)))
   {
      printf("FAIL seed %s: %d frames, chip %d, sound %d, reads %d\n", argv[1], frames_sent,
             chip == want, sent == want_sent, seen == want_seen);
      return 1;
   }
   return 0;
}
"""
cc = shutil.which("clang") or shutil.which("gcc") or shutil.which("cc")
if sys.platform != "linux" or not cc:
    print("SKIP: unnamed semaphores and thread priorities need Linux and a C compiler")
    raise SystemExit(77)
with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    (folder / "host.c").write_text(HOST)

    def build(name, *flags, cc=cc):
        return subprocess.run([cc, "-std=gnu11", "-Wall", "-Wno-unused-function", "-O2", *flags,
                               str(folder / "host.c"), "-pthread", "-o", str(folder / name)],
                              stderr=subprocess.PIPE, text=True)

    built = build("host", "-Werror")
    assert not built.returncode, built.stderr
    for seed in range(1, 25):
        subprocess.run([folder / "host", str(seed * 7919)], check=True, timeout=60)
    for seed in range(1, 7):
        subprocess.run([folder / "host", str(seed * 104729), "follow"], check=True, timeout=60)
    print("PASS 1440 frames of batches match a chip run in step, and none is lost with its interrupt on")
    if not any(tool and not build("races", "-g", "-fsanitize=thread", cc=tool).returncode
               for tool in (cc, shutil.which("gcc"))):
        print("skip - this compiler has no thread sanitizer")
    else:
        env = dict(os.environ, TSAN_OPTIONS="halt_on_error=1 exitcode=66")
        probe = subprocess.run([folder / "races", "7919"], env=env, stderr=subprocess.PIPE, text=True, timeout=120)
        if "unexpected memory mapping" in probe.stderr:
            print("skip - the thread sanitizer can't run on this kernel")
        else:
            assert not probe.returncode, probe.stderr
            print("PASS no two threads touch the chip at once")
