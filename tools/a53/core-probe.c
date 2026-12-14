// Offline lab only. Build with the selected frontend's libretro.h. Run in
// a disposable directory without user config, saves, BIOS, network or UI.
#define _POSIX_C_SOURCE 200809L
#include <dlfcn.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>
#include <libretro.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "failed: %s\n", #x); exit(1); } } while (0)
static uint64_t video = 14695981039346656037ULL, audio = 14695981039346656037ULL;
static uint64_t samples, pixels;
static enum retro_pixel_format format;
static unsigned frame;
static bool digest;

static uint64_t mix(uint64_t h, const void *buf, size_t len)
{
    const unsigned char *p = buf;
    while (len--) h = (h ^ *p++) * 1099511628211ULL;
    return h;
}

static bool environment(unsigned command, void *data)
{
    switch (command) {
    case RETRO_ENVIRONMENT_GET_CAN_DUPE:
        *(bool *)data = true;
        return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        if (*(enum retro_pixel_format *)data > RETRO_PIXEL_FORMAT_RGB565) return false;
        format = *(enum retro_pixel_format *)data;
        return true;
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
        *(const char **)data = ".";
        return true;
    default: return false;
    }
}

static void refresh(const void *data, unsigned width, unsigned height, size_t pitch)
{
    if (!data) return;
    CHECK(data != RETRO_HW_FRAME_BUFFER_VALID);
    size_t n = width * (format == RETRO_PIXEL_FORMAT_XRGB8888 ? 4u : 2u);
    CHECK(n <= pitch);
    pixels += (uint64_t)width * height;
    if (!digest) return;
    video = mix(video, &frame, sizeof(frame));
    video = mix(video, &width, sizeof(width));
    video = mix(video, &height, sizeof(height));
    for (unsigned y = 0; y < height; ++y)
        video = mix(video, (const char *)data + y * pitch, n);
}

static size_t batch(const int16_t *data, size_t count)
{
    samples += count;
    if (digest) audio = mix(audio, data, count * 2 * sizeof(*data));
    return count;
}

static void sample(int16_t l, int16_t r)
{
    int16_t pair[] = {l, r};
    batch(pair, 1);
}

static void poll_input(void) {}
static int16_t input(unsigned port, unsigned device, unsigned index, unsigned id)
{
    return !port && device == RETRO_DEVICE_JOYPAD && !index &&
        id == RETRO_DEVICE_ID_JOYPAD_A && (frame % 60) < 8;
}

static uint64_t now(void)
{
    struct timespec t;
    CHECK(!clock_gettime(CLOCK_MONOTONIC, &t));
    return t.tv_sec * 1000000000ULL + t.tv_nsec;
}

static void *read_file(const char *path, size_t *size)
{
    FILE *f = fopen(path, "rb");
    CHECK(f && !fseek(f, 0, SEEK_END));
    long n = ftell(f);
    CHECK(n > 0 && n <= 64 * 1024 * 1024);
    rewind(f);
    void *data = malloc(n);
    CHECK(data && fread(data, 1, n, f) == (size_t)n && !fclose(f));
    *size = n;
    return data;
}

int main(int argc, char **argv)
{
    if (argc != 2 && (argc != 5 || (strcmp(argv[3], "write") &&
        strcmp(argv[3], "read") && strcmp(argv[3], "time") && strcmp(argv[3], "reset")))) {
        fputs("core-probe CORE [ROM write|read|time|reset STATE]\n", stderr);
        return 2;
    }
#ifdef BIRD_DIRECT_CORE
    /* Same callbacks and workload, fixed implementation at final link.
     * Never pretend to test a path which this binary cannot load. */
    CHECK(!strcmp(argv[1], "direct"));
#define LOAD(fn) __typeof__(&retro_##fn) fn = retro_##fn
#else
    void *lib = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!lib) { fprintf(stderr, "%s\n", dlerror()); return 1; }
#define LOAD(fn) __typeof__(&retro_##fn) fn = dlsym(lib, "retro_" #fn); CHECK(fn)
#endif
    LOAD(api_version); LOAD(get_system_info); LOAD(set_environment);
    LOAD(init); LOAD(deinit); LOAD(set_video_refresh); LOAD(set_audio_sample);
    LOAD(set_audio_sample_batch); LOAD(set_input_poll); LOAD(set_input_state);
    LOAD(load_game); LOAD(unload_game); LOAD(run); LOAD(serialize_size);
    LOAD(serialize); LOAD(unserialize);
    CHECK(api_version() == RETRO_API_VERSION);
    struct retro_system_info info = {0};
    get_system_info(&info);
    CHECK(info.library_name && info.library_version && info.valid_extensions);
    if (argc == 2) {
        printf("%s\t%s\t%s\t%d\t%d\n", info.library_name, info.library_version,
               info.valid_extensions, info.need_fullpath, info.block_extract);
        return 0;
    }
    set_environment(environment);
    set_video_refresh(refresh);
    set_audio_sample(sample);
    set_audio_sample_batch(batch);
    set_input_poll(poll_input);
    set_input_state(input);
    init();
    struct retro_game_info game = {.path = argv[2]};
    if (!info.need_fullpath) game.data = read_file(game.path, &game.size);
    CHECK(load_game(&game));
    // A reader starts at reset. Replaying the writer's first 120 frames
    // would allow a no-op unserialize to appear to work.
    bool writing = !strcmp(argv[3], "write");
    if (writing) for (frame = 0; frame < 120; ++frame) run();
    size_t size = serialize_size();
    CHECK(size && size <= 64 * 1024 * 1024);
    if (writing) {
        void *state = calloc(1, size);
        CHECK(state && serialize(state, size));
        FILE *f = fopen(argv[4], "wbx");
        CHECK(f && fwrite(state, 1, size, f) == size && !fclose(f));
        free(state);
    } else if (strcmp(argv[3], "reset")) {
        size_t n;
        void *state = read_file(argv[4], &n);
        CHECK(n == size && unserialize(state, n));
        free(state);
    }
    digest = strcmp(argv[3], "time") != 0;
    samples = pixels = 0;
    uint64_t start = now();
    for (frame = 120; frame < 360; ++frame) run();
    uint64_t elapsed = now() - start;
    struct rusage usage;
    CHECK(!getrusage(RUSAGE_SELF, &usage));
    CHECK(samples && pixels);
    printf("{\"frames\":240,\"state_bytes\":%zu,\"format\":%u,\"pixels\":%" PRIu64
           ",\"samples\":%" PRIu64, size, (unsigned)format, pixels, samples);
    if (digest)
        printf(",\"video\":\"%016" PRIx64 "\",\"audio\":\"%016" PRIx64 "\"}\n", video, audio);
    else
        printf(",\"run_ns\":%" PRIu64 ",\"maxrss_kib\":%ld}\n", elapsed, usage.ru_maxrss);
    unload_game();
    deinit();
    free((void *)game.data);
    return 0;
}
