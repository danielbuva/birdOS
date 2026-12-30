// SPDX-License-Identifier: GPL-3.0-or-later
/* Compiled into the two birdOS frontends. Keep this in configuration.c so
 * the normal libretro config/override/core option readers remain authoritative.
 * The pinned JELOS/ROCKNIX setsettings.sh is the compatibility oracle. */
#include <errno.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>
#include "bird_defaults.h"
#include "bird-cheevos.h"
#ifdef BIRD_CONTRACT_HEADER
#include BIRD_CONTRACT_HEADER
#endif

#define BIRD_RA_CONFIG "/storage/.config/retroarch/retroarch.cfg"
#define BIRD_SYSTEM_CONFIG "/storage/.config/system/configs/system.cfg"
/* The menu is locked (docs/MENU.md, Locking the menu). Tests name their own. */
#ifndef BIRD_LOCK
#define BIRD_LOCK "/storage/bird-data/Bird/state/lock"
#endif
/* The menu's language, a code such as es, perhaps with spaces after it. English
 * has no file or no code. "off" in the second file: games keep their own. */
#ifndef BIRD_LANGUAGE
#define BIRD_LANGUAGE "/storage/bird-data/Bird/state/language"
#define BIRD_GAME_LANGUAGE "/storage/bird-data/Bird/state/game-language"
#define BIRD_NOTIFICATIONS "/storage/bird-data/Bird/state/notifications"
#endif

static const char *const bird_keys[] = {
   "system.autohotkeys", "system.loglevel", "cpugovernor",
   "retroarch.menu_driver", "showFPS", "retroachievements",
   "ai_service_enabled", "ai_target_lang", "ai_service_url",
   "ratio", "rotation", "smooth", "integerscale", "integerscaleoverscale",
   "shaderset", "videofilter", "rgascale", "bezel", "overlayset",
   "rewind", "incrementalsavestates", "maxincrementalsaves", "autosave",
   "netplay", "runahead", "secondinstance", "audiolatency", "analogue",
   "renderer.colorization"
};
#define BIRD_KEY_COUNT (sizeof(bird_keys) / sizeof(bird_keys[0]))

struct bird_session {
   const char *platform, *core, *saves, *states;
   char value[BIRD_KEY_COUNT][64];
   bool hotkeys;
};

static struct bird_session bird_game;
static bool bird_locked;

/* The game was started for a song kept from it (bird-song.h): it changes no
 * save, no setting and no achievement, and has no hotkeys. */
static bool bird_song_session(void)
{
   const char *song = getenv("BIRD_SONG");
   return song && *song;
}

static bool bird_off(const char *value)
{
   return !strcmp(value, "0") || !strcmp(value, "false") || !strcmp(value, "none");
}

static const char *bird_value(const struct bird_session *game, const char *key)
{
   size_t i;
   for (i = 0; i < BIRD_KEY_COUNT; i++)
      if (!strcmp(key, bird_keys[i]))
         return game->value[i];
   return "";
}

/* Match bird_lookup. A duplicate never replaces the first value, even
 * when that value was empty. Empty values fall through to the next scope. */
