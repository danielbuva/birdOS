// SPDX-License-Identifier: GPL-3.0-or-later
/* Saves of the small player. The rules are not here: bird-save.h, bird-pair.h,
 * bird-close.h, bird-handover.h and bird-resume.h are the files RetroArch is built
 * with, unchanged, and what stands around them gives them the names they use there.
 * So a battery file, a state and a claim mean the same in both programs, and
 * RetroArch's writer puts the claim on the card.
 *
 * All of it runs on the main thread, but for reading the state at the start, writing a
 * chosen slot and writing the battery file every ten seconds. */
#ifndef PLAY_SAVES_H
#define PLAY_SAVES_H
#include <limits.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stddef.h>
#include <sys/param.h>     /* MIN, which RetroArch has of its own */
#include "play-core.h"

/* ---- What RetroArch has around them ---- */
#define PATH_MAX_LENGTH 4096
#define RETRO_VFS_FILE_ACCESS_READ 1
#define RETRO_VFS_FILE_ACCESS_WRITE 2
#define RARCH_PATH_CONTENT 0
#define RUNLOOP_FLAG_USE_SRAM 1
#define ARRAY_SIZE(a) (sizeof(a) / sizeof(*(a)))
#define RARCH_LOG(...) ((void)(play_talks && fprintf(stderr, __VA_ARGS__)))
#define RARCH_WARN(...) fprintf(stderr, __VA_ARGS__)
#define RARCH_ERR(...) fprintf(stderr, __VA_ARGS__)
#define configuration_set_int(s, var, value) ((void)(s), (var) = (value))
#define runloop_msg_queue_push(msg, length, priority, frames, ...) play_say(msg, (frames) * 1000 / 60)
enum { MSG_FAILED_TO_SAVE_SRAM, MSG_SAVED_SUCCESSFULLY_TO, MSG_FAILED_TO_LOAD_STATE };
static const char *msg_hash_to_str(int id)
{
    static const char *const texts[] = { "Failed to save SRAM", "Saved successfully to", "Failed to load state from" };
    return texts[id];
}

typedef struct { void *data; size_t size; unsigned id; } retro_ctx_memory_info_t;
struct ram_type { const char *path; int type; };
/* The values the fit check insists on (play-fit.h), so no other can be meant. */
typedef struct {
    struct { bool save_file_compression, savestate_file_compression, block_sram_overwrite, savestate_auto_index, notification_show_save_state; } bools;
    struct { unsigned savestate_max_keep; } uints;
    struct { int state_slot; } ints;
} settings_t;
static settings_t play_settings = { .bools = { .savestate_file_compression = true, .notification_show_save_state = true } };
static struct { char savefile_dir[PATH_MAX_LENGTH]; unsigned flags; void *lib_handle; } play_loop = { .flags = RUNLOOP_FLAG_USE_SRAM };
struct string_list { size_t size; struct { char *data; struct { int i; } attr; } elems[2]; };
static struct string_list play_save_files, *task_save_files = &play_save_files;
static const char *play_content;
static char play_state[PATH_MAX_LENGTH - 64];        /* slot 0. The others are longer */
#define config_get_ptr() (&play_settings)
#define runloop_state_get_ptr() (&play_loop)
#define path_get(what) play_content
static const char *path_basename(const char *path) { const char *s = strrchr(path, '/'); return s ? s + 1 : path; }
#define runloop_environment_cb(command, data) environment(command, data)
#define core_get_system_info(to) (*(to) = core.info)
#define core_reset() core.reset()
#define dylib_proc(lib, name) dlsym(lib, name)
static bool core_get_memory(retro_ctx_memory_info_t *mem)
{
    mem->data = core.get_memory_data(mem->id);
    mem->size = core.get_memory_size(mem->id);
    return true;
}
static bool content_get_memory(retro_ctx_memory_info_t *mem, struct ram_type *ram, unsigned slot)
{
    ram->type = task_save_files->elems[slot].attr.i;
    ram->path = task_save_files->elems[slot].data;
    mem->id = ram->type;
    core_get_memory(mem);
    return mem->data && mem->size;
}

/* bird-pair.h has its own SHA-256 for the handheld. Host tests use this one. */
#ifndef __aarch64__
static void sha256_hash(char *out, const uint8_t *data, size_t size);
#endif

/* The battery writer, as bird_autosave_pause and _resume know it. */
#define HAVE_DYNAMIC
#define HAVE_THREADS
enum { CMD_EVENT_AUTOSAVE_INIT };
static struct { bool list; } autosave_state;
static void autosave_stop(bool last);
static void command_event(int what, void *data);

