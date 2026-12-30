/* Host and source-build checks. Use the real policy with in-memory configuration and pad tables. */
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
   struct config_entry_list entries[96];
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
      assert(c->n < 96);
      e = &c->entries[c->n++];
      assert(strlen(k) < sizeof(e->key));
      strcpy(e->key, k);
   }
   e->value = e->data;
   assert(strlen(v) < sizeof(e->data));
   strcpy(e->value, v);
   c->flags |= 1;
}
enum {
   RETRO_DEVICE_ID_JOYPAD_L, RETRO_DEVICE_ID_JOYPAD_R, RETRO_DEVICE_ID_JOYPAD_L2,
   RETRO_DEVICE_ID_JOYPAD_R2, RETRO_DEVICE_ID_JOYPAD_SELECT, RETRO_DEVICE_ID_JOYPAD_START,
   RETRO_DEVICE_ID_JOYPAD_X, RETRO_DEVICE_ID_JOYPAD_Y, RETRO_DEVICE_ID_JOYPAD_L3,
   RETRO_DEVICE_ID_JOYPAD_R3, RETRO_DEVICE_ID_JOYPAD_A, RETRO_DEVICE_ID_JOYPAD_B,
   RETRO_DEVICE_ID_JOYPAD_UP, RETRO_DEVICE_ID_JOYPAD_DOWN, RETRO_DEVICE_ID_JOYPAD_LEFT,
   RETRO_DEVICE_ID_JOYPAD_RIGHT, RARCH_FAST_FORWARD_HOLD_KEY, RARCH_SCREENSHOT,
   RARCH_STATE_SLOT_PLUS, RARCH_STATE_SLOT_MINUS, RARCH_ENABLE_HOTKEY,
   RARCH_SAVE_STATE_KEY, RARCH_LOAD_STATE_KEY, RARCH_QUIT_KEY, RARCH_MENU_TOGGLE,
   RARCH_FPS_TOGGLE, RARCH_FAST_FORWARD_KEY, RARCH_REWIND, BINDS
};
#define NO_BTN UINT16_MAX
#define AXIS_NONE UINT32_MAX
struct retro_keybind {
   uint64_t joykey;
   uint32_t joyaxis;
   char *joykey_label, *joyaxis_label;
   bool valid;
};
#define MAX_USERS 2
static struct retro_keybind input_autoconf_binds[MAX_USERS][BINDS];
enum { RETRO_LANGUAGE_FRENCH = 2, RETRO_LANGUAGE_SPANISH, RETRO_LANGUAGE_GERMAN,
   RETRO_LANGUAGE_ITALIAN, RETRO_LANGUAGE_PORTUGUESE_BRAZIL = 7 };
#define BIRD_LANGUAGE bird_test_language
#define BIRD_GAME_LANGUAGE bird_test_game_language
static char bird_test_language[64] = "/nonexistent", bird_test_game_language[64] = "/nonexistent";
#define BIRD_NOTIFICATIONS bird_test_notifications
static char bird_test_notifications[64] = "/nonexistent";
#define BIRD_LOCK bird_test_lock
static char bird_test_lock[64] = "/nonexistent";
#include "bird-session.h"
static bool cheevos;
bool bird_cheevos_on(void) { return cheevos; }
const char *bird_cheevos_user(void) { return "Somebody"; }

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
#define EXPECT(key, value_) assert(config_get_entry(&cfg, key) && \
   !strcmp(config_get_entry(&cfg, key)->value, value_))
