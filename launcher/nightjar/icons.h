/* SPDX-License-Identifier: GPL-2.0-or-later
 * nightjar's things on screen: which one a row is, what is painted on it, and
 * its picture kept from frame to frame so a still one is only copied.
 * Included by nightjar.h after solid.h and models.h. */

#define NI_SLOTS 20U
#define NI_CELL 118                  /* a thing in the grid, pixels each way */
#define NI_CHOSEN 148
#define NI_PITCH 964U                /* how far it leans to show its top */

struct ni_slot {
    u32 item, stamp;
    const char *model;
    struct ns_thing thing;
    u32 seed, own;
    u8 used, kind, drawn, fine; /* drawn for this item, fine when up to date */
    u8 art_due, game, model_due, detail_due, art_kind;
    union {
        u32 tex[2][NS_TEX * NS_TEX];
        u32 banner[2 * NS_TEX * NS_TEX];
    };
    u32 sprite[NI_CELL * NI_CELL];
};
static struct ni_slot ni_slot[NI_SLOTS];
static u32 ni_stamp;
static u32 ni_front[NI_LARGE * NI_LARGE]; /* the chosen one, or the large one */
/* Decoding a cover and drawing a pose never overlap. */
_Static_assert(PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT <= NS_MOST * NS_MOST, "picture scratch");
/* Only the object in focus can request a larger cover. */
static struct ni_slot *nj_focus;
static u32 ni_have;

#define NI_FILE "Bird/app-files/nightjar/models.nj"
static int ni_fd = -1;

/* The regular menu can use its mounted package. At power on the early
 * menu sees the card overlay before any package has been mounted. */
static long ni_open(void) {
    const char *line = app_rows_text + sizeof(APP_ROWS_HEADER) - 1U;
    const char *end = app_rows_text + sizeof(app_rows_text);
    while (app_rows_tag && end - line > (long)sizeof("app\tnightjar\t") && *line) {
        if (string_starts_with(line, "app\tnightjar\t")) {
            char path[96];
            u32 at = append_text(path, 0U, "/run/bird/apps/nightjar-");
            line += sizeof("app\tnightjar\t") - 1U;
            u32 n = 0U;
            while (line < end && *line >= '0' && *line <= '9' && n < 9U) path[at + n++] = *line++;
            if (n && line < end && *line == '\t') {
                append_text(path, at + n, "/card/" NI_FILE);
                long fd = fixed_open(path, O_RDONLY | O_CLOEXEC);
                if (fd >= 0) return fd;
            }
            break;
        }
        while (line < end && *line) line++;
        if (line == end) break;
        line++;
    }
    return fixed_open(LIVE_STORAGE_ROOT "/bird-data/" NI_FILE, O_RDONLY | O_CLOEXEC);
}
#define NI_ROWS 128U
static u32 ni_heads[2U + 5U * NI_ROWS]; /* "NJM4", a folder's name and where its model is */
static u32 ni_models[2048U * 1024U / 4U]; /* only what is read takes memory */
static u32 ni_at[NI_ROWS];           /* where a row's model was put, in words, plus one */
static u32 ni_model_count, ni_used;
static u8 ni_models_tried;

/* The modelled things: not part of the program, so that the first picture does
 * not wait for them. Only the list of them is read here; a model is read when
 * a system wears it, so a card pays for its own systems alone. */
static int ni_load_models(void) {
    long fd, got = 0, n;
    if (ni_models_tried) return 0;
    ni_models_tried = 1U;
    fd = ni_open();
    if (fd < 0) return 0;
    while (got < (long)sizeof(ni_heads) &&
           (n = sys_pread((int)fd, (u8 *)ni_heads + got, sizeof(ni_heads) - (u32)got, (u64)got)) > 0)
        got += n;
    if (got < 8 || ni_heads[0] != 0x344d4a4eU /* NJM4 */ || ni_heads[1] > NI_ROWS ||
        8U + 20U * ni_heads[1] > (u32)got) {
        sys_close((int)fd);
        return 0;
    }
    ni_fd = (int)fd;
    ni_model_count = ni_heads[1];
    return 1;
}

