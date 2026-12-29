/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Phoebe: a magical anime theme (apps/phoebe/README.md). The paintings are
 * David Revoy's Pepper&Carrot artworks (CC BY 4.0), one for each Home root,
 * made into blocks by tools/phoebe/make-art.py. The banner, the gold frame, the
 * ribbons, the stars and the small guide bird are drawn here. The bird flies to
 * the chosen row, a new page blooms open, and A on a game leaves a burst of
 * light and feathers on the screen while the game loads. A press is drawn at its
 * end state at once; only the ornaments move, and nothing runs while they are
 * still. Part of bird-launcher.c. */

#include "../xmbird/assets.generated.h" /* our own icons and the M PLUS 1p letters */

#define DW 720
#define DH 480
#ifndef PHOEBE_MS
#define PHOEBE_MS 1U           /* 0 builds one that doesn't move */
#endif
#define PB_FLY_MS 160U         /* the bird, row to row */
#define PB_BLOOM_MS 280U       /* a page opening */
#define PB_FRAME_MS 16U
#define DP_VSYNC 0x40044620UL

#define PB_ART_W 420U
#define PB_ART_H 480U
#define PB_ART_X 300
#define PB_ART_BYTES 100800U
#define PB_APPS_READY "/run/bird/application-contract-ready"

#define PB_NIGHT 0x170a2eU
#define PB_GOLD 0xf6cf7aU
#define PB_ROSE 0xff6fb5U
#define PB_VIOLET 0x8a55ffU
#define PB_SKY 0x7fe4ffU
#define DP_WATER PB_NIGHT
#define DP_CREAM 0xfff4ecU
#define DP_DIM 0xc3b0e0U

struct dp_box { int x0, y0, x1, y1; };
static const struct dp_box dp_full = {0, 0, DW, DH};
static const struct dp_box pb_left = {0, 0, 364, DH};
static u32 dp_back[DW * DH] __attribute__((aligned(4096)));
static struct dp_box dp_clip;

/* ---- pixels ---- */

static inline u32 dp_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void dp_fill(int x, int y, int w, int h, u32 tone, u32 share) {
    int left = x < dp_clip.x0 ? dp_clip.x0 : x, top = y < dp_clip.y0 ? dp_clip.y0 : y;
    int right = x + w > dp_clip.x1 ? dp_clip.x1 : x + w;
    int bottom = y + h > dp_clip.y1 ? dp_clip.y1 : y + h;
    for (int row = top; row < bottom; row++)
        for (int column = left; column < right; column++)
            dp_back[row * DW + column] =
                share >= 256U ? tone : dp_mix(dp_back[row * DW + column], tone, share);
}

struct dp_font {
    const struct xmb_glyph *glyphs;
    const u8 *bits;
    int ascent;
};

static const struct dp_font dp_big = {xmb_big_glyphs, xmb_big_bits, XMB_BIG_ASCENT};
static const struct dp_font dp_mid = {xmb_mid_glyphs, xmb_mid_bits, XMB_MID_ASCENT};
static const struct dp_font dp_small = {xmb_small_glyphs, xmb_small_bits, XMB_SMALL_ASCENT};

static const struct xmb_glyph *dp_glyph(const struct dp_font *font, char c) {
    u32 code = (u8)c;
    return &font->glyphs[code >= 32U && code < 127U ? code - 32U : (u32)('?' - 32)];
}

static int dp_coded(const char *text) {
    if (look_marked(text)) return 1;
    for (; *text; text++)
        if (language_byte(*text) || (u8)*text >= 0x7fU) return 1;
    return 0;
}

static int dp_width(const struct dp_font *font, const char *text) {
    int width = 0;
    if (dp_coded(text)) return (int)string_length(text) * 12;
    while (*text) width += dp_glyph(font, *text++)->advance;
    return width;
}

/* Words with their middle at y, cut with dots at limit. Returns where they end. */
static int dp_text(const struct dp_font *font, int x, int y, const char *text,
                   u32 tone, u32 alpha, int limit) {
    int top = y - font->ascent * 55 / 100 - 2, end = x + limit, cut;
    if (dp_coded(text)) {
        /* A language's own letters, which only the menu's font knows. */
        if (x >= dp_clip.x0 && x < dp_clip.x1 && y >= dp_clip.y0 && y < dp_clip.y1)
            draw_text_limited(x, y - 7, text, 2, dp_mix(DP_WATER, tone, alpha), (u32)(limit / 12));
        return x + dp_width(font, text);
    }
    cut = dp_width(font, text) > limit;
    if (cut) end -= 3 * dp_glyph(font, '.')->advance;
    while (*text) {
        const struct xmb_glyph *g = dp_glyph(font, *text++);
        const u8 *mask = font->bits + g->at;
        if (x + g->advance > end) break;
        for (int row = 0; row < g->height; row++) {
            int at = top + g->top + row;
            if (at < dp_clip.y0 || at >= dp_clip.y1) continue;
            for (int column = 0; column < g->width; column++) {
                u32 a = mask[row * g->width + column];
                int px = x + g->left + column;
                if (a && px >= dp_clip.x0 && px < dp_clip.x1)
                    dp_back[at * DW + px] = dp_mix(dp_back[at * DW + px], tone, a * alpha >> 8);
            }
        }
        x += g->advance;
    }
    if (cut) x = dp_text(font, x, y, "...", tone, alpha, limit);
    return x;
}

static void dp_centred(const struct dp_font *font, int x, int y, const char *text,
                       u32 tone, u32 alpha, int limit) {
    int width = dp_width(font, text);
    if (width > limit) width = limit;
    (void)dp_text(font, x - width / 2, y, text, tone, alpha, limit);
}

