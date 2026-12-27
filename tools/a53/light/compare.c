// SPDX-License-Identifier: GPL-2.0-or-later
// Offline only. Use an empty scratch directory, generated cartridges and -rdynamic.
// One process per core. Stop both after every call and compare bytes, including
// everything written between callback boundaries. Do not time this program.
#define _GNU_SOURCE
#define _DARWIN_C_SOURCE
#define BIRD_CORE_CALLBACKS
#include "../core-probe.c"
#include "pad.h"
#include <signal.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

enum { VIDEO, AUDIO, STATE, TIMING, RAM, BATTERY, KINDS, NO_RELOAD = KINDS, BOUNDARY };
static const char *const names[] = {"video", "audio", "state", "timing", "ram", "battery", "reload", "boundary"};
static const size_t room[] = {4 << 20, 1 << 18, 16 << 20, 1 << 20, 2 << 20, 2 << 20};

struct record {
    unsigned char *data[KINDS], *anchor;
    size_t used[KINDS], saved;
    uint64_t pictures, duplicates, pairs, nonzero, queries, pressed;
    unsigned changes;
    size_t state_size, ram_size, battery_size;
};
struct side {
    struct record *row;
    pid_t child;
    int go[2], done[2];
};

static struct record *out;
static bool plain, reload, active;
static int fault = -1;
static struct { char *key, *value; bool read; } options[16];
static size_t noptions;

// The cartridge clock in a Gambatte state would otherwise depend on launch time.
time_t time(time_t *t)
{
    if (t) *t = 1000000000;
    return 1000000000;
}

static void append(int kind, const void *p, size_t size)
{
    CHECK(size <= room[kind] - out->used[kind]);
    if (size) memcpy(out->data[kind] + out->used[kind], p, size);
    out->used[kind] += size;
}

// No pointers or C struct padding go in the event stream. Preserve the order of
// individual samples, batches, duplicate pictures, input polls and mode changes.
enum { PICTURE, ONE, BATCH, POLL, INPUT, ENV, MODE, INTERVAL, RUN };
#define EVENT(...) do { const uint64_t words[] = {__VA_ARGS__}; \
    append(TIMING, words, sizeof words); } while (0)

static void geometry(const struct retro_game_geometry *g)
{
    EVENT(MODE, g->base_width, g->base_height, g->max_width, g->max_height);
    append(TIMING, &g->aspect_ratio, sizeof g->aspect_ratio);
}

static void rates(const struct retro_system_av_info *av)
{
    geometry(&av->geometry);
    CHECK(av->timing.fps > 0 && av->timing.sample_rate > 0);
    append(TIMING, &av->timing.fps, sizeof av->timing.fps);
    // The timing control changes the rate by 1 Hz but keeps every PCM byte.
    double rate = av->timing.sample_rate;
    if (fault == TIMING) rate += 1;
    append(TIMING, &rate, sizeof rate);
}

// The probe uses legacy options. Refuse a value that isn't one of the choices.
// A misspelled or ignored key also fails, after the last frame.
static void set_options(const struct retro_variable *vars)
{
    for (size_t i = 0; vars && vars[i].key; ++i)
        for (size_t j = 0; j < noptions; ++j) {
            if (strcmp(vars[i].key, options[j].key)) continue;
            const char *p = strstr(vars[i].value, "; ") + 2;
            size_t n = strlen(options[j].value);
            while (strcspn(p, "|") != n || strncmp(p, options[j].value, n)) {
                p = strchr(p, '|');
                CHECK(p);
                ++p;
            }
            free((void *)defaults[i].value);
            defaults[i].value = strdup(options[j].value);
            CHECK(defaults[i].value);
        }
}

static bool setup(unsigned cmd, void *data)
{
    EVENT(ENV, cmd);
    switch (cmd) {
    case RETRO_ENVIRONMENT_SHUTDOWN:
        CHECK(0 && "unexpected shutdown");
    case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE:
        if (data) *(int *)data = RETRO_AV_ENABLE_AUDIO | RETRO_AV_ENABLE_VIDEO;
        return true;
    case RETRO_ENVIRONMENT_GET_SAVESTATE_CONTEXT:
        if (data) *(int *)data = RETRO_SAVESTATE_CONTEXT_NORMAL;
        return true;
    case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS:
        return true;
    case RETRO_ENVIRONMENT_SET_GEOMETRY:
        geometry(data);
        return true;
    case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO:
        rates(data);
        return true;
    case RETRO_ENVIRONMENT_SET_VARIABLES:
        CHECK(environment(cmd, data));
        set_options(data);
        return true;
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        bool ok = environment(cmd, data);
        const struct retro_variable *v = data;
        const char *key = v && v->key ? v->key : "";
        const char *value = ok && v && v->value ? v->value : "";
        EVENT(ok);
        append(TIMING, key, strlen(key) + 1);
        append(TIMING, value, strlen(value) + 1);
        for (size_t j = 0; j < noptions; ++j)
            if (ok && !strcmp(key, options[j].key) && !strcmp(value, options[j].value))
                options[j].read = true;
        return ok;
    }
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        EVENT(*(enum retro_pixel_format *)data);
        break;
    case RETRO_ENVIRONMENT_SET_FRAME_TIME_CALLBACK: {
        const struct retro_frame_time_callback *cb = data;
        EVENT(INTERVAL, cb && cb->callback, cb ? cb->reference : 0);
        break;
    }
    }
    return environment(cmd, data);
}

