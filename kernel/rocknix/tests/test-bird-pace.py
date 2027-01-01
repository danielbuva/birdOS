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
    "+++ b/gfx/drivers_context/drm_ctx.c", "+++ b/gfx/video_driver.c",
    "+++ b/audio/drivers/pipewire.c", "+++ b/command.c"}
added = [l[1:] for l in patch.splitlines() if l.startswith("+") and not l.startswith("+++")]


def function(head, patch=patch):
    patched = [s[1:] for s in patch.splitlines() if s.startswith(("+", " "))]
    start = patched.index(head)
    return "\n".join(patched[start:start + patched[start:].index("}") + 1]) + "\n"


# A threaded driver owns KMS state. Never touch it from the main loop.
assert "   if (VIDEO_DRIVER_IS_THREADED_INTERNAL(video_st) || !bird_pace.period)" in added
assert "   bird_pace_break();" in added
# Compile the swap body too. Leave EGL, mode changes and front-end
# settings out of this test. The buffer and the fence overlap a flip.
def swap():
    source = [s[1:] for s in patch.splitlines() if s.startswith(("+", " "))]
    decl = source.index("   int64_t gate;")
    start = source.index("   measure = bird_pace.read && !bird_pace.blind && drm->interval;")
    body = source[decl:source.index("#endif", source.index("   bool measure;")) + 1]
    body += source[source.index("#ifdef BIRD_PACE_TRIAL", source.index("   bool measure;") + 1):source.index("}", start) + 1]
    return "static void swap(gfx_ctx_drm_data_t *drm, unsigned max_swapchain_images)\n{\n" + "\n".join(body) + "\n"


