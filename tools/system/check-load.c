#ifdef CHECK_COMMANDS
#define _GNU_SOURCE
/* Reuse existing hotkeys in a test-only link. These options ordinarily
 * require menu navigation, which the null video driver cannot do. */
#include <stdio.h>
#include "command.h"
#include "runloop.h"
extern bool __real_command_event(enum event_command cmd, void *data);

bool __wrap_command_event(enum event_command cmd, void *data)
{
   switch (cmd)
   {
      case CMD_EVENT_VRR_RUNLOOP_TOGGLE: cmd = CMD_EVENT_UNDO_LOAD_STATE; break;
      case CMD_EVENT_PLAY_REPLAY: cmd = CMD_EVENT_LOAD_STATE_FROM_RAM; break;
      case CMD_EVENT_RECORD_REPLAY: cmd = CMD_EVENT_SAVE_STATE_TO_RAM; break;
      case CMD_EVENT_HALT_REPLAY: cmd = CMD_EVENT_UNDO_SAVE_STATE; break;
      default: break;
   }
   return __real_command_event(cmd, data);
}

/* What the box on screen is told. The null video driver draws none. */
extern void __real_runloop_task_msg_queue_push(retro_task_t *task, const char *msg,
      unsigned prio, unsigned duration, bool flush);

void __wrap_runloop_task_msg_queue_push(retro_task_t *task, const char *msg,
      unsigned prio, unsigned duration, bool flush)
{
   fprintf(stderr, "box %u %d %s\n", (unsigned)task->ident,
         !!(task->flags & RETRO_TASK_FLG_FINISHED), msg);
   __real_runloop_task_msg_queue_push(task, msg, prio, duration, flush);
}

/* The null video driver has no display plane. With CHECK_MENU the in-game menu gets some
 * memory instead, and the test's own program stands in for the menu (check-kept.py). */
#include <stdlib.h>
#include <sys/mman.h>
extern int __real_bird_menu_panel_open(void);
extern bool __real_bird_menu_panel_show(int x, int y, int w, int h);

int __wrap_bird_menu_panel_open(void)
{
   return getenv("CHECK_MENU") ? memfd_create("panel", MFD_CLOEXEC) : __real_bird_menu_panel_open();
}

bool __wrap_bird_menu_panel_show(int x, int y, int w, int h)
{
   return getenv("CHECK_MENU") || __real_bird_menu_panel_show(x, y, w, h);
}
#else
/* A cartridge that deliberately leaves its battery out of snapshots.
 * A refused restore partially changes the machine and the cartridge.
 * The test must observe both the real execution path and disk bytes. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "libretro.h"
#include "retroarch.h"

struct machine { uint32_t game, frame; };
static struct machine now;
static uint32_t battery;
static bool replaces_battery, rewind_battery, grow, large;
static unsigned capture, restore, fail_capture, fail_restore, writes;
static retro_environment_t env;
static retro_video_refresh_t video;
static retro_input_poll_t poll;

void retro_set_environment(retro_environment_t f) { env = f; }
void retro_set_video_refresh(retro_video_refresh_t f) { video = f; }
void retro_set_audio_sample(retro_audio_sample_t f) { (void)f; }
void retro_set_audio_sample_batch(retro_audio_sample_batch_t f) { (void)f; }
void retro_set_input_poll(retro_input_poll_t f) { poll = f; }
void retro_set_input_state(retro_input_state_t f) { (void)f; }
void retro_init(void) {}
void retro_deinit(void) {}
unsigned retro_api_version(void) { return RETRO_API_VERSION; }
void retro_set_controller_port_device(unsigned p, unsigned d) { (void)p; (void)d; }
void retro_reset(void) { now.game = now.frame = 0; }
void retro_get_system_info(struct retro_system_info *i)
{
   memset(i, 0, sizeof(*i));
   i->library_name = "Test";
   i->library_version = "1";
   i->valid_extensions = "tst";
}
void retro_get_system_av_info(struct retro_system_av_info *i)
{
   memset(i, 0, sizeof(*i));
   i->geometry.base_width = i->geometry.max_width = 160;
   i->geometry.base_height = i->geometry.max_height = 144;
   i->timing.fps = 60;
   i->timing.sample_rate = 48000;
}
void retro_run(void)
{
   static uint16_t pixels[160 * 144];
   poll();
   now.frame++;
   if (writes && now.frame == writes)
      battery++;
   video(pixels, 160, 144, 320);
}
/* A large state takes several steps to read, as on Dreamcast and N64. */
static size_t machine_size(void) { return sizeof(now) + (large ? 1 << 20 : 0); }
size_t retro_serialize_size(void) { return machine_size() + (grow && restore ? 4096 : 0); }
bool retro_serialize(void *p, size_t n)
{
   if (n != retro_serialize_size() || (++capture <= 32 && (fail_capture & (1u << (capture - 1)))))
      return false;
   memset(p, 0, n);
   memcpy(p, &now, sizeof(now));
   return true;
}
bool retro_unserialize(const void *p, size_t n)
{
   if (n != machine_size())
      return false;
   memcpy(&now, p, sizeof(now));
   fprintf(stderr, "restore %u %u %u\n", now.game, now.frame, battery);
   if (++restore <= 32 && (fail_restore & (1u << (restore - 1))))
   {
      now.game = battery = 999;
      return false;
   }
   if (replaces_battery)
      battery = now.game * 101;
   if (rewind_battery)
      battery = now.frame + 100;
   return true;
}
bool retro_load_game(const struct retro_game_info *g)
{
   const uint8_t *b = g->data;
   bool no_undo;
   if (g->size != 5)
      return false;
   no_undo = b[4] & 1;
   replaces_battery = b[4] & 2;
   rewind_battery = b[4] & 4;
   grow = b[4] & 8;
   large = b[4] & 16;
   env(RETRO_ENVIRONMENT_SET_SAVE_STATE_DISABLE_UNDO, &no_undo);
   now.game = b[0];
   fail_capture = b[1];
   fail_restore = b[2];
   writes = b[3];
   return true;
}
void retro_unload_game(void)
{
   fprintf(stderr, "finish %u %u %u\n", now.game, now.frame, battery);
}
bool retro_load_game_special(unsigned t, const struct retro_game_info *i, size_t n)
{
   (void)t; (void)i; (void)n;
   return false;
}
unsigned retro_get_region(void) { return RETRO_REGION_NTSC; }
void *retro_get_memory_data(unsigned id) { return id == RETRO_MEMORY_SAVE_RAM ? &battery : NULL; }
size_t retro_get_memory_size(unsigned id) { return id == RETRO_MEMORY_SAVE_RAM ? sizeof(battery) : 0; }
void retro_cheat_reset(void) {}
void retro_cheat_set(unsigned i, bool e, const char *c) { (void)i; (void)e; (void)c; }
#endif
