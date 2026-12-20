/* birdOS adapter for Marat Fayzullin's fMSX 6.0 and its libretro port.
 * See the pinned source LICENSE for use and distribution conditions. */
#include <sys/stat.h>
#include "libretro.h"

#define retro_load_game msx_load
#include "libretro.c"
#undef retro_load_game

static bool attempted, started;
extern uint8_t *ROMData[MAXSLOTS];

static bool complete_file(const char *name, size_t size)
{
   struct stat st;
   return stat(name, &st) == 0 && S_ISREG(st.st_mode) && st.st_size >= (off_t)size;
}

static bool firmware(const char *file, size_t size)
{
   char path[PATH_MAX];
   int n = snprintf(path, sizeof(path), "%s/%s", ProgDir ? ProgDir : ".", file);
   return n > 0 && n < (int)sizeof(path) && complete_file(path, size);
}

/* The port chooses a model from its options. Check only that model,
 * before a short ROM can be mistaken for a successful read. */
int __real_StartMSX(int, int, int);
int __wrap_StartMSX(int mode, int ram, int vram)
{
   static const char *const bios[] = {"MSX.ROM", "MSX2.ROM", "MSX2P.ROM"};
   static const char *const ext[] = {NULL, "MSX2EXT.ROM", "MSX2PEXT.ROM"};
   unsigned model = mode & MSX_MODEL;
   if (!image_buffer || model > MSX_MSX2P ||
       !firmware(bios[model], 32768) || (ext[model] && !firmware(ext[model], 16384)))
      return 0;
   attempted = true;
   started = __real_StartMSX(mode, ram, vram) != 0;
   return started;
}

bool retro_load_game(const struct retro_game_info *game)
{
   if (game)
   {
      if (!game->path || strlen(game->path) >= PATH_MAX)
         return false;
      const char *ext = strrchr(game->path, '.');
      if (ext && (!strcasecmp(ext, ".rom") || !strcasecmp(ext, ".mx1") ||
                  !strcasecmp(ext, ".mx2")) && !complete_file(game->path, 8192))
         return false;
   }
   attempted = started = false;
   frame_number = 0;
   require_disk_rom = false;
   ROMName[0] = DSKName[0] = CasName = NULL;
   DSKName_buffer[0] = 0;
   if (!msx_load(game) || !attempted)
   {
      /* The disk playlist may already have inserted an image. No
       * machine exists yet, so don't invoke its save-on-exit path. */
      if (num_disk_images)
         ChangeDisk(0, NULL);
      num_disk_images = 0;
      free(image_buffer);
      image_buffer = NULL;
      cleanup_sram();
      return false;
   }
   if (started && (!ROMName[0] || ROMData[0]))
      return true;
   retro_unload_game();
   return false;
}
