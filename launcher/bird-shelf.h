/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Read and Watch open on what is in them (docs/COLLECTIONS.md, In Read and
 * Watch): the collections that hold something of that kind, the folders a person
 * made on the card, then every file that is in neither. Part of bird-launcher.c.
 *
 * Which collections those are is read behind the menu, once the card is there and
 * the menu waits for a press, or when the page opens before that. Without a
 * collection it is one open that finds nothing. */

/* A line with the page's own address stands for all of it. The "Add to" page
 * writes that into "All", which a person makes there like any other. */
#define SHELVES 2U /* Read, Watch */

static u32 shelf_mask[SHELVES];  /* a bit for each collection shown on the page */
static u32 shelf_loose[SHELVES]; /* files in no collection and no folder */
static u64 shelf_held[CATALOG_MEDIA_ENTRY_CAPACITY / 64U]; /* in a collection */
static u32 shelf_at;             /* the collection being read */
static u8 shelf_everything;      /* a bit for each page with an "All" */

static u32 section_first(const struct catalog_view *c, u32 section) {
    return section == CATALOG_MEDIA_SECTION_LISTEN ? c->listen_first
           : section == CATALOG_MEDIA_SECTION_READ ? c->read_first : c->watch_first;
}

static u32 section_count(const struct catalog_view *c, u32 section) {
    return section == CATALOG_MEDIA_SECTION_LISTEN ? c->listen_count
           : section == CATALOG_MEDIA_SECTION_READ ? c->read_count : c->watch_count;
}

static u32 section_node(u32 section) {
    return menu_list_node[MENU_LIST_LISTEN + section - CATALOG_MEDIA_SECTION_LISTEN];
}

/* The category of the files that are in no folder, or ITEM_NONE. Listen keeps
 * its ALL: only albums and the songs beside them are there. */
static __attribute__((noinline, minsize)) u32 loose_category(const struct catalog_view *c,
                                                             u32 section) {
    u32 at = section_first(c, section), end = at + section_count(c, section);
    for (; section != CATALOG_MEDIA_SECTION_LISTEN && at < end; at++)
        if (string_equal(c->pool + c->media_category_name_offsets[at], "ALL")) return at;
    return ITEM_NONE;
}

static u32 loose_shown(const struct catalog_view *c, u32 section, u32 loose) {
    return loose == ITEM_NONE ? 0U
           : shelf_known ? shelf_loose[section - CATALOG_MEDIA_SECTION_READ]
                         : c->media_category_counts[loose];
}

/* How many rows a page has, and what is on one of them. */
static __attribute__((noinline, minsize)) u32 shelf_rows(u32 section) {
    u32 loose = loose_category(&catalog, section);
    u32 rows = media_app_count(section) + section_count(&catalog, section);
    if (loose != ITEM_NONE) rows += loose_shown(&catalog, section, loose) - 1U;
    if (section != CATALOG_MEDIA_SECTION_LISTEN)
        for (u32 mask = shelf_mask[section - CATALOG_MEDIA_SECTION_READ]; mask; mask &= mask - 1U)
            rows++;
    return rows;
}

static __attribute__((noinline, minsize)) u32 shelf_item(const struct catalog_view *c,
                                                         u32 section, u32 row) {
    u32 node = 0U, first = section_first(c, section), count = section_count(c, section);
    u32 loose = loose_category(c, section), at;
    while ((node = next_app(section_node(section), node)))
        if (!row--) return ITEM_NODE | node;
    if (section != CATALOG_MEDIA_SECTION_LISTEN) {
        u32 mask = shelf_mask[section - CATALOG_MEDIA_SECTION_READ];
        for (at = 0U; mask; at++, mask >>= 1)
            if ((mask & 1U) && !row--) return ITEM_COLLECTION | at;
    }
    if (loose != ITEM_NONE) {
        if (row < count - 1U) return ITEM_CATEGORY | (first + row + (first + row >= loose));
        row -= count - 1U;
        if (row >= loose_shown(c, section, loose)) return ITEM_NONE;
        at = c->media_category_firsts[loose];
        /* Only a card with collections has any to step over. */
        for (; shelf_known && shelf_mask[section - CATALOG_MEDIA_SECTION_READ]; at++)
            if (!(shelf_held[at / 64U] >> at % 64U & 1U) && !row--) return ITEM_MEDIA | at;
        return ITEM_MEDIA | (at + row);
    }
    return row < count ? ITEM_CATEGORY | (first + row) : ITEM_NONE;
}

static u32 shelf_row_of(u32 section, u32 item) {
    u32 row = 0U, rows = shelf_rows(section);
    while (row < rows && shelf_item(&catalog, section, row) != item) row++;
    return row;
}

