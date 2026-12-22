// Offline lab only, see check-runahead.py. Two processes load the same core. One
// plays plainly and never touches a state. The other saves and restores around
// every frame the way the frontend does. The parent compares their bytes in
// lockstep. States are read in a throwaway fork, so reading one changes nothing.
#define _GNU_SOURCE
#define _DARWIN_C_SOURCE
#define BIRD_CORE_CALLBACKS
#include "core-probe.c"
#include <errno.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { VIDEO, AUDIO, BATTERY, RAM, STATE, KINDS };
static const char *const names[KINDS] = {"video", "audio", "battery", "ram", "state"};
static const size_t room[KINDS] = {4 << 20, 1 << 18, 1 << 20, 1 << 20, 16 << 20};
enum { PLAIN, RESTORE, AHEAD, PREEMPT };
static const char *const modes[] = {"plain", "restore", "ahead", "preempt"};

struct record { size_t size[KINDS]; unsigned width, height; };
struct side {
    struct record *now;
    unsigned char *data[KINDS];
    int go[2], done[2];
    pid_t pid;
};

static struct side *self;
static int av = RETRO_AV_ENABLE_AUDIO | RETRO_AV_ENABLE_VIDEO;
static bool special, discard;
static uint16_t *pad;
static uint16_t held;
static unsigned long asked;
static size_t capacity;

static __typeof__(&retro_run) core_run;
static __typeof__(&retro_serialize) core_save;
static __typeof__(&retro_unserialize) core_load;
static __typeof__(&retro_get_memory_data) memory;
static __typeof__(&retro_get_memory_size) memory_size;

// Gambatte puts the hour of loading in its state. The two sides load at slightly
// different moments, so give both the same one. Needs -rdynamic.
time_t time(time_t *t)
{
    if (t) *t = 1000000000;
    return 1000000000;
}

static bool setup(unsigned command, void *data)
{
    switch (command) {
    case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE:
        if (data) *(int *)data = av | (special ? RETRO_AV_ENABLE_FAST_SAVESTATES : 0);
        return true;
    case RETRO_ENVIRONMENT_GET_SAVESTATE_CONTEXT:
        if (data) *(int *)data = special ? RETRO_SAVESTATE_CONTEXT_RUNAHEAD_SAME_INSTANCE
                                         : RETRO_SAVESTATE_CONTEXT_NORMAL;
        return true;
    case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS:
        return true;
    default:
        return environment(command, data);
    }
}

static void poll_pad(void) {}

static int16_t read_pad(unsigned port, unsigned device, unsigned index, unsigned id)
{
    if (port || (device & RETRO_DEVICE_MASK) != RETRO_DEVICE_JOYPAD || index) return 0;
    ++asked;
    if (id == RETRO_DEVICE_ID_JOYPAD_MASK) return (int16_t)held;
    return id < 16 ? held >> id & 1 : 0;
}

// A repeated picture (no data) leaves the last one on the screen. That one may
// belong to buttons since taken back, so it counts as no picture on both sides.
static void show(const void *data, unsigned width, unsigned height, size_t pitch)
{
    if (!data || discard) return;
    CHECK(data != RETRO_HW_FRAME_BUFFER_VALID);
    size_t row = width * (format == RETRO_PIXEL_FORMAT_XRGB8888 ? 4u : 2u);
    CHECK(row * height <= room[VIDEO]);
    for (unsigned y = 0; y < height; ++y)
        memcpy(self->data[VIDEO] + y * row, (const char *)data + y * pitch, row);
    self->now->width = width;
    self->now->height = height;
    self->now->size[VIDEO] = row * height;
}

static size_t play(const int16_t *data, size_t count)
{
    size_t have = self->now->size[AUDIO], bytes = count * 4;
    if (discard) return count;
    CHECK(have + bytes <= room[AUDIO]);
    memcpy(self->data[AUDIO] + have, data, bytes);
    self->now->size[AUDIO] = have + bytes;
    return count;
}

static void play_one(int16_t l, int16_t r)
{
    int16_t pair[] = {l, r};
    play(pair, 1);
}

