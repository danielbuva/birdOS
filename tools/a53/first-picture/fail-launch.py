#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fail only speculative work in an instrumented, disposable source tree."""
from pathlib import Path

video = Path("gfx/drivers_context/drm_ctx.c")
audio = Path("audio/drivers/pipewire.c")
files = {p: p.read_text() for p in (video, audio)}


def edit(name, old, new):
    if files[name].count(old) != 1:
        raise SystemExit(f"unexpected {name} at {old!r}")
    files[name] = files[name].replace(old, new)


edit(video, '   bird_gbm.device = gbm_create_device(fd);', r'''   errno = ENOMEM;
   fprintf(stderr, "bird-start simulated graphics allocation failure\n");
   bird_gbm.device = NULL;''')
edit(audio, '   if (bird_pwire_prepare(&pw, "audio_driver"))', r'''   errno = ENOMEM;
   fprintf(stderr, "bird-start simulated client allocation failure\n");
   if (false)''')
edit(video, '   if (drmModePageFlip(g_drm_fd, g_crtc_id, fb->fb_id,',
     r'''   if (drm->bird_keep_mode && !drm->bo)
      fprintf(stderr, "bird-start simulated refused page flip\n");
   else if (drmModePageFlip(g_drm_fd, g_crtc_id, fb->fb_id,''')
edit(video, '      drm->bo = drm->next_bo;', r'''      fprintf(stderr, "bird-start recovered by initial commit\n");
      drm->bo = drm->next_bo;''')
for path, source in files.items():
    path.write_text(source)