static void check_hotkeys(void)
{
   config_file_t cfg = {0};
   struct retro_keybind pad[BINDS];
   for (int i = 0; i < BINDS; i++)
      pad[i] = (struct retro_keybind){.joykey = NO_BTN, .joyaxis = AXIS_NONE};
   config_set_string(&cfg, "input_save_state_btn", "19");
   config_set_string(&cfg, "input_bind_hold", "3");
   cfg.flags = 0;
   assert(bird_hotkey_config(&cfg) && !bird_game.hotkeys);
   pad[RARCH_SAVE_STATE_KEY].joykey = 11;
   bird_pad_hotkeys(pad);
   assert(pad[RARCH_SAVE_STATE_KEY].joykey == 11);
   EXPECT("input_save_state_btn", "19");
   config_set_string(&cfg, "bird_auto_hotkeys", "true");
   cfg.flags = 0;
   assert(bird_hotkey_config(&cfg) && bird_game.hotkeys && !cfg.flags);
   EXPECT("input_save_state_btn", "nul");
   EXPECT("input_bind_hold", "3");
   assert(bird_automatic_button(RARCH_LOAD_STATE_KEY));
   assert(!bird_automatic_button(RETRO_DEVICE_ID_JOYPAD_L));
   pad[RETRO_DEVICE_ID_JOYPAD_L].joykey = 4;
   pad[RETRO_DEVICE_ID_JOYPAD_R].joykey = 5;
   bird_pad_hotkeys(pad);
   assert(!pad[RARCH_SAVE_STATE_KEY].valid);
   pad[RETRO_DEVICE_ID_JOYPAD_SELECT].joykey = 8;
   pad[RETRO_DEVICE_ID_JOYPAD_START].joykey = 9;
   pad[RETRO_DEVICE_ID_JOYPAD_L2].joyaxis = 2;
   pad[RETRO_DEVICE_ID_JOYPAD_R2].joyaxis = 3;
   bird_pad_hotkeys(pad);
   assert(pad[RARCH_ENABLE_HOTKEY].joykey == 8);
   assert(pad[RARCH_QUIT_KEY].joykey == 9);
   assert(pad[RARCH_SAVE_STATE_KEY].joykey == 5);
   assert(pad[RARCH_LOAD_STATE_KEY].joykey == 4);
   assert(pad[RARCH_FAST_FORWARD_KEY].joyaxis == 3);
   assert(pad[RARCH_REWIND].joyaxis == 2);
   pad[RARCH_ENABLE_HOTKEY].joykey = 10;
   pad[RETRO_DEVICE_ID_JOYPAD_L].joykey = 5;
   pad[RETRO_DEVICE_ID_JOYPAD_R].joykey = 4;
   pad[RETRO_DEVICE_ID_JOYPAD_L2].joykey = 6;
   pad[RETRO_DEVICE_ID_JOYPAD_R2].joykey = 7;
   pad[RARCH_SAVE_STATE_KEY].joykey_label = strdup("old");
   bird_pad_hotkeys(pad);
   assert(pad[RARCH_ENABLE_HOTKEY].joykey == 10);
   assert(pad[RARCH_SAVE_STATE_KEY].joykey == 4 && !pad[RARCH_SAVE_STATE_KEY].joykey_label);
   assert(pad[RARCH_LOAD_STATE_KEY].joykey == 5);
   assert(pad[RARCH_FAST_FORWARD_KEY].joykey == 7 && pad[RARCH_FAST_FORWARD_KEY].joyaxis == AXIS_NONE);
   pad[RETRO_DEVICE_ID_JOYPAD_L].joykey = 4;
   bird_pad_hotkeys(pad);
   assert(!pad[RARCH_SAVE_STATE_KEY].valid && !pad[RARCH_LOAD_STATE_KEY].valid);
   pad[RETRO_DEVICE_ID_JOYPAD_L].joykey = NO_BTN;
   bird_pad_hotkeys(pad);
   assert(pad[RARCH_SAVE_STATE_KEY].joykey == NO_BTN && pad[RARCH_LOAD_STATE_KEY].joykey == NO_BTN);

   /* The person's own, and files that count as none. */
   for (int i = 0; i < BINDS; i++)
      pad[i] = (struct retro_keybind){.joykey = i, .joyaxis = AXIS_NONE};
   pad[RETRO_DEVICE_ID_JOYPAD_L2] = (struct retro_keybind){.joykey = NO_BTN, .joyaxis = 2};
   FILE *f = fixture("hold l3\nsave l2\nfast-held r1\npicture up\nmenu select\n");
   bird_read_shortcuts(f);
   fclose(f);
   assert(bird_automatic_button(RARCH_SCREENSHOT) && bird_automatic_button(RARCH_LOAD_STATE_KEY));
   assert(!bird_automatic_button(RARCH_STATE_SLOT_PLUS));
   bird_pad_hotkeys(pad);
   assert(pad[RARCH_ENABLE_HOTKEY].joykey == RETRO_DEVICE_ID_JOYPAD_L3);
   assert(pad[RARCH_SAVE_STATE_KEY].joykey == NO_BTN && pad[RARCH_SAVE_STATE_KEY].joyaxis == 2);
   assert(pad[RARCH_FAST_FORWARD_HOLD_KEY].joykey == RETRO_DEVICE_ID_JOYPAD_R);
   assert(pad[RARCH_SCREENSHOT].joykey == RETRO_DEVICE_ID_JOYPAD_UP);
   assert(pad[RARCH_MENU_TOGGLE].joykey == RETRO_DEVICE_ID_JOYPAD_SELECT);
   assert(pad[RARCH_QUIT_KEY].joykey == RETRO_DEVICE_ID_JOYPAD_START);
   assert(!pad[RARCH_LOAD_STATE_KEY].valid && !pad[RARCH_FAST_FORWARD_KEY].valid);
   assert(pad[RARCH_STATE_SLOT_PLUS].joykey == RARCH_STATE_SLOT_PLUS);
   pad[RETRO_DEVICE_ID_JOYPAD_L3].joykey = NO_BTN;
   bird_pad_hotkeys(pad);
   assert(!pad[RARCH_ENABLE_HOTKEY].valid && !pad[RARCH_SCREENSHOT].valid && !pad[RARCH_QUIT_KEY].valid);
   for (const char *const *bad = (const char *const[]){"", "save r1\n", "hold select\nsave r1\nload r1\n",
        "hold select\nhold l3\n", "hold select\nsave r9\n", "hold select\njump a\n",
        "hold select\nsave r1 x\n", "hold select\n\n", "hold select\nsave\n", NULL}; *bad; bad++) {
      f = fixture(*bad);
      bird_read_shortcuts(f);
      fclose(f);
      assert(!bird_shortcut[0] && !bird_automatic_button(RARCH_SCREENSHOT));
   }
   bird_game = (struct bird_session){0};
}

