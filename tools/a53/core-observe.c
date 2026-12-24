// Offline diagnostics only. A separate process per run. Never time this
// build or point it at live content. Reuse the exact negotiation, frame
// interval, pixel checks and digests from the ordinary replay probe.
#define BIRD_CORE_CALLBACKS
#include "core-probe.c"

#ifdef BIRD_CORE_FRAME_DISPATCH
/* Opt-in only, for the authored ordinary PGO fixture at one observed frame.
 * Marker entry PCs are obtained from the non-PIE executable, never from a
 * core or runtime discovery. The guest dispatch counter excludes entries.
 */
#ifdef BIRD_CORE_SESSION_MEMORY
#error frame dispatch and session memory observers must remain separate
#endif
__attribute__((noinline,used)) void measure_begin(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline,used)) void measure_end(void) { __asm__ volatile("" ::: "memory"); }
#endif

#define SEED UINT64_C(14695981039346656037)
static unsigned step, mask, queries, down;
static bool pulse, stopped;
static uint64_t left_head, left_tail, right, nonzero;

#if defined(BIRD_CORE_ALLOCATOR_MEMORY) && !defined(BIRD_CORE_SESSION_MEMORY)
#error allocator observations require the ordinary session memory guard
#endif

#ifdef BIRD_CORE_SESSION_MEMORY
#ifdef BIRD_CORE_ALLOCATOR_MEMORY
/* Per-target glibc allocator accounting. This is not RSS/PSS, and is
 * meaningful even in user emulation without interpreting host /proc. */
#include <malloc.h>
#define observe_session_memory observe_allocator_memory
static void observe_allocator_memory(const char *stage, unsigned calls)
{
    struct mallinfo2 m = mallinfo2();
    fprintf(stderr, "bird-allocator %s calls=%u arena_bytes=%zu live_bytes=%zu mmap_bytes=%zu mmap_count=%zu free_bytes=%zu\n",
            stage, calls, m.arena, m.uordblks, m.hblkhd, m.hblks, m.fordblks);
    fflush(stderr);
}
#else
/* Optional ordinary-play observer. The calling environment must establish
 * whether this is a real ARM64 system guest; /proc/self under qemu-user
 * instead describes the host emulator. Never infer guest status here. */
static const char *const memory_keys[] = {
    "Rss", "Pss", "Pss_Anon", "Pss_File", "Pss_Shmem",
    "Private_Clean", "Private_Dirty", "Swap"
};
#define MEMORY_KEYS (sizeof(memory_keys) / sizeof(memory_keys[0]))
static void memory_values(FILE *file, uint64_t values[MEMORY_KEYS],
                          bool found[MEMORY_KEYS])
{
    char line[256], name[64], unit[16];
    uint64_t value;
    while (file && fgets(line, sizeof(line), file)) {
        if (sscanf(line, "%63[^:]: %" SCNu64 " %15s", name, &value, unit) != 3 ||
            strcmp(unit, "kB"))
            continue;
        for (size_t i = 0; i < MEMORY_KEYS; ++i) {
            if (!strcmp(name, memory_keys[i])) {
                values[i] = value;
                found[i] = true;
            }
        }
    }
    if (file && ferror(file))
        memset(found, 0, MEMORY_KEYS * sizeof(*found));
}

static void observe_session_memory(const char *stage, unsigned calls)
{
    uint64_t values[MEMORY_KEYS] = {0};
    bool found[MEMORY_KEYS] = {0};
    FILE *file = fopen("/proc/self/smaps_rollup", "r");
    memory_values(file, values, found);
    if (file) fclose(file);
    fprintf(stderr, "bird-memory %s calls=%u scope=process-context-unverified", stage, calls);
    for (size_t i = 0; i < MEMORY_KEYS; ++i) {
        fprintf(stderr, " %s_KiB=", memory_keys[i]);
        if (found[i]) fprintf(stderr, "%" PRIu64, values[i]);
        else fputs("NA", stderr);
    }
    fputc('\n', stderr);
    fflush(stderr);
}
#endif
#else
#define observe_session_memory(stage, calls) ((void)0)
#endif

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
        fputs("core-observe CORE [ROM play|reset|reload|write|read WARM COUNT MASK|pulse|pulse:MASK [STATE]]\n", stderr);
        return 2;
    }
    bool write = argc == 8 && !strcmp(argv[3], "write");
    bool read = argc == 8 && !strcmp(argv[3], "read");
    bool restarting = argc == 7 && !strcmp(argv[3], "reset");
    bool reload = argc == 7 && !strcmp(argv[3], "reload");
    CHECK(argc == 2 || write || read || restarting || reload || (argc == 7 && !strcmp(argv[3], "play")));