/* The menu's words are capitals; here they are written as titles. */
static const char *dp_title(const char *label, char *out, u32 size) {
    u32 length = 0U;
    int first = 1;
    if (dp_coded(label)) return label;
    for (; label[length] && length + 1U < size; length++) {
        char c = label[length];
        if (!first && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = c == ' ' || c == '&' || c == '/' || c == '-';
        out[length] = c;
    }
    out[length] = 0;
    return out;
}

/* A node's name is a title, and a system's is written as its maker writes it.
 * A game's or a file's is its own. */
static const char *dp_item_title(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return look_system_name(name, out, size);
    return item >= ITEM_NODE && item < ITEM_SYSTEM ? dp_title(name, out, size) : name;
}

/* An icon, its middle at (cx, cy), 32 or 64 pixels. */
static void dp_icon(int cx, int cy, u32 icon, int size, u32 tone, u32 alpha) {
    const u8 *mask = size == 64 ? xmb_icons + icon * 4096U : xmb_icons_half + icon * 1024U;
    int left = cx - size / 2, top = cy - size / 2;
    for (int y = 0; y < size; y++) {
        if (top + y < dp_clip.y0 || top + y >= dp_clip.y1) continue;
        for (int x = 0; x < size; x++) {
            u32 a = mask[y * size + x];
            if (a && left + x >= dp_clip.x0 && left + x < dp_clip.x1) {
                u32 *out = &dp_back[(top + y) * DW + left + x];
                *out = dp_mix(*out, tone, a * alpha >> 8);
            }
        }
    }
}

static const struct dp_root {
    const char *key;
    u32 tone;
    u8 icon;
} dp_roots[] = {
    {"menu-play", 0xff7d86U, XI_PLAY},        {"menu-listen", 0xffb656U, XI_LISTEN},
    {"menu-read", 0xd6dd5aU, XI_READ},        {"menu-watch", 0x55dcb0U, XI_WATCH},
    {"menu-create", 0x58c6f4U, XI_CREATE},    {"menu-tools", 0x94a4ffU, XI_TOOLS},
    {"menu-recent", 0xc98cf5U, XI_CLOCK},     {"menu-manage", 0x80d878U, XI_SLIDERS},
    {"menu-quit", 0xff9060U, XI_POWER},       {"menu-favorites", 0xffd860U, XI_STAR},
    {"menu-collections", 0x78bcffU, XI_STACK},
};

static struct dp_root dp_root_of(u32 node) {
    struct dp_root look = {"", 0xa9a0ffU, XI_APP};
    const char *key = menu_node[node].key;
    for (u32 i = 0U; key && i < sizeof(dp_roots) / sizeof(dp_roots[0]); i++)
        if (string_starts_with(key, dp_roots[i].key)) return dp_roots[i];
    return look;
}

static const char *dp_row_value(u32 item, const char **name) {
    const struct menu_node *node;
    const char *label, *text;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0]) return 0;
    label = node->label;
    text += string_length(label) < string_length(text) ? string_length(label) : 0U;
    while (*text == ' ' || *text == ':') text++;
    *name = label;
    return text;
}

static const char *dp_place(u32 root) {
    if (view == VIEW_MENU) return menu_node[menu_page].label;
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return catalog_system_name(active_system);
    if (view == VIEW_MEDIA_ENTRIES) return catalog_media_category_name(active_media_category);
    if (view == VIEW_COLLECTION) return open_name;
    if (view == VIEW_SEARCH) return menu_node[menu_list_node[MENU_LIST_SEARCH]].label;
    return menu_node[view_node() ? view_node() : root].label;
}


/* ---- ornaments ---- */

/* A pixel of light: added over what is there. */
static void pb_dot(int x, int y, u32 tone, u32 alpha) {
    if (x < dp_clip.x0 || x >= dp_clip.x1 || y < dp_clip.y0 || y >= dp_clip.y1) return;
    u32 *at = &dp_back[y * DW + x];
    *at = alpha >= 256U ? tone : dp_mix(*at, tone, alpha);
}

/* A filled ellipse with a soft rim. */
static void pb_disc(int cx, int cy, int rx, int ry, u32 tone, u32 alpha) {
    int all = rx * rx * ry * ry, rim = all / ((rx < ry ? rx : ry) + 1);
    for (int dy = -ry; dy <= ry; dy++)
        for (int dx = -rx; dx <= rx; dx++) {
            int d = dx * dx * ry * ry + dy * dy * rx * rx;
            if (d <= all) pb_dot(cx + dx, cy + dy, tone, d > all - rim ? alpha * 5U >> 3 : alpha);
        }
}

/* A four-pointed star: two thin rays and a bright heart. */
static void pb_star(int x, int y, int r, u32 tone, u32 alpha) {
    for (int i = -r; i <= r; i++) {
        u32 a = alpha * (u32)(r + 1 - (i < 0 ? -i : i)) / (u32)(r + 1);
        pb_dot(x + i, y, tone, a);
        pb_dot(x, y + i, tone, a);
    }
    if (r > 3) pb_disc(x, y, r / 4, r / 4, 0xffffffU, alpha);
}

/* A curl of the frame: a quarter ring around (cx, cy) toward (sx, sy). */
static void pb_curl(int cx, int cy, int r, int sx, int sy, u32 tone) {
    for (int y = 0; y <= r; y++)
        for (int x = 0; x <= r; x++) {
            int d = x * x + y * y;
            if (d <= r * r && d > (r - 3) * (r - 3)) pb_dot(cx + sx * x, cy + sy * y, tone, 256U);
        }
}

