/* GPL-2.0-or-later. Use the same machine, test CD and clock as the
 * headless check. Replace its empty video port with the core's own GLES
 * renderer. Run in a disposable directory with an original boot ROM. */
#define _GNU_SOURCE
#include <link.h>
#define main headless_main
#define YuiSwapBuffers headless_swap
#include "../../system/check-saturn.c"
#undef YuiSwapBuffers
#undef main
#include "vidogl.h"
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include <glsm/glsm.h>
#include "ygl.h"

enum { W = 320, H = 224 };
static EGLDisplay display;
static EGLSurface surface;
static EGLContext context;
static int drawing, swaps, flip_sample, chunks, until;
void saturn_begin(void);
void saturn_end(void);
static u32 pixels[H][W];
static FILE *video, *audio, *machine;

#define require(x) do { if (!(x)) { fprintf(stderr, "failed at %d: %s\n", __LINE__, #x); exit(1); } } while (0)
static uintptr_t framebuffer(void) { return 0; }

static bool environment(unsigned op, void *data)
{
   struct retro_hw_render_callback *hw = data;
   if (op != RETRO_ENVIRONMENT_SET_HW_RENDER) return false;
   hw->get_proc_address = eglGetProcAddress;
   hw->get_current_framebuffer = framebuffer;
   return true;
}

/* Record only the executable segment of libc. This lets the optional
 * library count separate bulk clears and copies from the GL driver. */
static int library(struct dl_phdr_info *info, size_t size, void *data)
{
   (void)size;
   const char *leaf = strrchr(info->dlpi_name, '/');
   if (strcmp(leaf ? leaf + 1 : info->dlpi_name, "libc.so.6")) return 0;
   for (unsigned i = 0; i < info->dlpi_phnum; ++i) {
      const ElfW(Phdr) *p = &info->dlpi_phdr[i];
      if (p->p_type == PT_LOAD && (p->p_flags & PF_X)) {
         uintptr_t start = info->dlpi_addr + p->p_vaddr;
         fprintf((FILE *)data, "%lx %lx\n", (unsigned long)start, (unsigned long)(start + p->p_memsz));
         return 1;
      }
   }
   return 0;
}

