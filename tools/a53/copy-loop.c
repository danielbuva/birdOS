/* Keep both spans within L1. Only the callee moves within a given size. */
typedef void *(*copy_fn)(void *, const void *, unsigned long);

int repeat_copy(copy_fn copy, unsigned char *dst, const unsigned char *src, unsigned width) {
    if (width != 8 && width != 16)
        return 1;
    for (unsigned i = 0; i < (1U << 20); ++i) {
        unsigned at = (i & 127U) * width;
        if (copy(dst + at, src + at, width) != dst + at)
            return 1;
    }
    return 0;
}