/* The handheld's own buttons, with the numbers and hotkeys of the board's profile. */
static struct retro_keybind *board(void)
{
   static const unsigned numbers[][2] = {
      {RETRO_DEVICE_ID_JOYPAD_SELECT, 8}, {RETRO_DEVICE_ID_JOYPAD_START, 9},
      {RETRO_DEVICE_ID_JOYPAD_X, 3}, {RETRO_DEVICE_ID_JOYPAD_Y, 2},
      {RETRO_DEVICE_ID_JOYPAD_L, 4}, {RETRO_DEVICE_ID_JOYPAD_R, 5},
      {RETRO_DEVICE_ID_JOYPAD_L2, 6}, {RETRO_DEVICE_ID_JOYPAD_R2, 7},
      {RARCH_ENABLE_HOTKEY, 10}, {RARCH_QUIT_KEY, 9}, {RARCH_MENU_TOGGLE, 3},
      {RARCH_FPS_TOGGLE, 2}, {RARCH_SAVE_STATE_KEY, 5}, {RARCH_LOAD_STATE_KEY, 4},
      {RARCH_REWIND, 6}, {RARCH_FAST_FORWARD_KEY, 7}
   };
   struct retro_keybind *pad = input_autoconf_binds[1];
   for (int i = 0; i < BINDS; i++)
      pad[i] = (struct retro_keybind){.joykey = NO_BTN, .joyaxis = AXIS_NONE};
   for (size_t i = 0; i < sizeof(numbers) / sizeof(*numbers); i++)
   {
      pad[numbers[i][0]].joykey = numbers[i][1];
      pad[numbers[i][0]].valid = true;
   }
   bird_pad_bound(MAX_USERS); /* no such player: nothing is touched */
   bird_pad_bound(1);
   return pad;
}