#ifndef PLAY_ROOT       /* tests only (play-fit.h) */
#define PLAY_ROOT ""
#endif
#define BIRD_KEPT_ROW PLAY_ROOT "/storage/bird-data/Bird/dev/in-game-saves"
#define BIRD_TITLE_STATE PLAY_ROOT "/storage/bird-data/Bird/state/"
#include "pair-api.h"       /* cut from bird-pair.patch and bird-resume.patch by build.sh */
#include "resume-api.h"

/* A picture beside a state. Only the final one goes to the writer. */
struct bird_image { uint32_t size, width, height, pitch, out_width, out_height, format, bgr24; };
struct screenshot_task_state { const uint8_t *frame; unsigned width, height, format; size_t pitch; };
static struct screenshot_task_state play_frame;     /* the core's last picture, as RetroArch keeps it */
static unsigned pixel_size(unsigned format) { return format == RETRO_PIXEL_FORMAT_XRGB8888 ? 4 : 2; }

static bool bird_thumbnail_describe(const struct screenshot_task_state *s, const char *path, struct bird_image *i)
{
    (void)path;
    if (!s->frame || !s->width || !s->height)
        return false;
    *i = (struct bird_image){ .width = s->width, .height = s->height, .out_width = s->width, .out_height = s->height,
                              .pitch = s->width * pixel_size(s->format), .format = s->format };
    i->size = i->pitch * i->height;
    return true;
}

/* From the last row up: that is how RetroArch's writer reads it. */
static bool bird_thumbnail_pack(const struct screenshot_task_state *s, const struct bird_image *i, int fd)
{
    uint8_t *all = malloc(i->size), *to = all;
    if (!all)
        return false;
    for (unsigned y = i->height; y--; to += i->pitch)
        memcpy(to, s->frame + y * s->pitch, i->pitch);
    size_t done = 0;
    for (ssize_t n; done < i->size; done += n)
        if ((n = write(fd, all + done, i->size - done)) <= 0) {
            if (n < 0 && errno == EINTR)
                n = 0;
            else
                break;
        }
    free(all);
    return done == i->size;
}
/* Only the writer's: nobody here runs bird_write_save(). */
static bool bird_thumbnail_write(const char *p, const struct bird_image *i, const void *d, const char *n)
{ (void)p; (void)i; (void)d; (void)n; return false; }

static bool dump_to_file_desperate(const void *data, size_t size, unsigned type)
{
    char path[96];
    snprintf(path, sizeof(path), "/storage/.config/retroarch/RetroArch-recovery-%u-%lld", type, (long long)time(NULL));
    int fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0644);
    bool ok = fd >= 0 && write(fd, data, size) == (ssize_t)size && !fsync(fd);
    if (fd >= 0)
        close(fd);
    return ok;
}

#include "bird-save.h"
#include "bird-slots.h"
#include "bird-pair.h"
/* The film beside a state (docs/LAST_TIME.md) is RetroArch's alone. */
#define bird_recap_leave(claim) ((void)0)
#define bird_recap_pass(claim, path, state) ((void)0)
#define bird_recap_films() 0
#define bird_recap_ready(loaded) ((void)0)
#include "bird-handover.h"

typedef struct { pthread_t thread; atomic_bool done; } retro_task_t;
typedef struct { void *data; int64_t size, bytes_read; struct bird_pair *pair; intfstream_t *stream; } load_task_data_t;
static unsigned pending_loads;
#include "bird-resume.h"

#ifndef __aarch64__
#include "play-sha256.h"
#endif

/* ---- A state: RASTATE, the core's own bytes, END ---- */

static struct { void *data; size_t size; } undo_load;
static struct { int fd; off_t length; char path[PATH_MAX_LENGTH]; } undo_save = { .fd = -1 };

static void *state_take(size_t *size)
{
    size_t core_size = core.serialize_size();
    uint8_t *data = core_size && core_size < INT32_MAX ? malloc(24 + BIRD_PAD(core_size)) : NULL;
    if (!data)
        return NULL;
    memcpy(data, "RASTATE\1MEM ", 12);
    put32(data + 12, (uint32_t)core_size);
    if (!core.serialize(data + 16, core_size)) {
        free(data);
        return NULL;
    }
    memset(data + 16 + core_size, 0, BIRD_PAD(core_size) - core_size);
    memcpy(data + 16 + BIRD_PAD(core_size), "END \0\0\0", 8);
    *size = 24 + BIRD_PAD(core_size);
    return data;
}

