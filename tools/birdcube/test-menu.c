/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Exercise the real menu and its drawing and service hooks with the film
 * runner's screen, buttons, card paths and clock. */
#include <assert.h>
#define BIRD_LOOK "birdcube/look.h"
#define main film_main
#include "../look/film.c"
#undef main

static void home_tiles(void) {
    for (u32 count = 1; count <= 9; count++) {
        u32 seen = 1;
        for (u32 step = 0; step < count; step++)
            for (u32 at = 0; at < count; at++) {
                if (!(seen & (1U << at))) continue;
                for (int d = CUBE_TURN_LEFT; d <= CUBE_TURN_DOWN; d++) {
                    u32 next = cube_neighbour(at, count, d);
                    assert(next < count);
                    seen |= 1U << next;
                }
            }
        assert(seen == (1U << count)-1U);
    }
    cube_anim_at = 1000;
    assert(cube_turn(1000) == 0.0f);
    assert(cube_abs(cube_turn(1183)-.5f) < .01f);
    assert(cube_turn(1367) >= .999f);
}

static u32 go(u32 key) {
    int direction;
    u32 steps;
    assert(look_move(key, &direction, &steps));
    return moved_row(selection, open_count, direction, steps);
}

static void banks(void) {
    view = VIEW_SYSTEMS;
    assert(cube_across(17) == 4);
    view = VIEW_COLLECTION;
    /* Include short last rows, the switch to two banks and three pages. */
    for (open_count = 1; open_count <= 70; open_count++) {
        u32 stride = open_count <= 16 ? 4U : 8U;
        assert(cube_across(open_count) == stride);
        for (selection = 0; selection < open_count; selection++) {
            assert(go(BTN_DPAD_RIGHT) == (selection+1)%open_count);
            assert(go(BTN_DPAD_LEFT) == (selection+open_count-1)%open_count);
            u32 up = go(BTN_DPAD_UP), down = go(BTN_DPAD_DOWN);
            assert(up < open_count && down < open_count);
            assert(up%stride == selection%stride);
            if (selection >= stride) assert(up == selection-stride);
            if (selection+stride < open_count) assert(down == selection+stride);
            else if (selection/stride == (open_count-1)/stride) assert(down == selection%stride);
            else assert(down == open_count-1);
        }
    }
    int d;
    u32 steps;
    view = VIEW_MENU;
    assert(!look_move(BTN_DPAD_LEFT, &d, &steps));
    selection = 0;
}

static void clock_and_rest(const char *marker) {
    storage_ready = 1;
    cube_face->node = MENU_NODE_RECENT;
    cube_tick(film_ms);
    film_ms += 10000;
    cube_tick(film_ms);
    assert(!cube_clock.known && !cube_face->clock && !cube_assets_ready(film_ms));
    FILE *f = fopen(marker, "w");
    assert(f && !fclose(f));
    film_ms += 201;
    cube_tick(film_ms);
    assert(cube_clock.known && cube_face->clock);
    assert(cube_today.year == 2026 && cube_today.month == 12 && cube_today.day == 24);
    assert(cube_today.hour == 20 && cube_today.minute == 15);
    assert(cube_days(2024, 3, 1)-cube_days(2024, 2, 28) == 2);
    cube_shown = 1;
    cube_input_ms = film_ms;
    cube_anim = CUBE_STILL;
    cube_next_ms = film_ms + 33U;
    assert(look_poll_timeout(5000) == 33U);
    film_ms += CUBE_SWAY_MS;
    assert(look_poll_timeout(5000) == 5000);
    cube_anim = CUBE_TURN_LEFT;
    assert(look_poll_timeout(5000) == 0U);
    look_service();
    assert(cube_anim == CUBE_STILL && look_poll_timeout(5000) == 5000);
}

/* No service tick or wait between entering a root and reading its
 * actual framebuffer. The four rows are lit over the departing glass. */
static void first_frame(void) {
    (void)go_to_menu_page(MENU_NODE_HOME, MENU_NODE_MANAGE);
    assert(look_frame());
    assert(cube_face->node == MENU_NODE_MANAGE);
    (void)go_to_menu_page(MENU_NODE_MANAGE, 0);
    assert(menu_page == MENU_NODE_MANAGE && menu_row_count >= 4);
    look_input();
    assert(look_frame());
    assert(cube_anim == CUBE_DIVE);
    for (int i = 0; i < 4; i++) {
        int mid = 140 + i*68 + (i ? 12 : 0);
        u32 bright = 0;
        for (int y = mid-19; y <= mid+19; y++)
            for (int x = 48; x < CW-48; x++) {
                const u8 *pixel = film_screen + y*RG34XX_FB_STRIDE + x*4;
                if (pixel[1] > 85 && pixel[1] > pixel[2]+22) bright++;
            }
        assert(bright > 130);
    }
}

/* Follow the illuminated outline into the upper right corner from
 * both straight edges. A separate cap used to rise above the top and
 * protrude past the right edge before curving back in. */
static void rounded_corner(void) {
    struct cube_pose pose = cube_pose_at(0, 0, 0, CUBE_HALF);
    struct cube_shell shell;
    cube_clear(0, CH);
    cube_shell(&shell, &pose);
    cube_edges(&shell, pose.radius, 0);
    cube_edges(&shell, pose.radius, 1);
    int x = (int)shell.points[1].x, y = (int)shell.points[1].y;
    int top = 0, right = CW-1;
    for (int i = -24; i <= 10; i++) {
        int row = 0, col = CW-1;
        while (row < CH && !(cube_back[row*CW+x+i] & 0xf8f8f8U)) row++;
        while (col >= 0 && !(cube_back[(y-i)*CW+col] & 0xf8f8f8U)) col--;
        assert(row >= top && row < CH);
        assert(col <= right && col >= 0);
        top = row;
        right = col;
    }
    /* By the diagonal the curve has left both straight runs. */
    assert(top > y-6 && right < x+6);

    /* The highlight itself must also round the bend. Compare its
     * brightness at the bisector with the two tangent points. */
    u32 above = 0, side = 0, diagonal = 0;
    for (int i = 0; i <= 15; i++) {
        u32 a = (cube_back[(y-i)*CW+x-10] >> 8) & 255U;
        u32 b = (cube_back[(y+10)*CW+x+i] >> 8) & 255U;
        u32 d = (cube_back[(y-i)*CW+x+i] >> 8) & 255U;
        if (a > above) above = a;
        if (b > side) side = b;
        if (d > diagonal) diagonal = d;
    }
    assert(diagonal && 8*diagonal >= 3*(above+side));
}

int main(int argc, char **argv) {
    assert(argc == 3);
    film_root = argv[1];
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    fb = film_screen;
    home_tiles();
    banks();
    clock_and_rest(argv[2]);
    first_frame();
    rounded_corner();
    return 0;
}
