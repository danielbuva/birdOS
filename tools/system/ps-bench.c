/* Runs a PlayStation libretro core headless on one program and reports what it
 * drew, played and cost. How to use it: docs/GAMING_STACK.md, "PCSX-ReARMed
 * version". On a unit it times frames. Under qemu it also marks the measured
 * part for ps-count-plugin.c with system call 7777, which Linux refuses. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/syscall.h>
#include <libretro.h>

static const char *dir = ".", *opt[64][2];
static const struct retro_core_option_v2_definition *defs;
static int nopt, frame, quiet = 1, dupes, fmt, pw, ph;
static FILE *hashes, *pcm;
static const char *dump_dir; static int dump_every;
static uint64_t vh = 14695981039346656037u, vall = 14695981039346656037u, ah = 14695981039346656037u;
static size_t samples; static unsigned nonzero;
static struct { int from, to, button; } keys[64]; static int nkeys;

static uint64_t fnv(uint64_t h, const void *p, size_t n) {
  const uint8_t *b = p; while (n--) h = (h ^ *b++) * 1099511628211u; return h;
}
static void logger(enum retro_log_level l, const char *f, ...) {
  if (quiet && l < RETRO_LOG_ERROR) return;
  va_list a; va_start(a, f); vfprintf(stderr, f, a); va_end(a);
}
static bool env(unsigned cmd, void *data) {
  switch (cmd) {
  case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY: case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    *(const char **)data = dir; return true;
  case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: fmt = *(int *)data; return true;
  case RETRO_ENVIRONMENT_GET_CAN_DUPE: *(bool *)data = true; return true;
  case RETRO_ENVIRONMENT_GET_LOG_INTERFACE: ((struct retro_log_callback *)data)->log = logger; return true;
  case RETRO_ENVIRONMENT_GET_VARIABLE: {
    struct retro_variable *v = data; v->value = NULL;
    for (int i = 0; i < nopt; i++) if (!strcmp(opt[i][0], v->key)) v->value = opt[i][1];
    for (const struct retro_core_option_v2_definition *d = defs; !v->value && d && d->key; d++)
      if (!strcmp(d->key, v->key)) v->value = d->default_value ? d->default_value : d->values[0].value;
    return v->value != NULL; }
  case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION: *(unsigned *)data = 2; return true;
  case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2: defs = ((struct retro_core_options_v2 *)data)->definitions; return true;
  case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2_INTL: defs = ((struct retro_core_options_v2_intl *)data)->us->definitions; return true;
  case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE: *(bool *)data = false; return true;
  default: return false;
  }
}
static void video(const void *p, unsigned w, unsigned h, size_t pitch) {
  if (!p) { dupes++; return; }
  size_t bpp = fmt == RETRO_PIXEL_FORMAT_XRGB8888 ? 4 : 2;
  vh = 14695981039346656037u; pw = w; ph = h;
  for (unsigned y = 0; y < h; y++) vh = fnv(vh, (const char *)p + y * pitch, w * bpp);
  if (dump_dir && dump_every && frame % dump_every == 0) {
    char n[512]; snprintf(n, sizeof n, "%s/%05d.ppm", dump_dir, frame);
    FILE *f = fopen(n, "wb"); if (!f) return;
    fprintf(f, "P6 %u %u 255\n", w, h);
    for (unsigned y = 0; y < h; y++) for (unsigned x = 0; x < w; x++) {
      uint8_t c[3]; const uint8_t *q = (const uint8_t *)p + y * pitch + x * bpp;
      if (bpp == 4) c[0] = q[2], c[1] = q[1], c[2] = q[0];
      else { unsigned v = q[0] | q[1] << 8; c[0] = (v >> 11) << 3; c[1] = ((v >> 5) & 63) << 2; c[2] = (v & 31) << 3; }
      fwrite(c, 1, 3, f);
    }
    fclose(f);
  }
}
static size_t batch(const int16_t *d, size_t n) {
  ah = fnv(ah, d, n * 4); samples += n;
  for (size_t i = 0; i < n * 2; i++) nonzero += d[i] != 0;
  if (pcm) fwrite(d, 4, n, pcm);
  return n;
}
static void sample(int16_t l, int16_t r) { int16_t s[2] = {l, r}; batch(s, 1); }
static void poll_(void) {}
static int16_t input(unsigned port, unsigned dev, unsigned idx, unsigned id) {
  int m = 0; (void)idx;
  if (port || dev != RETRO_DEVICE_JOYPAD) return 0;
  for (int i = 0; i < nkeys; i++) if (frame >= keys[i].from && frame < keys[i].to) m |= 1 << keys[i].button;
  return id == RETRO_DEVICE_ID_JOYPAD_MASK ? m : (m >> id) & 1;
}
static double now(void) { struct timespec t; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t); return t.tv_sec * 1e3 + t.tv_nsec * 1e-6; }
static void *slurp(const char *n, size_t *z) {
  FILE *f = fopen(n, "rb"); if (!f) return NULL;
  fseek(f, 0, SEEK_END); *z = ftell(f); rewind(f); void *p = malloc(*z + 1);
  if (fread(p, 1, *z, f) != *z) exit(1);
  fclose(f); return p;
}
static void spit(const char *n, const void *p, size_t z) { FILE *f = fopen(n, "wb"); if (!f || fwrite(p, 1, z, f) != z) { perror(n); exit(1); } fclose(f); }
static __typeof__(retro_set_environment) *c_set_environment;
static __typeof__(retro_set_video_refresh) *c_set_video_refresh;
static __typeof__(retro_set_audio_sample) *c_set_audio_sample;
static __typeof__(retro_set_audio_sample_batch) *c_set_audio_sample_batch;
static __typeof__(retro_set_input_poll) *c_set_input_poll;
static __typeof__(retro_set_input_state) *c_set_input_state;
static __typeof__(retro_init) *c_init;
static __typeof__(retro_load_game) *c_load_game;
static __typeof__(retro_run) *c_run;
static __typeof__(retro_serialize_size) *c_serialize_size;
static __typeof__(retro_serialize) *c_serialize;
static __typeof__(retro_unserialize) *c_unserialize;
static __typeof__(retro_get_memory_data) *c_get_memory_data;
static __typeof__(retro_get_memory_size) *c_get_memory_size;
static __typeof__(retro_unload_game) *c_unload_game;
static __typeof__(retro_deinit) *c_deinit;
static __typeof__(retro_get_system_av_info) *c_get_system_av_info;

int main(int argc, char **argv) {
  int frames = 600, warm = 0, save_at = -1, check = 0, c; const char *save = NULL, *load = NULL, *ram = NULL, *card = NULL, *maps = NULL;
  while ((c = getopt(argc, argv, "n:w:o:d:H:P:p:e:s:l:r:c:k:m:vX")) != -1) switch (c) {
    case 'n': frames = atoi(optarg); break;           /* frames to run */
    case 'w': warm = atoi(optarg); break;             /* frames before measuring */
    case 'o': { char *q = strchr(optarg, '='); *q = 0; opt[nopt][0] = optarg; opt[nopt++][1] = q + 1; } break;
    case 'd': dir = optarg; break;                    /* BIOS and save folder */
    case 'H': hashes = fopen(optarg, "w"); break;     /* one line per frame */
    case 'P': pcm = fopen(optarg, "wb"); break;
    case 'p': dump_dir = optarg; break; case 'e': dump_every = atoi(optarg); break;
    case 's': { char *q = strchr(optarg, ':'); save_at = atoi(optarg); save = q + 1; } break; /* frame:file */
    case 'l': load = optarg; break;                   /* state to start from */
    case 'r': ram = optarg; break;                    /* write main RAM at the end */
    case 'c': card = optarg; break;                   /* memory card 1, read and written */
    case 'k': sscanf(optarg, "%d-%d:%d", &keys[nkeys].from, &keys[nkeys].to, &keys[nkeys].button); nkeys++; break;
    case 'm': maps = optarg; break;                   /* write the address map */
    case 'X': check = 1; break;                       /* save, load, save each frame */
    case 'v': quiet = 0; break; default: return 2; }
  if (argc - optind < 2) { fprintf(stderr, "usage: ps-bench [options] CORE.so PROGRAM\n"); return 2; }
  void *h = dlopen(argv[optind], RTLD_NOW | RTLD_LOCAL); if (!h) { fprintf(stderr, "%s\n", dlerror()); return 1; }
