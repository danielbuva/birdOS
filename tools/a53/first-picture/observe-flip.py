#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Instrument a disposable RetroArch tree for the companion KMS reader."""
from pathlib import Path

p = Path("gfx/drivers_context/drm_ctx.c")
s = p.read_text()


def edit(old, new):
    global s
    if s.count(old) != 1:
        raise SystemExit("unexpected DRM source at " + old)
    s = s.replace(old, new)


if 'lab_buffer' in s:
    raise SystemExit("already instrumented")

# A single outstanding page flip. Record the ID while the GBM buffer is
# known, then pass it along with the timestamp the kernel returns.
edit('static void drm_flip_handler(int fd, unsigned frame,', '''#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <sys/stat.h>
#include <unistd.h>
static uint32_t lab_buffer;

static void drm_flip_handler(int fd, unsigned frame,''')
edit('   *(bool*)data = false;', '''   static int reader = -2;
   int keep = errno;
   uint32_t event[4] = {frame, sec, usec, lab_buffer};
   if (reader == -2)
   {
      struct stat st;
      reader = open("/run/bird/first-picture", O_RDWR | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
      if (reader >= 0 && (fstat(reader, &st) || !S_ISFIFO(st.st_mode)))
      {
         close(reader);
         reader = -1;
      }
   }
   if (reader >= 0 && write(reader, event, sizeof(event)) != sizeof(event))
   {
      close(reader);
      reader = -1;
   }
   errno = keep;
   *(bool*)data = false;''')
edit('   if (drmModePageFlip(g_drm_fd, g_crtc_id, fb->fb_id,',
     '''   lab_buffer = fb->fb_id;
   if (drmModePageFlip(g_drm_fd, g_crtc_id, fb->fb_id,''')
p.write_text(s)
