/* Lab only: a libretro core that asks RetroArch to end, as Select + Start does, and says how
 * many pictures later it did. With STILL=1 it draws nothing from picture 60 on, as a kept song.
 *
 *   gcc -shared -fPIC -I RETROARCH/libretro-common/include -o quit.so check-quit.c
 *   retroarch -c CFG -L ./quit.so -v 2>&1 | grep QUIT
 *
 * CFG: video_driver, audio_driver "null", menu_driver "rgui", video_threaded "true" and "false". Both must
 * say 0 pictures, also with STILL=1, where a drawing thread once kept the request from being seen at all. */
#define _DEFAULT_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include <libretro.h>

static retro_environment_t environment;
static retro_video_refresh_t video;
static retro_input_poll_t poll_input;
static uint16_t picture[64 * 48];
static unsigned count, asked;
static struct timespec since;

void retro_set_environment(retro_environment_t f) { bool yes = true; environment = f; f(RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME, &yes); }
void retro_set_video_refresh(retro_video_refresh_t f) { video = f; }
void retro_set_audio_sample(retro_audio_sample_t f) { (void)f; }
void retro_set_audio_sample_batch(retro_audio_sample_batch_t f) { (void)f; }
void retro_set_input_poll(retro_input_poll_t f) { poll_input = f; }
void retro_set_input_state(retro_input_state_t f) { (void)f; }
void retro_init(void) {}
void retro_deinit(void)
{
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    fprintf(stderr, "QUIT after %u more pictures, %.1f ms\n", count - asked,
            (now.tv_sec - since.tv_sec) * 1e3 + (now.tv_nsec - since.tv_nsec) / 1e6);
}
unsigned retro_api_version(void) { return RETRO_API_VERSION; }
void retro_get_system_info(struct retro_system_info *i) { *i = (struct retro_system_info){"Quit check", "1", "bin", false, false}; }
void retro_get_system_av_info(struct retro_system_av_info *i) { *i = (struct retro_system_av_info){{64, 48, 64, 48, 0}, {60, 48000}}; }
void retro_set_controller_port_device(unsigned port, unsigned device) { (void)port; (void)device; }
void retro_reset(void) {}
size_t retro_serialize_size(void) { return 0; }
bool retro_serialize(void *p, size_t n) { (void)p; (void)n; return false; }
bool retro_unserialize(const void *p, size_t n) { (void)p; (void)n; return false; }
void retro_cheat_reset(void) {}
void retro_cheat_set(unsigned i, bool on, const char *code) { (void)i; (void)on; (void)code; }
bool retro_load_game(const struct retro_game_info *g) { (void)g; enum retro_pixel_format f = RETRO_PIXEL_FORMAT_RGB565; return environment(RETRO_ENVIRONMENT_SET_PIXEL_FORMAT, &f); }
bool retro_load_game_special(unsigned t, const struct retro_game_info *g, size_t n) { (void)t; (void)g; (void)n; return false; }
void retro_unload_game(void) {}
unsigned retro_get_region(void) { return RETRO_REGION_NTSC; }
void *retro_get_memory_data(unsigned id) { (void)id; return NULL; }
size_t retro_get_memory_size(unsigned id) { (void)id; return 0; }

void retro_run(void)
{
    poll_input();
    usleep(16000);
    if (++count == 120) {
        asked = count;
        clock_gettime(CLOCK_MONOTONIC, &since);
        kill(getpid(), SIGTERM);
    } else if (count == 420) {
        fprintf(stderr, "never QUIT\n");
        _exit(3);
    }
    if (!getenv("STILL") || count <= 60)
        video(picture, 64, 48, 128);
}