HARNESS = r"""
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "bird-pace.h"
#ifndef TIMER_ABSTIME
#define TIMER_ABSTIME 1
#endif

typedef unsigned int __u32; typedef int __s32; typedef unsigned long long __u64;
struct dma_buf_export_sync_file { __u32 flags; __s32 fd; };
struct sync_fence_info { char obj_name[32], driver_name[32]; __s32 status; __u32 flags; __u64 timestamp_ns; };
struct sync_file_info { char name[32]; __s32 status; __u32 flags, num_fences, pad; __u64 sync_fence_info; };
enum { DMA_BUF_SYNC_READ = 1, DMA_BUF_IOCTL_EXPORT_SYNC_FILE = 100, SYNC_IOC_FILE_INFO };

struct bird_pace bird_pace;

/* The kernel: one sync file with up to three jobs. */
static int export_fails, info_fails, jobs, status[3], exports;
static __u64 ended[3];
static int last_info, last_closed;
static int ioctl(int fd, int request, void *arg)
{
   if (request == DMA_BUF_IOCTL_EXPORT_SYNC_FILE)
   {
      struct dma_buf_export_sync_file *out = arg;
      if (fd != 7 || out->flags != DMA_BUF_SYNC_READ) abort();
      exports++;
      if (export_fails) return -1;
      out->fd = 8 + exports;
      return 0;
   }
   struct sync_file_info *info = arg;
   struct sync_fence_info *one = (void*)(uintptr_t)info->sync_fence_info;
   if (fd < 9 || fd > 8 + exports || info->num_fences < 3) abort();
   last_info = fd;
   if (info_fails) return -1;
   info->num_fences = jobs;
   if (jobs > 3) return 0;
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
typedef struct { unsigned frame_delay_target, frame_delay_effective; bool threaded;
   struct { struct { double fps; } timing; } av_info; } video_driver_state_t;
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

#define HAVE_PIPEWIRE 1
#define bird_pace_measure ((void (*)(const struct bird_pace *, int64_t, int64_t))0)
static bool bird_pace_paused, single = true;
struct drm_fb { int bird_buf, fb_id; };
struct gbm_bo { struct drm_fb *fb; };
typedef struct {
   bool waiting, interval, waiting_for_flip;
   int gbm_surface;
   struct gbm_bo *next_bo;
} gfx_ctx_drm_data_t;
static int bird_pace_job = -1;
static int64_t bird_pace_handed;
static int closed, returned, locked, released, at_wait, at_lock, waits;
static bool refused, missing;
static struct gbm_bo image;
static void fake_close(int fd)
{
   if (fd >= 9 && fd <= 8 + exports) { last_closed = fd; closed++; }
   else if (fd == 7) returned++;
   else abort();
}
#define RARCH_WARN(x) ((void)0)
static void *gbm_bo_get_user_data(struct gbm_bo *bo) { return bo->fb; }
static int gbm_bo_get_fd(struct gbm_bo *bo) { if (bo != &image) abort(); return 7; }
static struct gbm_bo *gbm_surface_lock_front_buffer(int surface)
{
   if (surface != 5) abort();
   at_lock = waits;
   locked++;
   return missing ? NULL : &image;
}
static bool gbm_surface_has_free_buffers(int surface) { return surface == 5; }
static void gbm_surface_release_buffer(int surface, struct gbm_bo *bo)
{
   if (surface != 5 || bo != &image) abort();
   released++;
}
static bool gfx_ctx_drm_wait_flip(gfx_ctx_drm_data_t *drm, bool block)
{
   if (!drm->interval && block) abort();
   at_wait = exports;
   waits++;
   return drm->waiting;
}
static bool switch_mode, no_fb;
static int flips;
static struct drm_fb *drm_fb_get_from_bo(struct gbm_bo *bo)
{
   static struct drm_fb fb;
   if (bo != &image) abort();
   return no_fb ? NULL : &fb;
}
#define RARCH_DBG(x) ((void)0)
#define drmModeSetCrtc(...) abort()
#define drmModePageFlip(...) (flips++, refused ? -1 : 0)
#define close fake_close
static bool bird_pace_panel(void) { return single; }
static const char *budget = "3000";
#define getenv(x) budget
#define RINGBUFFER_SIZE (1u<<22)
static const int audio_pipewire;
typedef struct {
   const int *current_audio;
   struct { void (*callback)(void); } callback;
   void *context_audio_data;
} audio_driver_state_t;
typedef struct {
   bool reopen, pw, nonblock, bird_short;
   uint32_t frame_size, rate, bird_take;
   struct { bool armed; } begin;
   int ring;
} pipewire_audio_t;
static pipewire_audio_t audio = { .pw = true, .frame_size = 8, .rate = 48000, .bird_take = 4096, .ring = 20000 };
static audio_driver_state_t stream = { .current_audio = &audio_pipewire, .context_audio_data = &audio };
static audio_driver_state_t *audio_state_get_ptr(void) { return &stream; }
static int spa_ringbuffer_get_write_index(int *ring, uint32_t *idx) { *idx = 0; return *ring; }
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
   int64_t ready = clock_ns + 3 * MS;
   int64_t frame = bird_pace.period * bird_pace.refreshes;
   int64_t flip = bird_pace.flip + frame;
   clock_ns = ready;
   if (bird_pace.ahead)
   {
      /* The event carries the kernel time even when collected later. */
      clock_ns = flip > ready ? flip : ready;
      bird_pace_flip(&bird_pace, flip);
      bird_pace_shown(&bird_pace, handed);
      flip += frame;
   }
   handed = ready;
   bird_pace_sent(&bird_pace);
   if (settings.uints.video_max_swapchain_images >= 3)
      return own;
   clock_ns = flip > ready ? flip : ready;
   bird_pace_flip(&bird_pace, clock_ns);
   bird_pace_shown(&bird_pace, ready);
   return own;
}

int main(void)
{
   /* GPU finish times: the last job counts, unfinished is not an error. */
   CHECK(!bird_pace_budget(NULL) && !bird_pace_budget("") && !bird_pace_budget("-2"));
   CHECK(!bird_pace_budget("16ms") && !bird_pace_budget("999999999999999"));
   CHECK(bird_pace_budget("4000") == 4 * MS);
   CHECK(bird_pace_budget("100000") == 100 * MS && !bird_pace_budget("100001"));
   audio.bird_take = 0; CHECK(!bird_pace_sound() && audio.bird_take == UINT32_MAX);
   audio.bird_take = 4096; audio.ring = -1; CHECK(!bird_pace_sound());
   audio.ring = 4096; CHECK(!bird_pace_sound());
   audio.ring = 7936; CHECK(bird_pace_sound() == 10 * MS);
   audio.bird_short = true;
   CHECK(bird_pace_sound() < 0 && bird_pace_sound() == 10 * MS);
   audio.ring = 20000;
   audio.reopen = true; CHECK(!bird_pace_sound()); audio.reopen = false;
   audio.nonblock = true; CHECK(!bird_pace_sound()); audio.nonblock = false;
   audio.begin.armed = true; CHECK(!bird_pace_sound()); audio.begin.armed = false;
   stream.current_audio = NULL; CHECK(!bird_pace_sound()); stream.current_audio = &audio_pipewire;
   video.av_info.timing.fps = 60;
   CHECK(bird_pace_fence(-1) == -1);
   CHECK(bird_pace_fence(7) == 9);
   export_fails = 1; CHECK(bird_pace_fence(7) == -1);
   jobs = 2; status[0] = status[1] = 1; ended[0] = 40; ended[1] = 30;
   CHECK(bird_pace_finished(9) == 40);
   status[1] = 0; CHECK(bird_pace_finished(9) == 0);
   status[1] = -5; CHECK(bird_pace_finished(9) == -1);
   jobs = 9; CHECK(bird_pace_finished(9) == -1);
   jobs = 0; CHECK(bird_pace_finished(9) == -1);
   jobs = 1; ended[0] = 0; CHECK(bird_pace_finished(9) == 1);
   info_fails = 1; CHECK(bird_pace_finished(9) == -1);
   info_fails = 0;

   /* Repeating a picture can collect a flip. Retire its fence at once
    * before the next read can discard the cost. Never block on it. */
   gfx_ctx_drm_data_t drm = { .waiting = true };
   bird_pace_start(&bird_pace, 16 * MS, 1);
   bird_pace_flip(&bird_pace, clock_ns);
   bird_pace.read = clock_ns + MS;
   bird_pace.due = clock_ns + 16 * MS;
   bird_pace_handed = clock_ns + 3 * MS;
   bird_pace_job = 9;
   bird_pace_sent(&bird_pace);
   CHECK(bird_pace_skip(&drm) && !closed && !bird_pace.seen);
   drm.waiting = false;
   bird_pace_flip(&bird_pace, clock_ns + 16 * MS);
   CHECK(bird_pace_skip(&drm) && closed == 1 && bird_pace_job == -1);
   CHECK(bird_pace.seen == 1 && bird_pace.repeats == 2 && !bird_pace.blind);

   /* A draw can finish during the previous flip. Hold its fence
    * across the wait, then retire it only with the matching flip. */
   gfx_ctx_drm_data_t display = { .gbm_surface = 5, .interval = true };
   struct drm_fb fb = {0};
   export_fails = 0;
   closed = exports = waits = 0;
   bird_pace_start(&bird_pace, 16 * MS, 1);
   bird_pace_flip(&bird_pace, clock_ns);
   bird_pace.read = clock_ns - MS;
   swap(&display, 4);
   CHECK(at_wait == 1 && !at_lock && locked == 1 && !released);
   CHECK(returned == 1 && closed == 0 && bird_pace_job == 9);
   CHECK(display.waiting_for_flip && !bird_pace.blind && !bird_pace.seen);
   ended[0] = clock_ns + 2 * MS;
   clock_ns += 16 * MS;
   bird_pace_flip(&bird_pace, clock_ns);
   image.fb = &fb;
   bird_pace.read = clock_ns - MS;
   swap(&display, 4);
   CHECK(at_wait == 2 && at_lock == 1 && returned == 1 && fb.bird_buf == 8);
   CHECK(bird_pace.seen == 1 && !bird_pace.blind && closed == 1 && bird_pace_job == 10);
   CHECK(last_info == 9 && last_closed == 9);
   /* A failed wait owns only the new buffer and fence. */
   bird_pace.read = clock_ns;
   display.waiting = true;
   swap(&display, 4);
   CHECK(locked == 3 && released == 1 && closed == 2 && bird_pace_job == 10);
   CHECK(last_info == 9 && last_closed == 11);
   /* A refused flip already releases the buffer. Do not release twice. */
   display.waiting = false;
   refused = true;
   swap(&display, 4);
   CHECK(locked == 4 && released == 2 && closed == 4 && bird_pace_job == -1);
   CHECK(!display.waiting_for_flip && !bird_pace.read && !bird_pace.sent);
   CHECK(last_info == 10 && last_closed == 12 && !display.next_bo);
   refused = false;
   missing = true;
   bird_pace.read = clock_ns;
   swap(&display, 4);
   CHECK(locked == 5 && exports == 4 && released == 2 && !display.waiting_for_flip);
   missing = false;
   /* No early lock or export in ordinary play or fast forward. */
   swap(&display, 3);
   CHECK(at_lock == waits && exports == 4 && locked == 6);
   display.interval = false;
   display.waiting = true;
   bird_pace.read = clock_ns;
   swap(&display, 4);
   CHECK(locked == 6 && released == 2 && exports == 4);
   display.interval = true;
   display.waiting = false;
   export_fails = 1;
   swap(&display, 4);
   CHECK(bird_pace.blind && bird_pace_job == -1 && display.waiting_for_flip);

   /* First use can fail while registering a framebuffer. The game
    * must keep its chance to save after losing the display. */
   image.fb = NULL;
   no_fb = true;
   export_fails = 0;
   bird_pace.blind = false;
   bird_pace.read = clock_ns;
   int before = flips;
   swap(&display, 4);
   CHECK(flips == before && released == 3 && !display.next_bo && !display.waiting_for_flip);
   CHECK(last_closed == 14 && returned == 2 && bird_pace_job == -1);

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
   settings.bools.video_frame_delay_auto = false;
   CHECK(!loop() && !bird_pace.warm && !bird_pace.checked);
   settings.bools.video_frame_delay_auto = true;
   CHECK(loop() && !slept);
   for (int i = 0; i < 600; i++) CHECK(loop());
   /* A state command ends the current estimate and clears the next delay. */
   bird_pace_break();
   CHECK(loop() && !slept && !bird_pace.warm);
   for (int i = 0; i < 600; i++) CHECK(loop());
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
   /* With a spare and one refresh per picture, finish by the preceding
    * flip even with late reading. At double rate test both sides of
    * zero with the real run-loop function. */
   settings.uints.video_max_swapchain_images = 4;
   settings.uints.video_frame_delay = 0;
   settings.bools.video_frame_delay_auto = false;
   bird_pace_start(&bird_pace, 1000000LL * 813 * 533 / 26000, 1);
   bird_pace_flip(&bird_pace, clock_ns);
   CHECK(loop() && loop() && bird_pace.delay == -bird_pace.period && bird_pace_ahead(&bird_pace));
   for (int i = 0; i < 600; i++) CHECK(loop() && bird_pace.delay <= 0 && !video.frame_delay_effective);
   CHECK(bird_pace.peak == 3 * MS && bird_pace_ahead(&bird_pace));
   CHECK(bird_pace.delay == -3 * MS - BIRD_PACE_GUARD);
   settings.bools.video_frame_delay_auto = true;
   for (int i = 0; i < 600; i++) CHECK(loop());
   CHECK(bird_pace.delay == -3 * MS - BIRD_PACE_GUARD && !bird_pace.late);
   menu.flags = MENU_ST_FLAG_ALIVE; CHECK(loop() && !slept && bird_pace_ahead(&bird_pace)); menu.flags = 0;
   bird_pace_start(&bird_pace, 1000000LL * 813 * 533 / 26000, 1);
   bird_pace_flip(&bird_pace, clock_ns);
   for (int i = 0; i < 600; i++) CHECK(loop());
   CHECK(bird_pace.delay > bird_pace.floor && slept);
   audio.bird_short = true;
   CHECK(loop() && !slept && bird_pace.stopped && bird_pace_ahead(&bird_pace));
   bird_pace_start(&bird_pace, 1000000LL * 813 * 533 / 52000, 2);
   bird_pace_flip(&bird_pace, clock_ns);
   settings.bools.video_frame_delay_auto = false;
   for (int i = 0; i < 600; ++i) CHECK(loop() && bird_pace.delay <= 0);
   CHECK(bird_pace.delay == 0 && !bird_pace_ahead(&bird_pace));
   settings.bools.video_frame_delay_auto = true;
   for (int i = 0; i < 600; ++i) CHECK(loop());
   CHECK(bird_pace.delay == bird_pace.period - 3 * MS - BIRD_PACE_GUARD);
   CHECK(video.frame_delay_effective == 4 && !bird_pace.late);
   bird_pace_start(&bird_pace, 1000000LL * 813 * 533 / 26000, 1);
   bird_pace_flip(&bird_pace, clock_ns);
   single = false;
   for (int i = 0; i < 400; i++) CHECK(loop() && !slept);
   CHECK(!bird_pace.read && bird_pace.stopped && bird_pace_ahead(&bird_pace));
   single = true; budget = NULL;
   bird_pace_start(&bird_pace, 1000000LL * 813 * 533 / 26000, 1);
   bird_pace_flip(&bird_pace, clock_ns);
   for (int i = 0; i < 400; i++) CHECK(loop() && !slept);
   CHECK(!bird_pace.budget && bird_pace_ahead(&bird_pace));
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
        "static int bird_pace_capture(struct gbm_bo *bo)",
        "static void bird_pace_over(void)",
        "void bird_pace_break(void)",
        "static int64_t bird_pace_budget(const char *value)",
        "int64_t bird_pace_sound(void)",
        "static bool bird_pace_frame(video_driver_state_t *video_st, settings_t *settings)"))
    queue = function("static bool gfx_ctx_drm_queue_flip(gfx_ctx_drm_data_t *drm, struct gbm_bo *drawn)",
                          (SYSTEM/"bird-leave.patch").read_text())
    functions += queue + swap()
    functions += function("bool bird_pace_skip(void *data)", (SYSTEM/"bird-repeat.patch").read_text())
    (tmp/"glue.c").write_text(HARNESS.replace("FUNCTIONS", functions))
    subprocess.run(flags + ["-DBIRD_PACE_TRIAL", "-I", SYSTEM, "-o", tmp/"glue", tmp/"glue.c"], check=True)
    run = subprocess.run([tmp/"glue"], capture_output=True, text=True)
    assert run.returncode == 0 and run.stdout == "ok\n", run.stdout + run.stderr
    # Reuse the swap and queue from the actual patches with the timing
    # controller absent. No early buffer lock, fence or measurement call.
    fixed = HARNESS.partition("FUNCTIONS")[0] + function("static int64_t bird_pace_now(void)") + \
        function("void bird_pace_sleep(int64_t until)") + \
        "static inline void bird_pace_over(void) {}\n" + queue + swap() + r"""
