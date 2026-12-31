/* T3y: positive original 4x2 pixel patterns decoded by real pinned libraries.
 * Only the supplied generated BMP/GIF/PNG/WebP/JPEG files; no other file or app activity. */
#include "decode.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned notifications;
static void told(void) { notifications++; }

int main(int argc, char **argv)
{
    assert(argc == 14);
    static const uint32_t original[8] = {
        0xf02010, 0x1060d0, 0x40c020, 0xf0d030,
        0x1060d0, 0xf0d030, 0xf02010, 0x40c020
    };
    /* Independent half-up RGB-on-0x101010 reference for eight source RGBA
     * samples, including opaque, translucent and transparent pixels. */
    static const uint32_t alpha[8] = {
        0xf02010, 0x103870, 0x1c3c14, 0x101010,
        0x104fa7, 0x2c2814, 0x111010, 0x40c020
    };
    static const char *const kind[] = {"BMP", "GIF", "PNG", "WebP"};
    for (int input = 1; input <= 4; input++) {
        const uint32_t *expected=input<=2?original:alpha;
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
                assert(out->pixel[dy*w+dx] == expected[y*4+x]);
            }
            free(out);
            printf("PASS %s quarter-turn %d: eight exact original pixels\n", kind[input-1], turn);
        }
    }
    /* Ordinary EXIF orientation 1–8 and each requested quarter turn,
     * reference RGB generated independently by Pillow on these same inputs. */
    unsigned char expected_jpeg[8*4*8*3];
    FILE *reference=fopen(argv[13],"rb");assert(reference);
    assert(fread(expected_jpeg,1,sizeof(expected_jpeg),reference)==sizeof(expected_jpeg));
    assert(fgetc(reference)==EOF && !ferror(reference) && !fclose(reference));
    int maximum=0;
    for(int orientation=1;orientation<=8;orientation++){
        unsigned char data[4096];
        FILE *f=fopen(argv[4+orientation],"rb");assert(f);
        size_t n=fread(data,1,sizeof(data),f);
        assert(n && n<sizeof(data) && feof(f) && !ferror(f) && !fclose(f));
        for(int turn=0;turn<4;turn++){
            struct picture *out=calloc(1,sizeof(*out)+64*sizeof(uint32_t));assert(out);
            struct job job={.out=out,.box_w=8,.box_h=8,.turn=turn,.tell=told};
            unsigned before=notifications;
            decode(data,n,&job);
            int side=(orientation>=5)^(turn&1),w=side?2:4,h=side?4:2;
            assert(out->state==DONE && notifications==before+1);
            assert(out->w==w && out->h==h && out->full_w==w && out->full_h==h);
            const unsigned char *rgb=expected_jpeg+((orientation-1)*4+turn)*8*3;
            for(int i=0;i<8;i++)for(int c=0;c<3;c++){
                int delta=abs((int)((out->pixel[i]>>(16-8*c))&255)-rgb[3*i+c]);
                if(delta>maximum)maximum=delta;
                assert(delta<=2);
            }
            free(out);
            printf("PASS JPEG orientation %d quarter-turn %d: eight reference pixels\n",orientation,turn);
        }
    }
    assert(notifications == 48);
    printf("JPEG maximum channel delta %d\n",maximum);
    return 0;
}