static const u8 *ni_read_model(u32 row) {
    const u32 *head = ni_heads + 2U + 5U * row;
    u32 at = head[3], bytes = head[4], got = 0U;
    long n;
    for (u32 i = 0U; i < ni_model_count; i++) /* two folders, one model */
        if (ni_at[i] && ni_heads[2U + 5U * i + 3U] == at) return (const u8 *)(ni_models + ni_at[i] - 1U);
    if (bytes < NS_MESH_HEAD || bytes > sizeof(ni_models) - ni_used * 4U) return 0;
    while (got < bytes && (n = sys_pread(ni_fd, (u8 *)(ni_models + ni_used) + got, bytes - got, (u64)at + got)) > 0)
        got += (u32)n;
    if (got != bytes) return 0;
    const u8 *m = (const u8 *)(ni_models + ni_used);
    u32 verts = ns_word(m), tris = ns_word(m + 2), poses = m[4];
    if (!verts || verts > NS_MESH_MOST || !poses || !ns_word(m + 6) ||
        !m[5] || m[5] > 192U || ns_word(m + 8) > verts ||
        NS_MESH_HEAD + NS_TEXTURE_BYTES(m) + poses * 2U + verts * 14U + tris * 6U +
        ns_word(m + 8) * (poses - 1U) * 10U > bytes) return 0;
    ni_at[row] = ni_used + 1U;
    ni_used += (bytes + 3U) / 4U;
    return (const u8 *)(ni_models + ni_at[row] - 1U);
}

/* The systems that have a model of their own, by their folder's name. */
static const u8 *ni_model(const char *folder) {
    for (u32 i = 0U; i < ni_model_count; i++) {
        char name[13] = {0};
        for (u32 k = 0U; k < 12U; k++) name[k] = ((const char *)(ni_heads + 2U + 5U * i))[k];
        if (string_equal(folder, name)) return ni_read_model(i);
    }
    return 0;
}

static const struct ns_system *ni_system_of(const char *name) {
    for (u32 i = 0U; i < sizeof(ns_systems) / sizeof(ns_systems[0]); i++)
        if (string_equal(ns_systems[i].name, name)) return &ns_systems[i];
    return 0;
}

/* The folder a system's games are in, which is its short name. */
static const struct ns_system *ni_system(u32 index) {
    char folder[ART_SYSTEM_BYTES];
    if (catalog_system_entry_count(index)) {
        const char *path = catalog_entry_path(catalog_system_first(index));
        if (string_starts_with(path, CATALOG_GAME_ROOT "/") && art_system_of(path, folder))
            return ni_system_of(folder);
    }
    return ni_system_of(catalog_system_name(index));
}

/* Names beginning with @ are game media in generate-models.py. */
static const char *ni_medium(const struct ns_system *sys) {
    if (!sys) return "@small";
    if (string_equal(sys->name, "GBC")) return "@clear";
    if (string_equal(sys->name, "GBA")) return "@advance";
    if (string_equal(sys->name, "N64")) return "@arch";
    static const char *const names[] = {
        "@small", "@wide", "@tall", "@round", "@card", "@jewel", "@pocket", "@floppy", "@arcade"
    };
    return names[sys->medium - NS_K_CART_SMALL];
}

static u32 ni_shell(u32 media, u32 hash, const char *folder) {
    /* The Game Boy Color's cartridges came clear and coloured. */
    if (string_equal(folder, "GBC")) return (media & 0xff000000U) | nj_tint(hash);
    return media;
}

static void ni_piece(struct ns_piece *p, u32 kind, u32 own, float x, float y, float z, float scale) {
    p->part = ns_kinds[kind].part, p->move = ns_kinds[kind].move, p->own = own;
    p->x = x, p->y = y, p->z = z, p->scale = scale, p->turn = 0U;
}

static u32 ni_pad_of(const char *name) {
    const struct ns_system *sys = ni_system_of(name);
    u32 kind = sys ? sys->machine : NS_K_DESKTOP;
    if (kind == NS_K_BOX8) return NS_K_PAD_SQUARE;
    if (kind == NS_K_ROUND16 || (kind == NS_K_BLACK16)) return NS_K_PAD_DOG;
    if (kind == NS_K_HUMP64) return NS_K_PAD_TRIDENT;
    if (kind == NS_K_CDBOX) return NS_K_PAD_GRIPS;
    return 0U;
}

/* Home tiles also appear on the Edit page. A missing tile keeps its
 * identity until a card with that game, app or system comes back. */