static bool state_give(const void *data, size_t size)
{
    const uint8_t *p = data, *end = p + size;
    if (size < 8 || memcmp(p, "RASTATE\1", 8))
        return size && core.unserialize(data, size);        /* older than the container */
    for (p += 8; end - p >= 8;) {
        uint32_t n = get32(p + 4);
        const bool memory = !memcmp(p, "MEM ", 4);
        if (!memcmp(p, "END ", 4) || n > (size_t)(end - p - 8))
            break;
        if (memory)
            return core.unserialize(p + 8, n);
        p += 8;
        if (BIRD_PAD(n) > (size_t)(end - p))
            break;
        p += BIRD_PAD(n);
    }
    return false;
}

static void content_load_state_cb(retro_task_t *task, void *record, void *user, const char *error)
{
    load_task_data_t *data = record;
    (void)task; (void)user; (void)error;
    if (bird_resume_applying && state_give(data->data, data->size))
        bird_resume_reset();
    data->pair = NULL;      /* the caller's */
    bird_resume_discard(data);
}

/* ---- The battery file, every ten seconds ---- */

/* A game may take seconds for one save: a PlayStation sends its memory card 128 bytes at a time. So what
 * changed is looked at again after a second's worth of pictures, and written once the game leaves it
 * alone. Pictures, because the in-game menu stops the game in the middle of a save too. */
enum { BATTERY_SECONDS = 10, BATTERY_PICTURES = 60 };
static struct {
    pthread_t thread;
    bool running, told;
    atomic_bool done;
    int64_t next;       /* CLOCK_MONOTONIC, seconds */
    unsigned pictures;  /* until another look at a changed part */
    /* changed: not given to the writer yet. write: the writer's */
    struct {
        void *data;
        size_t size;
        const char *path;
        bool changed, write, bad, protect;
        unsigned looks;
        struct bird_ram_watch watch;
    } part[2];
} battery;

static int64_t seconds(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec;
}

static void *battery_write(void *unused)
{
    (void)unused;
    for (int i = 0; i < 2; i++)
        if (battery.part[i].write) {
            battery.part[i].bad = !bird_ram_write(battery.part[i].path, battery.part[i].data,
                battery.part[i].size, false, NULL, battery.part[i].protect);
            battery.part[i].protect &= battery.part[i].bad;
        }
    atomic_store(&battery.done, true);
    return NULL;
}

/* RetroArch's bird_ram_told(): once when the card refuses, once when it has the save. */
static void battery_tell(void)
{
    const bool bad = battery.part[0].bad || battery.part[1].bad;
    if (bad == battery.told)
        return;
    battery.told = bad;
    const char *text = bad ? "The card didn't store this game's save. Trying again." : "This game's save is on the card now.";
    RARCH_WARN("[SRAM] %s\n", text);
    play_say(text, bad ? 6000 : 3000);
}

static void battery_join(void)
{
    if (!battery.running)
        return;
    pthread_join(battery.thread, NULL);
    battery.running = false;
    /* If a paused copy was refused, require a full confirmation
     * interval in the game before trying an ordinary write. */
    if (battery.part[0].protect || battery.part[1].protect)
        battery.pictures = BATTERY_PICTURES;
    battery_tell();
}

/* Copy between pictures so the writer needs no lock on the core. A part
 * is ready when quiet or when it keeps changing the same bytes. */
static bool battery_copy(bool paused)
{
    bool any = false;
    for (unsigned i = 0; i < task_save_files->size; i++) {
        struct ram_type ram;
        retro_ctx_memory_info_t mem;
        bool moved = false, repeats = false;
        battery.part[i].write = false;
        if (!content_get_memory(&mem, &ram, i))
            continue;
        if (battery.part[i].size != mem.size) {
            void *room = realloc(battery.part[i].data, mem.size);
            if (!room)
                continue;
            battery.part[i].data = room;
            battery.part[i].size = mem.size;
            battery.part[i].looks = 0;
            moved = true;
        }
        if (moved || memcmp(battery.part[i].data, mem.data, mem.size)) {
            if (!moved)
                repeats = bird_ram_repeats(battery.part[i].data, mem.data, mem.size,
                    battery.part[i].looks, &battery.part[i].watch);
            memcpy(battery.part[i].data, mem.data, mem.size);
            battery.part[i].path = ram.path;
            battery.part[i].changed = moved = true;
        }
        battery.part[i].write = (battery.part[i].changed || battery.part[i].bad) && (paused || !moved || repeats);
        if (battery.part[i].write)
            battery.part[i].protect = paused;
        battery.part[i].changed &= !battery.part[i].write;
        if (battery.part[i].changed)
            battery.part[i].looks++;
        else
            battery.part[i].looks = 0;
        any |= battery.part[i].write;
    }
    return any;
}

