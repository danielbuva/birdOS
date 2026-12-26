// SPDX-License-Identifier: GPL-3.0-or-later
// Part of retro.c. Use the exact slot scanner, next slot and retirement policy.
#undef runloop_state_get_ptr
static struct { struct { const char *savestate; } name; } fake = {{"card/Pair.state"}};
typedef __typeof__(fake) runloop_state_t;
#define runloop_state_get_ptr() (&fake)
#define DIR_MAX_LENGTH PATH_MAX_LENGTH
#undef strlcat
#define strlcat(to, from, n) (strncat(to, from, (n) - strlen(to) - 1), strlen(to))

static bool runloop_get_savestate_path(char *s, size_t size, int index)
{
    return index ? snprintf(s, size, "card/Pair.state%d", index) > 0 :
                   snprintf(s, size, "card/Pair.state") > 0;
}
static bool read_error;
static struct dirent *entries(DIR *d)
{
    if (read_error) {
        read_error = false;
        errno = EIO;
        return NULL;
    }
    return readdir(d);
}
#define readdir entries
#include "index.h"
#undef readdir

static int slots(const char *test)
{
    options.bools.savestate_auto_index = true;
    options.uints.savestate_max_keep = 3;
    // Three recent states in slots 0, 1, 2. Slot 3 is free.
    char path[4096];
    for (int i = 0; i < 3; i++) {
        assert(runloop_get_savestate_path(path, sizeof(path), i));
        assert(bird_save_buffer(path, "old", 3, false));
    }
    read_error = !strcmp(test, "slot-scan");
    command_event_set_savestate_auto_index(&options);
    if (!strcmp(test, "slot-select"))
        options.ints.state_slot = 0; // Look at an older slot in LOAD STATE.
    int index = command_event_get_next_savestate_auto_index(&options);
    if (index < 0)
        return 0; // Refused.
    assert(runloop_get_savestate_path(path, sizeof(path), index));
    bool occupied = !access(path, F_OK);
    if (occupied) {
        printf("FAIL SAVE STATE shown as NEW targets occupied slot %d, slot 3 free\n", index);
        return 1;
    }
    assert(index == 3);
    return 0;
}

#ifdef HAVE_INPUTS
static bool path_is_valid(const char *path)
{
    struct stat st;
    assert(!stat(path, &st));
    errno = EIO; // Fail one preflight on an existing file.
    return false;
}
#define core_info_current_supports_savestate() true
#define bird_resume_state(p) true
#define strlcpy(to, from, n) ((size_t)snprintf(to, n, "%s", from))
#define HAVE_ZLIB 1
#include "frontend.h"

static int load_miss(const char *test)
{
    if (!strcmp(test, "ra-load")) {
        files.size = 1;
        strcpy(battery, "card/game.srm");
        fill(ram, sizeof(ram), 'A');
        assert(bird_save_buffer(battery, ram, sizeof(ram), false));
        fill(ram, sizeof(ram), 0);
        if (content_load_ram_file(0))
            return 0;
        struct bird_record *record = bird_record_capture();
        if (record && bird_record_publish(record, true)) {
            void *p;
            int64_t n;
            assert(read_whole(battery, &p, &n) && n == sizeof(ram));
            bool lost = !memcmp(p, ram, sizeof(ram)) && access("card/game.srm.bird-1", F_OK);
            free(p);
            if (lost) {
                puts("FAIL battery lookup EIO permits blank overwrite with no backup");
                return 1;
            }
        }
        return 0;
    }
    assert(!leave(1, 'A', 0, true, false) && !drain() && disk() == 'A');
    char base[4096];
    strcpy(base, game);
    base[strlen(base) - 5] = 0;
    fake.name.savestate = base;
    if (command_event_load_auto_state() || bird_keep_auto || bird_blocked)
        return 0;
    assert(!leave(2, 'B', 0, true, bird_keep_auto) && !drain());
    if (disk() != 'A' && access("card/game.state1", F_OK)) {
        puts("FAIL auto lookup EIO skips resume and replaces A without preserving it");
        return 1;
    }
    return 0;
}
#endif