static const char *ni_menu_model(u32 index) {
    static const char *const roots[MENU_ROOTS + 1U] = {
        [MENU_NODE_PLAY] = "#play", [MENU_NODE_LISTEN] = "#listen",
        [MENU_NODE_READ] = "#read", [MENU_NODE_WATCH] = "#watch",
        [MENU_NODE_CREATE] = "#create", [MENU_NODE_TOOLS] = "#tools",
        [MENU_NODE_RECENT] = "#recent", [MENU_NODE_MANAGE] = "#settings",
        [MENU_NODE_QUIT] = "#quit",
    };
    if (index && index <= MENU_ROOTS) return roots[index];
    if (index >= HOME_TILE_FIRST && index < HOME_TILE_FIRST + HOME_MAX) return "#missing";
    if (menu_node[index].app && string_equal(menu_node[index].app, "app:scraper")) return "#scraper";
    return "#app";
}

/* A press only identifies the object. The old pixels stay hidden until
 * service has drawn a still for the new occupant of this slot. */
static void ni_make(struct ni_slot *s, u32 item) {
    u32 index = item & ITEM_INDEX;
    s->item = item;
    s->used = 1U, s->drawn = s->fine = 0U;
    s->art_due = s->detail_due = s->art_kind = s->game = 0U;
    s->model = 0;
    s->thing.tex[0] = s->tex[0], s->thing.tex[1] = s->tex[1];
    s->thing.piece[1].part = 0;
    s->thing.mesh = 0;
    s->thing.print = s->thing.wide = 0U;
    s->thing.shell = 0U;
    s->model_due = 0U;
    if (item < ITEM_MEDIA) {
        const struct ns_system *sys = ni_system(catalog_entry_system(item));
        const char *name = catalog_entry_name(index);
        s->seed = nj_hash(name);
        s->kind = sys ? sys->medium : NS_K_CART_SMALL;
        s->own = sys ? ni_shell(sys->media, s->seed, sys->name) : 0x70707888U;
        s->game = 1U;
        s->model = ni_medium(sys);
        s->art_due = pictures_installed && pictures_mode < PICTURES_OFF;
    } else if (item < ITEM_NODE) {
        u32 category = catalog_media_entry_category(index);
        u32 section = catalog_media_category_section(category);
        s->thing.print = (u8)(index + 3U * (category + 1U));
        s->model = section == CATALOG_MEDIA_SECTION_LISTEN ? "#track" :
                   section == CATALOG_MEDIA_SECTION_READ ? "#volume" : "#tape";
        s->seed = nj_hash(catalog_media_entry_name(index));
        s->own = 0x90000000U | nj_tint(s->seed);
        s->kind = section == CATALOG_MEDIA_SECTION_LISTEN ? NS_K_SONG :
                  section == CATALOG_MEDIA_SECTION_READ ? NS_K_BOOK : NS_K_REEL;
    } else if (item < ITEM_SYSTEM) {
        s->seed = index * 2654435761U + 7U;
        s->kind = NS_K_APP;
        s->model = ni_menu_model(index);
        s->own = 0xc0000000U | nj_tint(index);
    } else if (item < ITEM_CATEGORY) {
        const struct ns_system *sys = ni_system(index);
        s->seed = nj_hash(catalog_system_name(index));
        s->kind = sys ? sys->machine : NS_K_DESKTOP;
        s->model = sys ? sys->name : 0;
        s->own = sys ? sys->shell : 0x60b0b4bcU;
    } else if (item < ITEM_COLLECTION) {
        u32 section = catalog_media_category_section(index);
        s->thing.print = (u8)index;
        s->model = section == CATALOG_MEDIA_SECTION_LISTEN ? "#album" :
                   section == CATALOG_MEDIA_SECTION_READ ? "#books" : "#films";
        s->seed = nj_hash(catalog_media_category_name(index)), s->kind = NS_K_FOLDER;
        s->own = 0x70000000U | nj_tint(s->seed);
    } else if (item < ITEM_NEW_COLLECTION) {
        s->seed = index, s->kind = NS_K_STACK;
        s->own = 0x90000000U | nj_tint(index + 3U);
    } else {
        s->seed = 1U, s->kind = NS_K_PLUS;
        s->own = 0x90b0b8c8U;
    }
    ni_piece(&s->thing.piece[0], s->kind, s->own, 0, 0, 0, 1.0f);
    s->model_due = s->model != 0;
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        const struct ns_system *sys = ni_system(index);
        u32 pad = sys ? ni_pad_of(sys->name) : 0U;
        if (pad) {
            ni_piece(&s->thing.piece[0], s->kind, s->own, -6.0f, -10.0f, -6.0f, 0.90f);
            ni_piece(&s->thing.piece[1], pad, s->own, 10.0f, 23.0f, 42.0f, 0.60f);
        }
    }
}

