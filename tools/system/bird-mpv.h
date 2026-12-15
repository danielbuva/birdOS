/* Reuse the existing player, playlist expansion and file-local start.
 * Nothing is imported into the configuration parser. */
#include "bird-position.h"

static bool bird_item(struct MPContext *mpctx, struct bird_dirs *dirs,
                      const char *file, struct bird_position *item)
{
    struct MPOpts *opts = mpctx->opts;
    bool url = mp_is_url(bstr0(file));
    bool check = opts->position_check_mtime && !url;
    struct stat st;
    if (check && stat(file, &st))
        return false;
    const char *name = file;
    char *cwd = NULL;
    if (!url && opts->ignore_path_in_watch_later_config) {
        name = mp_basename(file);
    } else if (!url && file[0] != '/') {
        cwd = mp_getcwd(NULL);
        if (!cwd)
            return false;
        name = mp_path_join(cwd, cwd, file);
    }
    bool ok = name && bird_lookup(dirs, item, name, check ? st.st_mtime : 0, check);
    talloc_free(cwd);
    return ok;
}

static void bird_begin(struct MPContext *mpctx, const char *file)
{
    struct MPOpts *opts = mpctx->opts;
    if (opts->play_start.type != REL_TIME_NONE)
        return;
    struct bird_dirs dirs = bird_dirs_open();
    struct bird_position *item = talloc_zero(mpctx->filename, struct bird_position);
    bool ok = bird_item(mpctx, &dirs, file, item);
    bird_dirs_close(&dirs);
    if (!ok)
        return;
    if (item->start > 0) {
        struct m_config_option *co = m_config_get_co(mpctx->mconfig, bstr0("start"));
        struct m_rel_time start = { .pos = item->start, .type = REL_TIME_ABSOLUTE };
        if (!co || m_config_set_option_raw(mpctx->mconfig, co, &start,
                                           M_SETOPT_BACKUP | M_SETOPT_PRESERVE_CMDLINE) < 0)
            return;
    }
    mpctx->bird_position = item;
}

static void bird_save(struct MPContext *mpctx, double pos)
{
    struct bird_position *item = mpctx->bird_position;
    struct demuxer *demux = mpctx->demuxer;
    if (!item || !mpctx->restart_complete || mpctx->error_playing ||
        !demux || !demux->seekable || demux->partially_seekable || !(pos >= 0))
        return;
    if (!bird_store(item, pos)) {
        MP_WARN(mpctx, "Could not save playback position\n");
        return;
    }
    bird_encode(item->previous, sizeof(item->previous), pos, item->mtime);
    item->start = pos;
}

void mp_bird_end(struct MPContext *mpctx)
{
    struct bird_position *item = mpctx->bird_position;
    if (!item)
        return;
    // Replacing the playlist removes the old entry. A next/previous
    // command leaves it in the playlist and deliberately skips it.
    if (mpctx->stop_play == PT_QUIT || (mpctx->stop_play == PT_CURRENT_ENTRY &&
                                       mpctx->playing && mpctx->playing->removed)) {
        if (mpctx->opts->position_save_on_quit)
            bird_save(mpctx, get_current_time(mpctx));
    } else if (item->start > 0 && (mpctx->stop_play == AT_END_OF_FILE ||
               mpctx->stop_play == PT_NEXT_ENTRY || mpctx->stop_play == PT_CURRENT_ENTRY)) {
        bird_save(mpctx, 0);
    }
    mpctx->bird_position = NULL;
}

static struct playlist_entry *bird_playlist(struct MPContext *mpctx, struct playlist *p)
{
    if (p->num_entries < 2 || mpctx->opts->play_start.type != REL_TIME_NONE)
        return NULL;
    struct bird_dirs dirs = bird_dirs_open();
    struct playlist_entry *result = NULL;
    for (int i = 0; i < p->num_entries; i++) {
        struct bird_position item;
        if (bird_item(mpctx, &dirs, p->entries[i]->filename, &item) && item.start > 0) {
            result = p->entries[i];
            break;
        }
    }
    bird_dirs_close(&dirs);
    return result;
}