static int take_shelf_line(char *line, u32 length, void *context) {
    u32 item, index, category;
    (void)context;
    if (!item_line_well_formed(line, length)) return 0;
    item = find_item(line, length);
    for (u32 i = 0U; i < SHELVES; i++)
        if (item == (ITEM_NODE | section_node(CATALOG_MEDIA_SECTION_READ + i))) {
            shelf_mask[i] |= 1U << shelf_at;
            shelf_everything |= (u8)(1U << i);
        }
    if (item < ITEM_MEDIA || item >= ITEM_NODE) return 0;
    index = item & ITEM_INDEX;
    category = catalog_media_entry_category(index);
    u32 section = catalog_media_category_section(category);
    if (section == CATALOG_MEDIA_SECTION_LISTEN) return 0;
    section -= CATALOG_MEDIA_SECTION_READ;
    shelf_mask[section] |= 1U << shelf_at;
    if (category == loose_category(&catalog, section + CATALOG_MEDIA_SECTION_READ) &&
        !(shelf_held[index / 64U] >> index % 64U & 1U)) shelf_loose[section]--;
    shelf_held[index / 64U] |= 1UL << index % 64U;
    return 0;
}

/* Reads them all again. */
static __attribute__((noinline, minsize)) void shelf_read(void) {
    char path[COLLECTION_PATH_BYTES];
    read_collections();
    shelf_everything = 0U;
    for (u32 i = 0U; i <= catalog.media_entry_count / 64U && collection_count; i++)
        shelf_held[i] = 0U;
    for (u32 i = 0U; i < SHELVES; i++) {
        u32 loose = loose_category(&catalog, CATALOG_MEDIA_SECTION_READ + i);
        shelf_mask[i] = 0U;
        shelf_loose[i] = loose == ITEM_NONE ? 0U : catalog_media_category_entry_count(loose);
    }
    for (shelf_at = 0U; shelf_at < collection_count; shelf_at++) {
        collection_path(collection_file[shelf_at], COLLECTION_SUFFIX, path);
        (void)walk_addresses(path, take_shelf_line, 0);
    }
    for (u32 i = 0U; i < SHELVES; i++)
        if (shelf_everything >> i & 1U) shelf_loose[i] = 0U;
    shelf_known = 1U;
    shelf_shown = (shelf_mask[0] | shelf_mask[1]) != 0U;
}

static void shelf_read_now(void) {
    if (!shelf_known && storage_ready) shelf_read();
}

/* The "Add to" page has the names in its own order meanwhile. */
static int shelf_waits(void) { return !shelf_known && view != VIEW_ADD; }

/* The first row of the list on the screen that isn't an app or another list. */
static __attribute__((noinline, minsize)) u32 first_file_row(void) {
    if (view != VIEW_MEDIA_CATEGORIES) return 0U;
    return shelf_rows(media_section) -
           loose_shown(&catalog, media_section, loose_category(&catalog, media_section));
}

/* What "All" gets instead of a book's or a film's own address, or 0. */
static __attribute__((noinline, minsize)) const char *all_address(u32 item) {
    u32 section;
    if (item < ITEM_MEDIA || item >= ITEM_NODE) return 0;
    section = catalog_media_category_section(catalog_media_entry_category(item & ITEM_INDEX));
    return section == CATALOG_MEDIA_SECTION_LISTEN ? 0 : menu_node[section_node(section)].key;
}

static __attribute__((noinline, minsize)) const char *add_address(u32 item, u32 collection,
                                                                  const char *own) {
    const char *all = all_address(item);
    return all && is_collection_name(collection_file[collection], ALL_NAME) ? all : own;
}

/* Every file of a page by name, whatever folder it is in: each folder's are in
 * order already, so each is merged in from the back. */
static __attribute__((noinline, minsize)) void open_everything(u32 section) {
    u32 at = section_first(&catalog, section), end = at + section_count(&catalog, section);
    open_by_name = 1U;
    for (open_count = 0U; at < end; at++) {
        u32 have = open_count, more = catalog_media_category_entry_count(at);
        u32 first = catalog_media_category_first(at);
        if (more > OPEN_ROWS_MAX - have) more = OPEN_ROWS_MAX - have;
        open_count += more;
        for (u32 to = open_count; more; ) {
            if (have && name_before(catalog_media_entry_name(first + more - 1U),
                                    catalog_media_entry_name(open_items[have - 1U] & ITEM_INDEX)))
                open_items[--to] = open_items[--have];
            else
                open_items[--to] = ITEM_MEDIA | (first + --more);
        }
    }
}