/* Its slot, made if need be. */
static struct ni_slot *ni_for(u32 item) {
    u32 old = 0U;
    for (u32 i = 0U; i < NI_SLOTS; i++) {
        if (ni_slot[i].used && ni_slot[i].item == item) {
            ni_slot[i].stamp = ni_stamp;
            return &ni_slot[i];
        }
        if (ni_slot[i].stamp < ni_slot[old].stamp) old = i;
    }
    ni_make(&ni_slot[old], item);
    ni_slot[old].stamp = ni_stamp;
    return &ni_slot[old];
}

/* How every thing stands at rest. */
#define NI_REST_YAW ((u32)-46)

static void ni_screen(struct ni_slot *s, u32 t) {
    if (!s->thing.mesh && !s->game && s->item >= ITEM_SYSTEM && s->item < ITEM_CATEGORY && s->kind != NS_K_CDBOX &&
        s->kind != NS_K_WOOD && !(s->kind >= NS_K_BOX8 && s->kind <= NS_K_BLACK16))
        ns_scene(s->tex[0], s->seed, t * 2U);
}

/* Sample the printed ink on a grid. Group by the strongest and
 * weakest channels so opposite colors do not average to gray. */
static u32 ni_plastic(const struct ni_slot *s) {
    u32 ink[7][4] = {{0U}};
    u32 best = 0U;
    for (u32 y = 5U; y < NS_TEX; y += 7U)
        for (u32 x = 5U; x < NS_TEX; x += 7U) {
            u32 pixel = s->thing.tex[0][(y * NS_TEX + x) << s->thing.wide];
            u32 c[3] = {pixel >> 16 & 255U, pixel >> 8 & 255U, pixel & 255U};
            u32 hi = c[0] > c[1] ? 0U : 1U, lo = 1U - hi;
            if (c[2] > c[hi]) hi = 2U;
            if (c[2] < c[lo]) lo = 2U;
            u32 w = c[hi] - c[lo];
            if (w < 38U) continue;
            /* Keep reds with reds and yellows with yellows. */
            u32 bin = c[3U - hi - lo] - c[lo] < w / 2U ? hi + 1U : lo + 4U;
            for (int k = 0; k < 3; k++) ink[bin][k] += c[k] * w;
            ink[bin][3] += w;
            if (ink[bin][3] > ink[best][3]) best = bin;
        }
    if (!best) return 0;
    /* A slight cast on light gray, more color in the darker plastics. */
    u32 base = 94U, strength = 52U;
    if (s->kind == NS_K_CASE) base = 79U, strength = 66U;
    else if (string_equal(s->model, "@advance") || string_equal(s->model, "@clear"))
        base = 78U, strength = 139U;
    else if (string_equal(s->model, "@round") || s->kind == NS_K_CARD)
        base = 110U, strength = 127U;
    else if (best == 6U) base = 107U, strength = 40U; /* warm gray for ocher */
    u32 high = ink[best][0];
    for (int k = 1; k < 3; k++)
        if (ink[best][k] > high) high = ink[best][k];
    u32 tint = 0U;
    for (int k = 0; k < 3; k++) {
        u32 color = ink[best][k] * strength / high;
        tint = (tint << 8) | (base + color);
    }
    return tint;
}

/* A closed sleeve and an open case both show the record as well
 * as the cover. Keep separate textures without another picture read. */
static int ni_disc(const struct ni_slot *s) {
    return s->kind == NS_K_CASE || s->kind == NS_K_SHELL;
}

static void ni_record(struct ni_slot *s) {
    if (s->kind == NS_K_SHELL && !s->thing.mesh) return;
    ns_platter(s->tex[1]);
    if (s->thing.mesh) ns_print_disc(s->tex[1], s->tex[0], s->kind == NS_K_CASE && s->art_kind == 'B');
}

/* Paint only the surfaces that the renderer will use. The file has
 * its own paint for every console and every Home miniature. */
