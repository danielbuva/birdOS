/* The unmodified player reads and unlinks whole config files before
 * it reports playback. Keep that path disabled even if this script
 * cannot load. Only the original provider needs a client thread. */
#include "bird-mpv-abi.h"
#include "bird-position.h"

static bool flag(mpv_handle *h, const char *name)
{
    int value;
    return mpv_get_property(h, name, MPV_FORMAT_FLAG, &value) >= 0 && value;
}

static bool is(mpv_handle *h, const char *name, const char *value)
{
    char *v = mpv_get_property_string(h, name);
    bool result = v && !strcmp(v, value);
    mpv_free(v);
    return result;
}

static bool lookup(mpv_handle *h, struct bird_dirs *dirs,
                   struct bird_position *item, const char *file)
{
    if (!file)
        return false;
    const char *name = file;
    char full[4096];
    bool url = strstr(file, "://") && *file != '/';
    bool check = !url && flag(h, "resume-playback-check-mtime");
    struct stat st;
    if (check && stat(file, &st))
        return false;
    if (!url && flag(h, "ignore-path-in-watch-later-config")) {
        const char *base = strrchr(file, '/');
        if (base)
            name = base + 1;
    } else if (!url && *file != '/') {
        char *cwd = mpv_get_property_string(h, "working-directory");
        int n = cwd ? snprintf(full, sizeof(full), "%s%s%s", cwd,
                                !strcmp(cwd, "/") ? "" : "/", file) : -1;
        mpv_free(cwd);
        if (n < 0 || (size_t)n >= sizeof(full))
            return false;
        name = full;
    }
    return bird_lookup(dirs, item, name, check ? st.st_mtime : 0, check);
}

/* 0.38 exports the resolved value but not is_set_from_config. A false
 * default and an explicit opt-out are indistinguishable. On clean quit
 * only, give MPV's false value precedence when a setting or an include
 * could own it. Never interpret values or execute an include here. */
static bool no_override(int dir, const char *name)
{
    char text[16385];
    int n = bird_read(dir, name, text, sizeof(text), NULL);
    if (n < 0) {
        struct stat s;
        return !fstatat(dir, name, &s, AT_SYMLINK_NOFOLLOW) &&
               S_ISREG(s.st_mode) && s.st_size == 0;
    }
    if (n == 0)
        return true;
    const char *p = text;
    if (!strncmp(p, "\xef\xbb\xbf", 3))
        p += 3;
    bool global = true;
    while (*p) {
        p += strspn(p, " \t");
        if (*p == '[')
            global = !strncmp(p, "[default]", 9);
        if (global) {
            if (!strncmp(p, "--", 2))
                p += 2;
            if (!strncmp(p, "no-", 3))
                p += 3;
            if (!strncmp(p, "save-position-on-quit", 21) ||
                !strncmp(p, "include", 7) ||
                (!strncmp(p, "profile", 7) && p[7 + strspn(p + 7, " \t")] == '='))
                return false;
        }
        p += strcspn(p, "\n");
        if (*p)
            p++;
    }
    return true;
}

static bool stock_default(void)
{
    int dir = bird_folder(BIRD_PREFS, false);
    if (dir < 0)
        return errno == ENOENT;
    // MPV may load both files, with mpv.conf taking precedence.
    bool ok = no_override(dir, "mpv.conf") && no_override(dir, "config");
    close(dir);
    return ok;
}

static bool begin(mpv_handle *h, struct bird_position *item)
{
    if (!flag(h, "resume-playback") || !is(h, "options/start", "none"))
        return false;
    struct bird_dirs dirs = bird_dirs_open();
    char *file = mpv_get_property_string(h, "path");
    bool ok = lookup(h, &dirs, item, file);
    mpv_free(file);
    bird_dirs_close(&dirs);
    if (ok && item->start > 0) {
        char value[32];
        snprintf(value, sizeof(value), "%.6f", item->start);
        ok = mpv_set_property_string(h, "file-local-options/start", value) >= 0;
    }
    return ok;
}

