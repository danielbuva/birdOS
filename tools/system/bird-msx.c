/* birdOS adapter for Marat Fayzullin's fMSX 6.0 and its libretro port.
 * See the pinned source LICENSE for use and distribution conditions. */
#include <sys/stat.h>
#include "libretro.h"
#include "EMULib/Sound.c"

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

/* The port exits the CPU at line 192 and normally sends the *previous*
 * picture at the next line zero. Keep its tape and field clock there.
 * At 100% refresh the buffer is ready for this call's own presentation
 * as soon as all visible lines have finished. No extra framebuffer. */
extern uint16_t JoyState;
extern uint8_t IRQPending;
static bool extended;
void __real_PutImage(void);
static uint16_t run_cpu(Z80 *);

void __wrap_PutImage(void)
{
   if (UPeriod != 100)
   {
      __real_PutImage();
      return;
   }
   ++frame_number;
   update_fps();
}

static inline uint16_t next_line(Z80 *cpu)
{
   uint16_t signal = LoopZ80(cpu);
   if (signal == INT_QUIT && ScanLine == 192 && ScanLines212 && started && UPeriod == 100)
   {
      /* Keep keyboard, sound and cheat work at 192. In tall modes
       * continue only to the first HBlank outside the picture. */
      extended = true;
      cpu->IRequest = IRQPending ? INT_IRQ : INT_NONE;
      return cpu->IRequest;
   }
   if (extended && ScanLine == 212 && (VDPStatus[2] & 0x20))
      return INT_QUIT;
   return signal;
}

uint16_t __wrap_RunZ80(Z80 *cpu)
{
   bool present = started && ScanLine >= 192 && UPeriod == 100;
   /* The port has polled the controller already. The old latch at the
    * end of the call remains authoritative for mouse and auto fire. */
   if (started && JOYTYPE(0) == JOY_STICK && JOYTYPE(1) == JOY_STICK &&
       !OPTION(MSX_AUTOFIREA | MSX_AUTOFIREB))
      JoyState = Joystick();
   extended = false;
   uint16_t pc = run_cpu(cpu);
   /* RunZ80 has charged this HBlank but INT_QUIT skips its IRQ check. */
   if (extended && cpu->IRequest != INT_NONE)
   {
      IntZ80(cpu, cpu->IRequest);
      pc = cpu->PC.W;
   }
   if (present)
   {
      set_image_buffer_size(ScrMode);
      video_cb(image_buffer, image_buffer_width, image_buffer_height,
               image_buffer_width * sizeof(*image_buffer));
   }
   return pc;
}

/* The AY chip registers alone do not describe the oscillator phases.
 * Use the unused tail of the port's fixed 5 MiB snapshot. The original
 * format and advertised capacity stay intact. Never copy mixer pointers. */
struct bird_phase {
   unsigned char tag[8];
   uint32_t noise, frame;
   uint16_t phase[AY8910_CHANNELS];
};

static const unsigned char version[8] = "birdPSG1";
_Static_assert(sizeof(struct bird_phase) == 28, "fMSX phase layout");

unsigned __real_SaveState(unsigned char *, unsigned);
unsigned __real_LoadState(unsigned char *, unsigned);

unsigned __wrap_SaveState(unsigned char *data, unsigned size)
{
   unsigned n = __real_SaveState(data, size);
   struct bird_phase extra;
   if (!n || n > size || size - n < sizeof(extra))
      return 0;
   memcpy(extra.tag, version, sizeof(version));
   extra.noise = NoiseGen;
   extra.frame = frame_number;
   for (unsigned i = 0; i < AY8910_CHANNELS; ++i)
      extra.phase[i] = WaveCH[FIRST_AY8910_CHANNEL + i].Count;
   memcpy(data + n, &extra, sizeof(extra));
   return n + sizeof(extra);
}

unsigned __wrap_LoadState(unsigned char *data, unsigned size)
{
   unsigned n = __real_LoadState(data, size);
   struct bird_phase extra = {.noise = 0x10000, .frame = frame_number};
   if (!n || n > size)
      return 0;
   if (size - n >= sizeof(extra) && !memcmp(data + n, version, sizeof(version)))
      memcpy(&extra, data + n, sizeof(extra));
   NoiseGen = extra.noise & 0x1ffff;
   frame_number = extra.frame;
   for (unsigned i = 0; i < AY8910_CHANNELS; ++i)
      WaveCH[FIRST_AY8910_CHANNEL + i].Count = extra.phase[i];
   return n;
}

/* Keep the hook inline. A link-time wrapper around LoopZ80 adds an
 * extra call and stack frame to each half of every scanline. */
#define LoopZ80 next_line
#define RunZ80 run_cpu
#include "Z80/Z80.c"