static bool battery_ready(void)
{
    if (!autosave_state.list)
        return false;
    if (battery.running) {
        if (!atomic_load(&battery.done))
            return false;
        battery_join();
    }
    return true;
}

static void battery_start(bool paused)
{
    const bool any = battery_copy(paused);
    battery.pictures = battery.part[0].changed || battery.part[1].changed ? BATTERY_PICTURES : 0;
    atomic_store(&battery.done, false);
    if (any && !(battery.running = !pthread_create(&battery.thread, NULL, battery_write, NULL))) {
        battery_write(NULL);
        if (battery.part[0].protect || battery.part[1].protect)
            battery.pictures = BATTERY_PICTURES;
        battery_tell();
    }
}

/* Between two pictures. */
static void battery_step(void)
{
    if (!battery_ready())
        return;
    if (battery.pictures) {
        if (--battery.pictures)
            return;
    } else {
        int64_t now = seconds();
        if (now < battery.next)
            return;
        battery.next = now + BATTERY_SECONDS;
    }
    battery_start(false);
}

/* We own the menu loop and know when the game stops. Its normal poll
 * supplies the clock. No extra timer or checks on the playing path. */
enum { BATTERY_PAUSE = 8 };
struct battery_pause { int64_t due; bool tried; };

static void battery_menu(struct battery_pause *pause, int64_t now)
{
    if (!battery_ready() || now < pause->due)
        return;
    if (pause->tried && !battery.part[0].bad && !battery.part[1].bad)
        return;
    battery_start(true);
    battery.next = seconds() + BATTERY_SECONDS;
    pause->tried = true;
    pause->due = now + BATTERY_SECONDS * 1000000000LL;
}

static void autosave_stop(bool last)
{
    (void)last;
    battery_join();
    autosave_state.list = false;
}

static void command_event(int what, void *data)
{
    (void)what; (void)data;
    /* From here on only what the game changes is written. After an older state was loaded
     * the card has the newer battery file, and keeps it until the game saves. */
    battery.pictures = 0;
    battery_copy(false);
    for (unsigned i = 0; i < 2; i++) {
        battery.part[i].looks = 0;
        battery.part[i].changed = battery.part[i].protect = false;
        battery.part[i].bad = i < task_save_files->size && battery.part[i].size &&
            bird_ram_retry(i, battery.part[i].data, battery.part[i].size);
    }
    autosave_state.list = true;
    battery.next = seconds() + BATTERY_SECONDS;
}

/* ---- Opening ---- */

/* RetroArch's content_load_ram_file(). */
static void battery_load(void)
{
    for (unsigned i = 0; i < task_save_files->size; i++) {
        struct ram_type ram;
        retro_ctx_memory_info_t mem;
        struct stat st;
        void *data;
        int64_t size;
        if (!content_get_memory(&mem, &ram, i) || bird_absent(ram.path))
            continue;
        if (rzipstream_read_file(ram.path, &data, &size)) {
            memcpy(mem.data, data, (size_t)size < mem.size ? (size_t)size : mem.size);
            free(data);
            continue;
        }
        if (!stat(ram.path, &st) && !st.st_size)
            continue;
        const char *text = "The battery save couldn't be read. It is kept next to the new one.";
        if (!bird_set_aside(ram.path)) {
            bird_blocked = true;
            text = "The battery save couldn't be read. This session won't be saved.";
        }
        RARCH_ERR("[SRAM] %s\n", text);
        play_say(text, 6000);
    }
}

/* After the game is loaded. false: no place for the names. */
static bool saves_open(const char *content, const char *saves, const char *states)
{
    static char file[2][PATH_MAX_LENGTH];
    const char *name = path_basename(content), *dot = strrchr(name, '.');
    int stem = dot && dot > name ? (int)(dot - name) : (int)strlen(name);
    play_content = content;
    if ((size_t)snprintf(play_loop.savefile_dir, sizeof(play_loop.savefile_dir), "%s", saves) >= sizeof(play_loop.savefile_dir) ||
        (size_t)snprintf(file[0], sizeof(*file), "%s/%.*s%s", saves, stem, name, bird_ram_extension()) >= sizeof(*file) ||
        (size_t)snprintf(file[1], sizeof(*file), "%s/%.*s.rtc", saves, stem, name) >= sizeof(*file) ||
        (size_t)snprintf(play_state, sizeof(play_state) - 16, "%s/%.*s.state", states, stem, name) >= sizeof(play_state) - 16)
        return false;
    play_loop.lib_handle = core.lib;
    play_save_files.elems[0].data = file[0];
    play_save_files.elems[0].attr.i = RETRO_MEMORY_SAVE_RAM;
    play_save_files.elems[1].data = file[1];
    play_save_files.elems[1].attr.i = RETRO_MEMORY_RTC;
    play_save_files.size = 2;
    bird_pair_reset();
    return true;
}

