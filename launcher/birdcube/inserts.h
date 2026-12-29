/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The contents of the two banks. A block is already usable with its
 * initials. Only an idle service step can replace them with a cover. */
#include "inserts.generated.h"

enum { CUBE_BANK = 16, CUBE_CELLS = 32, CUBE_TEXELS = CUBE_INSERT*CUBE_INSERT };
struct cube_insert {
    u32 item;
    int valid, pending;
    u32 picture[CUBE_TEXELS];
};
static struct cube_insert cube_cells[CUBE_CELLS];
static u32 cube_blue[CUBE_TEXELS];
static u32 cube_full[PICTURE_MAX_WIDTH*PICTURE_MAX_HEIGHT];
static u32 cube_first, cube_count, cube_columns, cube_token, cube_preview;
static u64 cube_opened;
static int cube_art_wait;

static int cube_cards(void) {
    return view == VIEW_SYSTEMS || view == VIEW_GAMES || view == VIEW_RECENT ||
           view == VIEW_FAVORITES || view == VIEW_COLLECTION;
}

static u32 cube_across(u32 count) {
    return count > CUBE_BANK && view != VIEW_SYSTEMS ? 8U : 4U;
}

/* Left and right also cross a row end. This reaches even a one-item last
 * page. Up and down keep the column, or stop on the last item of a short
 * row. The menu still handles the shoulders, Search and every action. */
static int look_move(u32 code, int *direction, u32 *steps) {
    if (!look_screen() || !cube_cards()) return 0;
    u32 count = current_count();
    if (!count || selection >= count) return 0;
    u32 across = cube_across(count);
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        *direction = code == BTN_DPAD_LEFT ? -1 : 1;
        *steps = 1U;
        return 1;
    }
    if (code != BTN_DPAD_UP && code != BTN_DPAD_DOWN) return 0;
    u32 target = selection;
    if (code == BTN_DPAD_UP) {
        if (selection >= across) target -= across;
        else target += (count-1U-selection)/across*across;
    } else {
        if (selection+across < count) target += across;
        else if (selection/across != (count-1U)/across) target = count-1U;
        else target %= across;
    }
    *direction = target > selection ? 1 : -1;
    *steps = target > selection ? target-selection : selection-target;
    return 1;
}

/* The tint and internal reflection are fixed in each little piece of
 * glass. Light on the rim moves with its orientation. */
static void cube_blue_glass(void) {
    if (cube_blue[0]) return;
    for (int y = 0; y < CUBE_INSERT; y++)
        for (int x = 0; x < CUBE_INSERT; x++) {
            float u = (x+.5f)/CUBE_INSERT, v = (y+.5f)/CUBE_INSERT;
            float glow = cube_pool(u-.97f, v-.14f);
            float edge = cube_pool(3.0f*(u-.08f), 2.4f*(v-.87f));
            u32 c = cube_mix(0x010323U, 0x084bd4U, (u32)(241.0f*glow));
            cube_blue[y*CUBE_INSERT+x] = cube_mix(c, 0x203aaaU, (u32)(182*edge));
        }
}

static const u8 *cube_machine(u32 system) {
    if (system >= catalog.system_count) return 0;
    const char *key = catalog_system_name(system);
    char folder[ART_SYSTEM_BYTES];
    if (catalog_system_entry_count(system)) {
        const char *path = catalog_entry_path(catalog_system_first(system));
        if (string_starts_with(path, CATALOG_GAME_ROOT "/") && art_system_of(path, folder)) key = folder;
    }
    for (u32 i = 0; i < sizeof(cube_systems)/sizeof(cube_systems[0]); i++)
        if (string_equal(key, cube_systems[i].folder))
            return cube_inserts + cube_systems[i].index*CUBE_TEXELS;
    return 0;
}