static void check_board(void)
{
   config_file_t cfg = {0};
   config_set_string(&cfg, "bird_auto_hotkeys", "true");
   bird_game = (struct bird_session){0};
   assert(bird_hotkey_config(&cfg) && bird_game.hotkeys);
   const struct retro_keybind *pad = board();
   assert(pad[RARCH_ENABLE_HOTKEY].joykey == 10 && pad[RARCH_QUIT_KEY].joykey == 9);
   /* Menu + X is the D-pad's and Menu + Y the guide's, not RetroArch's as well. */
   assert(!pad[RARCH_MENU_TOGGLE].valid && pad[RARCH_MENU_TOGGLE].joykey == NO_BTN);
   assert(!pad[RARCH_FPS_TOGGLE].valid && pad[RARCH_FPS_TOGGLE].joykey == NO_BTN);
   assert(pad[RARCH_SAVE_STATE_KEY].joykey == 5 && pad[RARCH_LOAD_STATE_KEY].joykey == 4);
   assert(pad[RARCH_FAST_FORWARD_KEY].joykey == 7 && pad[RARCH_REWIND].joykey == 6);
}

/* Locked, nothing opens the menu, whoever names a button for it. */
static void check_lock(void)
{
   config_file_t cfg = {0};
   struct retro_keybind pad[BINDS];
   int fd;
   for (int i = 0; i < BINDS; i++)
      pad[i] = (struct retro_keybind){.joykey = i, .joyaxis = AXIS_NONE, .valid = true};
   strcpy(bird_test_lock, "/tmp/bird-lock-XXXXXX");
   assert((fd = mkstemp(bird_test_lock)) >= 0 && !close(fd));
   config_set_string(&cfg, "input_menu_toggle_btn", "2");
   assert(bird_hotkey_config(&cfg));
   EXPECT("input_menu_toggle", "nul");
   EXPECT("input_menu_toggle_btn", "nul");
   EXPECT("input_menu_toggle_gamepad_combo", "0");
   bird_pad_hotkeys(pad);
   assert(!pad[RARCH_MENU_TOGGLE].valid && pad[RARCH_QUIT_KEY].valid);
   /* With the buttons set by hand too, on the handheld's own. */
   bird_game.hotkeys = false;
   assert(!board()[RARCH_MENU_TOGGLE].valid);
   /* A failed lookup says nothing about whether there is a lock. */
   size_t length = strlen(bird_test_lock);
   strcat(bird_test_lock, "/mode");
   cfg = (config_file_t){0};
   assert(bird_hotkey_config(&cfg) && bird_locked);
   bird_test_lock[length] = 0;
   assert(!unlink(bird_test_lock));
   cfg = (config_file_t){0};
   assert(bird_hotkey_config(&cfg) && !cfg.n);
}