static void ni_paint(struct ni_slot *s) {
    if (s->game) {
        if (!s->art_kind) ns_label(s->tex[0], s->seed, nj_tint(s->seed));
        if (s->thing.mesh && s->kind != NS_K_CAB_GAME) s->thing.shell = ni_plastic(s);
        if (ni_disc(s)) ni_record(s);
    } else if (!s->thing.mesh) {
        if (s->kind == NS_K_CLAM) ns_label(s->tex[1], s->seed, nj_tint(s->seed));
        else if (s->kind == NS_K_CAB) ns_label(s->tex[1], s->seed, s->own & 0xffffffU);
        else if (s->kind == NS_K_COMPUTER) ns_keys(s->tex[1], 11, 5, s->own & 0xffffffU, 0x34363eU);
        else if (s->kind == NS_K_PHONE) ns_keys(s->tex[1], 3, 4, 0x385078U, 0xe8ecf4U);
        else if (s->kind == NS_K_CDBOX) {
            ns_platter(s->tex[0]);
            ns_platter(s->tex[1]);
        } else if (s->kind == NS_K_WOOD) ns_wood_grain(s->tex[0]);
        else if (s->kind >= NS_K_BOX8 && s->kind <= NS_K_BLACK16)
            ns_label(s->tex[0], s->seed, nj_tint(s->seed));
        else if (s->kind == NS_K_APP) ns_label(s->tex[0], s->seed, nj_tint(s->item & ITEM_INDEX));
        else if (s->kind == NS_K_FOLDER) ns_keys(s->tex[0], 1, 9, 0xf4f6faU, 0x9aa4b8U);
        else if (s->kind == NS_K_SONG) ns_platter(s->tex[1]);
        else if (s->kind == NS_K_BOOK) {
            ns_keys(s->tex[0], 1, 18, 0xf0ead8U, 0xd8d0bcU);
            ns_label(s->tex[1], s->seed, nj_tint(s->seed));
        } else if (s->kind == NS_K_REEL) {
            ns_reel_face(s->tex[0]);
            ns_film(s->tex[1]);
        }
        ni_screen(s, 0U);
    }
}

static int ni_miniature(const struct ni_slot *s) {
    return s->kind == NS_K_APP || (s->thing.mesh && s->model && s->model[0] == '#');
}

/* Each game keeps its own angle on the shelf. A cartridge continues
 * from that point of its turn. A case squares up before it opens. */
static u32 ni_game_view(const struct ni_slot *s, u32 age, u32 angle, u32 *pitch) {
    if (s->kind == NS_K_CASE) {
        u32 yaw = NI_REST_YAW + (u32)((16384 - nj_cos(age % 4200U * 1024U / 4200U)) * 13 >> 14);
        *pitch = 994U;
        if (age < 600U) {
            int start = 25 + (int)(s->seed >> 13 & 31U);
            if (s->seed & 1U) start = -start;
            int left = 16384 + nj_cos(age * 512U / 600U);
            yaw += (u32)((start + 46) * left >> 15);
            *pitch += (u32)(((int)(s->seed >> 21 & 31U) - 15) * left >> 15);
        }
        return yaw;
    }
    angle += s->seed >> 11;
    int edge = 46 + (nj_cos(angle) * 27 >> 14);
    *pitch = (u32)(-44 + (nj_sin(angle) * 7 >> 14));
    return (u32)((s->seed & 1U) ? -edge : edge);
}

/* The picture a slot keeps: drawn once, standing still. */
static void ni_draw(struct ni_slot *s) {
    if (s->model_due && ni_models_tried) {
        s->thing.mesh = ni_model(s->model);
        s->model_due = 0U;
    }
    ni_paint(s);
    u32 pitch = ni_miniature(s) ? 1004U : NI_PITCH;
    u32 yaw = s->game && s->kind != NS_K_CAB_GAME ? ni_game_view(s, 0U, 0U, &pitch) : NI_REST_YAW;
    ns_render(&s->thing, s->sprite, NI_CELL, 94.0f, yaw, pitch, 0U);
    s->drawn = 1U;
    s->fine = 1U;
}

/* Sweep across the front, easing through the change of direction.
 * A lid opens in view and the label stays readable throughout the turn. */