#define S(n) if (!(*(void **)&c_##n = dlsym(h, "retro_" #n))) { fprintf(stderr, "no retro_%s\n", #n); return 1; }
  S(set_environment) S(set_video_refresh) S(set_audio_sample) S(set_audio_sample_batch) S(set_input_poll) S(set_input_state)
  S(init) S(load_game) S(run) S(serialize_size) S(serialize) S(unserialize)
  S(get_memory_data) S(get_memory_size) S(unload_game) S(deinit) S(get_system_av_info)
  c_set_environment(env); c_init(); c_set_video_refresh(video); c_set_audio_sample(sample);
  c_set_audio_sample_batch(batch); c_set_input_poll(poll_); c_set_input_state(input);
  struct retro_game_info gi = { argv[optind + 1], NULL, 0, NULL };
  if (!c_load_game(&gi)) { fprintf(stderr, "load failed\n"); return 1; }
  size_t z; void *b;
  if (card && (b = slurp(card, &z))) { void *m = c_get_memory_data(RETRO_MEMORY_SAVE_RAM); if (m && z == c_get_memory_size(RETRO_MEMORY_SAVE_RAM)) memcpy(m, b, z); else fprintf(stderr, "card not taken\n"); }
  if (load) {
    if (!(b = slurp(load, &z))) return 1;
    c_run(); /* as RetroArch: a frame may pass before the state arrives */
    bool ok = c_unserialize(b, z); printf("load=%s ", ok ? "accepted" : "refused"); if (!ok) { puts(""); return 3; }
    samples = nonzero = dupes = 0; ah = 14695981039346656037u;
  }
  double *t = calloc(frames, sizeof *t), total = 0; int bad = 0;
  for (frame = 0; frame < frames; frame++) {
    if (frame == warm) {
      if (maps) {
        FILE *f = fopen("/proc/self/maps", "r"), *o = fopen(maps, "w"); int ch;
        while ((ch = fgetc(f)) != EOF) fputc(ch, o);
        fclose(f); fclose(o);
      }
      syscall(7777, 1);
    }
    size_t s0 = samples; double a = now(); c_run(); a = now() - a;
    if (frame >= warm) t[frame] = a, total += a;
    vall = fnv(vall, &vh, 8);
    if (hashes) fprintf(hashes, "%d %016lx %016lx %zu %dx%d\n", frame, vh, ah, samples - s0, pw, ph);
    if (frame == save_at) { z = c_serialize_size(); b = calloc(1, z); if (!c_serialize(b, z)) return 1; spit(save, b, z); free(b); }
    if (check) { z = c_serialize_size(); char *x = calloc(1, z), *y = calloc(1, z);
      if (!c_serialize(x, z) || !c_unserialize(x, z) || !c_serialize(y, z)) return 1;
      if (memcmp(x, y, z)) bad++;
      free(x); free(y); }
  }
  syscall(7777, 2);
  struct retro_system_av_info av; c_get_system_av_info(&av);
  printf("frames=%d size=%dx%d fps=%.3f video=%016lx last=%016lx audio=%016lx samples=%zu nonzero=%u dupes=%d ms=%.3f state=%zu", frames, pw, ph, av.timing.fps, vall, vh, ah, samples, nonzero, dupes, total / (frames - warm), c_serialize_size());
  if (check) printf(" unequal_resaves=%d", bad);
  puts("");
  if (ram) { b = c_get_memory_data(RETRO_MEMORY_SYSTEM_RAM); spit(ram, b, c_get_memory_size(RETRO_MEMORY_SYSTEM_RAM)); }
  if (card) spit(card, c_get_memory_data(RETRO_MEMORY_SAVE_RAM), c_get_memory_size(RETRO_MEMORY_SAVE_RAM));
  c_unload_game(); c_deinit(); return 0;
}