/* The gold frame around the list, with a curl and a jewel at each corner. */
static void pb_ornate(int x0, int y0, int x1, int y1, u32 jewel) {
    dp_fill(x0 + 18, y0, x1 - x0 - 36, 2, PB_GOLD, 230U);
    dp_fill(x0 + 18, y1 - 2, x1 - x0 - 36, 2, PB_GOLD, 230U);
    dp_fill(x0, y0 + 18, 2, y1 - y0 - 36, PB_GOLD, 230U);
    dp_fill(x1 - 2, y0 + 18, 2, y1 - y0 - 36, PB_GOLD, 230U);
    dp_fill(x0 + 26, y0 + 5, x1 - x0 - 52, 1, PB_GOLD, 90U);
    dp_fill(x0 + 26, y1 - 6, x1 - x0 - 52, 1, PB_GOLD, 90U);
    for (int k = 0; k < 4; k++) {
        int sx = k & 1 ? 1 : -1, sy = k & 2 ? 1 : -1;
        int cx = sx < 0 ? x0 + 18 : x1 - 19, cy = sy < 0 ? y0 + 18 : y1 - 19;
        pb_curl(cx, cy, 18, sx, sy, PB_GOLD);
        pb_curl(cx + sx * 4, cy + sy * 4, 7, -sx, -sy, PB_GOLD);
        pb_disc(cx + sx * 9, cy + sy * 9, 4, 4, jewel, 256U);
        pb_dot(cx + sx * 9 - 1, cy + sy * 9 - 1, 0xffffffU, 256U);
    }
    pb_star((x0 + x1) / 2, y1 - 1, 9, PB_GOLD, 256U);
}

/* A ribbon from x0 to x1, its ends cut like a swallow's tail, shaded across. */
static void pb_ribbon(int x0, int x1, int cy, int half, u32 from, u32 to, u32 alpha, int notch_left) {
    int w = x1 - x0;
    if (w <= 0) return;
    /* Colour depends on the column and whether the row is the top gloss. */
    int start = x0 < dp_clip.x0 ? dp_clip.x0 : x0;
    int end = x1 > dp_clip.x1 ? dp_clip.x1 : x1;
    u32 tones[DW], gloss[DW];
    for (int x = start; x < end; x++) {
        tones[x] = dp_mix(from, to, (u32)(x - x0) * 256U / (u32)w);
        gloss[x] = dp_mix(tones[x], 0xffffffU, 36U);
    }
    for (int dy = -half; dy <= half; dy++) {
        if (cy + dy < dp_clip.y0 || cy + dy >= dp_clip.y1) continue;
        int cut = half - (dy < 0 ? -dy : dy);
        int left = x0 + (notch_left ? cut * 2 / 3 : 0), right = x1 - cut * 2 / 3;
        if (left < start) left = start;
        if (right > end) right = end;
        const u32 *shade = dy < -half / 3 ? gloss : tones;
        u32 *row = dp_back + (cy + dy) * DW;
        if (alpha >= 256U)
            for (int x = left; x < right; x++) row[x] = shade[x];
        else
            for (int x = left; x < right; x++) row[x] = dp_mix(row[x], shade[x], alpha);
        if (dy == -half || dy == half)
            for (int x = left; x < right; x++) row[x] = dp_mix(row[x], PB_GOLD, 220U);
    }
}

/* The guide: a small round bird with a swept crest, two tail feathers and a
 * star in its beak's reach. wing: 0 folded, else how high it is raised. */
static void pb_bird(int x, int y, int wing, int k) {
    for (int i = 0; i < 16; i++) { /* tail, two feathers */
        pb_disc(x - k * (10 + i), y + k * (1 - i / 3), 2 * k, 2 * k, dp_mix(0x6fd8ffU, PB_VIOLET, (u32)i * 16U), 256U);
        if (i < 12)
            pb_disc(x - k * (10 + i), y + k * (5 + i / 5), 2 * k, k, dp_mix(0x6fd8ffU, PB_ROSE, (u32)i * 21U), 256U);
    }
    pb_disc(x, y + k, 12 * k, 10 * k, 0x6fd8ffU, 256U);
    pb_disc(x + 3 * k, y + 5 * k, 8 * k, 6 * k, 0xfff2d8U, 256U);
    pb_disc(x + 6 * k, y - 6 * k, 8 * k, 8 * k, 0x8fe2ffU, 256U);
    for (int i = 0; i < 9; i++) pb_disc(x + k * (3 - i), y - k * (13 + i / 3), k, k, PB_ROSE, 256U);
    pb_disc(x + 9 * k, y - 7 * k, 2 * k, 3 * k, 0x2a1247U, 256U);
    pb_disc(x + 8 * k, y - 9 * k, k / 2, k / 2, 0xffffffU, 256U);
    pb_disc(x + 8 * k, y - 2 * k, 3 * k, 2 * k, PB_ROSE, 150U);
    for (int i = 0; i < 7; i++) dp_fill(x + k * (13 + i), y + k * (-6 + i / 2), k, k * (4 - i / 2), PB_GOLD, 256U);
    if (wing)
        for (int i = 0; i < 14; i++)
            pb_disc(x - k * (2 + i / 2), y - k * (i * wing / 14), k * (6 - i / 3), 3 * k,
                    dp_mix(0x9fe8ffU, 0xffffffU, (u32)i * 16U), 256U);
    else
        pb_disc(x - 3 * k, y + k, 8 * k, 5 * k, 0x4fbfeeU, 256U);
    dp_fill(x, y + 11 * k, 2 * k, 3 * k, PB_GOLD, 256U);
    dp_fill(x + 5 * k, y + 11 * k, 2 * k, 3 * k, PB_GOLD, 256U);
}

/* A direction of the circle, 24 to the turn, times 256. */
static const short pb_turn[24] = {256, 247, 222, 181, 128, 66, 0, -66, -128, -181, -222, -247,
                                  -256, -247, -222, -181, -128, -66, 0, 66, 128, 181, 222, 247};
