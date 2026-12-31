/* A save that was read and is of no use to its program, such as one that was cut
 * off: a copy of it stays when the next save takes its place. After bird-save.h. */
#ifndef BIRD_ASIDE_H
#define BIRD_ASIDE_H

enum bird_aside { ASIDE_FAILED, ASIDE_TAKEN, ASIDE_OK };

/* A full 255-byte name still fits in a folder named for the suffix. Keep
 * the whole name there so two long titles never lose their distinction. */
static enum bird_aside bird_aside_path(char kept[4096], const char *path, int number, bool copy)
{
    char suffix[24] = ".damaged";
    const char *leaf = strrchr(path, '/');
    leaf = leaf ? leaf + 1 : path;
    if (number > 1)
        snprintf(suffix, sizeof(suffix), ".damaged%d", number);
    if (strlen(leaf) + strlen(suffix) <= 255) {
        int n = snprintf(kept, 4096, "%s%s", path, suffix);
        return n >= 0 && n < 4096 ? ASIDE_OK : ASIDE_FAILED;
    }
    int n = snprintf(kept, 4096, "%.*s%s", (int)(leaf - path), path, suffix);
    if (n < 0 || (size_t)n + 1 + strlen(leaf) >= 4096)
        return ASIDE_FAILED;
    struct stat dir;
    if (copy && mkdir(kept, 0700) && errno != EEXIST)
        return ASIDE_FAILED;
    if (!lstat(kept, &dir)) {
        if (!S_ISDIR(dir.st_mode))
            return ASIDE_TAKEN;
        if (copy && !bird_save_sync(bird_save_parent(kept)))
            return ASIDE_FAILED;
    } else if (copy || errno != ENOENT)
        return ASIDE_FAILED;
    kept[n] = '/';
    strcpy(kept + n + 1, leaf);
    return ASIDE_OK;
}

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
    enum bird_aside where = bird_aside_path(kept, path, number, copy);
    if (where != ASIDE_OK)
        return where;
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

static __attribute__((unused)) bool bird_set_aside(const char *path)
{
    for (int number = 1; number < 100; number++) {
        enum bird_aside result = bird_aside_at(path, number, true);
        if (result != ASIDE_TAKEN)
            return result == ASIDE_OK;
    }
    return false;
}
#endif
