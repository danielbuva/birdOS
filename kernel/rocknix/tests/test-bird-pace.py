#!/usr/bin/env python3
"""Late reading in RetroArch: the pacer on a model panel, and its glue.

check-frame-pace.c replays tools/system/bird-pace.h. The second half takes the
functions that bird-pace.patch adds, exactly as the build applies them, and
runs them against stubs for the kernel and RetroArch's state.
"""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT/"tools/system"
patch = (SYSTEM/"bird-pace.patch").read_text()
assert "apps_patch_frontend /recipe /contract" in (SYSTEM/"apps.sh").read_text()
apps = (SYSTEM/"apps.sh").read_text()
assert apps.index("bird-refresh.patch") < apps.index('recipe_git_apply "$recipe/bird-pace.patch"')
assert '"$recipe/bird-pace.h"' in apps
assert {l for l in patch.splitlines() if l.startswith("+++ ")} == {
    "+++ b/gfx/drivers_context/drm_ctx.c", "+++ b/gfx/video_driver.c"}
added = [l[1:] for l in patch.splitlines() if l.startswith("+") and not l.startswith("+++")]


def function(head):
    start = added.index(head)
    return "\n".join(added[start:start + added[start:].index("}") + 1]) + "\n"


# Off means off: nothing but automatic frame delay reaches the pacer.
assert "         || !bird_pace.period" in added
# The flip waits for its refresh before it is queued, and the finish time is
# asked for after, in that order.
order = [added.index(l) for l in (
    "   if ((gate = bird_pace_gate(&bird_pace)) > bird_pace_now())",
    "   if ((drm->waiting_for_flip = gfx_ctx_drm_queue_flip(drm)))",
    "      bird_pace_job    = bird_pace_queued(drm->next_bo);",
    "      bird_pace_sent(&bird_pace);",
    "   if (ahead && gbm_surface_has_free_buffers(drm->gbm_surface))")]
assert order == sorted(order)

