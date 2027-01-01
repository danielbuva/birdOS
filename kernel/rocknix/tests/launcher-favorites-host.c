/* Exercise the bitmap without looking up games outside the test library.
 * A shorter library can be installed between loading stars and clearing
 * them or recovering a frame. Growing again must never expose old bits. */
#define main original_launcher_fixture
#include "launcher-runtime-host.c"
#undef main
#include <assert.h>

static void library_size(u32 count) {
    struct catalog_view next = catalog;
    next.entry_count = count;
    catalog_set_view(&next);
}

static void check_replacement(u32 small, int restore) {
    static struct frame_resume_state frame;
    library_size(CATALOG_ENTRY_CAPACITY);
    set_favorite(CATALOG_ENTRY_CAPACITY - 1U, 1);
    set_favorite(small, 1);
    assert(is_favorite(small) && is_favorite(CATALOG_ENTRY_CAPACITY - 1U));

    library_size(small);
    if (restore) {
        memset(&frame, 0, sizeof(frame));
        frame.catalog_id_a = catalog.id_a;
        frame.catalog_id_b = catalog.id_b;
        frame.favorites_loaded = 1U;
        frame.favorites_bytes = (small + 7U) / 8U;
        if (small) {
            bitmap_set_favorite(frame.favorites, small - 1U, 1);
            frame.favorite_count = 1U;
        }
        if (small & 7U) {
            bitmap_set_favorite(frame.favorites, small, 1);
            assert(!frame_resume_favorites_are_consistent(&frame));
            bitmap_set_favorite(frame.favorites, small, 0);
        }
        assert(frame_resume_favorites_are_consistent(&frame));
        restore_frame_resume_snapshot(&frame);
    } else {
        clear_favorites();
    }
    library_size(CATALOG_ENTRY_CAPACITY);
    assert(!is_favorite(small) && !is_favorite(CATALOG_ENTRY_CAPACITY - 1U));
    assert(favorite_count == (u32)(restore && small));
    assert(read_favorite_bitmap(favorites, 0) == favorite_count);
    if (favorite_count) {
        assert(is_favorite(small - 1U));
        assert(favorite_indices[0] == small - 1U);
    }
    clear_favorites();
}

int main(void) {
    static const u32 sizes[] = {0U, 1U, 7U, 8U, 9U, 4095U, CATALOG_ENTRY_CAPACITY - 1U};
    setup_main_view();
    set_favorite(CATALOG_ENTRY_COUNT - 1U, 1);
    library_size(0U);
    clear_favorites();
    library_size(CATALOG_ENTRY_COUNT);
    assert(!is_favorite(CATALOG_ENTRY_COUNT - 1U));
    for (u32 i = 0; i < sizeof(sizes) / sizeof(sizes[0]); i++) {
        check_replacement(sizes[i], 1);
        check_replacement(sizes[i], 0);
    }
    puts("ok - Favorites after clearing or recovering across library changes");
    return 0;
}