static void screen(void)
{
   EGLConfig cfg;
   EGLint n, attrs[] = {
      EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT,
      EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8,
      EGL_DEPTH_SIZE, 24, EGL_STENCIL_SIZE, 8, EGL_NONE
   };
   EGLint size[] = {EGL_WIDTH, W, EGL_HEIGHT, H, EGL_NONE};
   EGLint es[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
   display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
   require(eglInitialize(display, NULL, NULL) && eglBindAPI(EGL_OPENGL_ES_API));
   require(eglChooseConfig(display, attrs, &cfg, 1, &n) && n == 1);
   surface = eglCreatePbufferSurface(display, cfg, size);
   context = eglCreateContext(display, cfg, EGL_NO_CONTEXT, es);
   require(surface != EGL_NO_SURFACE && context != EGL_NO_CONTEXT);
   require(eglMakeCurrent(display, surface, surface, context));
   fprintf(stderr, "GLES %s\n", glGetString(GL_RENDERER));
   if (getenv("SATURN_LIBS")) {
      FILE *f = fopen("libc", "w");
      require(f && dl_iterate_phdr(library, f) && !fclose(f));
   }
   if (until) saturn_begin();
   glsm_ctx_params_t params = {.environ_cb = environment, .stencil = true};
   require(glsm_ctl(GLSM_CTL_STATE_CONTEXT_INIT, &params));
   require(glsm_ctl(GLSM_CTL_STATE_CONTEXT_RESET, NULL));
   require(glsm_ctl(GLSM_CTL_STATE_SETUP, NULL));
}

void YuiSwapBuffers(void)
{
   if (!drawing) return;  /* Load also swaps buffers. */
   ++swaps;
   if (until && !--until) saturn_end();
}

static void stereo(u32 *left, u32 *right, u32 n)
{
   /* Include chunk boundaries and both channels before the frontend clips. */
   require(n > 0 && n <= 4096);
   require(fwrite(&n, sizeof n, 1, audio) == 1);
   require(fwrite(left, sizeof *left, n, audio) == n);
   int change = flip_sample && ++chunks == 18;
   if (change) right[n / 2] ^= 1;
   require(fwrite(right, sizeof *right, n, audio) == n);
   if (change) right[n / 2] ^= 1;
}

extern int blocks(void);
__attribute__((noinline, noclone)) void saturn_ready(void) { __asm__ volatile("nop\nnop\nnop" ::: "memory"); }
__attribute__((noinline, noclone)) void saturn_begin(void) { __asm__ volatile("nop" ::: "memory"); }
__attribute__((noinline, noclone)) void saturn_end(void) { __asm__ volatile("nop\nnop" ::: "memory"); }

/* The step check polls the queue from its link wrapper. Count neither
 * this test call nor the locks it takes. Ordinary play has no wrapper. */
int __real_YaGetQueueSize(YabEventQueue *);
__attribute__((noinline, noclone)) void saturn_pause(void) { __asm__ volatile("nop" ::: "memory"); }
__attribute__((noinline, noclone)) void saturn_resume(void) { __asm__ volatile("nop" ::: "memory"); }
int __wrap_YaGetQueueSize(YabEventQueue *queue)
{
   saturn_pause();
   int n = __real_YaGetQueueSize(queue);
   saturn_resume();
   return n;
}

/* A player for the courses. Go after the lowest gold seed still
 * above the glider. The game reports the last key it took. */
static int steer(void)
{
   int target = 152, lowest = -16;
   u32 pos = T2ReadLong(HighWram, 0x1008);
   if (!T2ReadLong(HighWram, 0x1004)) return 0;
   int x = (pos >> 8) & 511, y = pos & 255;
   for (int i = 0; i < 24; ++i) {
      int sy = (int)T2ReadLong(LowWram, 0x10004 + 16 * i);
      if ((i & 3) != 3 && sy >= lowest && sy <= y + 8) {
         target = (int)T2ReadLong(LowWram, 0x10000 + 16 * i);
         lowest = sy;
      }
   }
   return (x < target - 2 ? 2 : x > target + 2 ? 1 : 0) |
          (lowest < y - 4 && y > 100 ? 4 : lowest > y + 4 && y < 200 ? 8 : 0);
}

/* Use the buffer entry points called by the libretro core. The file
 * moves the exact bytes between two test processes. For the second
 * reload in a running game, also exercise the core's file reader. */
static void serialize(const char *path)
{
   void *data = NULL;
   size_t size = 0;
   require(!YabSaveStateBuffer(&data, &size) && size && data);
   FILE *file = fopen(path, "wb");
   require(file && fwrite(data, size, 1, file) == 1 && !fclose(file));
   free(data);
}

static void restore(const char *path)
{
   FILE *file = fopen(path, "rb");
   require(file && !fseek(file, 0, SEEK_END));
   long size = ftell(file);
   require(size > 0 && !fseek(file, 0, SEEK_SET));
   void *data = malloc(size);
   require(data && fread(data, size, 1, file) == 1 && !fclose(file));
   require(!YabLoadStateBuffer(data, size));
   free(data);
}

/* view ROM step|batch|follow INPUT [save|load|back FRAME STATE]
 * The file holds one byte of buttons per frame. Negative tests change
 * an actual pixel, sample or RAM byte just before it is observed. */
int main(int argc, char **argv)
{
   require(argc == 4 || argc == 7);
   const char *fault = getenv("SATURN_FAULT");
   flip_sample = fault && !strcmp(fault, "sound");
   int save = argc == 7 && !strcmp(argv[4], "save");
   int load = argc == 7 && !strcmp(argv[4], "load");
   int back = argc == 7 && !strcmp(argv[4], "back");
   int at = argc == 7 ? atoi(argv[5]) : -1;
   step = !strcmp(argv[2], "step");
   batch = !strcmp(argv[2], "batch");
   require(batch || step || !strcmp(argv[2], "follow"));
   require(!save || step || batch);
   require(argc == 4 || save || load || back);
   FILE *pad = fopen(argv[3], "rb");
   require(pad && (video = fopen("pixels", "wb")) && (audio = fopen("samples", "wb")) &&
           (machine = fopen("machine", "wb")));
   FILE *tape = getenv("SATURN_RECORD") ? fopen("buttons", "wb") : NULL;
   require(tape || !getenv("SATURN_RECORD"));
   int cold = getenv("SATURN_UNTIL") != NULL;
   if (cold) {
      until = atoi(getenv("SATURN_UNTIL"));
      require(until > 0 && argc == 4);
   }
   screen();
   VIDCoreList[0] = &VIDOGL;
   SNDTest.UpdateAudio = stereo;
   yabauseinit_struct init = {0};
   init.vidcoretype = VIDCORE_OGL;
   init.resolution_mode = RES_ORIGINAL;
   init.sndcoretype = 9;
   init.cdcoretype = 9;
   init.percoretype = PERCORE_DUMMY;
   init.m68kcoretype = M68KCORE_MUSASHI;
   init.carttype = CART_NONE;
   init.sh2coretype = 3;
   init.biospath = argv[1];
   init.buppath = "backup";
   init.extend_backup = 1;
   init.regionid = 1;
   init.clocksync = 1;
   init.basetime = 1;
   init.use_new_scsp = 1;
   init.scsp_sync_count_per_frame = 1;
   init.scsp_main_mode = batch ? 2 : 0;
   init.videoformattype = VIDEOFORMATTYPE_NTSC;
   int boot = getenv("SATURN_BOOT") != NULL;
   if (boot) saturn_begin();
   require(!YabauseInit(&init) && yabsys.extend_backup);
   if (boot || cold) saturn_end();
   require(blocks());
   saturn_ready();
   if (cold) saturn_begin();
   require(glsm_ctl(GLSM_CTL_STATE_BIND, NULL));
   OSDChangeCore(OSDCORE_DUMMY);
   VIDCore->Resize(0, 0, W, H, 0, FULL);
   VIDCore->SetSettingValue(VDP_SETTING_RESOLUTION_MODE, RES_ORIGINAL);
   if (cold) saturn_end();
   if (load) restore(argv[6]);
   int first = getenv("SATURN_FIRST") ? atoi(getenv("SATURN_FIRST")) : 0;
   int frames = 0;
   for (int key; (key = fgetc(pad)) != EOF; ++frames) {
      if (back && frames == at) require(!YabLoadState(argv[6]));
      if (tape) {
         key = steer();
         require(fputc(key, tape) != EOF);
      }
      T2WriteWord(HighWram, 0x1000, key);
      swaps = 0;
      drawing = 1;
      if (cold) require(until);
      if (!boot && frames >= first) saturn_begin();
      int error = YabauseExec();
      if (batch) ScspLockThread();
      if (!boot && frames >= first && (!cold || until)) saturn_end();
      drawing = 0;
      require(!error && swaps == 1);
      int w, h;
      VIDCore->GetGlSize(&w, &h);
      require(w == W && h == H);
      glBindFramebuffer(GL_FRAMEBUFFER, 0);
      require(glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE);
      glReadPixels(0, 0, W, H, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
      require(glGetError() == GL_NO_ERROR);
      if (fault && frames == 18 && !strcmp(fault, "pixel")) pixels[H-2][W-3] ^= 1;
      require(fwrite(pixels, sizeof pixels, 1, video) == 1);
      u32 record[] = {crc32(work(), LowWram, 0x100000), batch || step ? chip() : 0, T2ReadLong(HighWram, 0x1004),
                      T2ReadLong(HighWram, 0x1008), T2ReadLong(HighWram, 0x1010)};
      if (fault && frames == 18 && !strcmp(fault, "machine")) record[3] ^= 1;
      if (batch) ScspUnLockThread();
      require(fwrite(record, sizeof record, 1, machine) == 1);
      if (save && frames == at) {
         if (fault && !strcmp(fault, "state")) LowWram[12345] ^= 1;
         clean();
         serialize(argv[6]);
         if (fault && !strcmp(fault, "state")) LowWram[12345] ^= 1;
      }
   }
   require(frames && !ferror(pad) && !until);
   YabauseDeInit();
   require(!flip_sample || chunks >= 18);
   require(!tape || !fclose(tape));
   require(!fclose(audio) && !fclose(video) && !fclose(machine) && !fclose(pad));
   glsm_ctl(GLSM_CTL_STATE_UNBIND, NULL);
   glsm_ctl(GLSM_CTL_STATE_CONTEXT_DESTROY, NULL);
   eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
   eglDestroySurface(display, surface);
   eglDestroyContext(display, context);
   eglTerminate(display);
   fprintf(stderr, "captured %d frames\n", frames);
}