static void ni_turn(struct ni_slot *s, int side, float size, u32 age) {
    u32 yaw, pitch = NI_PITCH;
    u32 period = s->game ? 3400U + s->seed % 700U : 4000U + s->seed % 1100U;
    if (s->kind == NS_K_BRICK) period = 2900U + s->seed % 500U;
    u32 angle = age % period * 1024U / period;
    if (s->game && s->kind != NS_K_CAB_GAME) yaw = ni_game_view(s, age, angle, &pitch);
    else if (ni_miniature(s)) {
        /* Show the edge of the miniature even at the near end of the sweep. */
        yaw = (u32)(-102 + ((16384 - nj_cos(angle + 48U)) * 44 >> 14));
        pitch = (u32)(-50 + (nj_sin(angle) * 14 >> 14));
    } else {
        yaw = NI_REST_YAW + (u32)((16384 - nj_cos(angle)) * 52 >> 14);
        /* A flatter object tips to show the top. A handheld rocks
         * through a smaller arc, keeping its screen in view. */
        if (s->kind == NS_K_BRICK || s->kind == NS_K_WIDE || s->kind == NS_K_PHONE) {
            yaw = NI_REST_YAW + (u32)((16384 - nj_cos(angle)) * 44 >> 14);
            pitch += (u32)(nj_sin(angle) * 8 >> 14);
        } else if (s->kind == NS_K_BOX8 || s->kind == NS_K_WOOD || s->kind == NS_K_BLACK16) {
            pitch -= (u32)((16384 - nj_cos(angle * 2U)) * 5 >> 14);
        } else pitch += (u32)(nj_sin(angle * 2U) * 11 >> 14);
    }
    ns_render(&s->thing, ni_front, side, size, yaw, pitch, age);
}

/* A little local contrast keeps thin strokes from disappearing when a
 * large cover is reduced to a pocket-sized label. Work
 * once, after sampling, in the space that held the decompressed cover. */
static int ni_ink(int shade, int around) {
    int c = shade + ((4 * shade - around + 4) >> 3);
    return c < 0 ? 0 : c > 255 ? 255 : c;
}

static void ni_sharpen(u32 *tex) {
    int width = 2 * NS_TEX;
    for (int i = 0; i < width * NS_TEX; i++) ns_colour[i] = tex[i];
    for (int y = 1; y < NS_TEX - 1; y++) {
        for (int x = 1; x < width - 1; x++) {
            int i = y * width + x;
            const u32 *p = ns_colour + i;
            u32 rb = (p[-width] & 0xff00ffU) + (p[width] & 0xff00ffU) +
                     (p[-1] & 0xff00ffU) + (p[1] & 0xff00ffU);
            u32 g = (p[-width] & 0xff00U) + (p[width] & 0xff00U) +
                    (p[-1] & 0xff00U) + (p[1] & 0xff00U);
            tex[i] = (u32)ni_ink((int)(*p >> 16), (int)(rb >> 16)) << 16 |
                     (u32)ni_ink((int)(*p >> 8 & 255U), (int)(g >> 8)) << 8 |
                     (u32)ni_ink((int)(*p & 255U), (int)(rb & 1023U));
        }
    }
}

/* Crop to the illustration inside a box's side band. */
static void ni_label(struct ni_slot *s, const struct art_entry *entry, u32 w, u32 h) {
    u32 want_w, want_h;
    art_draw(ns_colour, w, picture_blocks, w, h);
    s->art_kind = entry && entry->kind == 'B' ? 'B' : 1U;
    static const u8 shape[][2] = {{34, 28}, {37, 26}, {20, 30}, {33, 26}, {36, 34}, {39, 38},
                                  {1, 1}, {35, 24}, {20, 19}};
    u32 kind = s->kind - NS_K_CART_SMALL;
    want_w = shape[kind][0], want_h = shape[kind][1];
    int advance = string_equal(s->model, "@advance"), arch = string_equal(s->model, "@arch");
    /* The thumbnail can arrive before its model. The small disc in
     * the fallback drawing uses a square, the sleeve a portrait. */
    if (s->kind == NS_K_SHELL && (s->thing.mesh || (s->model_due && ni_model_count)))
        want_w = 28U, want_h = 47U;
    if (advance) want_w = 40U, want_h = 20U;
    if (arch) want_w = 33U, want_h = 23U;
    /* Use the title end of a box for wide labels. Leave personal art alone. */
    u32 left = 0U, right = 0U;
    int high = 0;
    if (entry && entry->kind == 'B') {
        if (w * 10U >= h * 9U && w * 10U <= h * 11U &&
            (advance || s->kind == NS_K_CART_SMALL)) {
            left = (w * 21U + 50U) / 100U;
            /* A pocket cartridge has room for the picture under the
             * title. On the wide, shallow label keep the title end. */
            if (!advance) want_h = 38U;
            else want_h = 21U, high = 1;
        }
        if (arch && w > h) right = w / 5U;
        if (string_equal(s->model, "@wide") && w * 10U >= h * 13U) {
            right = w * 20U / 100U;
            high = 1;
        }
    }
    /* A cartridge has no printed disc. Its label can use that space
     * for the close-up once the full picture has arrived. */
    s->thing.wide = s->thing.mesh && w > art_small(ART_WIDTH) && !ni_disc(s);
    u32 *tex = s->thing.wide ? s->banner : s->tex[0];
    s->thing.tex[0] = tex;
    ns_picture(tex, ns_colour + left, w, w - left - right, h, want_w, want_h, high, s->thing.wide);
    if (s->thing.wide && s->art_kind == 'B') ni_sharpen(tex);
}

