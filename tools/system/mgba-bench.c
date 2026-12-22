/* Runs a libretro GBA core headless on a ROM for N frames. Reports host CPU
 * time per frame (core only), audio frames per video frame, the emulated
 * loop count per frame from EWRAM, and RetroArch's sinc resampler cost for
 * the audio the core produced, at the frontend rate. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>
#include <time.h>
#include <math.h>
#include <libretro.h>
#include <audio/audio_resampler.h>
extern retro_resampler_t sinc_resampler;

static unsigned target_rate = 44100;
static int16_t *audio; static size_t audio_n, audio_cap, frame_audio;
static bool env(unsigned cmd, void *data) {
  switch (cmd) {
  case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY: case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    *(const char**)data = "/tmp/mgba-bench"; return true;
  case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: return true;
  case RETRO_ENVIRONMENT_GET_TARGET_SAMPLE_RATE: if (!target_rate) return false; *(unsigned*)data = target_rate; return true;
  case RETRO_ENVIRONMENT_GET_CAN_DUPE: *(bool*)data = true; return true;
  default: return false;
  }
}
static void video(const void *a, unsigned b, unsigned c, size_t d) { (void)a;(void)b;(void)c;(void)d; }
static void sample(int16_t l, int16_t r) { int16_t s[2]={l,r}; (void)s; }
static size_t batch(const int16_t *d, size_t n) {
  if (audio_n + n > audio_cap) { audio_cap = (audio_n + n) * 2; audio = realloc(audio, audio_cap * 4); }
  memcpy(audio + audio_n * 2, d, n * 4); audio_n += n; frame_audio += n; return n;
}
static void poll_(void) {}
static int16_t input(unsigned a, unsigned b, unsigned c, unsigned d) { (void)a;(void)b;(void)c;(void)d; return 0; }
static int cmp(const void *x, const void *y) { double d = *(const double*)x - *(const double*)y; return d < 0 ? -1 : d > 0; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t); return t.tv_sec + t.tv_nsec * 1e-9; }
#define SYM(n) n##_t n = (n##_t) dlsym(h, #n)
typedef void (*retro_init_t)(void); typedef bool (*retro_load_game_t)(const struct retro_game_info*);
typedef void (*retro_run_t)(void); typedef void (*retro_get_system_av_info_t)(struct retro_system_av_info*);
typedef void (*retro_set_environment_t)(retro_environment_t); typedef void (*retro_set_video_refresh_t)(retro_video_refresh_t);
typedef void (*retro_set_audio_sample_t)(retro_audio_sample_t); typedef void (*retro_set_audio_sample_batch_t)(retro_audio_sample_batch_t);
typedef void (*retro_set_input_poll_t)(retro_input_poll_t); typedef void (*retro_set_input_state_t)(retro_input_state_t);
typedef void *(*retro_get_memory_data_t)(unsigned);
int main(int argc, char **argv) {
  if (argc < 4) { fprintf(stderr, "usage: core.so rom.gba frames [target_rate|0] [pcm-out]\n"); return 2; }
  int frames = atoi(argv[3]); if (argc > 4) target_rate = atoi(argv[4]);
  void *h = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL); if (!h) { fprintf(stderr, "%s\n", dlerror()); return 1; }
  SYM(retro_set_environment); SYM(retro_set_video_refresh); SYM(retro_set_audio_sample); SYM(retro_set_audio_sample_batch);
  SYM(retro_set_input_poll); SYM(retro_set_input_state); SYM(retro_init); SYM(retro_load_game); SYM(retro_run);
  SYM(retro_get_system_av_info); SYM(retro_get_memory_data);
  retro_set_environment(env); retro_init(); retro_set_video_refresh(video); retro_set_audio_sample(sample);
  retro_set_audio_sample_batch(batch); retro_set_input_poll(poll_); retro_set_input_state(input);
  FILE *f = fopen(argv[2], "rb"); fseek(f, 0, SEEK_END); long sz = ftell(f); rewind(f);
  void *rom = malloc(sz); if (fread(rom, 1, sz, f) != (size_t)sz) return 1; fclose(f);
  struct retro_game_info gi = { argv[2], rom, (size_t)sz, NULL };
  if (!retro_load_game(&gi)) { fprintf(stderr, "load failed\n"); return 1; }
  struct retro_system_av_info av; retro_get_system_av_info(&av);
  double *ft = calloc(frames, sizeof *ft); size_t *fa = calloc(frames, sizeof *fa);
  for (int i = 0; i < 60; i++) retro_run(); /* warm up */
  audio_n = 0;
  double t0 = now();
  for (int i = 0; i < frames; i++) { frame_audio = 0; double a = now(); retro_run(); ft[i] = now() - a; fa[i] = frame_audio; }
  double core_s = now() - t0;
  /* Frame time distribution */
  double *s = malloc(frames * sizeof *s); memcpy(s, ft, frames * sizeof *s);
  qsort(s, frames, sizeof *s, cmp);
  size_t amin = (size_t)-1, amax = 0, azero = 0; for (int i = 0; i < frames; i++) { if (fa[i] < amin) amin = fa[i]; if (fa[i] > amax) amax = fa[i]; azero += !fa[i]; }
  uint32_t *ew = retro_get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
  uint64_t loops = 0; int nl = 0; if (ew) for (int i = 30; i < 90; i++) if (ew[i]) { loops += ew[i]; nl++; }
  /* RetroArch sinc, quality LOWER as birdOS's retroarch.cfg sets, to the frontend's output rate. */
  unsigned out_rate = target_rate ? target_rate : 44100;
  double ratio = (double)out_rate / av.timing.sample_rate;
  void *re = sinc_resampler.init(NULL, ratio, RESAMPLER_QUALITY_LOWER, 0);
  float *in = malloc(audio_n * 2 * sizeof(float)), *out = malloc((size_t)(audio_n * 2 * ratio + 4096) * sizeof(float));
  for (size_t i = 0; i < audio_n * 2; i++) in[i] = audio[i] / 32768.0f;
  double r0 = now(); size_t outn = 0, per = (size_t)(av.timing.sample_rate / av.timing.fps + 1);
  for (size_t pos = 0; pos < audio_n; pos += per) {
    struct resampler_data d = { .data_in = in + pos * 2, .data_out = out + outn * 2,
      .input_frames = (audio_n - pos < per ? audio_n - pos : per), .ratio = ratio };
    sinc_resampler.process(re, &d); outn += d.output_frames;
  }
  double ra_s = now() - r0;
  double secs = frames / av.timing.fps;
  printf("rate=%.0f fps=%.4f core_ms_per_frame=%.4f p50=%.4f p99=%.4f max=%.4f audio_per_frame=%.1f min=%zu max=%zu empty=%zu ra_sinc_ms_per_s=%.3f ra_out_frames=%zu loops_per_frame=%.1f\n",
    av.timing.sample_rate, av.timing.fps, core_s * 1e3 / frames, s[frames/2]*1e3, s[frames*99/100]*1e3, s[frames-1]*1e3,
    (double)audio_n / frames, amin, amax, azero, ra_s * 1e3 / secs, outn, nl ? (double)loops / nl : -1.0);
  if (argc > 5) { FILE *o = fopen(argv[5], "wb"); fwrite(audio, 4, audio_n, o); fclose(o); }
  return 0;
}
