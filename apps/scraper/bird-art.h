/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Reading a game's picture, for any frontend. docs/SCRAPER.md#the-files.
 *
 * No libc, no allocation and no picture format: a caller reads one small table
 * when a system is opened and one short run of bytes for the chosen game.
 * Its details are one more sector of the same file.
 *
 *   SYSTEM.a, SYSTEM.b   the table, twice. The newest whole one counts.
 *   SYSTEM.pix           the pictures and the details, only ever added to
 *
 * A picture is stored in 4x4 blocks of 8 bytes (BC1): the large one, up to
 * 288x272, and right behind it the same at a quarter of its width and height. */
#ifndef BIRD_ART_H
#define BIRD_ART_H

typedef unsigned char art_u8;
typedef unsigned short art_u16;
typedef unsigned int art_u32;
typedef unsigned long long art_u64;

#define ART_MAGIC 0x3154524144524942ULL /* "BIRDART1" */
#define ART_WIDTH 288U                  /* largest picture on disk on any card */
#define ART_NARROW_WIDTH 208U           /* beside a list on a 640 pixel screen */
#define ART_HEIGHT 272U
#define ART_UNIT 512U                   /* pictures start on a card sector */
#define ART_MAX_ENTRIES 65536U

struct art_head {
    art_u64 magic, serial, sum;         /* the sum covers serial, count and entries */
    art_u32 count, reserved;
};
struct art_entry {                      /* sorted by game */
    art_u64 game;                       /* art_hash of the path in library.catalog */
    art_u64 picture;                    /* which picture, so that games can share one */
    art_u32 at;                         /* in .pix, in ART_UNITs */
    art_u16 width, height;              /* 0: no picture, but perhaps details */
    art_u8 kind;                        /* B box, S in the game, T title screen, O the person's own */
    art_u8 about_sum[3];                /* for the scraper: is what it knows still the same? */
    art_u32 about;                      /* struct art_about in .pix, in ART_UNITs. 0: none */
};
/* Every text is plain ASCII, ends with a 0 and may be empty. */
struct art_about {
    art_u16 year;                       /* 0: not known */
    art_u8 players;                     /* at most, 0: not known */
    art_u8 reserved;
    char genre[28], developer[40];
    char publisher[40];                 /* empty when it is the developer */
    char text[400];                     /* a description. Empty until there is a source */
};
_Static_assert(sizeof(struct art_entry) == 32U && sizeof(struct art_about) == ART_UNIT, "as on the card");

static inline art_u64 art_hash(const char *path)
{
    art_u64 h = 14695981039346656037ULL;
    while (*path)
        h = (h ^ (art_u8)*path++) * 1099511628211ULL;
    return h;
}

static inline art_u64 art_sum(const struct art_head *head)
{
    const art_u64 *word = (const art_u64 *)(head + 1);
    art_u64 sum = 14695981039346656037ULL ^ head->serial ^ ((art_u64)head->count << 32);
    art_u64 left = (art_u64)head->count * (sizeof(struct art_entry) / 8U);
    while (left--) {
        sum = (sum ^ *word++) * 1099511628211ULL;
        sum ^= sum >> 32;
    }
    return sum;
}

/* `size` bytes of a table, aligned to 8. 0 when it is torn, foreign or empty. */
static inline art_u64 art_check(const void *table, art_u64 size)
{
    const struct art_head *head = table;
    if (size < sizeof(*head) || head->magic != ART_MAGIC || head->count > ART_MAX_ENTRIES ||
        size < sizeof(*head) + (art_u64)head->count * sizeof(struct art_entry) || head->sum != art_sum(head))
        return 0;
    return head->serial;
}

static inline const struct art_entry *art_find(const void *table, art_u64 game)
{
    const struct art_head *head = table;
    const struct art_entry *entry = (const struct art_entry *)(head + 1);
    art_u32 low = 0, count = head->count;
    while (count) {
        art_u32 half = count / 2;
        if (entry[low + half].game < game)
            low += half + 1, count -= half + 1;
        else
            count = half;
    }
    return low < head->count && entry[low].game == game ? &entry[low] : (const struct art_entry *)0;
}

static inline art_u32 art_small(art_u32 side) { return (side + 3U) / 4U; }
static inline art_u32 art_bytes(art_u32 width, art_u32 height)
{
    return ((width + 3U) / 4U) * ((height + 3U) / 4U) * 8U;
}

/* What one read has to fetch: the large picture, and the small one after it. */
static inline art_u64 art_offset(const struct art_entry *e, int small)
{
    return (art_u64)e->at * ART_UNIT + (small ? art_bytes(e->width, e->height) : 0U);
}

/* Draws blocks as XRGB8888 rows of `stride` pixels. */
static inline void art_draw(art_u32 *to, art_u32 stride, const void *blocks, art_u32 width, art_u32 height)
{
    const art_u8 *b = blocks;
    for (art_u32 y = 0; y < height; y += 4)
        for (art_u32 x = 0; x < width; x += 4, b += 8) {
            art_u32 c0 = b[0] | (art_u32)b[1] << 8, c1 = b[2] | (art_u32)b[3] << 8;
            art_u32 bits = b[4] | (art_u32)b[5] << 8 | (art_u32)b[6] << 16 | (art_u32)b[7] << 24;
            art_u32 r0 = ((c0 >> 11) * 527U + 23U) >> 6, r1 = ((c1 >> 11) * 527U + 23U) >> 6;
            art_u32 g0 = ((c0 >> 5 & 63U) * 259U + 33U) >> 6, g1 = ((c1 >> 5 & 63U) * 259U + 33U) >> 6;
            art_u32 b0 = ((c0 & 31U) * 527U + 23U) >> 6, b1 = ((c1 & 31U) * 527U + 23U) >> 6;
            art_u32 color[4];
            color[0] = r0 << 16 | g0 << 8 | b0;
            color[1] = r1 << 16 | g1 << 8 | b1;
            color[2] = (2U * r0 + r1) / 3U << 16 | (2U * g0 + g1) / 3U << 8 | (2U * b0 + b1) / 3U;
            color[3] = (r0 + 2U * r1) / 3U << 16 | (g0 + 2U * g1) / 3U << 8 | (b0 + 2U * b1) / 3U;
            art_u32 *out = to + y * stride + x;
            for (art_u32 row = 0; row < 4 && y + row < height; row++, bits >>= 8, out += stride) {
                if (x + 4 <= width) {
                    out[0] = color[bits & 3U];
                    out[1] = color[bits >> 2 & 3U];
                    out[2] = color[bits >> 4 & 3U];
                    out[3] = color[bits >> 6 & 3U];
                    continue;
                }
                for (art_u32 col = 0; x + col < width; col++) out[col] = color[bits >> (2U * col) & 3U];
            }
        }
}
#endif