/* On playlist expansion, reproduce MPV's first bookmarked item
 * selection. Respect explicit playlist starts and later navigation. */
static void playlist(mpv_handle *h, mpv_event_end_file *event)
{
    int64_t first, id;
    char prop[80];
    if (event->playlist_insert_num_entries < 2 || !flag(h, "resume-playback") ||
        !is(h, "options/playlist-start", "auto") ||
        mpv_get_property(h, "playlist-pos", MPV_FORMAT_INT64, &first) < 0 || first < 0)
        return;
    snprintf(prop, sizeof(prop), "playlist/%ld/id", (long)first);
    if (mpv_get_property(h, prop, MPV_FORMAT_INT64, &id) < 0 || id != event->playlist_insert_id)
        return;
    struct bird_dirs dirs = bird_dirs_open();
    for (int i = 0; i < event->playlist_insert_num_entries; i++) {
        int64_t n = first + i;
        struct bird_position item;
        snprintf(prop, sizeof(prop), "playlist/%ld/filename", (long)n);
        char *file = mpv_get_property_string(h, prop);
        if (!file)
            break;
        bool ok = lookup(h, &dirs, &item, file);
        mpv_free(file);
        if (ok && item.start > 0) {
            if (i)
                mpv_set_property(h, "playlist-pos", MPV_FORMAT_INT64, &n);
            break;
        }
    }
    bird_dirs_close(&dirs);
}

__attribute__((visibility("default"))) int mpv_open_cplugin(mpv_handle *h)
{
    enum { LOAD = 1, UNLOAD, AFTER };
    if (mpv_hook_add(h, LOAD, "on_load", 50) < 0 ||
        mpv_hook_add(h, UNLOAD, "on_unload", 50) < 0 ||
        mpv_hook_add(h, AFTER, "on_after_end_file", 50) < 0)
        return -1;
    struct bird_position item;
    mpv_event_end_file redirect = {0};
    bool valid = false, ready = false, save = false, local = false;
    double pos = -1;
    for (;;) {
        mpv_event *e = mpv_wait_event(h, -1);
        switch (e->event_id) {
        default:
            break;
        case MPV_EVENT_SHUTDOWN:
            return 0;
        case MPV_EVENT_PLAYBACK_RESTART:
            ready = valid;
            break;
        case MPV_EVENT_HOOK: {
            mpv_event_hook *hook = e->data;
            if (e->reply_userdata == LOAD) {
                save = flag(h, "save-position-on-quit");
                local = flag(h, "option-info/save-position-on-quit/set-locally") ||
                        flag(h, "option-info/save-position-on-quit/set-from-commandline");
                if (save)
                    mpv_set_property_string(h, "file-local-options/save-position-on-quit", "no");
                valid = begin(h, &item);
                ready = false;
                pos = -1;
            } else if (e->reply_userdata == UNLOAD && ready) {
                ready = !flag(h, "seeking") && flag(h, "seekable") &&
                        !flag(h, "partially-seekable") &&
                        mpv_get_property(h, "time-pos", MPV_FORMAT_DOUBLE, &pos) >= 0;
            } else if (e->reply_userdata == AFTER && redirect.playlist_insert_id) {
                playlist(h, &redirect);
                redirect.playlist_insert_id = 0;
            }
            mpv_hook_continue(h, hook->id);
            break;
        }
        case MPV_EVENT_END_FILE: {
            mpv_event_end_file *end = e->data;
            if (end->reason == MPV_END_FILE_REASON_REDIRECT)
                redirect = *end;
            bool quit = end->reason == MPV_END_FILE_REASON_QUIT;
            bool clear = end->reason == MPV_END_FILE_REASON_EOF ||
                         end->reason == MPV_END_FILE_REASON_STOP;
            if (ready && ((quit && pos >= 0 && (save || (!local && stock_default()))) ||
                          (clear && item.start > 0)) &&
                !bird_store(&item, quit ? pos : 0)) {
                const char msg[] = "Could not save playback position\n";
                write(2, msg, sizeof(msg) - 1);
            }
            valid = ready = false;
            break;
        }
        }
    }
}