static int pb_cos(u32 at) { return pb_turn[at % 24U]; }
static int pb_sin(u32 at) { return pb_turn[(at + 18U) % 24U]; }

/* ---- the paintings ---- */

static u8 pb_art[PB_ART_BYTES] __attribute__((aligned(16)));
static int pb_art_held = -1; /* which root's, -1: none */

static int pb_open(const char *file, int card) {
    static const char *const folder[] = {
        "/opt/bird/theme/", "../early/", LIVE_STORAGE_ROOT "/bird-data/Bird/app-files/phoebe/",
    };
    char path[256];
    for (u32 i = 0U; i < 3U; i++) {
        u32 length = 0U;
        long fd;
        if (i && !card) break;
        if (i == 1U) { /* beside this program, in its package */
            long n = syscall6(78 /* readlinkat */, AT_FDCWD, (long)"/proc/self/exe", (long)path, 200, 0, 0);
            if (n <= 0 || n >= 200) continue;
            while (n && path[n - 1] != '/') n--;
            length = (u32)n;
        }
        length = append_text(path, length, folder[i]);
        (void)append_text(path, length, file);
        fd = fixed_open(path, O_RDONLY | O_CLOEXEC);
        if (fd >= 0) return (int)fd;
    }
    return -1;
}

/* 1: picture number `want` of a file is now held. */
static int pb_read(int fd, u32 want) {
    u32 head[2];
    int ok;
    if (fd < 0) return 0;
    ok = read_exact(fd, head, sizeof(head), 0U) == 0 && head[0] == 0x31424850U /* PHB1 */ &&
         want < head[1] &&
         read_exact(fd, pb_art, PB_ART_BYTES, 8U + (u64)want * PB_ART_BYTES) == 0;
    sys_close(fd);
    return ok;
}

/* The painting of a root. The start archive holds the first; the others are on
 * the card and are read only once applications are ready, so that they are
 * never in the start's way. Until then the first stands in. */
static void pb_want(u32 which) {
    /* A bit for each picture the card could not give: a frame doesn't ask again. */
    static u32 bad;
    if (pb_art_held == (int)which) return;
    if (which && storage_ready && !(bad >> which & 1U)) {
        long fd = fixed_open(PB_APPS_READY, O_RDONLY);
        if (fd >= 0) {
            int from = pb_open("art.phb", 1);
            sys_close((int)fd);
            if (from >= 0) {
                pb_art_held = pb_read(from, which) ? (int)which : -1;
                if (pb_art_held >= 0) return;
            }
            bad |= 1U << which;
        }
    }
    if (!pb_art_held) return;
    pb_art_held = !(bad & 1U) && pb_read(pb_open("first.phb", storage_ready), 0U) ? 0 : -1;
    if (pb_art_held && storage_ready) bad |= 1U;
}

static void dp_show(struct dp_box box) {
    u32 none = 0U;
    box.x0 &= ~3, box.x1 = (box.x1 + 3) & ~3;
    (void)sys_ioctl(fb_fd, DP_VSYNC, &none);
    BIRD_PROFILE_RECTANGLE(box.x0, box.y0, box.x1 - box.x0, box.y1 - box.y0);
    for (int y = box.y0; y < box.y1; y++) {
        const xrgb_quad *from = (const xrgb_quad *)(const void *)(dp_back + y * DW + box.x0);
        volatile xrgb_quad *to =
            (volatile xrgb_quad *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE + (u64)(u32)box.x0 * 4U);
        for (int n = (box.x1 - box.x0) / 4; n; n--) *to++ = *from++;
    }
    framebuffer_barrier();
}

/* ---- where we are ---- */

static u32 dp_tiles(u8 *row, u32 *muted) { return menu_page_rows(MENU_NODE_HOME, row, muted); }

/* Which root this is, how far down, and its place among Home's nine. */
static u32 dp_where(u32 *root, u32 *level) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count = dp_tiles(row, &muted);
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    u32 depth = 0U;
    if (view == VIEW_MENU && !menu_page) {
        u32 at = selection < count ? selection : 0U;
        *root = count ? row[at] : 0U;
        *level = 0U;
    } else {
        while (node && menu_parent(node)) node = menu_parent(node), depth++;
        if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
            view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION)
            depth++;
        *root = node;
        *level = depth + 1U;
    }
    {
        static const char *const key[9] = {"menu-play", "menu-listen", "menu-read", "menu-watch",
            "menu-create", "menu-tools", "menu-recent", "menu-manage", "menu-quit"};
        const char *own = *root ? menu_node[*root].key : 0;
        for (u32 i = 0U; own && i < 9U; i++)
            if (string_starts_with(own, key[i])) return i;
    }
    return 0U;
}

/* ---- movement ---- */

static u64 pb_fly_at, pb_bloom_at, pb_next_ms;
static int pb_fly_from, pb_bird_y = 100, pb_flying, pb_blooming, pb_shown;
static struct { u32 view, page, place, level; } pb_was;

/* 0..256 of a movement that began at `began`, eased. */
static u32 pb_eased(u64 now, u64 began, u32 ms) {
    u32 t = (u32)(now - began) >= ms ? 256U : (u32)(now - began) * 256U / ms;
    u32 left = 256U - t;
    return 256U - left * left / 256U;
}

static void pb_key_dot(int x, int y, int w, int h, u32 tone) { dp_fill(x, y, w, h, tone, 256U); }
/* ---- the buttons' words ---- */