static bool bird_read_settings(FILE *file, struct bird_session *game)
{
   unsigned char seen[BIRD_KEY_COUNT] = {0};
   unsigned char best[BIRD_KEY_COUNT] = {0};
   size_t prefix = strlen(game->platform), i, n;
   char line[4096];
   bool any = false;
   while (fgets(line, sizeof(line), file))
   {
      const char *value, *tail;
      n = strlen(line);
      if (!n || (line[n-1] != '\n' && !feof(file)))
         return false;
      if (line[n-1] == '\n')
         line[--n] = '\0';
      if (!n || line[0] == '#')
         continue;
      n = strspn(line, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-");
      if (!n || line[n] != '=')
         return false;
      any = true;
      line[n] = '\0';
      value = line + n + 1;
      tail = strrchr(line, '.');
      tail = tail ? tail + 1 : line;
      if ((*value && (!strcmp(tail, "gpuperf") || !strcmp(tail, "cores") ||
                      !strcmp(tail, "threads") || !strcmp(tail, "display_mode") ||
                      !strcmp(tail, "forcepack") || !strcmp(line, "mangohud.enabled") ||
                      strstr(line, ".mangohud.enabled"))) ||
          (!strcmp(value, "1") && (!strcmp(line, "global.netplay") ||
                                   !strcmp(line, "cloud.backup"))))
         return false;
      for (i = 0; i < BIRD_KEY_COUNT; i++)
      {
         unsigned rank;
         const char *key = bird_keys[i];
         /* The first two records are global get_setting calls. */
         if (i >= 2 && n > prefix && line[prefix] == '.' &&
             !strncmp(line, game->platform, prefix) && !strcmp(line + prefix + 1, key))
            rank = 4;
         else if (!strncmp(line, "system.", 7) && !strcmp(line + 7, key))
            rank = 3;
         else if (!strcmp(line, key))
            rank = 2;
         else if (!strncmp(line, "global.", 7) && !strcmp(line + 7, key))
            rank = 1;
         else
            continue;
         if (seen[i] & (1u << rank))
            break;
         seen[i] |= 1u << rank;
         if (*value && best[i] < rank)
         {
            if (*value == '-' || strpbrk(value, " \t\r\v\f*?[\"\\") ||
                strlen(value) >= sizeof(game->value[i]))
               return false;
            strcpy(game->value[i], value);
            best[i] = rank;
         }
         break;
      }
   }
   return any && feof(file) && !ferror(file);
}

static bool bird_supported(const struct bird_session *game)
{
   const char *core = game->core;
   const char *ahead = bird_value(game, "runahead");
   const char *ai = bird_value(game, "ai_service_enabled");
   const char *filter = bird_value(game, "videofilter");
   const char *shader = bird_value(game, "shaderset");
   const char *bezel = bird_value(game, "bezel");
   const char *overlay = bird_value(game, "overlayset");
   /* Keep the provider for core option, remap, logging, networking,
    * delayed governor and file-dependent policy. */
   if (!strncmp(core, "freej2me", 8) || !strncmp(core, "easyrpg", 7) ||
       !strcmp(core, "atari800") || !strcmp(core, "mame2003_plus") ||
       !strcmp(core, "parallel_n64") || !strcmp(core, "kronos") ||
       !strcmp(core, "beetle_supafaust") || !strcmp(core, "flycast") ||
       !strcmp(core, "melondsds") || !strcmp(game->platform, "atomiswave") ||
       !strcmp(game->platform, "scummvm"))
      return false;
   if (!strcmp(core, "gambatte") && *bird_value(game, "renderer.colorization"))
      return false;
   return !*bird_value(game, "cpugovernor") &&
          strcmp(bird_value(game, "system.loglevel"), "verbose") &&
          strcmp(bird_value(game, "retroachievements"), "1") &&
          strcmp(bird_value(game, "netplay"), "1") &&
          (bird_off(ai) || (!*ai && !*bird_value(game, "ai_service_url") &&
                            !*bird_value(game, "ai_target_lang"))) &&
          (!*filter || bird_off(filter)) && (!*shader || bird_off(shader)) &&
          (!*bezel || !strcmp(bezel, "thebezelproject") ||
           (bird_off(bezel) && bird_off(overlay))) &&
          (!*ahead || (ahead[0] >= '0' && ahead[0] <= '9' && !ahead[1]));
}

/* Insert in the in-memory layer before RetroArch applies user overrides.
 * The session must not mark the base file as needing a rewrite. */
static bool bird_assign(config_file_t *conf, const char *key, const char *value)
{
   const struct config_entry_list *stored;
   uint8_t flags = conf->flags;
   conf->flags &= ~CONF_FILE_FLG_GUARANTEED_NO_DUPLICATES;
   config_set_string(conf, key, value);
   conf->flags = flags;
   stored = config_get_entry(conf, key);
   return stored && stored->value && !strcmp(stored->value, value);
}

/* The person's own shortcuts, written by apps/shortcuts: one line for each action,
 * "save r1". An action without a line has no button. No file, or one that isn't
 * exactly this, means the usual buttons. */
#define BIRD_SHORTCUTS "/storage/bird-data/Bird/state/shortcuts"
static const struct bird_word { const char *name; unsigned id; } bird_actions[] = {
   {"hold", RARCH_ENABLE_HOTKEY}, {"save", RARCH_SAVE_STATE_KEY},
   {"load", RARCH_LOAD_STATE_KEY}, {"menu", RARCH_MENU_TOGGLE},
   {"fps", RARCH_FPS_TOGGLE}, {"fast", RARCH_FAST_FORWARD_KEY},
   {"rewind", RARCH_REWIND}, {"fast-held", RARCH_FAST_FORWARD_HOLD_KEY},
   {"picture", RARCH_SCREENSHOT}, {"next-slot", RARCH_STATE_SLOT_PLUS},
   {"last-slot", RARCH_STATE_SLOT_MINUS}
};
#define BIRD_ACTIONS (sizeof(bird_actions) / sizeof(*bird_actions))
static const struct bird_word bird_pads[] = {
   {"select", RETRO_DEVICE_ID_JOYPAD_SELECT},
   {"l1", RETRO_DEVICE_ID_JOYPAD_L}, {"r1", RETRO_DEVICE_ID_JOYPAD_R},
   {"l2", RETRO_DEVICE_ID_JOYPAD_L2}, {"r2", RETRO_DEVICE_ID_JOYPAD_R2},
   {"l3", RETRO_DEVICE_ID_JOYPAD_L3}, {"r3", RETRO_DEVICE_ID_JOYPAD_R3},
   {"a", RETRO_DEVICE_ID_JOYPAD_A}, {"b", RETRO_DEVICE_ID_JOYPAD_B},
   {"x", RETRO_DEVICE_ID_JOYPAD_X}, {"y", RETRO_DEVICE_ID_JOYPAD_Y},
   {"up", RETRO_DEVICE_ID_JOYPAD_UP}, {"down", RETRO_DEVICE_ID_JOYPAD_DOWN},
   {"left", RETRO_DEVICE_ID_JOYPAD_LEFT}, {"right", RETRO_DEVICE_ID_JOYPAD_RIGHT}
};
#define BIRD_PADS (sizeof(bird_pads) / sizeof(*bird_pads))
/* 1 + the place in bird_pads for each action. The hold button is always set
 * when the file is in use. */
static unsigned char bird_shortcut[BIRD_ACTIONS];

static void bird_read_shortcuts(FILE *file)
{
   unsigned char set[BIRD_ACTIONS] = {0};
   unsigned used = 0;
   char action[16], pad[8], more;
   char line[32];
   memset(bird_shortcut, 0, sizeof(bird_shortcut));
   while (fgets(line, sizeof(line), file))
   {
      size_t a = 0, b = 0;
      if (sscanf(line, "%15s %7s %c", action, pad, &more) != 2)
         return;
      while (a < BIRD_ACTIONS && strcmp(action, bird_actions[a].name))
         a++;
      while (b < BIRD_PADS && strcmp(pad, bird_pads[b].name))
         b++;
      if (a == BIRD_ACTIONS || b == BIRD_PADS || set[a] || (used & (1u << b)))
         return;
      set[a] = b + 1;
      used |= 1u << b;
   }
   if (feof(file) && !ferror(file) && set[0])
      memcpy(bird_shortcut, set, sizeof(set));
}

/* Automatic buttons follow the actual controller assigned by RetroArch.
 * Mask only the global pad bindings before per-game overrides. Keyboard,
 * mouse, hold duration and explicit overrides keep their normal owners. */
static bool bird_hotkey_config(config_file_t *conf)
{
   size_t i;
   /* A locked handheld has no RetroArch menu: nothing in a game can change
    * a setting or delete a save. No button, key or combination opens it, and
    * the hold button's save, load and quit stay. */
   bird_locked = !access(BIRD_LOCK, F_OK) || errno != ENOENT || bird_song_session();
   if (bird_locked)
   {
      static const char *const menu[] = {
         "input_menu_toggle", "input_menu_toggle_btn",
         "input_menu_toggle_axis", "input_menu_toggle_mbtn"
      };
      for (i = 0; i < sizeof(menu) / sizeof(*menu); i++)
         if (!bird_assign(conf, menu[i], "nul"))
            return false;
      if (!bird_assign(conf, "input_menu_toggle_gamepad_combo", "0"))
         return false;
   }
   if (!bird_game.platform)
   {
      const struct config_entry_list *mode = config_get_entry(conf, "bird_auto_hotkeys");
      bird_game.hotkeys = mode && mode->value && !strcmp(mode->value, "true");
   }
   if (bird_game.hotkeys)
   {
      FILE *file = fopen(BIRD_SHORTCUTS, "re");
      if (file)
      {
         bird_read_shortcuts(file);
         fclose(file);
      }
      for (i = 0; i < sizeof(bird_buttons) / sizeof(*bird_buttons); i++)
      {
         const char *name = bird_buttons[i];
         if (config_get_entry(conf, name) && !bird_assign(conf, name, "nul"))
            return false;
      }
   }
   return true;
}

/* Automatic device bindings must not replace manual ones on config save. */
static bool bird_automatic_button(unsigned id)
{
   switch (id)
   {
      case RARCH_ENABLE_HOTKEY:
      case RARCH_SAVE_STATE_KEY:
      case RARCH_LOAD_STATE_KEY:
      case RARCH_QUIT_KEY:
      case RARCH_MENU_TOGGLE:
      case RARCH_FPS_TOGGLE:
      case RARCH_FAST_FORWARD_KEY:
      case RARCH_REWIND:
         return true;
      default:
      {
         size_t i;
         for (i = 0; i < BIRD_ACTIONS; i++)
            if (bird_shortcut[i] && bird_actions[i].id == id)
               return true;
         return false;
      }
   }
}

/* Assign scalar fields only. Autoconfiguration owns the label strings.
 * NO_BTN in the normal bindings means "fall back to the device", so the
 * device itself must drop conflicting or incomplete save/load mappings. */
static void bird_pad_button(struct retro_keybind *to, uint64_t key, uint32_t axis)
{
   if (to->joykey != key || to->joyaxis != axis)
   {
      free(to->joykey_label);
      free(to->joyaxis_label);
      to->joykey_label = to->joyaxis_label = NULL;
   }
   to->joykey = key;
   to->joyaxis = axis;
   to->valid = key != NO_BTN || axis != AXIS_NONE;
}

static void bird_pad_choices(struct retro_keybind *pad)
{
   uint64_t mod, right, left;
   bool buttons, axes;
   if (!bird_game.hotkeys)
      return;
   if (bird_shortcut[0])
   {
      size_t i;
      /* Without its hold button every action would fire on a plain press. */
      const struct retro_keybind *hold = pad + bird_pads[bird_shortcut[0] - 1].id;
      bool held = hold->joykey != NO_BTN || hold->joyaxis != AXIS_NONE;
      for (i = 0; i < BIRD_ACTIONS; i++)
      {
         const struct retro_keybind *from = bird_shortcut[i] && held
               ? pad + bird_pads[bird_shortcut[i] - 1].id : NULL;
         uint64_t key = from ? from->joykey : NO_BTN;
         /* The later actions are ours only when they were chosen. */
         if (bird_shortcut[i] || i < 7)
            bird_pad_button(pad + bird_actions[i].id, key,
                  from && key == NO_BTN ? from->joyaxis : AXIS_NONE);
      }
      /* Quit stays where every birdOS game has it. */
      bird_pad_button(pad + RARCH_QUIT_KEY,
            held ? pad[RETRO_DEVICE_ID_JOYPAD_START].joykey : NO_BTN, AXIS_NONE);
      return;
   }
   mod = pad[RARCH_ENABLE_HOTKEY].joykey;
   if (mod == NO_BTN)
      mod = pad[RETRO_DEVICE_ID_JOYPAD_SELECT].joykey;
   bird_pad_button(pad + RARCH_ENABLE_HOTKEY, mod, AXIS_NONE);

   right = pad[RETRO_DEVICE_ID_JOYPAD_R].joykey;
   left  = pad[RETRO_DEVICE_ID_JOYPAD_L].joykey;
   if (mod == NO_BTN || right == NO_BTN || left == NO_BTN ||
       right == left || right == mod || left == mod)
      right = left = NO_BTN;
   bird_pad_button(pad + RARCH_SAVE_STATE_KEY, right, AXIS_NONE);
   bird_pad_button(pad + RARCH_LOAD_STATE_KEY, left, AXIS_NONE);

#define BIRD_BUTTON(action, key) bird_pad_button(pad + action, \
      mod == NO_BTN ? NO_BTN : pad[RETRO_DEVICE_ID_JOYPAD_##key].joykey, AXIS_NONE)
   BIRD_BUTTON(RARCH_QUIT_KEY, START);
   /* With Menu as the hold button, Menu + X is the D-pad's (docs/DPAD_STICK.md).
    * RetroArch's menu is under ALL SETTINGS in ours. */
   if (mod == pad[RETRO_DEVICE_ID_JOYPAD_SELECT].joykey)
      BIRD_BUTTON(RARCH_MENU_TOGGLE, X);
   else
      bird_pad_button(pad + RARCH_MENU_TOGGLE, NO_BTN, AXIS_NONE);
   BIRD_BUTTON(RARCH_FPS_TOGGLE, Y);
#undef BIRD_BUTTON

   right = pad[RETRO_DEVICE_ID_JOYPAD_R2].joykey;
   left  = pad[RETRO_DEVICE_ID_JOYPAD_L2].joykey;
   buttons = mod != NO_BTN && right != NO_BTN && left != NO_BTN;
   axes = !buttons && mod != NO_BTN &&
         pad[RETRO_DEVICE_ID_JOYPAD_R2].joyaxis != AXIS_NONE &&
         pad[RETRO_DEVICE_ID_JOYPAD_L2].joyaxis != AXIS_NONE;
   bird_pad_button(pad + RARCH_FAST_FORWARD_KEY, buttons ? right : NO_BTN,
         axes ? pad[RETRO_DEVICE_ID_JOYPAD_R2].joyaxis : AXIS_NONE);
   bird_pad_button(pad + RARCH_REWIND, buttons ? left : NO_BTN,
         axes ? pad[RETRO_DEVICE_ID_JOYPAD_L2].joyaxis : AXIS_NONE);
}

static void bird_pad_hotkeys(struct retro_keybind *pad)
{
   bird_pad_choices(pad);
   if (bird_song_session())
   {
      size_t i;
      for (i = 0; i < BIRD_ACTIONS; i++)
         bird_pad_button(pad + bird_actions[i].id, NO_BTN, AXIS_NONE);
      bird_pad_button(pad + RARCH_QUIT_KEY, NO_BTN, AXIS_NONE);
   }
   /* Menu + Y is the guide then, and the speed has a row of its own (docs/GAME_MENU.md). */
   if (pad[RARCH_ENABLE_HOTKEY].joykey != pad[RETRO_DEVICE_ID_JOYPAD_SELECT].joykey)
      bird_pad_button(pad + RARCH_FPS_TOGGLE, NO_BTN, AXIS_NONE);
   /* The controller's own profile or a chosen shortcut names a menu button. */
   if (bird_locked)
      bird_pad_button(pad + RARCH_MENU_TOGGLE, NO_BTN, AXIS_NONE);
}

/* The handheld's own buttons are bound without a file (h700-pad.patch). */
void bird_pad_bound(unsigned port)
{
   if (port < MAX_USERS)
      bird_pad_hotkeys(input_autoconf_binds[port]);
}

/* The session owns these values only for the duration of the launch.
 * Do not persist a mounted path, a title's save directory or a cache
 * decision over a preference in the base file or an override. */
static const char *const bird_scoped[] = {
   "libretro_directory", "libretro_info_path", "core_info_cache_enable",
   "savestates_in_content_dir", "savestate_directory",
   "savefiles_in_content_dir", "savefile_directory",
   "sort_savefiles_enable", "sort_savefiles_by_content_enable",
   "sort_savestates_enable", "sort_savestates_by_content_enable"
};

static bool bird_provider_key(const char *name)
{
   size_t i;
   for (i = 0; i < sizeof(bird_scoped) / sizeof(*bird_scoped); i++)
      if (!strcmp(name, bird_scoped[i]))
         return true;
   return false;
}

/* Unlike a base config save, saving overrides builds a new file. Retain
 * explicit values even if these were the only keys in that file. */
static bool bird_keep_override(config_file_t *conf, config_file_t *old)
{
   size_t i;
   if (!old)
      return false;
   for (i = 0; i < sizeof(bird_scoped) / sizeof(*bird_scoped); i++)
   {
      const char *name = bird_scoped[i];
      const struct config_entry_list *entry = config_get_entry(old, name);
      if (entry)
      {
         if (!entry->value || !bird_assign(conf, name, entry->value))
            return false;
         conf->flags |= CONF_FILE_FLG_MODIFIED;
      }
   }
   return true;
}

/* Apply after append and override files, including on reloads. */
static bool bird_provider_settings(config_file_t *conf)
{
   const char *dir = getenv("BIRD_PROVIDER_DIR");
   const char *states, *saves;
   if (!dir)
      return true;
   states = getenv("BIRD_PROVIDER_STATES");
   saves = getenv("BIRD_PROVIDER_SAVES");
   return *dir && states && *states && saves && *saves &&
          bird_assign(conf, "libretro_directory", dir) &&
          bird_assign(conf, "libretro_info_path", dir) &&
          bird_assign(conf, "core_info_cache_enable", "false") &&
          bird_assign(conf, "savefiles_in_content_dir", "false") &&
          bird_assign(conf, "savefile_directory", saves) &&
          /* The managed path is already bound to one provider/title. */
          bird_assign(conf, "sort_savefiles_enable", "false") &&
          bird_assign(conf, "sort_savefiles_by_content_enable", "false") &&
          bird_assign(conf, "sort_savestates_enable", "false") &&
          bird_assign(conf, "sort_savestates_by_content_enable", "false") &&
          bird_assign(conf, "savestates_in_content_dir", "false") &&
          bird_assign(conf, "savestate_directory", states);
}

/* Cores that kept every frame on a device while waiting for each page flip
 * (docs/GAMING_STACK.md). N64 lost 21% of its frames that way, so a core
 * needs its own measurement before it is listed. */
static bool bird_short_queue(const char *core)
{
   static const char *const passed[] = {
      "gambatte", "snes9x", "genesis_plus_gx", "nestopia", "beetle_pce_fast", "gearsystem"
   };
   unsigned i;
   for (i = 0; i < sizeof(passed) / sizeof(*passed); i++)
      if (!strcmp(core, passed[i]))
         return true;
   return false;
}

/* The first word of a small file. False: none. */
static bool bird_state_word(const char *path, char word[8])
{
   FILE *file = fopen(path, "re");
   word[0] = 0;
   if (!file)
      return false;
   if (!fgets(word, 8, file))
      word[0] = 0;
   fclose(file);
   word[strcspn(word, " \r\n")] = 0;
   return word[0] != 0;
}

/* RetroArch's messages and menu follow the menu's language, and so do cores
 * that ask for it (flycast-language.patch). A language saved in RetroArch
 * itself stays. Only those its text menu has letters for without another font. */
static bool bird_language(config_file_t *conf)
{
   static const struct bird_word languages[] = {
      {"es", RETRO_LANGUAGE_SPANISH}, {"pt", RETRO_LANGUAGE_PORTUGUESE_BRAZIL},
      {"fr", RETRO_LANGUAGE_FRENCH}, {"de", RETRO_LANGUAGE_GERMAN},
      {"it", RETRO_LANGUAGE_ITALIAN}
   };
   const struct config_entry_list *own;
   char code[8], off[8], number[12];
   size_t i;
   if (!bird_state_word(BIRD_LANGUAGE, code) ||
         (bird_state_word(BIRD_GAME_LANGUAGE, off) && !strcmp(off, "off")))
      return true;
   own = config_get_entry(conf, "user_language");
   if (own && own->value && *own->value && strcmp(own->value, "0"))
      return true;
   for (i = 0; i < sizeof(languages) / sizeof(*languages); i++)
      if (!strcmp(code, languages[i].name))
      {
         snprintf(number, sizeof(number), "%u", languages[i].id);
         return bird_assign(conf, "user_language", number);
      }
   return true;
}

/* The generated arrays preserve the pinned script's substring matches,
 * including short platform names. Keep config priority and the first
 * duplicate exactly as in the direct wrapper. */
static bool bird_session_apply(config_file_t *conf)
{
   const struct bird_session *g = &bird_game;
   const struct config_entry_list *sound;
   const char *ratio, *filter, *ahead, *autosave;
   bool auto_state, rewind, run_ahead, short_queue, song = bird_song_session();
   char index[12];
   unsigned i;
   if (!g->platform)
      return true;
#define BIRD_PUT(key, v) do { if (!bird_assign(conf, key, v)) return false; } while (0)
#define BIRD_VALUE(name) bird_value(g, name)
   for (i = 0; i < sizeof(bird_paths) / sizeof(*bird_paths); i++)
      BIRD_PUT(bird_paths[i][0], bird_paths[i][1]);

   BIRD_PUT("menu_driver", "rgui");
#if defined(BIRD_CONTRACT_HEADER) && BIRD_DEVICE_FB_WIDTH == 640
   /* RGUI's 4:3 setting gives 320 by 240, doubled on the panel. */
   BIRD_PUT("rgui_aspect_ratio", "0");
#else
   /* RetroArch's menu takes the game's shape unless it is locked to the
    * screen's: 3:2 (7), fitted (1), fills the panel at exactly twice its own
    * size in every game. It gives the game its shape back when it closes. */
   BIRD_PUT("rgui_aspect_ratio", "7");
#endif
   BIRD_PUT("rgui_aspect_ratio_lock", "1");
   if (!bird_language(conf))
      return false;
   if (!strcmp(BIRD_VALUE("retroarch.menu_driver"), "rgui"))
      BIRD_PUT("menu_linear_filter", "true");
   BIRD_PUT("fps_show", BIRD_VALUE("showFPS"));
   /* The achievements app, when it is on. No game waits for it, and nothing
    * of it uses the network (docs/ACHIEVEMENTS.md). */
   if (!song && bird_cheevos_on())
   {
      BIRD_PUT("cheevos_enable", "true");
      BIRD_PUT("cheevos_username", bird_cheevos_user());
      BIRD_PUT("cheevos_token", BC_TOKEN);
      BIRD_PUT("cheevos_hardcore_mode_enable", "false");
      BIRD_PUT("cheevos_test_unofficial", "false");
      BIRD_PUT("cheevos_start_active", "false");
      BIRD_PUT("cheevos_badges_enable", "false");
      BIRD_PUT("cheevos_verbose_enable", "false");
      BIRD_PUT("cheevos_auto_screenshot", "false");
      BIRD_PUT("cheevos_unlock_sound_enable", "false");
      BIRD_PUT("cheevos_challenge_indicators", "false");
      BIRD_PUT("cheevos_richpresence_enable", "false");
      BIRD_PUT("cheevos_visibility_summary", "1"); /* games that have some */
      BIRD_PUT("cheevos_visibility_account", "false");
      BIRD_PUT("cheevos_visibility_lboard_start", "false");
      BIRD_PUT("cheevos_visibility_lboard_submit", "false");
      BIRD_PUT("cheevos_visibility_lboard_cancel", "false");
      BIRD_PUT("cheevos_visibility_lboard_trackers", "false");
      /* Settings > System > Notifications, off: no pop-ups. An unlock is
       * still counted, and the achievements app lists it. */
      {
         char word[8];
         if (bird_state_word(BIRD_NOTIFICATIONS, word) && !strcmp(word, "off"))
         {
            BIRD_PUT("cheevos_visibility_summary", "2");
            BIRD_PUT("cheevos_visibility_unlock", "false");
            BIRD_PUT("cheevos_visibility_mastery", "false");
            BIRD_PUT("cheevos_visibility_progress_tracker", "false");
         }
      }
   }
   else
      BIRD_PUT("cheevos_enable", "false");
   if (bird_off(BIRD_VALUE("ai_service_enabled")))
      BIRD_PUT("ai_service_enable", "false");
   else
   {
      BIRD_PUT("ai_service_enable", "true");
      BIRD_PUT("ai_service_url", "&mode=Fast&output=png&target_lang=");
   }
   ratio = BIRD_VALUE("ratio");
   if (bird_off(ratio))
      ratio = "core";
   for (i = 0; i < sizeof(bird_ratios) / sizeof(*bird_ratios); i++)
      if (!strcmp(ratio, bird_ratios[i]))
      {
         snprintf(index, sizeof(index), "%u", i);
         BIRD_PUT("aspect_ratio_index", index);
         break;
      }
   BIRD_PUT("video_rotation", BIRD_VALUE("rotation"));
   BIRD_PUT("video_smooth", BIRD_VALUE("smooth"));
   BIRD_PUT("video_scale_integer", BIRD_VALUE("integerscale"));
   BIRD_PUT("video_scale_integer_overscale", BIRD_VALUE("integerscaleoverscale"));
   if (bird_off(BIRD_VALUE("shaderset")))
      BIRD_PUT("video_shader_enable", "false");
   else
   {
      BIRD_PUT("video_shader_enable", "true");
      BIRD_PUT("video_shader", "");
   }
   /* Set both choices. A config saved by hand in one core must not change
    * the queue of another. Core and game overrides still apply after this. */
   short_queue = bird_short_queue(g->core);
   BIRD_PUT("video_threaded", short_queue ? "false" : "true");
   BIRD_PUT("video_max_swapchain_images", short_queue ? "2" : "3");
   /* Late reading and the doubled screen rate wait for their trial on a unit
    * (docs/FRAME_LATENCY.md). Written for the same reason as the queue: a
    * core's own override turns them on for that core and no other. */
   BIRD_PUT("video_frame_delay_auto", "false");
   BIRD_PUT("video_frame_delay", "0");
   BIRD_PUT("video_swap_interval", "1");
   filter = BIRD_VALUE("videofilter");
   BIRD_PUT("video_filter", "");
   BIRD_PUT("video_ctx_scaling", BIRD_VALUE("rgascale"));
   if (!*filter)
   {
      BIRD_PUT("video_filter_dir", "/usr/share/retroarch/filters/64bit/video/");
      BIRD_PUT("audio_filter_dir", "/usr/share/retroarch/filters/64bit/audio");
   }
   if (bird_off(BIRD_VALUE("bezel")))
   {
      BIRD_PUT("input_overlay_enable", "false");
      BIRD_PUT("input_overlay", "");
   }
   rewind = !song && !strcmp(BIRD_VALUE("rewind"), "1") && !strstr(bird_no_rewind, g->platform);
   BIRD_PUT("rewind_enable", rewind ? "true" : "false");
   BIRD_PUT("savestate_auto_index", bird_off(BIRD_VALUE("incrementalsavestates")) ? "false" : "true");
   BIRD_PUT("savestate_max_keep", BIRD_VALUE("maxincrementalsaves"));
   autosave = BIRD_VALUE("autosave");
   auto_state = !song && autosave[0] >= '1' && autosave[0] <= '3' && !autosave[1] &&
                strcmp(g->core, "dosbox_pure");
   BIRD_PUT("savestate_auto_load", auto_state ? "true" : "false");
   BIRD_PUT("savestate_auto_save", auto_state ? "true" : "false");
   BIRD_PUT("netplay", "false");
   ahead = BIRD_VALUE("runahead");
   run_ahead = !song && *ahead && *ahead != '0' && !strstr(bird_no_runahead, g->platform);
   BIRD_PUT("run_ahead_enabled", run_ahead ? "true" : "false");
   BIRD_PUT("run_ahead_frames", run_ahead ? ahead : "0");
   if (run_ahead)
      BIRD_PUT("run_ahead_secondary_instance", BIRD_VALUE("secondinstance"));
   /* One sound path (docs/AUDIO_SESSION.md): a native PipeWire stream at
    * the graph's 48 kHz, in place of the seed's alsathread worker into the
    * ALSA plugin at 44.1 kHz, which PipeWire then resampled again. The core's
    * rate is converted once, by RetroArch. The session links it to the
    * default output and moves it with the route. A run that asked for no
    * sound (the checks' null drivers) keeps none. */
   sound = config_get_entry(conf, "audio_driver");
   if (!sound || !sound->value || strcmp(sound->value, "null"))
   {
      BIRD_PUT("audio_driver", "pipewire");
      BIRD_PUT("audio_device", "");
      BIRD_PUT("audio_out_rate", "48000");
   }
   BIRD_PUT("audio_latency", BIRD_VALUE("audiolatency"));
   BIRD_PUT("input_player1_analog_dpad_mode",
            strstr(bird_no_analog, g->platform) ? "0" : BIRD_VALUE("analogue"));
   BIRD_PUT("savefiles_in_content_dir", "false");
   BIRD_PUT("savestates_in_content_dir", "false");
   BIRD_PUT("savefile_directory", g->saves);
   BIRD_PUT("savestate_directory", g->states);
#undef BIRD_VALUE
#undef BIRD_PUT
   return true;
}

#include <fcntl.h>

static bool bird_settings_ready(struct bird_session *g)
{
   bool accepted;
   FILE *file = fopen(BIRD_SYSTEM_CONFIG, "r");
   if (!file)
      return false;
   accepted = bird_read_settings(file, g);
   fclose(file);
   if (!accepted || !bird_supported(g))
      return false;
   g->hotkeys = !strcmp(bird_value(g, "system.autohotkeys"), "1");
   return true;
}

/* A game in ROMS/SGB runs in mGBA as a Super Game Boy with its border. RetroArch
 * reads and saves core options by the game's folder (validate_folder_options),
 * so the GBA games in the same core keep theirs and the person's choices for
 * these stay. Only the first such game writes the file. Without it mGBA still
 * draws the border of games that aren't also for the Game Boy Color. */
static void bird_border_options(const char *config)
{
   char path[256], part[264];
   struct stat st;
   FILE *file;
   bool ok;
   if (snprintf(path, sizeof(path), "%s/mGBA/SGB.opt", config) >= (int)sizeof(path) ||
       (!stat(path, &st) && st.st_size))
      return;
   snprintf(part, sizeof(part), "%s/mGBA", config);
   mkdir(config, 0755);
   mkdir(part, 0755);
   snprintf(part, sizeof(part), "%s.new", path);
   if (!(file = fopen(part, "we")))
      return;
   ok = fputs("mgba_gb_model = \"Super Game Boy\"\nmgba_sgb_borders = \"ON\"\n", file) >= 0;
   if (fclose(file) || !ok || rename(part, path))
      unlink(part);
}

/* The ordinary run-content entry still owns profiles, user state, cgroup
 * admission, cancellation, ABI selection and the handoff back to the menu.
 * Re-enter only the compatibility branch, before opening a core or display.
 * No runtime error after that point can cause another launch. */
int bird_prepare_session(char **args)
{
   static char core_path[256];
   struct bird_session *g = &bird_game;
   const char *config = BIRD_RA_CONFIG;
   const char *dir = getenv("BIRD_PROVIDER_DIR");
   const char *provider = getenv("BIRD_PROVIDER_CORE");
   int fd;
   g->platform = args[2];
   g->core = args[3];
   g->saves = args[5];
   g->states = args[6];
   if (dir && (!*dir || !provider || strcmp(provider, g->core) ||
         !getenv("BIRD_PROVIDER_SAVES") || strcmp(getenv("BIRD_PROVIDER_SAVES"), g->saves) ||
         !getenv("BIRD_PROVIDER_STATES") || strcmp(getenv("BIRD_PROVIDER_STATES"), g->states)))
      return -1;
   if (!*g->platform || strspn(g->platform, "abcdefghijklmnopqrstuvwxyz0123456789_-") != strlen(g->platform) ||
       !*g->core || strspn(g->core, "abcdefghijklmnopqrstuvwxyz0123456789_") != strlen(g->core) ||
       strlen(g->core) > 128)
      goto compatibility;
   if (!strcmp(g->platform, "sgb"))
      bird_border_options("/storage/.config/retroarch/config");
   if (!bird_settings_ready(g))
      goto compatibility;
   fd = snprintf(core_path, sizeof(core_path), "%s/%s_libretro.so",
         dir ? dir : "/tmp/cores", g->core);
   if (fd < 0 || (size_t)fd >= sizeof(core_path))
      return -1;
   fd = open("/sys/devices/system/cpu/cpufreq/policy0/scaling_governor", O_WRONLY | O_CLOEXEC);
   if (fd < 0)
      goto compatibility;
   if (write(fd, "performance\n", 12) != 12)
   {
      close(fd);
      goto compatibility;
   }
   close(fd);
   puts("Bird RetroArch settings=direct");
   fflush(stdout);
   fd = open("/var/log/exec.log", O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC, 0644);
   if (fd < 0 || dup2(fd, STDOUT_FILENO) < 0 || dup2(fd, STDERR_FILENO) < 0)
      return -1;
   if (fd > STDERR_FILENO)
      close(fd);
   args[1] = (char *)"-L";
   args[2] = core_path;
   args[3] = (char *)"--config";
   args[5] = args[4];
   args[4] = (char *)config;
   args[6] = NULL;
   if (!bird_song_session())
      return 6;
   args[6] = (char *)"-Mnoload-nosave";
   args[7] = NULL;   /* as it was: the owner ends its list there */
   return 7;

compatibility:
   if (bird_song_session())
      return -1;     /* the script would start the game with its saves */
   execl("/bin/bash", "/bin/bash", "/flash/bird/run-content.sh", "--retroarch",
         args[2], args[3], args[4], (char *)NULL);
   return -1;
}