static void state_path(char *path, size_t size, int slot)
{
    if (slot < 0)
        snprintf(path, size, "%s.auto", play_state);
    else if (slot)
        snprintf(path, size, "%s%d", play_state, slot);
    else
        snprintf(path, size, "%s", play_state);
}

static void *resume_work(void *data)
{
    load_task_data_t *load = data;
    load->data = intfstream_take(load->stream, &load->size);
    load->bytes_read = load->data ? load->size : 0;
    if (load->data)
        bird_pair_check(load->pair, load->data, load->size);
    atomic_store(&resume_task->done, true);
    return NULL;
}

/* The state it was left with is read while the core runs its first two pictures. */
static load_task_data_t *resume_load;
static void resume_begin(void)
{
    static retro_task_t task;
    char path[PATH_MAX_LENGTH];
    state_path(path, sizeof(path), -1);
    if (bird_state_none(path))
        return;
    if (bird_title_wanted(play_content)) {
        bird_title_start();
        return;
    }
    bird_resume = BIRD_RESUME_FAILED;
    if (bird_blocked || !core.serialize_size() || !(resume_load = calloc(1, sizeof(*resume_load))))
        return;
    if (!(resume_load->pair = bird_pair_new()) || !(resume_load->stream = bird_state_open(path))) {
        /* A later exit must not write over what couldn't be read. */
        bird_resume_discard(resume_load);
        resume_load = NULL;
        return;
    }
    snprintf(resume_path, sizeof(resume_path), "%s", path);
    resume_task = &task;
    pending_loads++;
    bird_resume = BIRD_RESUME_READING;
    atomic_store(&task.done, false);
    if (pthread_create(&task.thread, NULL, resume_work, resume_load)) {
        task.thread = pthread_self();
        resume_work(resume_load);
    }
}

/* Its bytes are in memory. They still go into the core only through bird_resume_apply(). */
static void resume_join(void)
{
    if (bird_resume != BIRD_RESUME_READING)
        return;
    if (!pthread_equal(resume_task->thread, pthread_self()))
        pthread_join(resume_task->thread, NULL);
    bird_resume_read(resume_task, resume_load, NULL, NULL);
}

/* ---- Slots ---- */

static uint8_t *png_chunk(uint8_t *to, const char *type, const void *data, uint32_t size)
{
    uint32_t v = __builtin_bswap32(size);
    memcpy(to, &v, 4);
    memcpy(to + 4, type, 4);
    if (data)
        memcpy(to + 8, data, size);
    v = __builtin_bswap32((uint32_t)crc32_z(0, to + 4, size + 4));
    memcpy(to + 8 + size, &v, 4);
    return to + 12 + size;
}

/* The picture the menu shows beside a slot. */
static bool png_write(const char *state, const struct screenshot_task_state *s)
{
    const size_t row = 1 + (size_t)s->width * 3, raw = row * s->height;
    uLongf packed = compressBound(raw);
    char path[PATH_MAX_LENGTH + 16];
    uint8_t *all = malloc(raw), *out = malloc(packed + 64), *p = all, *end;
    uint8_t head[13] = { 0, 0, s->width >> 8, s->width, 0, 0, s->height >> 8, s->height, 8, 2, 0, 0, 0 };
    bool ok = all && out;
    for (unsigned y = 0; ok && y < s->height; y++) {
        const uint8_t *from = s->frame + y * s->pitch;
        *p++ = 0;
        for (unsigned x = 0; x < s->width; x++, p += 3) {
            if (s->format == RETRO_PIXEL_FORMAT_XRGB8888) {
                p[0] = from[x * 4 + 2]; p[1] = from[x * 4 + 1]; p[2] = from[x * 4];
                continue;
            }
            unsigned c = from[x * 2] | from[x * 2 + 1] << 8, b = c & 31;
            const bool six = s->format == RETRO_PIXEL_FORMAT_RGB565;
            unsigned r = c >> (six ? 11 : 10) & 31, g = c >> 5 & (six ? 63 : 31);
            p[0] = r << 3 | r >> 2; p[1] = six ? g << 2 | g >> 4 : g << 3 | g >> 2; p[2] = b << 3 | b >> 2;
        }
    }
    ok = ok && compress2(out + 41, &packed, all, raw, 1) == Z_OK;
    if (ok) {
        memcpy(out, "\x89PNG\r\n\x1a\n", 8);
        end = png_chunk(out + 8, "IHDR", head, sizeof(head));
        end = png_chunk(end, "IDAT", NULL, (uint32_t)packed);
        end = png_chunk(end, "IEND", NULL, 0);
        snprintf(path, sizeof(path), "%s.png", state);
        ok = bird_save_buffer(path, out, end - out, false);
    }
    free(all);
    free(out);
    return ok;
}

