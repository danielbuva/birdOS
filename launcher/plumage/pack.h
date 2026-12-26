/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Reads "BLK1", the file a converted theme becomes (tools/es-theme/pack.js,
 * docs/ES_THEMES.md). The file came from a stranger's theme and may be damaged
 * or made up: every number in it is checked before it is used, and a bad one
 * only means that something is not drawn. */

#define PL_MAGIC 0x314b4c42U
#define PL_INDEX_BYTES (512U * 1024U)
#define PL_PAGE 4096U
#define PL_PAGES 2304U              /* 9 MB, taken as pictures come */
#define PL_STORED_MAX (440U * 1024U)
#define PL_FONT_BYTES (1536U * 1024U)
#define PL_FONTS 24U
#define PL_GLYPHS 195U
#define PL_SLOTS 256U
#define PL_STRIP 32U
#define PL_OP 28U

enum { PL_PIC = 1, PL_TEXT, PL_GAMEPIC, PL_FAVORITE, PL_HELP, PL_CLOCK, PL_STATUS, PL_LIST,
       PL_CAROUSEL, PL_GRID };

struct pl_picture { u32 at, stored, raw; u16 w, h; short x, y; u32 flags, spare; };
struct pl_font_entry { u32 at, stored, raw; int line, cap; u32 count; };
struct pl_place { u32 name; int screen[3][2]; int item[2]; u32 flags; };
struct pl_glyph { u32 at; u8 w, h; short left, top; u16 advance; };
struct pl_font { const struct pl_glyph *glyph; const u8 *bits; int px, cap; };
struct pl_head { u32 magic, version, stored, raw, base, bytes; char name[40]; };
_Static_assert(sizeof(struct pl_picture) == 28U && sizeof(struct pl_font_entry) == 24U &&
               sizeof(struct pl_place) == 40U && sizeof(struct pl_glyph) == 12U &&
               sizeof(struct pl_head) == 64U, "as pack.js writes it");

#define PL_START_BYTES (512L << 10) /* no more in the start */
static u32 pl_index[PL_INDEX_BYTES / 4U];
static u8 pl_stored[PL_STORED_MAX];
static u8 pl_font_room[PL_FONT_BYTES] __attribute__((aligned(4)));
static struct pl_font pl_fonts[PL_FONTS];
static struct {
    int fd;            /* the card's file, or -1 */
    const u8 *map;     /* the start's file, which stays in memory */
    u32 base, bytes, from_card;
    const struct pl_picture *pics; u32 pic_count;
    const struct pl_place *places; u32 place_count;
    const int (*ops)[PL_OP]; u32 op_count;
    u32 font_count, serial, plain; /* plain: the letters for the pages a theme does not know */
} pl_pack = {.fd = -1};

/* No C library: a copy is sixteen bytes at a time. */
static void pl_copy(void *to, const void *from, u32 bytes) {
    u8 *out = to;
    const u8 *in = from;
    for (; bytes >= 16U; bytes -= 16U, in += 16, out += 16) __builtin_memcpy(out, in, 16U);
    for (; bytes; bytes--, in++, out++) {
        *out = *in;
        __asm__ volatile("" : : : "memory");
    }
}

/* LZ4's block format. Returns the bytes written, or 0 for anything odd. */
static u32 pl_unpack(const u8 *in, u32 in_bytes, u8 *out, u32 room) {
    const u8 *end = in + in_bytes;
    u32 o = 0U;
    while (in < end) {
        u32 token = *in++, count = token >> 4, back, more;
        if (count == 15U)
            do {
                if (in >= end) return 0U;
                more = *in++;
                count += more;
            } while (more == 255U);
        if (count > (u32)(end - in) || count > room - o) return 0U;
        pl_copy(out + o, in, count);
        in += count;
        o += count;
        if (in == end) break;
        if (end - in < 2) return 0U;
        back = (u32)in[0] | (u32)in[1] << 8;
        in += 2;
        count = (token & 15U) + 4U;
        if (count == 19U)
            do {
                if (in >= end) return 0U;
                more = *in++;
                count += more;
            } while (more == 255U);
        if (!back || back > o || count > room - o) return 0U;
        if (back >= 16U)
            while (count >= 16U) {
                __builtin_memcpy(out + o, out + o - back, 16U);
                o += 16U;
                count -= 16U;
            }
        while (count--) {
            out[o] = out[o - back];
            o++;
        }
    }
    return o;
}