static void go(unsigned t, bool visible)
{
    held = pad[t];
    discard = !visible;
    if (visible) self->now->size[VIDEO] = 0;
    av = visible ? RETRO_AV_ENABLE_AUDIO | RETRO_AV_ENABLE_VIDEO : 0;
    run_frame(core_run);
    av = RETRO_AV_ENABLE_AUDIO | RETRO_AV_ENABLE_VIDEO;
    discard = false;
}

static void save(void *state) { CHECK(core_save(state, capacity)); }
static void load(const void *state) { CHECK(core_load(state, capacity)); }

static void capture(bool with_state)
{
    static const unsigned ids[] = {RETRO_MEMORY_SAVE_RAM, RETRO_MEMORY_SYSTEM_RAM};
    for (int i = 0; i < 2; ++i) {
        size_t n = memory_size(ids[i]);
        const void *p = memory(ids[i]);
        if (!p) n = 0;
        CHECK(n <= room[BATTERY + i]);
        if (n) memcpy(self->data[BATTERY + i], p, n);
        self->now->size[BATTERY + i] = n;
    }
    self->now->size[STATE] = 0;
    if (!with_state) return;
    fflush(NULL);
    pid_t child = fork();
    CHECK(child >= 0);
    if (!child) {
        special = false;
        memset(self->data[STATE], 0, capacity);
        _exit(core_save(self->data[STATE], capacity) ? 0 : 1);
    }
    int status;
    CHECK(waitpid(child, &status, 0) == child && WIFEXITED(status) && !WEXITSTATUS(status));
    self->now->size[STATE] = capacity;
}

static void turn(int from, int to)
{
    char c;
    CHECK(write(to, "x", 1) == 1);
    if (read(from, &c, 1) != 1) _exit(0);
}

static void player(const char *path, const char *file, int mode, unsigned frames,
                   bool fast, unsigned stride, unsigned shift, unsigned warm)
{
    char c;
    void *lib = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!lib) { fprintf(stderr, "%s\n", dlerror()); _exit(1); }
#define LOAD(fn) __typeof__(&retro_##fn) fn = dlsym(lib, "retro_" #fn); CHECK(fn)
    LOAD(get_system_info); LOAD(set_environment); LOAD(init); LOAD(set_video_refresh);
    LOAD(set_audio_sample); LOAD(set_audio_sample_batch); LOAD(set_input_poll);
    LOAD(set_input_state); LOAD(load_game); LOAD(run); LOAD(serialize_size);
    LOAD(serialize); LOAD(unserialize); LOAD(get_memory_data); LOAD(get_memory_size);
    LOAD(get_system_av_info);
    core_run = run; core_save = serialize; core_load = unserialize;
    memory = get_memory_data; memory_size = get_memory_size;
    struct retro_system_info info = {0};
    struct retro_system_av_info timing = {0};
    struct retro_game_info game = {.path = file};
    get_system_info(&info);
    provide_defaults = true;
    set_environment(setup);
    set_video_refresh(show);
    set_audio_sample(play_one);
    set_audio_sample_batch(play);
    set_input_poll(poll_pad);
    set_input_state(read_pad);
    init();
    game.data = read_file(file, &game.size);
    CHECK(load_game(&game));
    get_system_av_info(&timing);
    // The frontend asks for the size after a frame has run.
    go(0, false);
    capacity = serialize_size();
    CHECK(capacity && capacity <= room[STATE]);
    void *state = calloc(1, capacity);
    CHECK(state);
    // Both sides play the start of the game plainly.
    for (unsigned t = 1; t < warm; ++t) {
        go(0, true);
        self->now->size[AUDIO] = 0;
    }
    CHECK(read(self->go[0], &c, 1) == 1);
    for (unsigned t = 1; t <= frames; ++t) {
        // Running back captures before its visible frame, so plain is one behind.
        bool look = stride && (t + shift) % stride == 0;
        self->now->size[AUDIO] = 0;
        switch (mode) {
        case PLAIN:
            go(t, true);
            capture(look);
            break;
        case RESTORE:   // save, run, restore, run again
            special = fast;
            save(state);
            special = false;
            go(t, true);
            self->now->size[AUDIO] = 0;
            special = fast;
            load(state);
            special = false;
            go(t, true);
            capture(look);
            break;
        case AHEAD:     // runahead_run(), one frame, same instance
            go(t, false);
            special = fast;
            save(state);
            special = false;
            go(t, true);
            special = fast;
            load(state);
            special = false;
            capture(look);
            break;
        case PREEMPT:   // preempt_run(), one frame
            special = fast;
            if (t > 1 && pad[t] != pad[t - 1]) {
                load(state);
                go(t, false);
            }
            save(state);
            special = false;
            capture(look);
            go(t, true);
            break;
        }
        turn(self->go[0], self->done[1]);
    }
    if (self->now->size[VIDEO] && !asked) _exit(3);
    _exit(0);
}