#ifdef BIRD_CORE_SESSION_MEMORY
    CHECK(argc == 7 && !strcmp(argv[3], "play") && number(argv[4], 1000000) == 0);
#endif
#ifdef BIRD_CORE_FRAME_DISPATCH
    /* Reject all other modes before loading the core. Warm-up remains outside
     * the interval, in the same ordinary play path as a normal replay. */
    CHECK(argc == 7 && !strcmp(argv[3], "play") && number(argv[5], 1000000) == 1);
#endif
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
    observe_session_memory("metadata", 0);
    provide_defaults = true;
    set_environment(setup);
    set_video_refresh(refresh);
    set_audio_sample(single);
    set_audio_sample_batch(sound);
    set_input_poll(poll);
    set_input_state(buttons);
    init();
    puts("bird-init"); fflush(stdout);
    observe_session_memory("init", 0);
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
    if (!strcmp(argv[6], "pulse")) {
        pulse = true;
        mask = 1u << RETRO_DEVICE_ID_JOYPAD_A;
    } else if (!strncmp(argv[6], "pulse:", 6)) {
        pulse = true;
        mask = number(argv[6] + 6, 65535);
    } else {
        mask = number(argv[6], 65535);
    }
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
    observe_session_memory("loaded", 0);
#ifdef BIRD_CORE_SESSION_MEMORY
    /* Round up nominal frame calls, not host time. Invalid/missing negotiated
     * rates cannot establish ten emulated seconds. */
    bool rate_known = av.timing.fps > 0.0 && av.timing.fps <= 1000.0;
    double target = rate_known ? 10.0 * av.timing.fps : 0.0;
    unsigned ten_seconds = (unsigned)target;
    if (ten_seconds < target) ++ten_seconds;
    bool first_picture = false, ten_observed = false, sound_seen = false;
#endif
    if (read || write) CHECK(size && size <= 64 * 1024 * 1024);
    const char *prime = getenv("BIRD_CORE_PRIME");
    unsigned before = read ? (prime && !strcmp(prime, "1")) : warm;
    for (step = 0; step < before; ++step) {
        run_frame(run);
        CHECK(!stopped);
    }
    if (write) {
        const char *requery = getenv("BIRD_CORE_REQUERY_STATE");
        if (requery && !strcmp(requery, "1")) {
            // Some cores change the requested state capacity during warm-up.
            // Observe this separately from the initial bird-loaded report.
            size = serialize_size();
            CHECK(size && size <= 64 * 1024 * 1024);
            printf("bird-capture-capacity %zu\n", size);
            fflush(stdout);
        }
        void *state = calloc(1, size);
        CHECK(state && serialize(state, size));
        FILE *f = fopen(argv[7], "wbx");
        CHECK(f && fwrite(state, 1, size, f) == size && !fclose(f));
        free(state);
    } else if (read) {
        size_t n;
        void *state = read_file(argv[7], &n);
        CHECK(unserialize(state, n));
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
#ifdef BIRD_CORE_FRAME_DISPATCH
        measure_begin();
#endif
        run_frame(run);
#ifdef BIRD_CORE_FRAME_DISPATCH
        measure_end();
#endif
        CHECK(!stopped);
        printf("bird-frame %u %u %u %" PRIu64 " %016" PRIx64 " %" PRIu64
               " %" PRIu64 " %016" PRIx64 " %016" PRIx64 " %016" PRIx64 " %016" PRIx64,
               step, queries, down, pixels, video, samples, nonzero, audio, left_head, left_tail, right);
        witness(get_memory_data, get_memory_size, RETRO_MEMORY_SYSTEM_RAM, ram);
        witness(get_memory_data, get_memory_size, RETRO_MEMORY_SAVE_RAM, save);
        putchar('\n');
#ifdef BIRD_CORE_SESSION_MEMORY
        sound_seen |= nonzero != 0;
        if (!first_picture && pixels) {
            first_picture = true;
            observe_session_memory("first-software-frame", step + 1);
        }
        if (rate_known && step + 1 == ten_seconds) {
            ten_observed = true;
            observe_session_memory("ten-emulated-seconds-nominal", step + 1);
        }
#endif
    }
    fflush(stdout);
#ifdef BIRD_CORE_SESSION_MEMORY
    if (!first_picture) fputs("bird-memory first-software-frame unavailable\n", stderr);
    if (!ten_observed)
        fprintf(stderr, "bird-memory ten-emulated-seconds-nominal unavailable target_calls=%u\n",
                ten_seconds);
    fprintf(stderr, "bird-memory observation-complete calls=%u target_calls=%u nonzero_audio=%s\n",
            count, ten_seconds, sound_seen ? "yes" : "no");
#endif
    unload_game();
    deinit();
    clear_defaults();
    free((void *)game.data);
    puts("bird-closed");
    return 0;
}