static void poll_pad(void) { EVENT(POLL); }

static int16_t read_pad(unsigned port, unsigned device, unsigned index, unsigned id)
{
    int16_t reply = 0;
    if (!port && (device & RETRO_DEVICE_MASK) == RETRO_DEVICE_JOYPAD && !index) {
        uint16_t pad = light_pad(frame);
        if (id == RETRO_DEVICE_ID_JOYPAD_MASK) reply = (int16_t)pad;
        else if (id < 16) reply = (pad >> id) & 1;
        ++out->queries;
        out->pressed += reply != 0;
    }
    EVENT(INPUT, port, device, index, id, (uint16_t)reply);
    return reply;
}

static void show(const void *p, unsigned width, unsigned height, size_t pitch)
{
    EVENT(PICTURE, p != NULL, format, width, height, pitch);
    if (!p) { ++out->duplicates; return; }
    CHECK(width && height && width <= 4096 && height <= 4096 && pitch <= room[VIDEO]);
    refresh(p, width, height, pitch);
    size_t row = width * (format == RETRO_PIXEL_FORMAT_XRGB8888 ? 4u : 2u);
    for (unsigned y = 0; y < height; ++y)
        append(VIDEO, (const char *)p + y * pitch, row);
    ++out->pictures;
}

static size_t sound(const int16_t *p, size_t count)
{
    CHECK((p || !count) && count <= room[AUDIO] / 4);
    append(AUDIO, p, count * 4);
    for (size_t i = 0; i < count; ++i) out->nonzero += p[2*i] || p[2*i+1];
    out->pairs += count;
    return batch(p, count);
}

static size_t play(const int16_t *p, size_t count)
{
    EVENT(BATCH, count + (fault == BOUNDARY));
    return sound(p, count);
}

static void single(int16_t l, int16_t r)
{
    int16_t pair[] = {l, r};
    EVENT(fault == BOUNDARY ? BATCH : ONE);
    sound(pair, 1);
}

static void player(const char *path, const char *file, struct side *self, const struct record *other)
{
    out = self->row;
    void *lib = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!lib) { fprintf(stderr, "%s\n", dlerror()); _exit(1); }
#define LOAD(fn) __typeof__(&retro_##fn) fn = dlsym(lib, "retro_" #fn); CHECK(fn)
    LOAD(api_version); LOAD(get_system_info); LOAD(set_environment); LOAD(init); LOAD(deinit);
    LOAD(set_video_refresh); LOAD(set_audio_sample); LOAD(set_audio_sample_batch);
    LOAD(set_input_poll); LOAD(set_input_state); LOAD(load_game); LOAD(unload_game);
    LOAD(get_system_av_info); LOAD(run); LOAD(serialize_size); LOAD(serialize);
    LOAD(unserialize); LOAD(get_memory_data); LOAD(get_memory_size);