static void *shared(size_t size)
{
    void *p = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    CHECK(p != MAP_FAILED);
    return p;
}

static struct { unsigned compared, different, frame; size_t offset, size; int want, got; } result[KINDS];

static void compare(int kind, const struct side *plain, const struct side *other, unsigned t)
{
    size_t a = plain->now->size[kind], b = other->now->size[kind], n = a < b ? a : b, i = 0;
    ++result[kind].compared;
    if (a == b && !memcmp(plain->data[kind], other->data[kind], a)) {
        result[kind].size = a;
        return;
    }
    if (result[kind].different++) return;
    while (i < n && plain->data[kind][i] == other->data[kind][i]) ++i;
    result[kind].frame = t;
    result[kind].offset = i;
    result[kind].size = a;
    result[kind].want = i < a ? plain->data[kind][i] : -1;
    result[kind].got = i < b ? other->data[kind][i] : -1;
}

static bool step(struct side *side)
{
    char c;
    return write(side->go[1], "x", 1) == 1 && read(side->done[0], &c, 1) == 1;
}

int main(int argc, char **argv)
{
    int mode = -1;
    if (argc == 10)
        for (int i = 0; i < 4; ++i)
            if (!strcmp(argv[3], modes[i])) mode = i;
    if (mode < 0) {
        fputs("check-runahead CORE ROM plain|restore|ahead|preempt FRAMES SEED FAST STATE_EVERY WARM KEYS\n", stderr);
        return 2;
    }
    unsigned frames = atoi(argv[4]), stride = atoi(argv[7]);
    bool fast = atoi(argv[6]);
    uint32_t seed = strtoul(argv[5], NULL, 0) | 1;
    CHECK(frames > 1 && frames < 1000000);
    // One more frame than played: running ahead looks one frame further.
    unsigned keys = strtoul(argv[9], NULL, 0);
    uint16_t *script = calloc(frames + 3, sizeof(*script));
    CHECK(script);
    unsigned changes = 0;
    for (unsigned t = 1, left = 30, tap = 0; t < frames + 3; ++t) {
        script[t] = script[t - 1];
        if (left--) continue;
        seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5;
        left = seed >> 24 & 15;                   // held for 1 to 16 frames
        if (tap) script[t] = script[t - 2];       // a one-frame tap, then back
        else script[t] = seed >> 8 & seed >> 3 & keys;  // few keys at a time
        tap = !tap && !(seed >> 28 & 3);
        if (tap) left = 0;
        changes += script[t] != script[t - 1];
    }
    struct side sides[2];
    for (int i = 0; i < 2; ++i) {
        sides[i].now = shared(sizeof(struct record));
        for (int k = 0; k < KINDS; ++k) sides[i].data[k] = shared(room[k]);
        CHECK(!pipe(sides[i].go) && !pipe(sides[i].done));
    }
    for (int i = 0; i < 2; ++i) {
        fflush(NULL);
        sides[i].pid = fork();
        CHECK(sides[i].pid >= 0);
        if (sides[i].pid) continue;
        for (int j = 0; j < 2; ++j) { close(sides[j].go[1]); close(sides[j].done[0]); }
        close(sides[!i].go[0]); close(sides[!i].done[1]);
        self = &sides[i];
        // Preemptive frames give the machine every button one frame sooner.
        pad = script + (!i && mode == PREEMPT);
        player(argv[1], argv[2], i ? mode : PLAIN, frames + 1, fast, stride,
               !i && mode == PREEMPT, atoi(argv[8]));
    }
    for (int i = 0; i < 2; ++i) { close(sides[i].go[0]); close(sides[i].done[1]); }
    struct side *plain = &sides[0], *other = &sides[1];
    uint64_t last = 0, sound = 0, battery = 0;
    unsigned pictures = 0, sounding = 0, writes = 0;
    bool ok = step(plain);
    for (unsigned t = 1; ok && t <= frames; ++t) {
        uint64_t h = mix(14695981039346656037ULL, plain->data[VIDEO], plain->now->size[VIDEO]);
        pictures += h != last;
        last = h;
        h = mix(14695981039346656037ULL, plain->data[AUDIO], plain->now->size[AUDIO]);
        sounding += h != sound;
        sound = h;
        h = mix(14695981039346656037ULL, plain->data[BATTERY], plain->now->size[BATTERY]);
        writes += h != battery;
        battery = h;
        bool state = stride && t % stride == 0;
        if (mode == PREEMPT) {
            // Taken before the visible frame, so it belongs to the plain frame before.
            ok = step(other);
            if (ok && script[t] == script[t + 1]) {
                compare(VIDEO, plain, other, t);
                compare(AUDIO, plain, other, t);
            }
            if (ok && t < frames) {
                // Hold the plain side at t while the other one captures t.
                static unsigned char *kept[KINDS];
                static size_t sizes[KINDS];
                struct side before = *plain;
                struct record past = *plain->now;
                if (t > 1) {
                    before.now = &past;
                    for (int k = BATTERY; k < KINDS; ++k) {
                        past.size[k] = sizes[k];
                        before.data[k] = kept[k];
                        if (k < STATE || state) compare(k, &before, other, t);
                    }
                }
                for (int k = BATTERY; k < KINDS; ++k) {
                    if (!kept[k]) CHECK(kept[k] = malloc(room[k]));
                    sizes[k] = plain->now->size[k];
                    memcpy(kept[k], plain->data[k], sizes[k]);
                }
                ok = step(plain);
            }
        } else if (mode == AHEAD) {
            ok = step(other);
            if (!ok) break;
            compare(BATTERY, plain, other, t);
            compare(RAM, plain, other, t);
            if (state) compare(STATE, plain, other, t);
            ok = step(plain);           // what it shows belongs to the next frame
            if (ok && script[t] == script[t + 1]) {
                compare(VIDEO, plain, other, t);
                compare(AUDIO, plain, other, t);
            }
        } else {
            ok = step(other);
            if (!ok) break;
            for (int k = 0; k < STATE; ++k) compare(k, plain, other, t);
            if (state) compare(STATE, plain, other, t);
            if (t < frames) ok = step(plain);
        }
    }
    for (int i = 0; i < 2; ++i) {
        int status;
        close(sides[i].go[1]);
        CHECK(waitpid(sides[i].pid, &status, 0) == sides[i].pid);
        if (!WIFEXITED(status) || WEXITSTATUS(status)) {
            fprintf(stderr, "%s side failed: %x\n", i ? argv[3] : "plain", status);
            return 1;
        }
    }
    CHECK(ok);
    printf("{\"frames\":%u,\"changes\":%u,\"pictures\":%u,\"sounds\":%u,\"battery_writes\":%u",
           frames, changes, pictures, sounding, writes);
    for (int k = 0; k < KINDS; ++k) {
        printf(",\"%s\":{\"compared\":%u,\"different\":%u,\"bytes\":%zu", names[k],
               result[k].compared, result[k].different, result[k].size);
        if (result[k].different)
            printf(",\"frame\":%u,\"offset\":%zu,\"plain\":%d,\"got\":%d", result[k].frame,
                   result[k].offset, result[k].want, result[k].got);
        printf("}");
    }
    puts("}");
    return 0;
}
