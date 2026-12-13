/* Actual U-Boot decoder proof; header shims only provide host primitives. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "u-boot/lz4.h"

static unsigned char *load(const char *path, size_t *size)
{
    FILE *file = fopen(path, "rb");
    assert(file);
    assert(fseek(file, 0, SEEK_END) == 0);
    long length = ftell(file);
    assert(length > 0);
    *size = (size_t)length;
    rewind(file);
    unsigned char *bytes = malloc(*size);
    assert(bytes && fread(bytes, 1, *size, file) == *size);
    fclose(file);
    return bytes;
}

int main(int argc, char **argv)
{
    assert(argc == 4 || argc == 5);
    size_t frame_size, kernel_size;
    unsigned char *frame = load(argv[1], &frame_size);
    unsigned char *kernel = load(argv[2], &kernel_size);
    size_t installed_bound = strtoul(argv[3], NULL, 0);
    const size_t limit = argc == 5 ? strtoul(argv[4], NULL, 0) : 0;
    assert(installed_bound >= frame_size);
    const size_t bounds[] = {frame_size, installed_bound};
    const unsigned char patterns[] = {0, 255, 0xa5};

    for (size_t i = 0; i < 2; i++) {
        for (size_t pattern = 0; pattern < 3; pattern++) {
            size_t bound = bounds[i];
            unsigned char *input = malloc(bound);
            assert(input);
            memcpy(input, frame, frame_size);
            memset(input + frame_size, patterns[pattern], bound - frame_size);
            size_t size = limit ? limit : bound * 10;
            unsigned char *output = malloc(size);
            assert(output);
            int result = ulz4fn(input, bound, output, &size);
            assert(result == 0 && size == kernel_size);
            assert(memcmp(output, kernel, kernel_size) == 0);
            printf("bound=%zu suffix=%02x return=%d output=%zu exact=yes\n",
                   bound, patterns[pattern], result, size);
            free(input);
            free(output);
        }
    }

    /* Nominal srcn exceeds the allocation: ASan detects any trailing read. */
    size_t size = limit ? limit : installed_bound * 10;
    unsigned char *output = malloc(size);
    assert(output);
    assert(ulz4fn(frame, installed_bound, output, &size) == 0);
    assert(size == kernel_size && memcmp(output, kernel, kernel_size) == 0);
    puts("old bound with exact-frame allocation: PASS (ASan no trailing read)");
    if (limit) {
        /* A complete descriptor followed by only 0 to 3 bytes of the
         * first block header. Allocate exactly srcn to expose overreads. */
        for (size_t n = 7; n < 11; n++) {
            unsigned char *short_input = malloc(n);
            assert(short_input);
            memcpy(short_input, frame, n);
            short_input[4] &= ~8;
            size = limit;
            assert(ulz4fn(short_input, n, output, &size) != 0);
            free(short_input);
        }
        size = kernel_size - 1;
        assert(ulz4fn(frame, frame_size, output, &size) != 0);
    }
    free(output);
    free(frame);
    free(kernel);
    return 0;
}