#undef LOAD
    CHECK(api_version() == RETRO_API_VERSION);
    struct retro_system_info info = {0};
    get_system_info(&info);
    // Give each player its own empty system and save directory. No file
    // written by one core can change the other's startup or later frames.
    const char *name = strrchr(file, '/');
    struct retro_game_info game = {.path = name ? name + 1 : file};
    game.data = read_file(file, &game.size);
    char scratch[] = "player-XXXXXX";
    CHECK(mkdtemp(scratch) && !chdir(scratch));
    if (info.need_fullpath) {
        FILE *copy = fopen(game.path, "wbx");
        CHECK(copy && fwrite(game.data, 1, game.size, copy) == game.size && !fclose(copy));
        free((void *)game.data);
        game.data = NULL;
        game.size = 0;
    }
    provide_defaults = true;
    set_environment(setup);
    set_video_refresh(show);
    set_audio_sample(single);
    set_audio_sample_batch(play);
    set_input_poll(poll_pad);
    set_input_state(read_pad);
    init();
    CHECK(load_game(&game));
    struct retro_system_av_info av = {0};
    get_system_av_info(&av);
    rates(&av);
    size_t size = plain ? 0 : serialize_size();
    CHECK(plain || (size && size <= room[STATE]));
    out->state_size = size;

    char action;
    while (read(self->go[0], &action, 1) == 1 && action != 'q') {
        if (action == 'r') {
            CHECK(reload && other->saved == size);
            if (fault != NO_RELOAD) CHECK(unserialize(other->anchor, size));
        } else {
            EVENT(RUN, frame, frame_time.callback != NULL, frame_time.reference);
            run_frame(run);
            ++frame;
        }
        // A battery query can settle pending writes after a load. Leave
        // it out of the reload run. Plain playback makes no memory queries.
        for (int k = RAM; !plain && k <= (reload ? RAM : BATTERY); ++k) {
            unsigned id = k == RAM ? RETRO_MEMORY_SYSTEM_RAM : RETRO_MEMORY_SAVE_RAM;
            size_t n = get_memory_size(id);
            const void *p = n ? get_memory_data(id) : NULL;
            CHECK(!n || p);
            append(k, p, n);
            size_t *largest = k == RAM ? &out->ram_size : &out->battery_size;
            if (n > *largest) *largest = n;
        }
        if (!plain) {
            memset(out->data[STATE], 0, size);
            CHECK(serialize(out->data[STATE], size));
            out->used[STATE] = size;
        }
        // Corrupt the candidate's captured data before the reader sees it.
        if (fault >= 0 && fault < KINDS && fault != TIMING && out->used[fault])
            out->data[fault][out->used[fault] / 2] ^= 1;
        CHECK(write(self->done[1], ".", 1) == 1);
    }
    unload_game();
    deinit();
    clear_defaults();
    free((void *)game.data);
    for (size_t j = 0; j < noptions; ++j) {
        if (!options[j].read) fprintf(stderr, "unused option %s\n", options[j].key);
        CHECK(options[j].read);
    }
    CHECK(write(self->done[1], "!", 1) == 1);
    _exit(0);
}

static void *shared(size_t size)
{
    void *p = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    CHECK(p != MAP_FAILED);
    return p;
}

static bool step(const struct side *s, char action)
{
    char reply;
    return write(s->go[1], &action, 1) == 1 && read(s->done[0], &reply, 1) == 1
        && reply == (action == 'q' ? '!' : '.');
}

static int check(struct side sides[2], unsigned t, char action)
{
    if (!step(&sides[0], action) || !step(&sides[1], action)) return 1;
    const struct record *a = sides[0].row, *b = sides[1].row;
    for (int k = 0; k < KINDS; ++k) {
        size_t n = a->used[k], m = b->used[k];
        if (n == m && !memcmp(a->data[k], b->data[k], n)) continue;
        size_t i = 0;
        while (i < n && i < m && a->data[k][i] == b->data[k][i]) ++i;
        fprintf(stderr, "mismatch frame=%u stream=%s offset=%zu old=%d new=%d sizes=%zu,%zu%s\n",
                t, names[k], i, i < n ? a->data[k][i] : -1, i < m ? b->data[k][i] : -1,
                n, m, action == 'r' ? " after reload" : "");
        return 3;
    }
    return 0;
}

static void clear(struct side sides[2])
{
    for (int i = 0; i < 2; ++i) memset(sides[i].row->used, 0, sizeof sides[i].row->used);
}

static int compare(struct side sides[2], unsigned count)
{
    struct record *a = sides[0].row;
    size_t last = 0;
    unsigned char *previous = malloc(room[VIDEO]);
    if (!previous) return 1;
    for (unsigned t = 1; t <= count; ++t) {
        int status = check(sides, t, 'p');
        if (status) return status;
        size_t n = a->used[VIDEO];
        if (n) {
            a->changes += last && (last != n || memcmp(previous, a->data[VIDEO], n));
            memcpy(previous, a->data[VIDEO], n);
            last = n;
        }
        size_t state_size = a->used[STATE];
        if (reload && t == count / 3)
            for (int i = 0; i < 2; ++i) {
                struct record *r = sides[i].row;
                memcpy(r->anchor, r->data[STATE], state_size);
                r->saved = state_size;
            }
        clear(sides);
        if (reload && t == 2 * count / 3) {
            // Each core reads the other's earlier position. The current one must
            // be different, and a reader that says yes without moving must fail.
            unsigned char *before = malloc(state_size);
            if (!before) return 1;
            memcpy(before, a->data[STATE], state_size);
            if (!memcmp(before, a->anchor, state_size)) {
                fputs("identical positions cannot test a reload\n", stderr);
                return 1;
            }
            status = check(sides, t, 'r');
            if (status) return status;
            if (!memcmp(before, a->data[STATE], state_size)) {
                fputs("reload left the position unchanged\n", stderr);
                return 1;
            }
            free(before);
            clear(sides);
        }
    }
    free(previous);
    return 0;
}