/* With automatic numbers each state gets a place of its own (bird-slots.h). The slot in
 * the settings is the one somebody looks at. */
static struct bird_slots play_slots = { -1, 0 };
static bool slots_known;
static void slots_find(void)
{
    if (!slots_known && play_settings.bools.savestate_auto_index) {
        const int last = bird_slots_start(&play_slots, play_state, play_settings.uints.savestate_max_keep);
        play_settings.ints.state_slot = last < 0 ? 0 : last;
    }
    slots_known = true;
}

static bool slot_delete(const char *path)
{
    struct stat st;
    return !lstat(path, &st) && S_ISREG(st.st_mode) && st.st_nlink == 1 && st.st_mode & 0222 && !unlink(path);
}

/* A new state is on the card. */
static void slot_saved(int slot)
{
    const unsigned keep = play_settings.uints.savestate_max_keep;
    char path[PATH_MAX_LENGTH + 16];
    play_settings.ints.state_slot = slot;
    const int oldest = bird_slots_saved(&play_slots, play_state, keep, slot);
    if (oldest < 0)
        return;
    state_path(path, sizeof(path), oldest);
    if (slot_delete(path))
        slot_delete(strcat(path, ".png"));
}

static struct {
    pthread_t thread;
    bool running, ok, next;
    atomic_bool done;
    int slot;
    char path[PATH_MAX_LENGTH];
    void *data;
    size_t size;
    struct screenshot_task_state picture;
    struct bird_previous before;
} slot_job;

static void *slot_write(void *unused)
{
    (void)unused;
    struct bird_save *save = bird_save_begin(slot_job.path, true);
    slot_job.ok = bird_save_end(save, bird_save_chunk(save, slot_job.data, slot_job.size), &slot_job.before);
    if (slot_job.ok && slot_job.picture.frame && !png_write(slot_job.path, &slot_job.picture))
        RARCH_WARN("[State] No picture for \"%s\".\n", slot_job.path);
    atomic_store(&slot_job.done, true);
    return NULL;
}

static void undo_save_forget(void)
{
    if (undo_save.fd >= 0)
        close(undo_save.fd);
    undo_save.fd = -1;
}

static bool saves_supported(void)
{
    static int known;
    if (!known)
        known = core.serialize_size() ? 1 : -1;
    return known > 0;
}

static void slot_finish(bool wait)
{
    char text[64];
    if (!slot_job.running || (!wait && !atomic_load(&slot_job.done)))
        return;
    pthread_join(slot_job.thread, NULL);
    slot_job.running = false;
    free(slot_job.data);
    free((void *)slot_job.picture.frame);
    /* A file that was replaced can come back, also when the new one may not last. */
    if (slot_job.before.fd >= 0 || (slot_job.ok && !strcmp(slot_job.path, undo_save.path))) {
        undo_save_forget();
        undo_save.fd = slot_job.before.fd;
        undo_save.length = slot_job.before.length;
        strcpy(undo_save.path, slot_job.path);
    }
    if (slot_job.slot < 0)
        snprintf(text, sizeof(text), "Saved state to slot: Auto.");
    else
        snprintf(text, sizeof(text), "Saved state to slot: %d.", slot_job.slot);
    play_say(slot_job.ok ? text : "Failed to save state.", slot_job.ok ? 1000 : 3000);
    if (slot_job.ok && slot_job.next)
        slot_saved(slot_job.slot);
}