/* Part of the file as it is, in memory. */
static const u8 *pl_part(u32 at, u32 bytes, u8 *room, u32 room_bytes) {
    if (at > pl_pack.bytes || bytes > pl_pack.bytes - at) return 0;
    if (pl_pack.map) return pl_pack.map + at;
    if (bytes > room_bytes || pl_pack.fd < 0 || read_exact(pl_pack.fd, room, bytes, at) < 0) return 0;
    return room;
}

static u32 pl_expand(u32 at, u32 stored, u32 raw, u8 *out, u32 room) {
    const u8 *in;
    if (!stored || raw > room || pl_pack.base > pl_pack.bytes || at > pl_pack.bytes - pl_pack.base) return 0U;
    in = pl_part(pl_pack.base + at, stored, pl_stored, sizeof(pl_stored));
    if (!in) return 0U;
    if (stored == raw) {
        pl_copy(out, in, raw);
        return raw;
    }
    return pl_unpack(in, stored, out, raw) == raw ? raw : 0U;
}

/* ---- pictures in memory ---- */

/* id: a picture of the pack, or a game's (PL_GAME | item) at one size. */
#define PL_GAME 0x80000000U
struct pl_slot { u32 id, first, pages, used, w, h; };
static u8 pl_pool[PL_PAGES * PL_PAGE] __attribute__((aligned(4096)));
static struct pl_slot pl_slots[PL_SLOTS];
static u32 pl_serial = 1U; /* one for each frame: what this one shows stays */

static struct pl_slot *pl_find(u32 id, u32 w, u32 h) {
    for (u32 i = 0U; i < PL_SLOTS; i++)
        if (pl_slots[i].pages && pl_slots[i].id == id && (id < PL_GAME || (pl_slots[i].w == w && pl_slots[i].h == h)))
            return &pl_slots[i];
    return 0;
}

/* Room for a picture, taken from the ones not used for longest. */
static struct pl_slot *pl_room(u32 id, u32 bytes) {
    u32 pages = (bytes + PL_PAGE - 1U) / PL_PAGE;
    if (!pages || pages > PL_PAGES) return 0;
    for (;;) {
        struct pl_slot *free = 0, *oldest = 0;
        u32 at = 0U;
        for (u32 i = 0U; i < PL_SLOTS; i++) {
            if (!pl_slots[i].pages) free = &pl_slots[i];
            else if (pl_slots[i].used < pl_serial && (!oldest || pl_slots[i].used < oldest->used)) oldest = &pl_slots[i];
        }
        while (free && at + pages <= PL_PAGES) {
            u32 past = 0U;
            for (u32 i = 0U; i < PL_SLOTS; i++)
                if (pl_slots[i].pages && pl_slots[i].first < at + pages && pl_slots[i].first + pl_slots[i].pages > at &&
                    pl_slots[i].first + pl_slots[i].pages > past)
                    past = pl_slots[i].first + pl_slots[i].pages;
            if (!past) {
                *free = (struct pl_slot){id, at, pages, pl_serial, 0U, 0U};
                return free;
            }
            at = past;
        }
        if (!oldest) return 0;
        oldest->pages = 0U;
    }
}

static u8 *pl_bytes(const struct pl_slot *slot) { return pl_pool + slot->first * PL_PAGE; }

static u32 pl_reads, pl_read_bytes; /* for the measurements */