static void cube_initials(u32 *to, const char *name, u32 item) {
    static const u32 colors[] = {0xb4eafe, 0x80ffcf, 0xffcf78, 0xeda6ff, 0xf58b96, 0xd6fe7c};
    char letters[2] = {0,0};
    int n = 0, space = 1;
    u32 hash = item;
    for (const char *p = name; p && *p; p++) {
        char c = *p;
        hash = hash*33U + (u8)c;
        if (c >= 'a' && c <= 'z') c = (char)(c-32);
        int word = (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9');
        if (word && space && n < 2) letters[n++] = c;
        space = !word;
    }
    if (!n) letters[n++] = (char)('0'+item%10U);
    u32 color = colors[hash%6U];
    int side = n == 1 ? 4 : 3;
    int x = (CUBE_INSERT-(6*n-1)*side)/2, y = (CUBE_INSERT-7*side)/2;
    for (int i = 0; i < n; i++, x += 6*side) {
        const struct glyph *g = find_glyph(letters[i]);
        for (int r = 0; r < 7*side; r++)
            for (int c = 0; c < 5*side; c++)
                if (g->row[r/side] & (16U >> (c/side)))
                    to[(y+r)*CUBE_INSERT+x+c] = cube_mix(color, 0x0a2463U, (u32)r*4U);
    }
}

static void cube_make_insert(struct cube_insert *slot, u32 item, int art) {
    if (slot->valid && slot->item == item) return;
    slot->valid = 1;
    slot->item = item;
    slot->pending = art && item < ITEM_MEDIA;
    const u8 *model = item >= ITEM_SYSTEM && item < ITEM_CATEGORY ? cube_machine(item & ITEM_INDEX) : 0;
    if (model) {
        for (int i = 0; i < CUBE_TEXELS; i++) {
            u32 ink = model[i];
            slot->picture[i] = ink ? cube_mix(cube_blue[i], cube_colors[ink & 63U],
                                             64U + (ink >> 6)*64U) : cube_blue[i];
        }
    } else {
        for (int i = 0; i < CUBE_TEXELS; i++) slot->picture[i] = cube_blue[i];
        cube_initials(slot->picture, item_name(item), item);
    }
}

static void cube_cover(struct cube_insert *slot, const u32 *pixels, u32 w, u32 h) {
    u32 biggest = w > h ? w : h;
    if (!biggest || !w || !h) return;
    u32 width = (w*(CUBE_INSERT-2U)+biggest/2U)/biggest;
    u32 height = (h*(CUBE_INSERT-2U)+biggest/2U)/biggest;
    if (!width || !height) return;
    for (int i = 0; i < CUBE_TEXELS; i++) slot->picture[i] = cube_blue[i];
    u32 x = (CUBE_INSERT-width)/2U, y = (CUBE_INSERT-height)/2U;
    u32 dx = (w<<16)/width, dy = (h<<16)/height;
    for (u32 j = 0; j < height; j++) {
        u32 *dest = slot->picture + (y+j)*CUBE_INSERT + x;
        const u32 *a = pixels + ((j*dy+dy/4U) >> 16)*w;
        const u32 *b = pixels + ((j*dy+3U*dy/4U) >> 16)*w;
        for (u32 i = 0; i < width; i++) {
            u32 lo = (i*dx+dx/4U) >> 16, hi = (i*dx+3U*dx/4U) >> 16;
            dest[i] = ((a[lo] & 0xfcfcfcU) + (a[hi] & 0xfcfcfcU) +
                       (b[lo] & 0xfcfcfcU) + (b[hi] & 0xfcfcfcU)) >> 2;
        }
    }
}

/* The system at the left chooses a preview bank at the right. It has no
 * separate cursor or stored selection. A opens that system as usual. */
static void cube_prepare(u64 now) {
    static int had_art;
    cube_art_due = 0;
    cube_art_wait = 0;
    if (!cube_cards()) return;
    u32 count = current_count();
    if (!count || selection >= count) return;
    cube_blue_glass();
    cube_columns = cube_across(count);
    u32 per = cube_columns*4U;
    cube_first = selection/per*per;
    cube_count = count-cube_first < per ? count-cube_first : per;
    cube_token = selection-cube_first;
    cube_preview = 0;
    int art = pictures_installed && pictures_mode < PICTURES_OFF;
    if (art != had_art) {
        for (u32 i = 0; i < CUBE_CELLS; i++) cube_cells[i].valid = 0;
        had_art = art;
    }
    if (view != cube_was.view || (view == VIEW_GAMES && active_system != cube_was.place))
        cube_opened = now;
    else if (selection != cube_was.selection) cube_opened = 0;
    int pending = view_takes_pictures() && selected_game() < ITEM_MEDIA && selected_game() != picture_item;
    for (u32 i = 0; i < cube_count; i++) {
        u32 item = item_on_row(cube_first+i);
        /* The preview becomes the first bank on A, without dropping
         * back to letters or reading the same small cover twice. */
        if (view == VIEW_GAMES && cube_was.view == VIEW_SYSTEMS && i < CUBE_BANK &&
            cube_cells[i+CUBE_BANK].valid && cube_cells[i+CUBE_BANK].item == item) {
            struct cube_insert *to = &cube_cells[i], *from = &cube_cells[i+CUBE_BANK];
            to->valid = 1, to->pending = from->pending, to->item = item;
            for (int k = 0; k < CUBE_TEXELS; k++) to->picture[k] = from->picture[k];
        } else cube_make_insert(&cube_cells[i], item, art);
        pending |= cube_cells[i].pending;
    }
    if (view == VIEW_SYSTEMS) {
        u32 system = cube_cells[cube_token].item & ITEM_INDEX;
        if (system < catalog.system_count) {
            cube_preview = catalog_system_entry_count(system);
            for (u32 i = 0; i < cube_preview && i < CUBE_BANK; i++) {
                struct cube_insert *slot = &cube_cells[CUBE_BANK+i];
                cube_make_insert(slot, catalog_system_first(system)+i, art);
                pending |= slot->pending;
            }
        }
    }
    if (pending) cube_art_due = now + PICTURE_REST_MS;
}

/* One read per service step. A quick pass through a list reads nothing. */
static int cube_fetch(void) {
    if (!cube_cards() || !pictures_installed || pictures_mode >= PICTURES_OFF) return 0;
    if (view_takes_pictures() && selected_game() < ITEM_MEDIA && selected_game() != picture_item) {
        struct cube_insert *slot = &cube_cells[cube_token];
        read_picture(selected_game());
        if (picture_width && picture_height) {
            art_draw(cube_full, picture_width, picture_blocks, picture_width, picture_height);
            cube_cover(slot, cube_full, picture_width, picture_height);
        }
        slot->pending = 0;
        return 1;
    }
    u32 last = view == VIEW_SYSTEMS ? CUBE_BANK+cube_preview : cube_count;
    if (last > CUBE_CELLS) last = CUBE_CELLS;
    for (u32 i = 0; i < last; i++) {
        if (i >= cube_count && i < CUBE_BANK) continue;
        struct cube_insert *slot = &cube_cells[i];
        if (!slot->pending) continue;
        slot->pending = 0;
        u32 w, h;
        if (look_read_picture(slot->item, 1, picture_blocks, &w, &h)) {
            static u32 small[(PICTURE_MAX_WIDTH/4U)*(PICTURE_MAX_HEIGHT/4U)];
            art_draw(small, w, picture_blocks, w, h);
            cube_cover(slot, small, w, h);
        }
        return 1;
    }
    return 0;
}