HARNESS = r"""
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "bird-pace.h"

typedef unsigned int __u32; typedef int __s32; typedef unsigned long long __u64;
struct dma_buf_export_sync_file { __u32 flags; __s32 fd; };
struct sync_fence_info { char obj_name[32], driver_name[32]; __s32 status; __u32 flags; __u64 timestamp_ns; };
struct sync_file_info { char name[32]; __s32 status; __u32 flags, num_fences, pad; __u64 sync_fence_info; };
enum { DMA_BUF_SYNC_READ = 1, DMA_BUF_IOCTL_EXPORT_SYNC_FILE = 100, SYNC_IOC_FILE_INFO };

struct bird_pace bird_pace;

/* The kernel: one sync file with up to three jobs. */
static int export_fails, info_fails, jobs, status[3];
static __u64 ended[3];
static int ioctl(int fd, int request, void *arg)
{
   if (request == DMA_BUF_IOCTL_EXPORT_SYNC_FILE)
   {
      struct dma_buf_export_sync_file *out = arg;
      if (fd != 7 || out->flags != DMA_BUF_SYNC_READ) abort();
      if (export_fails) return -1;
      out->fd = 9;
      return 0;
   }
   struct sync_file_info *info = arg;
   struct sync_fence_info *one = (void*)(uintptr_t)info->sync_fence_info;
   if (fd != 9 || info->num_fences < 3) abort();
   if (info_fails) return -1;
   info->num_fences = jobs;
   for (int i = 0; i < jobs; i++) { one[i].status = status[i]; one[i].timestamp_ns = ended[i]; }
   return 0;
}

/* The clock: sleeping moves it. */
static int64_t clock_ns = 5000000000LL, slept;
static int interrupted;
static int fake_gettime(int id, struct timespec *t)
{
   if (id != CLOCK_MONOTONIC) abort();
   t->tv_sec = clock_ns / 1000000000LL; t->tv_nsec = clock_ns % 1000000000LL; return 0;
}
static int fake_nanosleep(int id, int flags, const struct timespec *t, struct timespec *left)
{
   if (id != CLOCK_MONOTONIC || flags != TIMER_ABSTIME || left) abort();
   if (interrupted) { interrupted = 0; return EINTR; }
   slept = t->tv_sec * 1000000000LL + t->tv_nsec;
   if (slept > clock_ns) clock_ns = slept;
   return 0;
}
#define clock_gettime fake_gettime
#define clock_nanosleep fake_nanosleep

/* RetroArch. */
typedef struct { unsigned frame_delay_target, frame_delay_effective; bool threaded; } video_driver_state_t;
typedef struct { unsigned flags; } runloop_state_t;
typedef struct { struct { unsigned video_frame_delay, video_max_swapchain_images; } uints;
                 struct { bool video_frame_delay_auto; } bools; } settings_t;
struct menu_state { unsigned flags; };
enum { RUNLOOP_FLAG_SLOWMOTION = 1, RUNLOOP_FLAG_FASTMOTION = 2, RUNLOOP_FLAG_PAUSED = 4, MENU_ST_FLAG_ALIVE = 8 };
static runloop_state_t runloop;
static struct menu_state menu;
static bool reversed;
static runloop_state_t *runloop_state_get_ptr(void) { return &runloop; }
static struct menu_state *menu_state_get_ptr(void) { return &menu; }
static bool state_manager_frame_is_reversed(void) { return reversed; }
#define VIDEO_DRIVER_IS_THREADED_INTERNAL(v) ((v)->threaded)
#define HAVE_MENU 1

FUNCTIONS

#define CHECK(c) do { if (!(c)) { fprintf(stderr, "line %d: %s\n", __LINE__, #c); return 1; } } while (0)
#define MS 1000000LL

static video_driver_state_t video;
static settings_t settings;

/* One loop: the delay, 3 ms of core, the flip at the next refresh. */
static bool loop(void)
{
   bool own;
   slept = 0;
   static int64_t handed;
   own = bird_pace_frame(&video, &settings);
   int64_t ready = clock_ns + 3 * MS, flip = bird_pace.flip + bird_pace.period;
   if (bird_pace.ahead)
   {
      clock_ns = flip > ready ? flip : ready;
      bird_pace_flip(&bird_pace, clock_ns);
      bird_pace_shown(&bird_pace, handed);
      flip += bird_pace.period;
   }
   handed = ready;
   bird_pace_sent(&bird_pace);
   if (settings.uints.video_max_swapchain_images > 3 && bird_pace_ahead(&bird_pace))
      return own;
   clock_ns = flip > ready ? flip : ready;
   bird_pace_flip(&bird_pace, clock_ns);
   bird_pace_shown(&bird_pace, ready);
   return own;
}

int main(void)
{
   /* GPU finish times: the last job counts, unfinished is not an error. */
   CHECK(bird_pace_fence(-1) == -1);
   CHECK(bird_pace_fence(7) == 9);
   export_fails = 1; CHECK(bird_pace_fence(7) == -1);
   jobs = 2; status[0] = status[1] = 1; ended[0] = 40; ended[1] = 30;
   CHECK(bird_pace_finished(9) == 40);
   status[1] = 0; CHECK(bird_pace_finished(9) == 0);
   status[1] = -5; CHECK(bird_pace_finished(9) == -1);
   jobs = 0; CHECK(bird_pace_finished(9) == -1);
   jobs = 1; ended[0] = 0; CHECK(bird_pace_finished(9) == 1);
   info_fails = 1; CHECK(bird_pace_finished(9) == -1);

   interrupted = 1; bird_pace_sleep(clock_ns + 5);
   CHECK(slept == clock_ns && bird_pace_now() == clock_ns);

   bird_pace_start(&bird_pace, 1000000LL * 813 * 533 / 26000, 1);
   bird_pace_flip(&bird_pace, clock_ns);
   settings.uints.video_max_swapchain_images = 2;

   /* Defaults: RetroArch's own code runs, and it never sleeps here. */
   for (int i = 0; i < 400; i++) CHECK(!loop() && !slept);
   /* On: the read climbs to just before the flip. */
   settings.bools.video_frame_delay_auto = true;
   for (int i = 0; i < 600; i++) CHECK(loop());
   CHECK(slept && bird_pace.delay > 12 * MS && bird_pace.late == 0);
   CHECK(video.frame_delay_effective == 12 && video.frame_delay_target == 16);
   /* A limit in milliseconds, or as a share of the frame. */
   settings.uints.video_frame_delay = 10; loop();
   CHECK(bird_pace.delay == 10 * MS && video.frame_delay_target == 10);
   settings.uints.video_frame_delay = 50; loop();
   CHECK(bird_pace.delay == bird_pace.period / 2);
   /* Menu, pause, fast and slow motion, rewind: read at once. */
   menu.flags = MENU_ST_FLAG_ALIVE; CHECK(loop() && !slept && !video.frame_delay_effective); menu.flags = 0;
   loop(); CHECK(!slept);                      /* and climb again after */
   for (unsigned f = 1; f <= 4; f *= 2) { runloop.flags = f; CHECK(loop() && !slept); }
   runloop.flags = 0;
   reversed = true; CHECK(loop() && !slept); reversed = false;
   /* The video thread, three images or another display: not ours. */
   video.threaded = true; CHECK(!loop()); video.threaded = false;
   settings.uints.video_max_swapchain_images = 3; CHECK(!loop());
   settings.uints.video_max_swapchain_images = 2;
   /* Four images: a spare picture at first, none once the frames are quick,
    * and no later read without automatic delay. */
   settings.uints.video_max_swapchain_images = 4;
   settings.uints.video_frame_delay = 0;
   settings.bools.video_frame_delay_auto = false;
   bird_pace_start(&bird_pace, 1000000LL * 813 * 533 / 26000, 1);
   bird_pace_flip(&bird_pace, clock_ns);
   CHECK(loop() && loop() && bird_pace.delay == -bird_pace.period && bird_pace_ahead(&bird_pace));
   for (int i = 0; i < 600; i++) CHECK(loop() && bird_pace.delay <= 0 && !video.frame_delay_effective);
   CHECK(bird_pace.delay == 0 && !bird_pace_ahead(&bird_pace));
   settings.bools.video_frame_delay_auto = true;
   for (int i = 0; i < 600; i++) CHECK(loop());
   CHECK(bird_pace.delay > 11 * MS && bird_pace.late == 0);
   menu.flags = MENU_ST_FLAG_ALIVE; CHECK(loop() && !slept && bird_pace_ahead(&bird_pace)); menu.flags = 0;
   bird_pace.period = 0; CHECK(!bird_pace_frame(&video, &settings));
   puts("ok");
   return 0;
}
"""

cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    flags = [cc, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror"]
    subprocess.run(flags + ["-o", tmp/"model", ROOT/"kernel/rocknix/tests/check-frame-pace.c"], check=True)
    subprocess.run([tmp/"model"], check=True)
    functions = "".join(function(head) for head in (
        "static int64_t bird_pace_now(void)",
        "void bird_pace_sleep(int64_t until)",
        "static int bird_pace_fence(int buf)",
        "static int64_t bird_pace_finished(int fence)",
        "static bool bird_pace_frame(video_driver_state_t *video_st, settings_t *settings)"))
    (tmp/"glue.c").write_text(HARNESS.replace("FUNCTIONS", functions))
    if not sys.platform.startswith("linux"):
        print("skip - the glue needs clock_nanosleep")
        raise SystemExit(0)
    subprocess.run(flags + ["-I", SYSTEM, "-o", tmp/"glue", tmp/"glue.c"], check=True)
    run = subprocess.run([tmp/"glue"], capture_output=True, text=True)
    assert run.returncode == 0 and run.stdout == "ok\n", run.stdout + run.stderr
print("bird-pace: ok")