static int pb_hint(int x, const char *button, u32 tone, const char *word) {
    char title[48];
    tone = bird_key_fill(button, tone);
    const char *name = dp_title(word, title, sizeof(title));
    int w = dp_width(&dp_small, name);
    if (w > 130) w = 130;
    pb_disc(x + 11, 456, 11, 11, tone, 256U);
    dp_centred(&dp_small, x + 11, 456, bird_key_mark(button), bird_key_ink(button, PB_NIGHT), 256U, 24);
    bird_key_over(button, x + 11, 456, 22, bird_key_ink(button, PB_NIGHT), pb_key_dot);
    (void)dp_text(&dp_small, x + 27, 456, name, DP_CREAM, 256U, 130);
    return x + 27 + w + 16;
}

static void pb_hints(u32 level) {
    const char *action = selected_action();
    int confirm = pending_replacement == PENDING_REPLACEMENT_CONFIRM;
    int y_add = !confirm && selected_can_be_favorite(), x_random = !confirm && random_scope() != RANDOM_NONE;
    int x = 12;
    /* A dark strip first, so that the words stay readable over any painting. */
    pb_ribbon(2, 250 + 110 * (y_add + x_random), 456, 17, PB_NIGHT, 0x2a1250U, 220U, 0);
    if (confirm) {
        x = pb_hint(x, "A", PB_SKY, menu_word[WORD_REPLACE]);
        (void)pb_hint(x, "B", PB_ROSE, menu_word[WORD_KEEP]);
        return;
    }
    if (action) x = pb_hint(x, "A", PB_SKY, action);
    if (level) x = pb_hint(x, "B", PB_ROSE, menu_word[WORD_BACK]);
    if (y_add)
        x = pb_hint(x, "Y", PB_GOLD, menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
    if (x_random) (void)pb_hint(x, "X", 0xb9a0ffU, menu_word[WORD_RANDOM]);
}

/* A launch that waits for the card, or asks to replace one. */
static void pb_waiting(int x, int y, int limit) {
    char title[48];
    const char *head;
    int end;
    head = dp_title(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM ? WORD_REPLACE
                                                                                : WORD_QUEUED],
                    title, sizeof(title));
    end = dp_text(&dp_small, x, y, head, PB_GOLD, 256U, 110);
    (void)dp_text(&dp_small, end + 8, y, pending_launch_name(&pending_launch), DP_CREAM, 256U,
                  x + limit - end - 8);
}

/* ---- the screen ---- */

/* The night behind the list: plain where it meets the painting, a soft violet
 * glow and still stars elsewhere. */
static void pb_night(void) {
    static const struct { short x, y, r; } star[] = {
        {30, 40, 3}, {352, 24, 6}, {120, 6, 4}, {290, 64, 3}, {6, 190, 4}, {362, 260, 3},
        {4, 330, 6}, {372, 120, 4}, {20, 434, 3}, {330, 436, 5}, {210, 440, 2}, {364, 392, 2},
        {66, 66, 2}, {250, 10, 2}};
    for (int y = dp_clip.y0; y < dp_clip.y1; y++) {
        u32 *row = dp_back + y * DW;
        for (int x = dp_clip.x0; x < dp_clip.x1 && x < PB_ART_X; x++) {
            int far = (x * x + (y - 40) * (y - 40)) >> 8;
            row[x] = far < 220 ? dp_mix(PB_NIGHT, 0x4a1c7aU, (u32)(220 - far)) : PB_NIGHT;
        }
        for (int x = PB_ART_X > dp_clip.x0 ? PB_ART_X : dp_clip.x0; x < dp_clip.x1; x++) row[x] = PB_NIGHT;
    }
    if (pb_art_held >= 0)
        art_draw(dp_back + PB_ART_X, DW, pb_art, PB_ART_W, PB_ART_H);
    for (u32 i = 0U; i < sizeof(star) / sizeof(star[0]); i++)
        pb_star(star[i].x, star[i].y, star[i].r, i & 1U ? PB_SKY : PB_GOLD, 220U);
}

/* The night and the painting, made once for each painting and then copied: a
 * press costs the list and its ornaments, not the picture again. */
static u32 pb_still[DW * DH] __attribute__((aligned(4096)));
static int pb_still_for = -2;

static void pb_backdrop(void) {
    if (pb_still_for != pb_art_held) {
        struct dp_box box = dp_clip;
        dp_clip = dp_full;
        pb_night();
        for (u32 i = 0U; i < DW * DH; i++) pb_still[i] = dp_back[i];
        dp_clip = box;
        pb_still_for = pb_art_held;
        return;
    }
    for (int y = dp_clip.y0; y < dp_clip.y1; y++) {
        const xrgb_quad *from = (const xrgb_quad *)(const void *)(pb_still + y * DW);
        xrgb_quad *to = (xrgb_quad *)(void *)(dp_back + y * DW);
        for (int n = 0; n < DW / 4; n++) to[n] = from[n];
    }
}

static void pb_banner(const char *title, u32 tone) {
    pb_ribbon(6, 358, 36, 23, PB_ROSE, PB_VIOLET, 256U, 1);
    pb_ribbon(20, 344, 36, 18, dp_mix(PB_ROSE, PB_NIGHT, 90U), dp_mix(PB_VIOLET, PB_NIGHT, 90U), 256U, 1);
    int w = dp_width(&dp_big, title);
    if (w > 270) w = 270;
    (void)dp_text(&dp_big, 183 - w / 2, 37, title, PB_NIGHT, 160U, 270);
    (void)dp_text(&dp_big, 182 - w / 2, 36, title, DP_CREAM, 256U, 270);
    pb_star(182 - w / 2 - 16, 34, 8, PB_GOLD, 256U);
    pb_star(182 + w / 2 + 16, 34, 8, tone, 256U);
}

BAR_PUT(phoebe_mark_put, dp_fill(x, y, 1, 1, colour, share))

