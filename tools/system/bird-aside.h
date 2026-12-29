/* A save that was read and is of no use to its program, such as one that was cut
 * off: a copy of it stays when the next save takes its place. After bird-save.h. */
#ifndef BIRD_ASIDE_H
#define BIRD_ASIDE_H

enum bird_aside { ASIDE_FAILED, ASIDE_TAKEN, ASIDE_OK };

/* A set of files needs one number. Check the whole set before copying any of it.
 * On a retry after a cut, a complete copy already made under this number counts. */
static enum bird_aside bird_aside_at(const char *path, int number, bool copy)
{
    struct stat st, old;
    char kept[4096];
    /* Most difficulties have no script. In the first pass only the name
     * of its copy matters. In the second, skip a missing or empty file. */
    if (copy) {
        if (lstat(path, &st))
            return errno == ENOENT ? ASIDE_OK : ASIDE_FAILED;
        if (!S_ISREG(st.st_mode))
            return ASIDE_FAILED;
        if (!st.st_size)
            return ASIDE_OK;
    }
    int n = number == 1 ? snprintf(kept, sizeof(kept), "%s.damaged", path)
                        : snprintf(kept, sizeof(kept), "%s.damaged%d", path, number);
    if (n < 0 || (size_t)n >= sizeof(kept))
        return ASIDE_FAILED;
    if (lstat(kept, &old)) {
        if (errno != ENOENT)
            return ASIDE_FAILED;
        return !copy || bird_save_copy(path, kept, NULL) ? ASIDE_OK : ASIDE_FAILED;
    }
    if (!copy && lstat(path, &st))
        return errno == ENOENT ? ASIDE_TAKEN : ASIDE_FAILED;
    if (!S_ISREG(st.st_mode) || !S_ISREG(old.st_mode) || !bird_save_same(path, kept))
        return ASIDE_TAKEN;
    return !copy || bird_save_sync(bird_save_parent(kept)) ? ASIDE_OK : ASIDE_FAILED;
}

static bool bird_set_aside(const char *path)
{
    for (int number = 1; number < 100; number++) {
        enum bird_aside result = bird_aside_at(path, number, true);
        if (result != ASIDE_TAKEN)
            return result == ASIDE_OK;
    }
    return false;
}
#endif
