// Offline diagnostics only. A separate process per run. Never time this
// build or point it at live content. Reuse the exact negotiation, frame
// interval, pixel checks and digests from the ordinary replay probe.
#define BIRD_CORE_CALLBACKS
#include "core-probe.c"

#define SEED UINT64_C(14695981039346656037)
static unsigned step, mask, queries, down;
static bool pulse, stopped;
static uint64_t left_head, left_tail, right, nonzero;

static bool setup(unsigned command, void *data)
{
    if (command == RETRO_ENVIRONMENT_SHUTDOWN) {
        stopped = true;
        return true;
    }
    return environment(command, data);
}

static void poll(void) {}

static int16_t buttons(unsigned port, unsigned device, unsigned index, unsigned id)
{
    if (port || device != RETRO_DEVICE_JOYPAD || index || id > 15) return 0;
    ++queries;
    if (!(mask & (1u << id)) || (pulse && step % 60 >= 8)) return 0;
    ++down;
    return 1;
}

static size_t sound(const int16_t *data, size_t count)
{
    CHECK(data || !count);
    if (digest) {
        for (size_t i = 0; i < count; ++i) {
            // Nestopia delays the left channel by 64 samples. Report that
            // part separately even if callbacks split or cross the boundary.
            uint64_t *part = samples + i < 64 ? &left_head : &left_tail;
            *part = mix(*part, data + 2 * i, 2);
            right = mix(right, data + 2 * i + 1, 2);
            nonzero += data[2 * i] != 0 || data[2 * i + 1] != 0;
        }
    }
    return batch(data, count);
}

static void single(int16_t l, int16_t r)
{
    int16_t pair[] = {l, r};
    sound(pair, 1);
}

static unsigned number(const char *s, unsigned limit)
{
    char *end;
    unsigned long n = strtoul(s, &end, 0);
    CHECK(*s && !*end && *s != '-' && n <= limit);
    return (unsigned)n;
}

// A diagnostic cartridge may put independent progress counters here.
// Do not log memory for other content. A hyphen means unobserved.
static void witness(__typeof__(&retro_get_memory_data) get,
                    __typeof__(&retro_get_memory_size) capacity,
                    unsigned type, const char *offset)
{
    if (!offset) {
        fputs(" -", stdout);
        return;
    }
    size_t start = number(offset, 0x7fffffff);
    size_t size = capacity(type);
    const uint8_t *p = size > start ? get(type) : NULL;
    if (!p) {
        fputs(" none", stdout);
        return;
    }
    putchar(' ');
    for (size_t i = 0; i < 4 && i < size - start; ++i)
        printf("%02x", p[start + i]);
}

int main(int argc, char **argv)
{
    if (argc != 2 && argc != 7 && argc != 8) {
        fputs("core-observe CORE [ROM play|reset|reload|write|read WARM COUNT MASK|pulse [STATE]]\n", stderr);
        return 2;
    }
    bool write = argc == 8 && !strcmp(argv[3], "write");
    bool read = argc == 8 && !strcmp(argv[3], "read");
    bool restarting = argc == 7 && !strcmp(argv[3], "reset");
    bool reload = argc == 7 && !strcmp(argv[3], "reload");
    CHECK(argc == 2 || write || read || restarting || reload || (argc == 7 && !strcmp(argv[3], "play")));
    void *lib = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!lib) { fprintf(stderr, "%s\n", dlerror()); return 1; }