static void pb_battery(void) {
    char text[8];
    u32 length = 0U;
    int shown = battery_percent >= 0 && battery_percent <= 100 && bar_battery();
    int marks = bar_marks_wide();
    if (!shown && !marks) return;
    pb_ribbon((shown ? 644 : 704) - marks, 716, 22, 13, PB_NIGHT, PB_NIGHT, 215U, 1);
    if (!shown) {
        (void)draw_bar_smooth(phoebe_mark_put, 706, 13, DP_CREAM, BAR_REGULAR);
        return;
    }
    length = append_number(text, 0U, (u32)battery_percent);
    text[length++] = '%';
    text[length] = 0;
    (void)draw_bar_smooth(phoebe_mark_put, 646, 13, DP_CREAM, BAR_REGULAR);
    pb_star(658, 22, 6, charging_state == 1 ? 0x8ee08eU : PB_GOLD, 256U);
    (void)dp_text(&dp_small, 704 - dp_width(&dp_small, text), 22, text,
                  charging_state == 1 ? 0x8ee08eU : DP_CREAM, 256U, 60);
}

/* A game's own picture, in a gold frame over the painting. */
static void pb_told(const struct look_lines *told, int y) {
    const char *word[2] = {told->who, told->what};
    for (int i = 0; i < 2 && word[i][0]; i++) {
        int w = dp_width(&dp_small, word[i]);
        if (w > 290) w = 290;
        dp_fill(548 - w / 2 - 8, y + i * 24 - 12, w + 16, 24, PB_NIGHT, 190U);
        (void)dp_text(&dp_small, 548 - w / 2, y + i * 24, word[i], DP_CREAM, 256U, w);
    }
}

static void pb_cover(void) {
    struct look_lines told;
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD) return;
    int known = look_lines(&told, in_small);
    if (!(view_takes_pictures() && picture_width && picture_item == selected_game())) {
        if (known) pb_told(&told, 372);
        return;
    }
    if (known) pb_told(&told, 240 + (int)picture_height / 2 + 34);
    int x = 548 - (int)picture_width / 2, y = 240 - (int)picture_height / 2;
    dp_fill(x - 10, y - 10, (int)picture_width + 20, (int)picture_height + 20, PB_NIGHT, 180U);
    pb_ornate(x - 16, y - 16, x + (int)picture_width + 16, y + (int)picture_height + 16, PB_ROSE);
    art_draw(dp_back + y * DW + x, DW, picture_blocks, picture_width, picture_height);
}

/* The list, or Home's nine, inside the frame. */
static void pb_list(u32 root, u32 level) {
    u32 count = current_count(), chosen = selection, first, shown = level ? 7U : 9U;
    struct dp_root look = dp_root_of(root);
    int step = level ? 42 : 37, top = 96, x = 20;
    char words[96], title[96];
    const char *place = !level ? "" : view == VIEW_CHOICES ? item_name(choices.item)
                        : view == VIEW_ADD ? item_name(add_item) : dp_place(root);
    const char *note;
    if (view == VIEW_CHOICES) count = current_count();
    if (view == VIEW_ADD) count = add_rows();
    if (view == VIEW_SEARCH) {
        count = search_count;
        shown = 4U;
        if (chosen == SEARCH_KEYS) chosen = 99999U;
        u32 length = 0U;
        while (length < search_length) words[length] = search_query[length], length++;
        words[length] = 0;
        place = length ? words : dp_title(menu_word[WORD_SEARCH_HINT], title, sizeof(title));
    }
    if (!level) place = dp_title(menu_node[MENU_NODE_HOME].label, title, sizeof(title));
    else if (view == VIEW_GAMES) place = dp_item_title(ITEM_SYSTEM | active_system, place, title, sizeof(title));
    else if (view == VIEW_MENU || (view != VIEW_SEARCH && view != VIEW_CHOICES && view != VIEW_ADD))
        place = dp_title(place, title, sizeof(title));
    pb_banner(place, look.tone);
    if (!count && view != VIEW_SEARCH)
        (void)dp_text(&dp_mid, 56, top + 40, menu_word[WORD_LOADING], DP_DIM, 256U, 260);
    first = chosen < count && chosen >= shown ? chosen - shown / 2U : 0U;
    if (first + shown > count) first = count > shown ? count - shown : 0U;
    for (u32 i = first; i < count && i < first + shown; i++) {
        int y = top + (int)(i - first) * step;
        u32 item = ITEM_NONE, lit = i == chosen, alpha = 256U;
        const char *name, *value;
        char row_title[96], value_title[64];
        if (view == VIEW_CHOICES) {
            name = dp_title(menu_word[i ? WORD_POWER : WORD_EMULATOR], row_title, sizeof(row_title));
            value = i ? choices_power_text() : choices_core_text();
        } else {
            item = item_on_row(i);
            name = item_name(item);
            if (!name) continue;
            value = dp_row_value(item, &name);
            if (!value && view == VIEW_ADD && add_row_is_member(i)) value = "*";
            name = dp_item_title(item, name, row_title, sizeof(row_title));
        }
        if (view == VIEW_MENU && row_is_muted(i)) alpha = 100U;
        if (lit) {
            pb_ribbon(x - 6, 366, y, 18, PB_ROSE, PB_VIOLET, 236U, 0);
            pb_bird_y = y;
        }
        int left = x + 38, room = 352 - left - 6;
        if (!level) {
            struct dp_root of = dp_root_of(item >= ITEM_NODE && item < ITEM_SYSTEM ? item & ITEM_INDEX : 0U);
            if (!lit) dp_icon(x + 16, y, of.icon, 32, of.tone, alpha);
        } else if (!lit) {
            pb_star(x + 20, y, 4, look.tone, 200U);
        }
        if (value) {
            const char *shown_value = dp_title(value, value_title, sizeof(value_title));
            int w = dp_width(&dp_mid, shown_value);
            int settable = lit && (view == VIEW_CHOICES ||
                                   (view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING));
            if (w > 130) w = 130;
            (void)dp_text(&dp_mid, 336 - w, y, shown_value, lit ? DP_CREAM : PB_GOLD, alpha, 130);
            if (settable) {
                (void)dp_text(&dp_mid, 336 - w - 17, y, "<", PB_GOLD, 256U, 20);
                (void)dp_text(&dp_mid, 342, y, ">", PB_GOLD, 256U, 20);
            }
            room -= w + 36;
        }
        (void)dp_text(&dp_mid, left, y, name, DP_CREAM, lit ? alpha : alpha * 220U >> 8, room);
    }
    if (level && view != VIEW_SEARCH && count > shown) {
        int room = (int)shown * step - 16, size = room * (int)shown / (int)count;
        if (size < 8) size = 8;
        dp_fill(350, top - 12, 3, room, DP_DIM, 60U);
        dp_fill(350, top - 12 + (room - size) * (int)first / (int)(count - shown), 3, size, PB_GOLD, 256U);
    }
    note = !level ? 0 : view == VIEW_CHOICES ? choices_note() : view == VIEW_SEARCH ? 0 : selected_note();
    char of[32];
    {
        u32 item = !level || view == VIEW_CHOICES || view == VIEW_ADD || chosen >= count ? ITEM_NONE
                                                                                        : item_on_row(chosen);
        if (!note && item < ITEM_MEDIA && view != VIEW_GAMES && view != VIEW_SEARCH)
            note = look_system_name(catalog_system_name(catalog_entry_system(item)), of, sizeof(of));
    }
    if (view == VIEW_SEARCH) {
        if (search_length && !search_count)
            (void)dp_text(&dp_mid, 56, top, menu_word[WORD_NO_MATCH], DP_DIM, 256U, 280);
        return;
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) pb_waiting(30, 402, 300);
    else if (note && dp_coded(note) && string_length(note) > 19U) {
        /* The menu's letters are wider: two lines, broken between words. */
        char head[20];
        u32 cut = 19U;
        while (cut > 8U && note[cut] != ' ') cut--;
        for (u32 i = 0U; i < cut; i++) head[i] = note[i];
        head[cut] = 0;
        (void)dp_text(&dp_small, 30, 392, head, DP_DIM, 256U, 230);
        (void)dp_text(&dp_small, 30, 410, note + cut + (note[cut] == ' '), DP_DIM, 256U, 230);
    } else if (note) (void)dp_text(&dp_small, 30, 402, note, DP_DIM, 256U, 230);
    if (level && chosen < count) {
        u32 length = append_number(words, 0U, chosen + 1U);
        words[length++] = '/';
        length = append_number(words, length, count);
        words[length] = 0;
        (void)dp_text(&dp_small, 336 - dp_width(&dp_small, words), 402, words, DP_DIM, 256U, 90);
    }
}