static void ni_read_art(struct ni_slot *s) {
    u32 w = 0U, h = 0U;
    ni_have = 0U;
    s->art_due = 0U;
    if (!pictures_installed || !look_read_picture(s->item, 1, picture_blocks, &w, &h) || w < 8U ||
        h < 8U || w > 72U || h > 68U) return;
    ni_label(s, art_find(current_art->table, art_hash(catalog_entry_path(s->item))), w, h);
    s->fine = 0U;
    s->detail_due = 1U;
}

/* Only for a settled close-up. Keep its thumbnail in view. Read at most
 * one page between checks of the pad, abandoning the read on any input. */
static void ni_detail(struct ni_slot *s) {
    static u32 reading;
    const struct art_entry *entry = entry_of_game(s->item);
    if (reading != s->item) reading = s->item, ni_have = 0U;
    s->detail_due = 0U;
    if (!entry || entry->width < 8U || entry->height < 8U) return;
    u32 bytes = art_bytes(entry->width, entry->height);
    if (ni_have >= bytes || bytes > sizeof(picture_blocks)) return;
    u32 part = bytes - ni_have;
    if (part > 4096U) part = 4096U;
    if (read_exact(art_pix_fd, picture_blocks + ni_have, part, art_offset(entry, 0) + ni_have)) return;
    ni_have += part;
    if (ni_have < bytes) {
        s->detail_due = 1U;
        return;
    }
    ni_have = 0U;
    ni_label(s, entry, entry->width, entry->height);
    if (s->thing.mesh && ni_disc(s)) ni_record(s);
}

/* A sprite over the screen being made, its cover already in its colours. */
static void ni_put_rows(const u32 *sprite, int side, int x0, int y0, u32 share, int top, int end, u32 channels) {
    for (int y = 0; y < side; y++) {
        if (y0 + y < top || y0 + y >= end) continue;
        const u32 *from = sprite + y * side;
        u32 *out = nj_back + (y0 + y) * NW + x0;
        for (int x = 0; x < side; x++) {
            u32 p = from[x], a = p >> 24;
            if (!a || (u32)(x0 + x) >= NW) continue;
            a += a >> 7;
            if (share < 256U) a = a * share >> 8, p = ((p & 0xff00ffU) * share >> 8 & 0xff00ffU) |
                                                     ((p & 0x00ff00U) * share >> 8 & 0x00ff00U);
            u32 under = out[x], keep = 256U - a;
            out[x] = (((under & 0xff00ffU) * keep >> 8) & 0xff00ffU) +
                     (((under & 0x00ff00U) * keep >> 8) & 0x00ff00U) + (p & channels);
        }
    }
}

static void ni_put(const u32 *sprite, int side, int x0, int y0, u32 share) {
    ni_put_rows(sprite, side, x0, y0, share, 0, NH, 0xffffffU);
}

/* Its shadow on the wall behind, a little down and to the right. */
static void ni_shade(const u32 *sprite, int side, int x0, int y0, u32 share) {
    for (int y = 0; y < side; y += 1) {
        int row = y0 + y;
        if (row < NJ_GRID_TOP || row >= NJ_GRID_END) continue;
        u32 alpha = row > NJ_GRID_END - 9 ? share * (u32)(NJ_GRID_END - 1 - row) / 8U : share;
        const u32 *from = sprite + y * side;
        u32 *out = nj_back + (y0 + y) * NW + x0;
        for (int x = 0; x < side; x++) {
            u32 a = from[x] >> 24;
            if (!a || (u32)(x0 + x) >= NW) continue;
            out[x] = nj_mix(out[x], 0x101014U, a * alpha >> 8);
        }
    }
}
