// SPDX-License-Identifier: GPL-2.0-or-later
/* Only for disposable RetroArch copies made with observe-play.py.
 * Call the original controller first. Add presses only inside retro_run
 * on this thread, after a one-use request and an exclusive log open. */
#include <inttypes.h>
#include <unistd.h>

static FILE *lab_play_log;
static retro_input_state_t lab_play_input;
static unsigned lab_step, lab_loaded, lab_seen, lab_buttons;
static unsigned lab_calls, lab_width, lab_height;
static uint64_t lab_pixels, lab_audio, lab_frames;
static _Thread_local bool lab_playing;

#define LAB_START UINT64_C(14695981039346656037)
static uint64_t lab_bytes(uint64_t h, const void *data, size_t len)
{
   const uint8_t *p = (const uint8_t*)data;
   for (; len >= 8; len -= 8, p += 8)
   {
      uint64_t value;
      memcpy(&value, p, sizeof(value));
      h = (h ^ value) * UINT64_C(1099511628211);
   }
   while (len--)
      h = (h ^ *p++) * UINT64_C(1099511628211);
   return h;
}

static void lab_sample(int16_t left, int16_t right)
{
   if (lab_playing)
   {
      int16_t frame[2] = { left, right };
      lab_audio = lab_bytes(lab_audio, frame, sizeof(frame));
      lab_frames++;
   }
   audio_driver_sample(left, right);
}

static size_t lab_batch(const int16_t *data, size_t frames)
{
   if (lab_playing && data && frames <= SIZE_MAX / 4)
   {
      lab_audio = lab_bytes(lab_audio, data, frames * 4);
      lab_frames += frames;
   }
   return audio_driver_sample_batch(data, frames);
}

static int16_t lab_pad(unsigned port, unsigned dev, unsigned idx, unsigned id)
{
   int16_t value = lab_play_input(port, dev, idx, id);
   if (lab_playing && lab_buttons && !port && dev == RETRO_DEVICE_JOYPAD && !idx &&
         (id == RETRO_DEVICE_ID_JOYPAD_MASK || (id < 16 && lab_buttons == (1u << id))))
   {
      lab_seen |= lab_buttons;
      value |= id == RETRO_DEVICE_ID_JOYPAD_MASK ? lab_buttons : 1;
   }
   return value;
}

static void lab_video(const void *data, unsigned w, unsigned h, size_t pitch)
{
   if (lab_playing)
   {
      lab_calls++;
      lab_width = w;
      lab_height = h;
      if (data == RETRO_HW_FRAME_BUFFER_VALID)
         lab_pixels = UINT64_MAX;
      else if (data)
      {
         unsigned bytes = video_state_get_ptr()->pix_fmt == RETRO_PIXEL_FORMAT_XRGB8888 ? 4 : 2;
         unsigned y;
         if (!w || !h || w > pitch / bytes || pitch > SIZE_MAX / h)
            lab_width = 0; /* The reader rejects invalid geometry. */
         else
         {
            lab_pixels = LAB_START;
            for (y = 0; y < h; y++)
               lab_pixels = lab_bytes(lab_pixels, (const uint8_t*)data + y * pitch, (size_t)w * bytes);
         }
      }
   }
   video_driver_frame(data, w, h, pitch);
}

static void lab_play_begin(void)
{
   if (!lab_step && unlink("/run/bird/test-play-once") == 0)
      lab_play_log = fopen("/run/bird/test-session", "wx");
   if (lab_step < LAB_STEPS)
      lab_step++;
   if (!lab_play_log)
      return;
   lab_buttons = lab_press[lab_step];
   lab_calls = lab_seen = lab_width = lab_height = 0;
   lab_frames = lab_pixels = 0;
   lab_audio = LAB_START;
   lab_playing = true;
}

static void lab_play_end(struct retro_core_t *core)
{
   uint64_t memory = 0;
   lab_playing = false;
   if (!lab_play_log)
      return;
   if (lab_pixels == UINT64_MAX && !(lab_step % 16))
   {
      const void *p = core->retro_get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
      size_t len = core->retro_get_memory_size(RETRO_MEMORY_SYSTEM_RAM);
      if (p && len >= 4 * 1024 * 1024)
         memory = lab_bytes(LAB_START, p, 4 * 1024 * 1024);
   }
   if (fprintf(lab_play_log, "%u %u %x %u %u %u %016" PRIx64 " %016" PRIx64
            " %" PRIu64 " %016" PRIx64 "\n", lab_step, lab_loaded, lab_seen,
            lab_calls, lab_width, lab_height, lab_pixels, memory, lab_frames, lab_audio) < 0 ||
         lab_step == LAB_STEPS)
   {
      fclose(lab_play_log);
      lab_play_log = NULL;
   }
}