static void pb_search_keys(void) {
    dp_fill(12, 270, 342, 158, PB_NIGHT, 235U);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 23 + (int)search_key_column(key) * 32;
        int y = 292 + (int)search_key_row(key) * 36;
        int width = wide ? 64 : 32;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0}, title[24];
        const char *label = !wide ? letter
            : dp_title(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE], title, sizeof(title));
        if (lit) pb_disc(x + width / 2, y, width / 2 - 1, 16, PB_ROSE, 256U);
        dp_centred(&dp_mid, x + width / 2, y, label, lit ? DP_CREAM : DP_DIM, 256U, width);
    }
}

/* The opening of a page: the frame swells to its size, two ribbons of light
 * run across it and stars burst at its corners. Only light over finished
 * words, never the whole screen. */
static void pb_bloom(u32 t) {
    u32 fade = 256U - t;
    for (int k = 0; k < 2; k++) {
        u32 tone = k ? PB_SKY : PB_ROSE;
        int head = (int)t * 460 / 256 - 40 - k * 50;
        for (int i = 0; i < 180; i++) {
            int x = head - i, at = x + 2640 + k * 99;
            int from = pb_sin((u32)(at / 11)), to = pb_sin((u32)(at / 11 + 1));
            int wave = (from * (11 - at % 11) + to * (at % 11)) / 11 * 26 / 256;
            int y = (k ? 300 : 150) + wave - (x * (k ? -1 : 1)) / 6;
            int half = 3 + (180 - i) / 22;
            for (int d = -half; d <= half; d++) {
                int far = d < 0 ? -d : d;
                u32 light = fade * (u32)(180 - i) / 200U * (u32)(half + 1 - far) / (u32)(half + 1);
                pb_dot(x, y + d, far < 2 ? 0xffffffU : tone, i < 30 ? light * (u32)i / 30U : light);
            }
        }
    }
    for (u32 n = 0U; n < 20U; n++) {
        int cx = n & 1U ? 352 : 14, cy = n & 2U ? 426 : 72;
        int reach = 10 + (int)(t * (30U + n * 3U) / 256U);
        pb_star(cx + pb_cos(n * 5U) * reach / 256, cy + pb_sin(n * 5U) * reach / 256, 3 + (int)(n % 5U),
                n % 3U ? PB_GOLD : 0xffffffU, fade);
    }
}

/* The transformation: a ring of light and feathers over the painting, part of
 * the one frame the launcher draws as a game starts. It stays on the screen
 * while the game loads: the launch waits for nothing. */