#include <assert.h>
int main(void)
{
   gfx_ctx_drm_data_t d = {.interval = true, .gbm_surface = 5};
   _Static_assert(sizeof(struct bird_pace) == 24, "fixed cadence holds two times and two counters");
   bird_pace_start(&bird_pace, 16000000, 1);
   bird_pace_flip(&bird_pace, 1000000);
   assert(!bird_pace_gate(&bird_pace));
   bird_pace_interval(&bird_pace, 2);
   assert(bird_pace_gate(&bird_pace) == 17000000 + BIRD_PACE_GUARD);
   bird_pace_interval(&bird_pace, 1);
   d.waiting = true;
   swap(&d, 3);
   assert(waits == 1 && !locked);
   d.waiting = false;
   swap(&d, 3);
   assert(at_lock == 2 && waits == 2 && locked == 1 && d.waiting_for_flip);
   swap(&d, 2);
   assert(at_lock == 3 && waits == 4 && locked == 2 && flips == 2);
   refused = true;
   swap(&d, 3);
   assert(!d.waiting_for_flip && !d.next_bo && released == 1);
   refused = false;
   no_fb = true;
   swap(&d, 3);
   assert(!d.waiting_for_flip && !d.next_bo && released == 2 && flips == 3);
   missing = true;
   swap(&d, 2);
   assert(!d.waiting_for_flip && !d.next_bo && released == 2 && flips == 3);
   assert(!exports && !closed && !returned);
}
"""
    (tmp/"fixed.c").write_text(fixed)
    # The shared hardware mocks include lab functions this build cannot call.
    subprocess.run(flags + ["-DBIRD_PACE_FIXED", "-Wno-unused-function", "-Wno-unused-variable",
                            "-I", SYSTEM, "-o", tmp/"fixed", tmp/"fixed.c"], check=True)
    subprocess.run([tmp/"fixed"], check=True)
print("bird-pace: ok")