/* A picture of the pack. load: also fetch it. 0: not here (yet). */
static struct pl_slot *pl_picture_of(int id, int load) {
    const struct pl_picture *p;
    struct pl_slot *slot;
    u32 strips;
    if (id < 0 || (u32)id >= pl_pack.pic_count) return 0;
    slot = pl_find((u32)id, 0U, 0U);
    if (slot) {
        slot->used = pl_serial;
        return slot;
    }
    p = &pl_pack.pics[id];
    strips = (p->h + PL_STRIP - 1U) / PL_STRIP;
    if (!load || !p->stored || !p->w || !p->h || p->w > 2160U || p->h > 1440U ||
        p->raw != strips * 1024U + (u32)p->w * p->h)
        return 0;
    slot = pl_room((u32)id, p->raw);
    if (!slot) return 0;
    if (!pl_expand(p->at, p->stored, p->raw, pl_bytes(slot), p->raw)) {
        slot->pages = 0U;
        return 0;
    }
    pl_reads++, pl_read_bytes += p->stored;
#ifdef PL_MEASURE
    fprintf(stderr, "m read %u %u\n", p->stored, p->raw);
#endif
    slot->w = p->w, slot->h = p->h;
    return slot;
}

/* ---- opening ---- */

/* The words of an operation that are colours. Any other is a place, a size or a
 * number, and small: then nothing that is made of them can run over or last. */
static int pl_op_fits(const int *o) {
    static const u32 colors[PL_GRID + 1U] = {
        [PL_TEXT] = 1U << 7 | 1U << 12, [PL_HELP] = 1U << 7 | 1U << 8 | 1U << 12, [PL_CLOCK] = 1U << 7 | 1U << 8 | 1U << 12,
        [PL_STATUS] = 1U << 7 | 1U << 8 | 1U << 12, [PL_LIST] = 1U << 7 | 1U << 8 | 1U << 10 | 1U << 19 | 1U << 23,
        [PL_CAROUSEL] = 1U << 7 | 1U << 8 | 1U << 26, [PL_GRID] = 1U << 7 | 1U << 8 | 1U << 26};
    if (o[0] < PL_PIC || o[0] > PL_GRID) return 0;
    for (u32 i = 1U; i < PL_OP; i++)
        if (!(colors[o[0]] >> i & 1U) && (o[i] > 32767 || o[i] < -32768)) return 0;
    if (o[0] == PL_GAMEPIC && (o[1] < 0 || o[1] > 2 || o[4] < 0 || o[5] < 0)) return 0;
    return o[0] < PL_CAROUSEL || (o[12] > 0 && o[12] <= 2048 && o[13] >= 0 && o[13] <= 256);
}