static void slot_save(int slot)
{
    const unsigned keep = play_settings.uints.savestate_max_keep;
    slot_finish(true);
    slots_find();
    slot_job.next = play_settings.bools.savestate_auto_index;
    if (slot_job.next && (slot = bird_slots_next(&play_slots, play_state, keep)) < 0) {
        play_say("The card couldn't be read. The state wasn't saved.", 6000);   /* it might replace an older one */
        return;
    }
    if (!(slot_job.data = state_take(&slot_job.size))) {
        play_say("Failed to save state.", 3000);
        return;
    }
    state_path(slot_job.path, sizeof(slot_job.path), slot);
    slot_job.slot = slot;
    slot_job.before = (struct bird_previous){ -1, 0 };
    slot_job.picture = play_frame;
    uint8_t *copy = play_frame.frame ? malloc(play_frame.pitch * play_frame.height) : NULL;
    if (copy)       /* the last row may end before its pitch does */
        for (unsigned y = 0; y < play_frame.height; y++)
            memcpy(copy + y * play_frame.pitch, play_frame.frame + y * play_frame.pitch,
                   play_frame.width * pixel_size(play_frame.format));
    slot_job.picture.frame = copy;
    atomic_store(&slot_job.done, false);
    slot_job.running = !pthread_create(&slot_job.thread, NULL, slot_write, NULL);
    if (!slot_job.running) {
        free(slot_job.data);
        free(copy);
        play_say("Failed to save state.", 3000);
    }
}

/* The machine and the save to go back to, in memory and on the card (bird-kept.h). */
static void undo_keep(void *data, size_t size, const struct bird_record *before)
{
    char automatic[PATH_MAX_LENGTH];
    state_path(automatic, sizeof(automatic), -1);
    bird_unload_keep(automatic, data, size, before);
    bird_unload_free(undo_load.data);
    undo_load.data = data;
    undo_load.size = size;
}

/* RetroArch's bird_load_manual(): publish the cartridge first, and go all the way back
 * when the core refuses. `back`: somebody goes back, so the save goes on the card as well. */
static bool state_load(const void *data, size_t size, bool undo, bool back)
{
    size_t length = 0;
    void *candidate;
    struct bird_record *before;
    bool ok;
    if (!data || !size || !(candidate = state_take(&length)))
        return false;
    if (!(before = bird_slot_begin())) {
        free(candidate);
        return false;
    }
    back = back && !bird_slot_was_held(undo ? NULL : data, size);
    if (undo)
        bird_slot_undo_battery();
    else if (!bird_slot_battery(data, size)) {
        bird_slot_end(before, false);
        free(candidate);
        return false;
    }
    ok = state_give(data, size) && bird_slot_hold();
    if (!ok) {
        bird_record_restore(before);
        if (!state_give(candidate, length)) {
            RARCH_ERR("[State] Could not roll back. Resetting with the current cartridge.\n");
            core.reset();
            bird_resume_reset();
            bird_resume = BIRD_RESUME_FAILED;
        }
    } else {
        undo_keep(candidate, length, before);
        candidate = NULL;
        if (bird_resume != BIRD_RESUME_FAILED || !*resume_path)
            bird_resume_reset();
    }
    bird_slot_end(before, ok);
    if (ok && back)
        bird_slot_restored();
    core.options_changed = true;    /* a state can bring old options back */
    free(candidate);
    return ok;
}

/* The chosen place, which a save that still runs may be about to change. */
static void slot_load(void)
{
    char path[PATH_MAX_LENGTH], text[64];
    void *data = NULL;
    int64_t size = 0;
    slot_finish(true);
    slots_find();
    const int slot = play_settings.ints.state_slot;
    state_path(path, sizeof(path), slot);
    bool ok = rzipstream_read_file(path, &data, &size) && state_load(data, size, false, false);
    free(data);
    if (slot < 0)
        snprintf(text, sizeof(text), "Loaded state from slot: Auto.");
    else
        snprintf(text, sizeof(text), "Loaded state from slot: %d.", slot);
    play_say(ok ? text : "Failed to load state.", ok ? 1000 : 3000);
}

/* Undo load, from memory or from before this session, or the resume point that a start at the
 * title screen left alone. NULL: neither. */
static const char *unload_path(char *path, size_t room)
{
    char automatic[PATH_MAX_LENGTH];
    state_path(automatic, sizeof(automatic), -1);
    return bird_beside_auto(path, room, automatic, "unload") && !access(path, F_OK) ? path : NULL;
}
static const char *left_path(char *path, size_t room)
{
    char automatic[PATH_MAX_LENGTH];
    state_path(automatic, sizeof(automatic), -1);
    return bird_title_left(path, room, automatic) ? path : NULL;
}

static bool path_load(const char *path, bool back)
{
    int64_t size = 0;
    slot_finish(true);
    void *data = path ? intfstream_take(bird_state_open(path), &size) : NULL;
    bool ok = data && state_load(data, size, false, back);
    free(data);
    return ok;
}