/* The menu's language, unless RetroArch has one of its own. */
static void check_language(void)
{
   static const struct { const char *file, *before, *after, *games; } tries[] = {
      {"es\n", NULL, NULL, "off\n"}, {"es\n", NULL, "3", "on\n"}, {"es\n", "4", "4", "off"},
      {"es      \n", NULL, "3", NULL}, {"        \n", NULL, NULL, NULL}, {"es\n", NULL, "3", NULL},
      {"pt", "0", "7", NULL}, {"fr\n", "", "2", NULL}, {"es\n", "4", "4", NULL},
      {"ja\n", NULL, NULL, NULL}, {"", NULL, NULL, NULL}, {"spanish\n", "0", "0", NULL}
   };
   char name[] = "/tmp/bird-language-XXXXXX";
   int fd = mkstemp(name);
   assert(fd >= 0 && !close(fd));
   strcpy(bird_test_language, name);
   snprintf(bird_test_game_language, sizeof(bird_test_game_language), "%s.games", name);
   for (size_t i = 0; i < sizeof(tries) / sizeof(*tries); i++) {
      config_file_t cfg = {0};
      FILE *f = fopen(name, "w");
      assert(f && fputs(tries[i].file, f) >= 0 && !fclose(f));
      if (tries[i].games) {
         f = fopen(bird_test_game_language, "w");
         assert(f && fputs(tries[i].games, f) >= 0 && !fclose(f));
      }
      if (tries[i].before)
         config_set_string(&cfg, "user_language", tries[i].before);
      assert(bird_language(&cfg));
      if (tries[i].after)
         EXPECT("user_language", tries[i].after);
      else
         assert(!cfg.n);
      if (tries[i].games)
         assert(!unlink(bird_test_game_language));
   }
   assert(!unlink(name));
}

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
   check_hotkeys();
   check_board();
   check_lock();
   check_language();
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
   config_set_string(&cfg, "video_threaded", "true");
   config_set_string(&cfg, "video_frame_delay_auto", "true");
   config_set_string(&cfg, "video_frame_delay", "12");
   config_set_string(&cfg, "video_swap_interval", "0");
   cfg.flags = 0;
   assert(accepted("system.autohotkeys=1\nglobal.analogue=1\ngb.integerscale=0\ngb.integerscale=1\n"
      "global.autosave=1\ngb.ratio=core\nglobal.smooth=0\nsystem.smooth=1\ngb.smooth=\ngb.smooth=0\n"
      "global.rewind=1\ngb.runahead=2\naudiolatency=64\ngb.audiolatency=80\n"
      "global.retroarch.menu_driver=ozone", "gb", "gambatte"));
   assert(bird_session_apply(&cfg) && !cfg.flags);
   EXPECT("video_scale_integer", "0");
   EXPECT("video_smooth", "1");
   EXPECT("user_override", "keep");
   EXPECT("video_threaded", "false");
   EXPECT("video_max_swapchain_images", "2");
   /* Another core's saved late reading does not follow into this one. */
   EXPECT("video_frame_delay_auto", "false");
   EXPECT("video_frame_delay", "0");
   EXPECT("video_swap_interval", "1");
   EXPECT("audio_latency", "80");
   EXPECT("audio_driver", "pipewire");
   EXPECT("audio_device", "");
   EXPECT("audio_out_rate", "48000");
   EXPECT("aspect_ratio_index", "22");
   EXPECT("video_filter", "");
   EXPECT("video_filter_dir", "/usr/share/retroarch/filters/64bit/video/");
   EXPECT("menu_driver", "rgui");
#if defined(BIRD_CONTRACT_HEADER) && BIRD_DEVICE_FB_WIDTH == 640
   EXPECT("rgui_aspect_ratio", "0");
#else
   EXPECT("rgui_aspect_ratio", "7");
