/* Host and source-build checks. Only the in-memory libretro table is a stub. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define CONF_FILE_FLG_GUARANTEED_NO_DUPLICATES 2
#define CONF_FILE_FLG_MODIFIED 1
struct config_entry_list { char key[80], data[512], *value; };
typedef struct {
   uint8_t flags;
   unsigned n;
   struct config_entry_list entries[80];
} config_file_t;
static struct config_entry_list *config_get_entry(config_file_t *c, const char *k)
{
   for (unsigned i = 0; i < c->n; ++i)
      if (!strcmp(c->entries[i].key, k))
         return &c->entries[i];
   return NULL;
}
static bool fail_write;
static void config_set_string(config_file_t *c, const char *k, const char *v)
{
   struct config_entry_list *e = config_get_entry(c, k);
   if (fail_write)
      return;
   if (!e) {
      assert(c->n < 80);
      e = &c->entries[c->n++];
      assert(strlen(k) < sizeof(e->key));
      strcpy(e->key, k);
   }
   e->value = e->data;
   assert(strlen(v) < sizeof(e->data));
   strcpy(e->value, v);
   c->flags |= 1;
}
#include "bird-session.h"

static bool load(FILE *file, const char *platform, const char *core)
{
   bird_game = (struct bird_session){
      .platform = platform, .core = core,
      .saves = "/data/Saves/GB/A & B.gb", .states = "/data/States/gambatte/GB/A & B.gb"
   };
   if (!bird_read_settings(file, &bird_game) || !bird_supported(&bird_game))
      return false;
   bird_game.hotkeys = !strcmp(bird_value(&bird_game, "system.autohotkeys"), "1");
   return true;
}
static FILE *fixture(const char *text)
{
   FILE *f = tmpfile();
   assert(f && fputs(text, f) >= 0);
   rewind(f);
   return f;
}
static bool accepted(const char *text, const char *platform, const char *core)
{
   FILE *f = fixture(text);
   bool ok = load(f, platform, core);
   fclose(f);
   return ok;
}
static bool internal(const char *text)
{
   FILE *f = fixture(text);
   bool ok = bird_only_internal(f);
   fclose(f);
   return ok;
}
#define EXPECT(key, value_) assert(config_get_entry(&cfg, key) && \
   !strcmp(config_get_entry(&cfg, key)->value, value_))
#define PAD "N: Name=\"H700 Gamepad\"\nP: Phys=rocknix-singleadc-joypad/input0\nH: Handlers=js0 event4 \n"

int main(int argc, char **argv)
{
   config_file_t cfg = {0};
   if (argc == 3) {
      if (!load(stdin, argv[1], argv[2]))
         return 64;
      assert(bird_session_apply(&cfg));
      for (unsigned i = 0; i < cfg.n; i++)
         printf("%s = \"%s\"\n", cfg.entries[i].key, cfg.entries[i].value);
      return 0;
   }
   assert(internal(PAD) && !internal(PAD PAD) && !internal(""));
   assert(!internal("N: Name=\"H700 Gamepad\"\nP: Phys=usb\nH: Handlers=js0 event4 \n"));
   assert(!internal(PAD "N: Name=\"Sony DualSense\"\n"));
   assert(!internal(PAD "N: Name=\"other\"\nH: Handlers=js1 event5 \n"));
   assert(bird_session_apply(&cfg) && !cfg.n);
   assert(!setenv("BIRD_PROVIDER_DIR", "/verified", 1));
   assert(!bird_provider_settings(&cfg));
   assert(!setenv("BIRD_PROVIDER_STATES", "/isolated", 1));
   assert(!bird_provider_settings(&cfg));
   assert(!setenv("BIRD_PROVIDER_SAVES", "/shared", 1));
   config_set_string(&cfg, "libretro_info_path", "/storage/cores");
   config_set_string(&cfg, "core_info_cache_enable", "true");
   config_set_string(&cfg, "sort_savefiles_enable", "true");
   config_set_string(&cfg, "sort_savestates_by_content_enable", "true");
   assert(bird_session_apply(&cfg) && bird_provider_settings(&cfg));
   EXPECT("sort_savefiles_enable", "false");
   EXPECT("sort_savefiles_by_content_enable", "false");
   EXPECT("sort_savestates_enable", "false");
   EXPECT("sort_savestates_by_content_enable", "false");
   EXPECT("libretro_directory", "/verified");
   EXPECT("libretro_info_path", "/verified");
   EXPECT("core_info_cache_enable", "false");
   EXPECT("savestate_directory", "/isolated");
   EXPECT("savefile_directory", "/shared");
   assert(!unsetenv("BIRD_PROVIDER_DIR") && !unsetenv("BIRD_PROVIDER_STATES") &&
          !unsetenv("BIRD_PROVIDER_SAVES"));
   {
      config_file_t old = {0};
      config_set_string(&old, "savestate_directory", "/previous");
      config_set_string(&old, "savestates_in_content_dir", "true");
      config_set_string(&old, "video_smooth", "do not copy");
      cfg = (config_file_t){0};
      config_set_string(&old, "sort_savefiles_enable", "true");
      assert(bird_provider_key("savestate_directory") && !bird_provider_key("video_smooth"));
      assert(bird_provider_key("sort_savefiles_enable"));
      assert(!bird_keep_override(&cfg, NULL));
      fail_write = true;
      assert(!bird_keep_override(&cfg, &old));
      fail_write = false;
      assert(bird_keep_override(&cfg, &old) && cfg.n == 3 && cfg.flags == CONF_FILE_FLG_MODIFIED);
      EXPECT("savestate_directory", "/previous");
      EXPECT("savestates_in_content_dir", "true");
      EXPECT("sort_savefiles_enable", "true");
   }
   cfg = (config_file_t){0};
   config_set_string(&cfg, "video_smooth", "old");
   config_set_string(&cfg, "user_override", "keep");
   cfg.flags = 0;
   assert(accepted("system.autohotkeys=1\nglobal.analogue=1\ngb.integerscale=0\ngb.integerscale=1\n"
      "global.autosave=1\ngb.ratio=core\nglobal.smooth=0\nsystem.smooth=1\ngb.smooth=\ngb.smooth=0\n"
      "global.rewind=1\ngb.runahead=2\naudiolatency=64\ngb.audiolatency=80\n"
      "global.retroarch.menu_driver=ozone", "gb", "gambatte"));
   assert(bird_session_apply(&cfg) && !cfg.flags);
   EXPECT("video_scale_integer", "0");
   EXPECT("video_smooth", "1");
   EXPECT("user_override", "keep");
   EXPECT("audio_latency", "80");
   EXPECT("aspect_ratio_index", "22");
   EXPECT("video_filter", "");
   const char *video = sizeof(void *) == 4 ? "/usr/share/retroarch/filters/32bit/video/" :
                                             "/usr/share/retroarch/filters/64bit/video/";
   EXPECT("video_filter_dir", video);
   EXPECT("menu_driver", "rgui");
   EXPECT("input_enable_hotkey_btn", "10");
   EXPECT("run_ahead_frames", "2");
   EXPECT("savefile_directory", "/data/Saves/GB/A & B.gb");
   EXPECT("savestate_directory", "/data/States/gambatte/GB/A & B.gb");
   EXPECT("savestate_auto_load", "true");
   EXPECT("rewind_enable", "true");
   EXPECT("input_player1_analog_dpad_mode", "1");
   unsigned count = cfg.n;
   assert(bird_session_apply(&cfg) && cfg.n == count);
   assert(!setenv("BIRD_PROVIDER_DIR", "/pack", 1));
   assert(!setenv("BIRD_PROVIDER_STATES", "/current", 1));
   assert(!setenv("BIRD_PROVIDER_SAVES", "/shared", 1));
   assert(bird_session_apply(&cfg) && bird_provider_settings(&cfg));
   EXPECT("libretro_directory", "/pack");
   EXPECT("libretro_info_path", "/pack");
   EXPECT("savestate_directory", "/current");
   EXPECT("user_override", "keep");
   assert(!unsetenv("BIRD_PROVIDER_DIR") && !unsetenv("BIRD_PROVIDER_STATES") &&
          !unsetenv("BIRD_PROVIDER_SAVES"));
   assert(accepted("n64.runahead=1\nn64.rewind=1\nn64.analogue=1\n", "n64", "mupen64plus_next"));
   cfg = (config_file_t){0};
   assert(bird_session_apply(&cfg));
   EXPECT("run_ahead_frames", "0");
   EXPECT("rewind_enable", "false");
   EXPECT("input_player1_analog_dpad_mode", "0");
   assert(!config_get_entry(&cfg, "input_enable_hotkey_btn"));
   assert(accepted("global.autosave=1", "pc", "dosbox_pure"));
   assert(bird_session_apply(&cfg));
   EXPECT("savestate_auto_save", "false");
   assert(accepted("global.smooth=0", "gba", "gpsp") && bird_session_apply(&cfg));
   EXPECT("video_filter_dir", video);
   cfg = (config_file_t){0};
   fail_write = true;
   assert(!bird_session_apply(&cfg));
   const char *reject[] = {"", "broken", "gb[\"Test.gb\"].autosave=1", "gb.netplay=1",
      "system.loglevel=verbose", "gb.smooth=*?", "gb.shaderset=foo", "gb.videofilter=filter",
      "gb.renderer.colorization=SGB", "cpugovernor=ondemand", "cloud.backup=1",
      "controllers.bluetooth.enabled=1", "gb.cores=2", "gb.runahead=5+1",
      "global.retroachievements=1", "ai_service_enabled=1", "gb.bezel=custom"};
   for (unsigned i = 0; i < sizeof(reject) / sizeof(*reject); ++i)
      assert(!accepted(reject[i], "gb", "gambatte"));
   assert(!accepted("global.smooth=0", "mame", "mame2003_plus"));
   assert(!accepted("global.smooth=0", "atomiswave", "flycast2021"));
   return 0;
}
