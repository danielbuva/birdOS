#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""After observe-flip.py, report only pictures drawn after a successful resume."""
from pathlib import Path

files = {}


def edit(name, old, new):
    path = Path(name)
    if path not in files:
        files[path] = path.read_text()
        if "lab_need_picture" in files[path] or "lab_drawing_restored" in files[path]:
            raise SystemExit(f"{path} already instrumented")
    if files[path].count(old) != 1:
        raise SystemExit(f"unexpected {path} at {old!r}")
    files[path] = files[path].replace(old, new)


# The main thread applies the state. The first new libretro picture
# determines the earliest eligible video frame. Repeats of the last
# warmup picture and already queued video work cannot satisfy this.
edit("runloop.c", "      bird_resume_apply();", """      bird_resume_apply();
      if (bird_resume == BIRD_RESUME_IDLE)
      {
         extern bool lab_need_picture;
         __atomic_store_n(&lab_need_picture, true, __ATOMIC_RELEASE);
      }""")
video = "gfx/video_driver.c"
at = """void video_driver_frame(const void *data, unsigned width,
      unsigned height, size_t pitch)
{"""
edit(video, at, """bool lab_need_picture;
uint64_t lab_first_restored = UINT64_MAX;

""" + at + """
   if (data && __atomic_load_n(&lab_need_picture, __ATOMIC_ACQUIRE))
   {
      __atomic_store_n(&lab_first_restored, video_state_get_ptr()->frame_count, __ATOMIC_RELEASE);
      __atomic_store_n(&lab_need_picture, false, __ATOMIC_RELEASE);
   }""")
# The threaded video wrapper passes frame_count along with the pixels.
# Each flip must remember the answer at submission. The next frame can
# start drawing before the previous completion reaches the driver.
at = "   struct gl3_filter_chain_texture texture;"
edit("gfx/drivers/gl3.c", at, """   extern uint64_t lab_first_restored;
   extern bool lab_drawing_restored;
   lab_drawing_restored = frame_count >= __atomic_load_n(&lab_first_restored, __ATOMIC_ACQUIRE);
""" + at)
drm = "gfx/drivers_context/drm_ctx.c"
edit(drm, "static uint32_t lab_buffer;", """static uint32_t lab_buffer;
bool lab_drawing_restored;
static bool lab_queued_restored;""")
edit(drm, "   lab_buffer = fb->fb_id;", """   lab_buffer = fb->fb_id;
   lab_queued_restored = lab_drawing_restored;""")
edit(drm, "   if (reader == -2)", """   if (!lab_queued_restored)
   {
      *(bool*)data = false;
      return;
   }
   if (reader == -2)""")
for path, source in files.items():
    path.write_text(source)