static void slot_undo_load(void)
{
    char path[PATH_MAX_LENGTH];
    bool ok = undo_load.data ? state_load(undo_load.data, undo_load.size, true, true) :
              path_load(unload_path(path, sizeof(path)), true);
    play_say(ok ? "Undid load state." : "Failed to undo load state.", 2000);
}

static void left_load(void)
{
    char path[PATH_MAX_LENGTH];
    bool ok = path_load(left_path(path, sizeof(path)), false);
    play_say(ok ? "Loaded state from slot: Auto." : "Failed to load state.", ok ? 1000 : 3000);
}

/* RetroArch's content_load_game_save(). */
static void game_save_load(int place)
{
    size_t length = 0;
    struct bird_record *before;
    slot_finish(true);
    void *candidate = saves_supported() ? state_take(&length) : NULL;
    bool ok = false;
    if ((candidate || !saves_supported()) && (before = bird_slot_begin())) {
        if ((ok = bird_game_save_apply(place))) {
            undo_keep(candidate, length, before);
            candidate = NULL;
        }
        bird_slot_end(before, ok);
        if (ok)
            bird_slot_restored();
    }
    free(candidate);
    if (!ok)
        play_say("This in-game save couldn't be loaded.", 3000);
}

static void slot_undo_save(void)
{
    slot_finish(true);
    uint8_t *old = undo_save.fd >= 0 && undo_save.length > 0 ? malloc(undo_save.length) : NULL;
    bool ok = old && pread(undo_save.fd, old, undo_save.length, 0) == undo_save.length &&
              bird_save_buffer(undo_save.path, old, undo_save.length, false);
    free(old);
    if (ok)
        undo_save_forget();
    play_say(ok ? "Restored old save state." : "Failed to undo save state.", 2000);
}

/* ---- The end ---- */

/* Would the card take the state of this moment, and the battery and picture that go with it? A
 * game that goes on in RetroArch is closed before its state is written, and a full card would
 * then end it. So as many bytes are written and flushed beside the state first, and removed. */
static bool saves_fit(void)
{
    enum { ROOM = 256 * 1024 };
    char path[PATH_MAX_LENGTH + 4];
    size_t size = 0;
    uint8_t *data = state_take(&size), *more = data ? realloc(data, size + ROOM) : NULL;
    bool ok = false;
    if (more) {
        memset((data = more) + size, 0, ROOM);
        state_path(path, PATH_MAX_LENGTH, -1);
        strcat(path, ".try");
        ok = bird_save_buffer(path, data, size + ROOM, false);
        unlink(path);
    }
    free(data);
    return ok;
}

/* Everything of the game is safe when this returns true: on the card, or in this game's
 * claim for the writer. After bird_save_closing(). The core is closed before anything is named, because some write
 * files of their own while they close (bird-pair.h). */
static bool saves_close(bool automatic)
{
    char path[PATH_MAX_LENGTH];
    struct bird_record *record;
    void *data = NULL;
    size_t size = 0;
    slot_finish(true);
    resume_join();
    /* A short look at the title screen leaves no state behind. */
    automatic = automatic && !bird_title_glance();
    const bool waiting = bird_resume_waiting();
    /* A state that could not be used, or was never looked at, stays as it is. */
    if (automatic && bird_resume == BIRD_RESUME_IDLE)
        data = state_take(&size);
    const bool lost = automatic && bird_resume == BIRD_RESUME_IDLE && saves_supported() && !data;
    bird_power_off(data != NULL);
    record = waiting ? NULL : bird_record_capture();
    bird_exit_owns_ram();
    struct screenshot_task_state picture = play_frame;
    uint8_t *copy = data && picture.frame ? malloc(picture.pitch * picture.height) : NULL;
    if (copy)
        for (unsigned y = 0; y < picture.height; y++)
            memcpy(copy + y * picture.pitch, picture.frame + y * picture.pitch, picture.width * pixel_size(picture.format));
    picture.frame = copy;
    core.unload_game();
    core.deinit();
    if (!waiting) {
        bool published = record && bird_record_publish(record, true), written = !data;
        state_path(path, sizeof(path), -1);
        if (published && data)
            written = bird_record_handover(path, data, size, record, true, copy ? &picture : NULL);
        if (record && data && !written) {
            written = bird_state_commit(path, data, size, record, true, true);
            if (written && copy && !png_write(path, &picture))
                RARCH_WARN("[State] No picture for \"%s\".\n", path);
        }
        if (!published || !written || lost)
            bird_save_failed();
    }
    bird_unload_wait();
    return bird_save_finish();
}
#endif
