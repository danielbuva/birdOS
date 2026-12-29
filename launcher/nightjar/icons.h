/* SPDX-License-Identifier: GPL-2.0-or-later
 * nightjar's things on screen: which one a row is, what is painted on it, and
 * its picture kept from frame to frame so a still one is only copied.
 * Included by nightjar.h after solid.h and models.h. */

#define NI_SLOTS 20U
#define NI_CELL 118                  /* a thing in the grid, pixels each way */
#define NI_CHOSEN 148
#define NI_LARGE 224                 /* on a page of its own */
#define NI_PITCH 964U                /* how far it leans to show its top */

struct ni_slot {
    u32 item, stamp, art_w, art_h;
    struct ns_thing thing;
    u32 seed, own;
    u8 used, kind, medium, fine;     /* fine: its kept picture is up to date */
    u8 art_due, game, model_due;
    u32 tex[3][NS_TEX * NS_TEX];
    u32 sprite[NI_CELL * NI_CELL];
};
static struct ni_slot ni_slot[NI_SLOTS];
static u32 ni_stamp;
static u32 ni_front[NI_LARGE * NI_LARGE]; /* the chosen one, or the large one */
static u32 ni_art[72 * 68];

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
static u32 ni_heads[2U + 5U * NI_ROWS]; /* "NJM3", a folder's name and where its model is */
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
    if (got < 8 || ni_heads[0] != 0x334d4a4eU /* NJM3 */ || ni_heads[1] > NI_ROWS ||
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
        ns_word(m + 8) > verts || NS_MESH_HEAD + poses * 2U + verts * 14U + tris * 6U +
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

/* The shape of the picture on each thing a game comes on. */
static void ni_label_shape(u32 kind, u32 *w, u32 *h) {
    static const u8 shape[][2] = {{37, 36}, {45, 27}, {30, 36}, {36, 30}, {33, 36}, {39, 45},
                                  {1, 1}, {36, 29}, {32, 34}};
    u32 at = kind >= NS_K_CART_SMALL && kind <= NS_K_CAB_GAME ? kind - NS_K_CART_SMALL : 6U;
    *w = shape[at][0], *h = shape[at][1];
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

/* A game is the thing it comes on, with a little actor in front of it. */
static void ni_cast(struct ni_slot *s, u32 actor, u32 tone) {
    ni_piece(&s->thing.piece[0], s->kind, s->own, -11.0f, -12.0f, -14.0f, 0.80f);
    ni_piece(&s->thing.piece[1], actor, 0x70000000U | (tone & 0xffffffU), 19.0f, 18.0f, 24.0f, 0.70f);
}

static int ni_says(const char *genre, const char *word) {
    for (; *genre; genre++) {
        u32 i = 0U;
        while (word[i] && (genre[i] | 32) == word[i]) i++;
        if (!word[i]) return 1;
    }
    return 0;
}

/* Which actor: after what the scraper says it is, else after its name. */
static u32 ni_actor(const char *genre, u32 seed) {
    static const struct { const char *word; u8 actor; } sorts[] = {
        {"racing", NS_K_CAR}, {"driving", NS_K_CAR}, {"sport", NS_K_ORB}, {"soccer", NS_K_ORB},
        {"football", NS_K_ORB}, {"shoot", NS_K_SHIP}, {"role", NS_K_BLADE}, {"rpg", NS_K_BLADE},
        {"strategy", NS_K_BLADE}, {"fight", NS_K_GLOVE}, {"beat", NS_K_GLOVE}, {"box", NS_K_GLOVE},
        {"puzzle", NS_K_BLOCKS}, {"board", NS_K_BLOCKS}, {"platform", NS_K_HERO},
        {"adventure", NS_K_CHEST}, {"pinball", NS_K_CUP}, {"party", NS_K_CUP},
    };
    static const u8 any[] = {NS_K_HERO, NS_K_CRITTER, NS_K_CUP, NS_K_CHEST};
    if (genre)
        for (u32 i = 0U; i < sizeof(sorts) / sizeof(sorts[0]); i++)
            if (ni_says(genre, sorts[i].word)) return sorts[i].actor;
    return genre && genre[0] ? (seed & 1U ? NS_K_HERO : NS_K_CRITTER) : any[seed % 4U];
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

/* What a row is, and everything painted on it. */
static void ni_make(struct ni_slot *s, u32 item) {
    u32 index = item & ITEM_INDEX;
    s->item = item;
    s->used = 1U, s->fine = 0U, s->art_due = 0U, s->game = 0U, s->medium = 0U;
    s->thing.tex[0] = s->tex[0], s->thing.tex[1] = s->tex[1], s->thing.tex[2] = s->tex[2];
    s->thing.piece[1].part = 0;
    s->thing.mesh = 0;
    s->model_due = 0U;
    if (item < ITEM_MEDIA) {
        const struct ns_system *sys = ni_system(catalog_entry_system(item));
        const char *name = catalog_entry_name(index);
        s->seed = nj_hash(name);
        s->kind = sys ? sys->medium : NS_K_CART_SMALL;
        s->own = sys ? ni_shell(sys->media, s->seed, sys->name) : 0x70707888U;
        s->game = 1U;
        ns_label(s->tex[0], s->seed, nj_tint(s->seed));
        ns_platter(s->tex[1]);
        s->art_due = pictures_installed && pictures_mode < PICTURES_OFF;
    } else if (item < ITEM_NODE) {
        u32 section = catalog_media_category_section(catalog_media_entry_category(index));
        s->seed = nj_hash(catalog_media_entry_name(index));
        s->own = 0x90000000U | nj_tint(s->seed);
        if (section == CATALOG_MEDIA_SECTION_LISTEN) {
            s->kind = NS_K_SONG;
            ns_platter(s->tex[1]);
        } else if (section == CATALOG_MEDIA_SECTION_LISTEN + 1U) {
            s->kind = NS_K_BOOK;
            ns_keys(s->tex[0], 1, 18, 0xf0ead8U, 0xd8d0bcU);
            ns_label(s->tex[1], s->seed, nj_tint(s->seed));
        } else {
            s->kind = NS_K_REEL;
            ns_reel_face(s->tex[0]);
            ns_film(s->tex[1]);
        }
    } else if (item < ITEM_SYSTEM) {
        s->seed = index * 2654435761U + 7U;
        s->kind = NS_K_APP;
        s->own = 0xc0000000U | nj_tint(index);
        ns_label(s->tex[0], s->seed, nj_tint(index));
    } else if (item < ITEM_CATEGORY) {
        const struct ns_system *sys = ni_system(index);
        s->seed = nj_hash(catalog_system_name(index));
        s->kind = sys ? sys->machine : NS_K_DESKTOP;
        s->medium = sys ? sys->medium : NS_K_CART_SMALL;
        s->own = sys ? sys->shell : 0x60b0b4bcU;
        /* Painted again while it moves: see ni_alive. */
        ns_scene(s->tex[0], s->seed, 0U);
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
    } else if (item < ITEM_COLLECTION) {
        s->seed = index, s->kind = NS_K_FOLDER;
        s->own = 0x704f8fd8U;
        ns_keys(s->tex[0], 1, 9, 0xf4f6faU, 0x9aa4b8U);
    } else if (item < ITEM_NEW_COLLECTION) {
        s->seed = index, s->kind = NS_K_STACK;
        s->own = 0x90000000U | nj_tint(index + 3U);
    } else {
        s->seed = 1U, s->kind = NS_K_PLUS;
        s->own = 0x90b0b8c8U;
    }
    ni_piece(&s->thing.piece[0], s->kind, s->own, 0, 0, 0, 1.0f);
    s->thing.phase = s->seed >> 7;
    if (s->game) ni_cast(s, ni_actor(0, s->seed), nj_tint(s->seed >> 3));
    else if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        const struct ns_system *sys = ni_system(index);
        u32 pad = sys ? ni_pad_of(sys->name) : 0U;
        s->model_due = sys != 0;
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
    /* Nothing is drawn here: a press never waits. The picture follows. */
    for (u32 i = 0U; i < NI_CELL * NI_CELL; i++) ni_slot[old].sprite[i] = 0U;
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

/* The picture a slot keeps: drawn once, standing still. */
static void ni_draw(struct ni_slot *s) {
    if (s->model_due && ni_models_tried) {
        const struct ns_system *sys = ni_system(s->item & ITEM_INDEX);
        s->thing.mesh = sys ? ni_model(sys->name) : 0;
        s->model_due = 0U;
    }
    ni_screen(s, 0U);
    ns_still = 1;
    ns_render(&s->thing, s->sprite, NI_CELL, 2, 97.0f, NI_REST_YAW, NI_PITCH, 0U);
    ns_still = 0;
    s->fine = 1U;
}

/* Sweep across the front, easing through the change of direction.
 * A lid opens in view and the label stays readable throughout the turn. */
static void ni_turn(struct ni_slot *s, int side, float size, u32 age) {
    u32 yaw = NI_REST_YAW + age * 1024U / 4600U, pitch = NI_PITCH;
    u32 pose = age * 2U + (s->seed & 4095U);
    if (s->thing.mesh || s->game) {
        u32 period = s->game ? 3400U + s->seed % 700U : 4600U;
        u32 angle = age % period * 1024U / period;
        yaw = NI_REST_YAW + (u32)((16384 - nj_cos(angle)) * 52 >> 14);
        pitch += (u32)(nj_sin(angle * 2U) * 11 >> 14);
        pose = age;
    }
    ns_render(&s->thing, ni_front, side, 2, size, yaw, pitch, pose);
}

/* The strongest colour of a picture, for the actor beside it. */
static u32 ni_hue(const u32 *art, u32 count, u32 seed) {
    u32 r = 0U, g = 0U, b = 0U, total = 0U;
    for (u32 i = 0U; i < count; i += 3U) {
        u32 p = art[i], pr = p >> 16 & 255U, pg = p >> 8 & 255U, pb = p & 255U;
        u32 high = pr > pg ? pr : pg, low = pr < pg ? pr : pg;
        high = pb > high ? pb : high, low = pb < low ? pb : low;
        u32 weight = (high - low) * (high - low) >> 8;
        r += pr * weight >> 4, g += pg * weight >> 4, b += pb * weight >> 4, total += weight;
    }
    if (total < 256U) return nj_tint(seed >> 3);
    r = r / total * 16U, g = g / total * 16U, b = b / total * 16U;
    u32 high = r > g ? r : g;
    high = b > high ? b : high;
    if (high < 40U) return nj_tint(seed >> 3);
    return (r * 230U / high) << 16 | (g * 230U / high) << 8 | (b * 230U / high);
}

/* One game's own picture from the card, the small one, and what sort it is. */
static int ni_read_art(struct ni_slot *s) {
    u32 w = 0U, h = 0U, want_w, want_h;
    struct art_about about;
    s->art_due = 0U;
    if (!pictures_installed || !look_read_picture(s->item, 1, picture_blocks, &w, &h) || w < 8U ||
        h < 8U || w > 72U || h > 68U)
        return 0;
    art_draw(ni_art, w, picture_blocks, w, h);
    ni_label_shape(s->kind, &want_w, &want_h);
    ns_picture(s->tex[0], ni_art, w, h, want_w, want_h);
    const struct art_entry *entry = entry_of_game(s->item);
    if (entry && entry->about &&
        read_exact(art_pix_fd, &about, sizeof(about), (u64)entry->about * ART_UNIT) == 0) {
        char genre[sizeof(about.genre) + 1U];
        copy_fact(genre, about.genre, sizeof(about.genre));
        ni_cast(s, ni_actor(genre, s->seed), ni_hue(ni_art, w * h, s->seed));
    }
    s->fine = 0U;
    return 1;
}

/* A sprite over the screen being made, its cover already in its colours. */
static void ni_put(const u32 *sprite, int side, int x0, int y0, u32 share) {
    for (int y = 0; y < side; y++) {
        if ((u32)(y0 + y) >= NH) continue;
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
                     (((under & 0x00ff00U) * keep >> 8) & 0x00ff00U) + (p & 0xffffffU);
        }
    }
}

/* Its shadow on the wall behind, a little down and to the right. */
static void ni_shade(const u32 *sprite, int side, int x0, int y0, u32 share) {
    for (int y = 0; y < side; y += 1) {
        if ((u32)(y0 + y) >= NH) continue;
        const u32 *from = sprite + y * side;
        u32 *out = nj_back + (y0 + y) * NW + x0;
        for (int x = 0; x < side; x++) {
            u32 a = from[x] >> 24;
            if (!a || (u32)(x0 + x) >= NW) continue;
            out[x] = nj_mix(out[x], 0x101014U, a * share >> 8);
        }
    }
}