#endif
   EXPECT("rgui_aspect_ratio_lock", "1");
   assert(bird_hotkey_config(&cfg) && bird_game.hotkeys);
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
   assert(bird_short_queue("genesis_plus_gx") && bird_short_queue("nestopia") &&
          bird_short_queue("beetle_pce_fast") && bird_short_queue("gearsystem"));
   assert(!bird_short_queue("picodrive") && !bird_short_queue("mgba") &&
          !bird_short_queue("pcsx_rearmed") && !bird_short_queue("genesis_plus_gx_wide"));
   assert(accepted("n64.runahead=1\nn64.rewind=1\nn64.analogue=1\n", "n64", "mupen64plus_next"));
   cfg = (config_file_t){0};
   config_set_string(&cfg, "video_max_swapchain_images", "2");
   assert(bird_session_apply(&cfg));
   EXPECT("video_threaded", "true");
   EXPECT("video_max_swapchain_images", "3");
   EXPECT("video_frame_delay_auto", "false");
   EXPECT("video_frame_delay", "0");
   EXPECT("video_swap_interval", "1");
   EXPECT("run_ahead_frames", "0");
   EXPECT("rewind_enable", "false");
   EXPECT("input_player1_analog_dpad_mode", "0");
   assert(!config_get_entry(&cfg, "input_enable_hotkey_btn"));
   EXPECT("audio_driver", "pipewire");
   /* A run that asked for no sound keeps none. */
   cfg = (config_file_t){0};
   config_set_string(&cfg, "audio_driver", "null");
   assert(bird_session_apply(&cfg));
   EXPECT("audio_driver", "null");
   assert(!config_get_entry(&cfg, "audio_out_rate"));
   assert(accepted("global.autosave=1", "pc", "dosbox_pure"));
   assert(bird_session_apply(&cfg));
   EXPECT("savestate_auto_save", "false");
   assert(accepted("global.smooth=0", "gba", "gpsp") && bird_session_apply(&cfg));
   EXPECT("video_filter_dir", "/usr/share/retroarch/filters/64bit/video/");
   cfg = (config_file_t){0};
   fail_write = true;
   assert(!bird_session_apply(&cfg));
   fail_write = false;
   /* Achievements: off unless the app is on, and then casual and quiet. */
   assert(accepted("global.smooth=0", "gb", "gambatte"));
   cfg = (config_file_t){0};
   config_set_string(&cfg, "cheevos_enable", "true");
   assert(bird_session_apply(&cfg));
   EXPECT("cheevos_enable", "false");
   assert(!config_get_entry(&cfg, "cheevos_token"));
   cheevos = true;
   config_set_string(&cfg, "cheevos_hardcore_mode_enable", "true");
   assert(bird_session_apply(&cfg));
   EXPECT("cheevos_enable", "true");
   EXPECT("cheevos_username", "Somebody");
   EXPECT("cheevos_token", "card");
   EXPECT("cheevos_hardcore_mode_enable", "false");
   EXPECT("cheevos_badges_enable", "false");
   assert(!config_get_entry(&cfg, "cheevos_visibility_unlock"));
   /* Settings > System > Notifications, off. */
   {
      FILE *f;
      strcpy(bird_test_notifications, "/tmp/bird-check-XXXXXX");
      int fd = mkstemp(bird_test_notifications);
      assert(fd >= 0 && (f = fdopen(fd, "w")) && fputs("off", f) >= 0 && !fclose(f));
      assert(bird_session_apply(&cfg));
      EXPECT("cheevos_visibility_summary", "2");
      EXPECT("cheevos_visibility_unlock", "false");
      EXPECT("cheevos_visibility_mastery", "false");
      EXPECT("cheevos_visibility_progress_tracker", "false");
      assert(!unlink(bird_test_notifications));
   }
   cheevos = false;
   /* Bluetooth has no helper to pause around a game. */
   assert(accepted("controllers.bluetooth.enabled=1", "gb", "gambatte"));
   const char *reject[] = {"", "broken", "gb[\"Test.gb\"].autosave=1", "gb.netplay=1",
      "system.loglevel=verbose", "gb.smooth=*?", "gb.shaderset=foo", "gb.videofilter=filter",
      "gb.renderer.colorization=SGB", "cpugovernor=ondemand", "cloud.backup=1",
      "gb.cores=2", "gb.runahead=5+1",
      "global.retroachievements=1", "ai_service_enabled=1", "gb.bezel=custom"};
   for (unsigned i = 0; i < sizeof(reject) / sizeof(*reject); ++i)
      assert(!accepted(reject[i], "gb", "gambatte"));
   {  /* Super Game Boy: written once, and never over the person's own choice. */
      char dir[] = "/tmp/bird-border.XXXXXX", path[96], text[128] = "";
      FILE *file;
      assert(mkdtemp(dir));
      snprintf(path, sizeof(path), "%s/config", dir);
      bird_border_options(path);
      snprintf(path, sizeof(path), "%s/config/mGBA/SGB.opt", dir);
      assert((file = fopen(path, "r+")) && fread(text, 1, sizeof(text) - 1, file) > 0);
      assert(!strcmp(text, "mgba_gb_model = \"Super Game Boy\"\nmgba_sgb_borders = \"ON\"\n"));
      rewind(file);
      assert(fputs("mgba_gb_model = \"Game Boy Color", file) >= 0 && !fclose(file));
      snprintf(path, sizeof(path), "%s/config", dir);
      bird_border_options(path);
      snprintf(path, sizeof(path), "%s/config/mGBA/SGB.opt", dir);
      assert((file = fopen(path, "r")) && fgets(text, sizeof(text), file) && !fclose(file));
      assert(!strncmp(text, "mgba_gb_model = \"Game Boy Color", 31) && !unlink(path));
      snprintf(path, sizeof(path), "%s/config/mGBA", dir);
      assert(!rmdir(path));
      snprintf(path, sizeof(path), "%s/config", dir);
      assert(!rmdir(path) && !rmdir(dir));
   }
   assert(!accepted("global.smooth=0", "mame", "mame2003_plus"));
   assert(!accepted("global.smooth=0", "atomiswave", "flycast2021"));
   return 0;
}