#define LOAD(fn) __typeof__(&retro_##fn) fn = dlsym(lib, "retro_" #fn); CHECK(fn)
    LOAD(api_version); LOAD(get_system_info); LOAD(set_environment);
    LOAD(set_video_refresh); LOAD(set_audio_sample); LOAD(set_audio_sample_batch);
    LOAD(set_input_poll); LOAD(set_input_state); LOAD(init); LOAD(deinit);
    CHECK(api_version() == RETRO_API_VERSION);
    struct retro_system_info info = {0};
    get_system_info(&info);
    CHECK(info.library_name && info.library_version && info.valid_extensions);
    puts("bird-bound"); fflush(stdout);
    provide_defaults = true;
    set_environment(setup);
    set_video_refresh(refresh);
    set_audio_sample(single);
    set_audio_sample_batch(sound);
    set_input_poll(poll);
    set_input_state(buttons);
    init();
    puts("bird-init"); fflush(stdout);
    CHECK(!stopped);
    if (argc == 2) {
        deinit();
        clear_defaults();
        puts("bird-closed");
        return 0;
    }

    LOAD(load_game); LOAD(unload_game); LOAD(get_system_av_info);
    LOAD(run); LOAD(serialize_size); LOAD(serialize); LOAD(unserialize);
    LOAD(get_memory_data); LOAD(get_memory_size);
    unsigned warm = number(argv[4], 1000000);
    unsigned count = number(argv[5], 1000000);
    CHECK(count);
    pulse = !strcmp(argv[6], "pulse");
    mask = pulse ? 1u << RETRO_DEVICE_ID_JOYPAD_A : number(argv[6], 65535);
    struct retro_game_info game = {.path = argv[2]};
    if (!info.need_fullpath) game.data = read_file(game.path, &game.size);
    CHECK(load_game(&game) && !stopped);
    struct retro_system_av_info av = {0};
    get_system_av_info(&av);
    const char *pad = getenv("BIRD_CORE_PAD");
    __typeof__(&retro_set_controller_port_device) connect_pad = NULL;
    if (pad && !strcmp(pad, "1")) {
        LOAD(set_controller_port_device);
        connect_pad = set_controller_port_device;
        connect_pad(0, RETRO_DEVICE_JOYPAD);
    }
    size_t size = read || write ? serialize_size() : 0;
    printf("bird-loaded %u %.8f %.8f %zu\n", (unsigned)format, av.timing.fps, av.timing.sample_rate, size);
    fflush(stdout);
    if (read || write) CHECK(size && size <= 64 * 1024 * 1024);
    const char *prime = getenv("BIRD_CORE_PRIME");
    unsigned before = read ? (prime && !strcmp(prime, "1")) : warm;
    for (step = 0; step < before; ++step) {
        run_frame(run);
        CHECK(!stopped);
    }
    if (write) {
        void *state = calloc(1, size);
        CHECK(state && serialize(state, size));
        FILE *f = fopen(argv[7], "wbx");
        CHECK(f && fwrite(state, 1, size, f) == size && !fclose(f));
        free(state);
    } else if (read) {
        size_t n;
        void *state = read_file(argv[7], &n);
        CHECK(n == size && unserialize(state, n));
        free(state);
    } else if (restarting) {
        LOAD(reset);
        reset();
    } else if (reload) {
        unload_game();
        CHECK(!stopped);
        puts("bird-unloaded"); fflush(stdout);
        CHECK(load_game(&game) && !stopped);
        get_system_av_info(&av);
        if (connect_pad) connect_pad(0, RETRO_DEVICE_JOYPAD);
        printf("bird-reloaded %u %.8f %.8f\n", (unsigned)format, av.timing.fps, av.timing.sample_rate);
        fflush(stdout);
    }
    const char *ram = getenv("BIRD_CORE_RAM"), *save = getenv("BIRD_CORE_SAVE");
    digest = true;
    // The shared refresh callback mixes 'frame' into its stream. Leave it
    // at zero so identical pictures in different rows compare equal.
    for (step = warm; step < warm + count; ++step) {
        queries = down = 0;
        pixels = samples = nonzero = 0;
        video = audio = left_head = left_tail = right = SEED;
        run_frame(run);
        CHECK(!stopped);
        printf("bird-frame %u %u %u %" PRIu64 " %016" PRIx64 " %" PRIu64
               " %" PRIu64 " %016" PRIx64 " %016" PRIx64 " %016" PRIx64 " %016" PRIx64,
               step, queries, down, pixels, video, samples, nonzero, audio, left_head, left_tail, right);
        witness(get_memory_data, get_memory_size, RETRO_MEMORY_SYSTEM_RAM, ram);
        witness(get_memory_data, get_memory_size, RETRO_MEMORY_SAVE_RAM, save);
        putchar('\n');
    }
    fflush(stdout);
    unload_game();
    deinit();
    clear_defaults();
    free((void *)game.data);
    puts("bird-closed");
    return 0;
}