static void report(const struct record *a, unsigned count)
{
    CHECK(fault < 0 && a->pictures && a->pairs);
    CHECK(!active || (a->changes && a->nonzero && a->pressed));
    printf("{\"frames\":%u,\"pictures\":%" PRIu64 ",\"changes\":%u,\"duplicates\":%" PRIu64
           ",\"pairs\":%" PRIu64 ",\"nonzero\":%" PRIu64 ",\"queries\":%" PRIu64
           ",\"pressed\":%" PRIu64 ",\"state_bytes\":%zu,\"states\":%u,\"reload\":%u"
           ",\"ram_bytes\":%zu,\"battery_bytes\":%zu}\n",
           count, a->pictures, a->changes, a->duplicates, a->pairs, a->nonzero, a->queries,
           a->pressed, a->state_size, plain ? 0 : count + reload, (unsigned)reload,
           a->ram_size, a->battery_size);
}

int main(int argc, char **argv)
{
    if (argc < 5) {
        fputs("compare OLD.so NEW.so ROM FRAMES [--plain|--reload] [--active] [--set KEY=VALUE] "
              "[--fault video|audio|state|timing|ram|battery|reload|boundary]\n", stderr);
        return 2;
    }
    char *end;
    unsigned long count = strtoul(argv[4], &end, 10);
    CHECK(!*end && count && count <= 1000000);
    for (int i = 5; i < argc; ++i) {
        if (!strcmp(argv[i], "--plain")) plain = true;
        else if (!strcmp(argv[i], "--reload")) reload = true;
        else if (!strcmp(argv[i], "--active")) active = true;
        else if (!strcmp(argv[i], "--set") && i + 1 < argc) {
            char *key = argv[++i], *eq = strchr(key, '=');
            CHECK(eq && eq != key && eq[1] && noptions < sizeof options / sizeof *options);
            *eq = 0;
            options[noptions].key = key;
            options[noptions++].value = eq + 1;
        } else if (!strcmp(argv[i], "--fault") && i + 1 < argc && fault < 0) {
            ++i;
            for (int k = 0; k <= BOUNDARY; ++k)
                if (!strcmp(argv[i], names[k])) fault = k;
            CHECK(fault >= 0);
        } else return 2;
    }
    CHECK(!(reload && (plain || count < 3)) && !(plain && fault == STATE));
    CHECK(fault != NO_RELOAD || reload);
    CHECK(!(plain && (fault == RAM || fault == BATTERY)) && !(reload && fault == BATTERY));
    struct side sides[2];
    CHECK(signal(SIGPIPE, SIG_IGN) != SIG_ERR);
    for (int i = 0; i < 2; ++i) {
        struct side *s = &sides[i];
        s->row = shared(sizeof *s->row);
        for (int k = 0; k < KINDS; ++k) s->row->data[k] = shared(room[k]);
        if (reload) s->row->anchor = shared(room[STATE]);
        CHECK(!pipe(s->go) && !pipe(s->done));
    }
    for (int i = 0; i < 2; ++i) {
        sides[i].child = fork();
        CHECK(sides[i].child >= 0);
        if (sides[i].child) continue;
        for (int j = 0; j < 2; ++j) { close(sides[j].go[1]); close(sides[j].done[0]); }
        close(sides[!i].go[0]);
        close(sides[!i].done[1]);
        if (!i) fault = -1;
        player(argv[1 + i], argv[3], &sides[i], sides[!i].row);
    }
    for (int i = 0; i < 2; ++i) { close(sides[i].go[0]); close(sides[i].done[1]); }
    int result = compare(sides, count);
    struct record summary = *sides[0].row;
    for (int i = 0; i < 2; ++i) {
        int status;
        if (!step(&sides[i], 'q')) result = 1;
        CHECK(waitpid(sides[i].child, &status, 0) == sides[i].child);
        if (!WIFEXITED(status) || WEXITSTATUS(status)) {
            fprintf(stderr, "%s core failed (%x)\n", i ? "new" : "old", status);
            result = 1;
        }
    }
    if (!result) report(&summary, count);
    return result;
}