static void pb_burst(void) {
    const int cx = 540, cy = 232;
    for (int y = cy - 170; y <= cy + 170; y++)
        for (int x = cx - 170; x <= cx + 170; x++) {
            int d = ((x - cx) * (x - cx) + (y - cy) * (y - cy)) >> 7;
            if (d < 225) pb_dot(x, y, 0xffe6f6U, (u32)(225 - d) * 3U / 4U);
        }
    for (u32 n = 0U; n < 24U; n++) { /* feathers, turning outward */
        u32 tone = n % 3U == 0U ? PB_SKY : n % 3U == 1U ? PB_ROSE : PB_GOLD;
        int from = n & 1U ? 70 : 96, to = n & 1U ? 150 : 172;
        for (int r = from; r < to; r += 2) {
            int half = (r - from) * (to - r) * 36 / ((to - from) * (to - from)) + 1;
            int bend = (r - from) * (r - from) / 260;
            pb_disc(cx + (pb_cos(n) * r - pb_sin(n) * bend) / 256, cy + (pb_sin(n) * r + pb_cos(n) * bend) / 256,
                    half, half, tone, 200U);
        }
        pb_star(cx + pb_cos(n) * 188 / 256, cy + pb_sin(n) * 188 / 256, 5 + (int)(n % 4U) * 2,
                0xffffffU, 256U);
    }
    pb_bird(cx - 2, cy + 2, 26, 3);
    pb_star(cx + 62, cy - 56, 26, PB_GOLD, 256U);
}

/* The whole scene at this moment, as far as it is inside box. */
static void pb_compose(struct dp_box box) {
    volatile u8 *display = fb;
    u32 root, level, which = dp_where(&root, &level);
    u64 now = boot_ms();
    u32 bloom = 256U, fly = 256U;
    if (pb_blooming) {
        bloom = pb_eased(now, pb_bloom_at, PB_BLOOM_MS);
        if (bloom >= 256U) pb_blooming = 0;
    }
    if (pb_flying) {
        fly = pb_eased(now, pb_fly_at, PB_FLY_MS);
        if (fly >= 256U) pb_flying = 0;
    }
    pb_want(which);
    dp_clip = box;
    pb_backdrop();
    fb = (volatile u8 *)dp_back;
    {
        int in = (int)(256U - bloom) * 26 / 256;
        struct dp_root look = dp_root_of(root);
        dp_fill(10 + in, 68 + in, 346 - 2 * in, 362 - 2 * in, 0x0e0522U, 130U);
        pb_ornate(10 + in, 68 + in, 356 - in, 430 - in, look.tone);
        pb_list(root, level);
    }
    pb_cover();
    if (view == VIEW_SEARCH) pb_search_keys();
    if (view != VIEW_SEARCH || selection != SEARCH_KEYS) {
        int y = pb_flying ? pb_fly_from + (pb_bird_y - pb_fly_from) * (int)fly / 256 : pb_bird_y;
        if (pb_flying)
            for (u32 n = 1U; n < 9U; n++) { /* a trail of sparks behind it */
                int ty = y - (pb_bird_y - pb_fly_from) * (int)n / 10;
                if ((ty - pb_fly_from) * (pb_bird_y - pb_fly_from) < 0) break;
                pb_star(30 + pb_sin(n * 7U) * 12 / 256, ty, 8 - (int)n / 2, n & 1U ? PB_GOLD : PB_SKY,
                        (256U - fly) * (10U - n) / 10U + 60U);
            }
        pb_bird(36, y, pb_flying ? (fly < 128U ? 16 : 9) : 0, 1);
    }
    if (pb_blooming) pb_bloom(bloom);
    if (selected_status && string_equal(selected_status, "STARTING GAME")) pb_burst();
    pb_battery();
    pb_hints(level);
    if (!level) {
        pb_ribbon(478, 716, 456, 13, PB_NIGHT, PB_NIGHT, 190U, 1);
        (void)dp_text(&dp_small, 496, 456, "Art: David Revoy, CC BY 4.0", DP_DIM, 256U, 214);
    }
    fb = display;
    dp_show(box);
}

/* A whole new frame, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    u32 root, level;
    u64 now = boot_ms();
    if (!look_screen()) return 0;
    (void)dp_where(&root, &level);
    u32 place = view == VIEW_GAMES ? active_system
                : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    int moves = pb_shown && PHOEBE_MS && look_may_animate() && !saver && !menu_dim_level;
    if (pb_shown && (view != pb_was.view || menu_page != pb_was.page || place != pb_was.place ||
                     level != pb_was.level)) {
        pb_blooming = moves;
        pb_flying = 0;
        pb_bloom_at = now - PB_FRAME_MS;
    } else if (pb_shown) {
        static u32 was_selection;
        if (selection != was_selection) {
            pb_fly_from = pb_bird_y; /* where the last frame left it */
            pb_flying = moves;
            pb_fly_at = now - PB_FRAME_MS;
        }
        was_selection = selection;
    }
    pb_was.view = view, pb_was.page = menu_page, pb_was.place = place, pb_was.level = level;
    pb_compose(dp_full);
    pb_shown = 1;
    pb_next_ms = boot_ms() + PB_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the night and the first painting. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd < 0) {
        dp_clip = dp_full;
        pb_want(0U);
        pb_night();
        dp_show(dp_full);
    }
    pending_render_invalid = 0U;
    return 1;
}

static void look_input(void) {}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0; /* every button does what it does in the plain menu */
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!pb_flying && !pb_blooming) return timeout_ms;
    wait = pb_next_ms > now ? pb_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame of a movement, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now); /* nothing moves by itself: nothing to draw */
    if ((!pb_flying && !pb_blooming) || now < pb_next_ms) return;
    pb_next_ms = now + PB_FRAME_MS;
    pb_compose(pb_blooming ? dp_full : pb_left);
}
