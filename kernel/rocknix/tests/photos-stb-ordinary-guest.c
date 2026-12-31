/* T3y: positive original 4x2 pixel patterns decoded by real pinned stb.
 * Only the supplied generated BMP/GIF files; no other file or app activity. */
#include "decode.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned notifications;
static void told(void) { notifications++; }

int main(int argc, char **argv)
{
    assert(argc == 3);
    static const uint32_t original[8] = {
        0xf02010, 0x1060d0, 0x40c020, 0xf0d030,
        0x1060d0, 0xf0d030, 0xf02010, 0x40c020
    };
    static const char *const kind[] = {"BMP", "GIF"};
    for (int input = 1; input <= 2; input++) {
        unsigned char data[4096];
        FILE *f = fopen(argv[input], "rb");
        assert(f);
        size_t n = fread(data, 1, sizeof(data), f);
        assert(n && n < sizeof(data) && feof(f) && !ferror(f) && !fclose(f));
        for (int turn = 0; turn < 4; turn++) {
            struct picture *out = calloc(1, sizeof(*out) + 64 * sizeof(uint32_t));
            assert(out);
            const struct job job = {.out = out, .box_w = 8, .box_h = 8,
                .turn = turn, .tell = told};
            unsigned before = notifications;
            decode(data, n, &job);
            const int w = turn & 1 ? 2 : 4, h = turn & 1 ? 4 : 2;
            assert(out->state == DONE && notifications == before + 1);
            assert(out->w == w && out->h == h && out->full_w == w && out->full_h == h);
            for (int y = 0; y < 2; y++) for (int x = 0; x < 4; x++) {
                int dx = turn == 0 ? x : turn == 1 ? 1-y : turn == 2 ? 3-x : y;
                int dy = turn == 0 ? y : turn == 1 ? x : turn == 2 ? 1-y : 3-x;
                assert(out->pixel[dy*w+dx] == original[y*4+x]);
            }
            free(out);
            printf("PASS %s quarter-turn %d: eight exact original pixels\n", kind[input-1], turn);
        }
    }
    assert(notifications == 8);
    return 0;
}
