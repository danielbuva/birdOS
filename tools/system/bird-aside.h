/* A save that was read and is of no use to its program, such as one that was cut
 * off: a copy of it stays when the next save takes its place. After bird-save.h. */
#ifndef BIRD_ASIDE_H
#define BIRD_ASIDE_H

/* PATH.damaged, then .damaged2 and so on. A copy that is there is never replaced, and
 * one that an earlier run made of the same file counts. `number` is where to begin, and
 * then the copy's own. An empty file holds nothing to keep. False: there is no copy, and
 * the file has to stay. */
static bool bird_set_aside(const char *path, int *number)
{
    struct stat st;
    char kept[4096];
    if (lstat(path, &st))
        return errno == ENOENT;
    if (!S_ISREG(st.st_mode))
        return false;
    for (; st.st_size && *number < 100; ++*number) {
        int n = *number < 2 ? snprintf(kept, sizeof(kept), "%s.damaged", path)
                            : snprintf(kept, sizeof(kept), "%s.damaged%d", path, *number);
        if (n < 0 || (size_t)n >= sizeof(kept))
            return false;
        if (bird_absent(kept))
            return bird_save_copy(path, kept, NULL);
        if (bird_save_same(path, kept))
            return true;
    }
    return !st.st_size;
}
#endif