/* 1: this file is now what is drawn from. The one before stays when it is bad. */
static int pl_take(int fd, const u8 *map, u32 bytes) {
    struct pl_head head;
    u32 words, was_bytes = pl_pack.bytes;
    const u8 *was_map = pl_pack.map;
    int was_fd = pl_pack.fd;
    const u8 *in;
    const u32 *x = pl_index;
    pl_pack.fd = fd, pl_pack.map = map, pl_pack.bytes = bytes;
    in = bytes < sizeof(head) ? 0 : pl_part(0U, sizeof(head), pl_stored, sizeof(pl_stored));
    if (in) pl_copy(&head, in, sizeof(head));
    if (!in || head.magic != PL_MAGIC || head.version != 1U || head.raw > PL_INDEX_BYTES || head.raw < 40U ||
        head.raw % 4U || head.bytes != bytes || head.base > bytes || head.stored > bytes - 64U ||
        !(in = pl_part(64U, head.stored, pl_stored, sizeof(pl_stored)))) {
        pl_pack.fd = was_fd, pl_pack.map = was_map, pl_pack.bytes = was_bytes;
        return 0;
    }
    /* From here the tables of the one before are gone. */
    pl_pack.pic_count = pl_pack.place_count = pl_pack.op_count = pl_pack.font_count = 0U;
    pl_pack.serial++;
    for (u32 i = 0U; i < PL_SLOTS; i++) pl_slots[i].pages = 0U;
    if (pl_unpack(in, head.stored, (u8 *)pl_index, head.raw) != head.raw) return 0;
    words = head.raw / 4U;
    pl_pack.base = head.base;
#define PL_FITS(at, count, each) ((at) <= words && (count) <= (words - (at)) / (each))
    if (x[8] != PL_OP || !PL_FITS(x[1], x[0], 7U) || !PL_FITS(x[3], x[2], 6U) ||
        !PL_FITS(x[5], x[4], 10U) || !PL_FITS(x[7], x[6], PL_OP) || x[2] > PL_FONTS ||
        x[0] > 4096U) /* pl_bad has a bit for each */
        return 0;
    pl_pack.pics = (const struct pl_picture *)(pl_index + x[1]), pl_pack.pic_count = x[0];
    pl_pack.places = (const struct pl_place *)(pl_index + x[5]), pl_pack.place_count = x[4];
    pl_pack.ops = (const int (*)[PL_OP])(pl_index + x[7]), pl_pack.op_count = x[6];
    for (u32 i = 0U; i < pl_pack.op_count; i++)
        if (!pl_op_fits(pl_pack.ops[i])) {
            pl_pack.pic_count = pl_pack.place_count = pl_pack.op_count = 0U;
            return 0;
        }
    /* The letters stay: a text never waits. */
    u32 used = 0U;
    for (u32 i = 0U; i < x[2]; i++) {
        const struct pl_font_entry *f = (const struct pl_font_entry *)(pl_index + x[3]) + i;
        const struct pl_glyph *g = (const struct pl_glyph *)(pl_font_room + used);
        u32 head_bytes = PL_GLYPHS * sizeof(struct pl_glyph);
        if (f->count != PL_GLYPHS || f->line < 1 || f->line > 160 || f->cap < 0 || f->cap > 160 || f->raw < head_bytes || f->raw > sizeof(pl_font_room) - used ||
            !pl_expand(f->at, f->stored, f->raw, pl_font_room + used, sizeof(pl_font_room) - used))
            break;
        for (u32 c = 0U; c < PL_GLYPHS; c++)
            if (g[c].at > f->raw - head_bytes || (u32)g[c].w * g[c].h > f->raw - head_bytes - g[c].at) {
                pl_pack.pic_count = pl_pack.place_count = pl_pack.op_count = pl_pack.font_count = 0U;
                return 0;
            }
        pl_fonts[i] = (struct pl_font){g, pl_font_room + used + head_bytes, f->line, f->cap};
        pl_pack.font_count = i + 1U;
        used += (f->raw + 3U) & ~3U;
    }
    if (was_fd >= 0 && was_fd != fd) sys_close(was_fd);
    pl_pack.plain = x[9] < pl_pack.font_count ? x[9] : 0U;
    if (!pl_pack.font_count) pl_pack.place_count = 0U;
    return pl_pack.place_count != 0U;
}

static int pl_open(const char *path, int keep) {
    long fd = fixed_open(path, O_RDONLY | O_CLOEXEC), bytes;
    const u8 *map = 0;
    int ok;
    if (fd < 0) return 0;
    bytes = sys_lseek((int)fd, 0, 2);
    if (bytes < 64 || bytes > (keep ? PL_START_BYTES : 96L << 20)) {
        sys_close((int)fd);
        return 0;
    }
    if (keep) {
        long got = (long)sys_mmap_readonly((int)fd, (u64)bytes);
        if (got > 0 || got < -4095) map = (const u8 *)got;
        sys_close((int)fd);
        if (!map) return 0;
        fd = -1;
    }
    ok = pl_take((int)fd, map, (u32)bytes);
    if (!ok && fd >= 0 && pl_pack.fd != (int)fd) sys_close((int)fd);
    pl_pack.from_card = ok && !keep;
    return ok;
}

static u32 pl_name(const char *kind, const char *name) {
    u32 hash = 2166136261U;
    for (; *kind; kind++) hash = (hash ^ (u8)*kind) * 16777619U;
    for (; *name; name++) hash = (hash ^ (u8)*name) * 16777619U;
    return hash;
}

static const struct pl_place *pl_place_named(u32 name) {
    for (u32 i = 0U; i < pl_pack.place_count; i++)
        if (pl_pack.places[i].name == name) return &pl_pack.places[i];
    return 0;
}

static const int (*pl_screen(const struct pl_place *place, u32 which, u32 *count))[PL_OP] {
    *count = 0U;
    if (!place || place->screen[which][0] < 0 || place->screen[which][1] < 0 ||
        (u32)place->screen[which][0] > pl_pack.op_count ||
        place->screen[which][1] > 64 || (u32)place->screen[which][1] > pl_pack.op_count - (u32)place->screen[which][0])
        return 0;
    *count = (u32)place->screen[which][1];
    return pl_pack.ops + place->screen[which][0];
}
