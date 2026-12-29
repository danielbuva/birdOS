/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A bank of small glass cases. The one under the cursor rises off the
 * grid. The others can use their cached fronts at their natural size. */
#include "inserts.h"

static void cube_outline(int x, int y, int w, int h, u32 color) {
    cube_fill(x, y, w, 2, color, 256U);
    cube_fill(x, y+h-2, w, 2, color, 256U);
    cube_fill(x, y, 2, h, color, 256U);
    cube_fill(x+w-2, y, 2, h, color, 256U);
}

/* The front of an object, seen through the glass. The corner positions
 * are also the endpoints of its sides. Only the moving objects need the
 * inverse transform. */
static void cube_decal(const struct cube_xy *p, const u32 *source, int w, int h) {
    float ax = p[1].x-p[0].x, ay = p[1].y-p[0].y;
    float bx = p[3].x-p[0].x, by = p[3].y-p[0].y;
    float det = ax*by-ay*bx;
    if (det < 1.0f) return;
    float sx = 65536.0f*w/det, sy = 65536.0f*h/det;
    int du = (int)(by*sx), dv = (int)(-ay*sy);
    int top = CH, end = 0;
    for (int k = 0; k < 4; k++) {
        int y = (int)(p[k].y+.5f);
        if (y < top) top = y;
        if (y > end) end = y;
    }
    if (end > CH) end = CH;
    if (top < 0) top = 0;
    for (int y = top; y < end; y++) {
        int x, stop;
        if (!cube_span(p, 4, y+.5f, &x, &stop)) continue;
        float rx = x+.5f-p[0].x, ry = y+.5f-p[0].y;
        int u = (int)((by*rx-bx*ry)*sx), v = (int)((ax*ry-ay*rx)*sy);
        for (; x < stop; x++, u += du, v += dv)
            if ((u32)u < ((u32)w<<16) && (u32)v < ((u32)h<<16))
                cube_back[y*CW+x] = source[(v>>16)*w+(u>>16)];
    }
}

static u32 cube_halfway(u32 a, u32 b) {
    return (a & b) + (((a ^ b) & 0xfefefeU) >> 1);
}

/* A second reflection inside the case comes up with it. At 44 pixels
 * across, the broad bands can follow its angle without filtering a whole
 * display. Only the raised block has this moving light. */
static const u32 *cube_glaze(const u32 *pixels, float yaw, float pitch) {
    static u32 face[CUBE_TEXELS];
    for (int j = 0; j < CUBE_INSERT; j++) {
        float y = (j+.5f)/CUBE_INSERT;
        for (int i = 0; i < CUBE_INSERT; i++) {
            float x = (i+.5f)/CUBE_INSERT;
            float a = cube_pool(1.53f*(x-.8f+yaw), 1.48f*(y-.18f-pitch));
            float b = cube_pool(1.90f*(x-.19f+yaw), 2.0f*(y-.80f-pitch));
            float u = cube_abs(x-.5f), v = cube_abs(y-.5f);
            float light = cube_sat(((u > v ? u : v)-.367f)*7.9f);
            float beam = cube_pool((x+.48f*y-1.00f+yaw*1.6f)*5.6f, (y-.23f)*1.55f);
            int k = j*CUBE_INSERT+i;
            u32 col = cube_mix(pixels[k], 0x72caffU, (u32)(3+16*a+15*b+92*light));
            face[k] = cube_mix(col, 0xe4feffU, (u32)((a+b)*light*149.0f+beam*52.0f));
        }
    }
    /* The raised case magnifies the insert. Interpolate this one small
     * picture instead of taking four samples for every projected pixel. */
    static u32 fine[CUBE_TEXELS*4];
    for (int row = 0; row < CUBE_INSERT; row++) {
        u32 *line = fine + row*4*CUBE_INSERT;
        const u32 *source = face + row*CUBE_INSERT;
        for (int i = 0; i < CUBE_INSERT-1; i++) {
            line[2*i] = source[i];
            line[2*i+1] = cube_halfway(source[i], source[i+1]);
        }
        line[CUBE_INSERT*2-2] = line[CUBE_INSERT*2-1] = source[CUBE_INSERT-1];
        if (row)
            for (int i = 0; i < CUBE_INSERT*2; i++)
                line[i-CUBE_INSERT*2] = cube_halfway(line[i-CUBE_INSERT*4], line[i]);
    }
    for (int i = 0; i < CUBE_INSERT*2; i++)
        fine[4*CUBE_TEXELS-CUBE_INSERT*2+i] = fine[4*CUBE_TEXELS-CUBE_INSERT*4+i];
    return fine;
}

static void cube_box(float x, float y, float w, float h, const u32 *pixels, int sw, int sh,
                     float yaw, float pitch, float roll, float depth, int chosen) {
    struct cube_pose axes = cube_pose_at(yaw, pitch, roll, 1);
    struct cube_xy front[4], back[4], inner[4], edge[4];
    for (int k = 0; k < 4; k++) {
        float u = k == 1 || k == 2 ? .5f : -.5f, v = k >= 2 ? .5f : -.5f;
        float dx = u*w*axes.x.x + v*h*axes.y.x;
        float dy = u*w*axes.x.y + v*h*axes.y.y;
        front[k] = (struct cube_xy){x+dx,y+dy};
        back[k] = (struct cube_xy){x+dx-axes.z.x*depth, y+dy-axes.z.y*depth};
        float inset = chosen ? .926f : .95f;
        inner[k] = (struct cube_xy){x+dx*inset, y+dy*inset};
    }
    for (int k = 0; k < 4; k++) {
        int other = (k+1) & 3;
        edge[0] = front[k], edge[1] = front[other], edge[2] = back[other], edge[3] = back[k];
        u32 tint = chosen ? (k & 1 ? 0x346ab5U : 0x5eaff8U) : (k & 1 ? 0x183cc7U : 0x0a247aU);
        cube_quad(edge, tint, chosen ? 146U : 204U);
        if (chosen) {
            /* The rear edge and the return of the light on the inner
             * wall show the thickness, even with a nearly black cover. */
            u32 shine = (u32)(202.0f*cube_sat(.49f + 2.1f*(k & 1 ? yaw : -pitch)));
            cube_seam(back[k], back[other], 0xb6dbffU, 37U+shine/2U);
            cube_seam(back[k], front[k], 0xa4eaffU, 62U);
            edge[2] = (struct cube_xy){(edge[2].x+edge[1].x)*.5f, (edge[2].y+edge[1].y)*.5f};
            edge[3] = (struct cube_xy){(edge[3].x+edge[0].x)*.5f, (edge[3].y+edge[0].y)*.5f};
            cube_quad(edge, 0x8dc9ffU, 41U+shine/3U);
        }
    }
    cube_quad(front, chosen ? 0x448bc6U : 0x2241acU, chosen ? 221U : 256U);
    if (chosen) cube_decal(inner, cube_glaze(pixels, yaw, pitch), sw*2, sh*2);
    else cube_decal(inner, pixels, sw, sh);
    for (int k = 0; k < 4; k++) {
        int other = (k+1) & 3;
        edge[0] = front[k], edge[1] = front[other];
        edge[2] = inner[other], edge[3] = inner[k];
        cube_quad(edge, chosen ? 0xd7ffffU : 0x99c2ffU, k < 2 ? 132U : 61U);
        if (chosen) cube_seam(front[k], front[other], 0xc7ebffU, k < 2 ? 124U : 56U);
    }
}

/* Small blocks at rest. Keep the depth on the outside of each column. */
static void cube_rest(int cx, int cy, const u32 *pixels, int column) {
    int x = cx - CUBE_INSERT/2, y = cy - CUBE_INSERT/2;
    int side = (column*2 - 3)*2;
    if (!pixels) {
        for (int j = 0; j < 34; j++) {
            u32 c = cube_mix(0x002262U, 0x000218U, (u32)j*7U);
            cube_fill(cx-17, cy-17+j, 34, 1, c, 245U);
        }
        return;
    }
    cube_fill(x+side-1, y+3, CUBE_INSERT+2, CUBE_INSERT, 0x061b8aU, 222U);
    cube_fill(side < 0 ? x+side-1 : x+CUBE_INSERT+side, y+3, 1, CUBE_INSERT, 0x2948deU, 255U);
    cube_outline(x-1, y-1, CUBE_INSERT+2, CUBE_INSERT+2, 0x1b43b6U);
    for (int j = 0; j < CUBE_INSERT; j++) {
        u32 *to = cube_back + (y+j)*CW + x;
        for (int i = 0; i < CUBE_INSERT; i++) to[i] = pixels[j*CUBE_INSERT+i];
    }
    cube_fill(x, y, CUBE_INSERT, 1, 0x6386ffU, 214U);
}

/* The landing places are visible at once, dimly, under the flight.
 * A second press ends the motion and the cursor is already on that item. */
static void cube_landings(float enter) {
    u32 fade = (u32)(256.0f*cube_sat((.486f-enter)*4.5f));
    if (!fade) return;
    for (u32 i = 0; i < CUBE_CELLS; i++) {
        int preview = view == VIEW_SYSTEMS && i >= CUBE_BANK;
        u32 cell = preview ? i-CUBE_BANK : i;
        if (cell >= (preview ? cube_preview : cube_count)) continue;
        int bank = preview || cell%cube_columns >= 4U;
        int x = 111 + (int)(cell%4U)*64 + bank*302 - CUBE_INSERT/2;
        int y = 111 + (int)(cell/cube_columns)*59 - CUBE_INSERT/2;
        u32 strength = fade*(i == cube_token ? 201U : 130U) >> 8;
        if (i == cube_token) cube_outline(x-2, y-2, CUBE_INSERT+4, CUBE_INSERT+4,
                                          cube_mix(0, 0x8acce7, strength));
        for (int r = 0; r < CUBE_INSERT; r++) {
            u32 *to = cube_back + (y+r)*CW+x;
            const u32 *source = cube_cells[i].picture + r*CUBE_INSERT;
            for (int j = 0; j < CUBE_INSERT; j++) to[j] = cube_mix(0, source[j], strength);
        }
    }
}

static void cube_slot(int cx, int cy, int col, u32 index, int chosen, float enter, float time) {
    const u32 *tex = cube_cells[index].picture;
    int both = view == VIEW_SYSTEMS || cube_columns == 8U;
    float delay = (index*7U%16U)*.013f;
    float f = cube_sat((enter-.454f-delay)*2.98f);
    float turn = (1-f)*(1-f)*(1+2*f);
    float x = (float)cx, y = (float)cy;
    if (turn > .001f) {
        u32 total = cube_count + (view == VIEW_SYSTEMS ?
                                 (cube_preview > CUBE_BANK ? CUBE_BANK : cube_preview) : 0U);
        u32 rank = view == VIEW_SYSTEMS && index >= CUBE_BANK ? index-CUBE_BANK+cube_count : index;
        float a = rank*6.2831853f/total + enter*4.75f;
        float r = cube_sat((enter-.258f)*4.6f);
        float dx = cube_cos(a)*r, dy = cube_sin(a)*r;
        float depth = cube_sin(2*a+1.75f*enter)*r*turn;
        float size = 18.0f + 23.0f*r + 3.0f*f + depth*9.0f;
        /* A single blue block opens into a ring, then breaks apart in
         * depth. Keep the selected title in front throughout the move. */
        if (!r && !chosen) return;
        x += (CUBE_X + ((both ? 171 : 150)+27*depth)*dx - x)*turn;
        y += (208.0f + (128+14*depth)*dy - y)*turn;
        cube_box(x, y, size, size, r ? tex : cube_blue, CUBE_INSERT, CUBE_INSERT,
                 (.47f*dx+.40f*depth)*turn, (-.12f+.54f*dy)*turn,
                 (dx*.41f+depth*.11f)*turn, size*.79f, 0);
    } else if (!chosen) {
        cube_rest(cx, cy, tex, col);
    } else {
        float phase = time*2.26f;
        float rise = cube_sat(time*7.4f)*cube_sat((enter-.79f)*5.05f);
        float size = 47.0f + rise*22.0f;
        y -= (5.0f+2.7f*cube_sin(phase*1.6f))*rise;
        cube_box(x, y, size, size, tex, CUBE_INSERT, CUBE_INSERT,
                 .28f*cube_sin(phase), -.195f*cube_cos(phase*.82f),
                 .092f*cube_sin(phase*.71f + 1.24f), size*.74f, 1);
    }
}

static void cube_bank_title(int cx, const char *label, u32 count, int lit) {
    char words[96], number[16];
    const char *name = view == VIEW_GAMES ? look_system_name(label, words, sizeof(words)) :
                       cube_title(label, words, sizeof(words));
    append_number(number, 0, count);
    int width = cube_width(&cube_small, number)+24;
    if (width < 59) width = 59;
    int room = 260-width;
    int x = cx+129-width;
    cube_middle(cube_width(&cube_big,name) <= room ? &cube_big : &cube_small,
                cx-width/2-5, 49, room, name, 0xf9f9ffU, lit ? 256U : 137U);
    cube_outline(x, 36, width, 27, lit ? 0xaaaabcU : 0x52525cU);
    cube_middle(&cube_small, x+width/2, 49, width-6, number, 0xeeeffeU, lit ? 256U : 130U);
}

/* The banner remains in place throughout the flight. Its title comes
 * straight from the row selected by the press, even before a read. */
static void cube_banner(u32 count, int art, int waiting, u32 age) {
    u32 item = cube_cells[cube_token].item;
    const char *name = item_name(item);
    if (!name) return;
    struct look_lines details;
    char words[160], number[32], window[48];
    const char *title = look_system_name(name, words, sizeof(words));
    const char *note = selected_note();
    char hint[96];
    if (note) note = cube_title(note, hint, sizeof(hint));
    /* Reserve the final text position even before the cover arrives.
     * Do not flash the system's name in place of the maker and year. */
    if (!waiting && look_lines(&details, in_small)) note = details.who;
    if (!note && !waiting && item < ITEM_MEDIA)
        note = catalog_system_name(catalog_entry_system(item));
    for (int y = 337; y < 413; y++) {
        u32 color = cube_mix(0x000b92U, 0x380055U, (u32)(y-337)*3U);
        cube_fill(71, y, 578, 1, color, 217U);
    }
    cube_outline(69, 335, 582, 80, 0xafafc6U);
    int x = 171;
    if (art) {
        u32 part = picture_width*60U/147U;
        if (part > picture_height) part = picture_height;
        if (!part) part = 1;
        u32 start = (picture_height-part)/5U;
        struct cube_xy p[4] = {{82,345},{229,345},{229,405},{82,405}};
        cube_decal(p, cube_full + start*picture_width, (int)picture_width, (int)part);
        x = 242;
    } else {
        int l = waiting ? 124 : 88;
        if (waiting) x = 242;
        struct cube_xy p[4] = {{l,344},{l+62,344},{l+62,406},{l,406}};
        cube_decal(p, cube_cells[cube_token].picture, CUBE_INSERT, CUBE_INSERT);
    }
    int width = 633 - x;
    const struct cube_font *font = cube_width(&cube_big, title) <= width ? &cube_big : &cube_small;
    if (cube_width(font, title) > width && !cube_coded(title))
        title = cube_window(title, 1, (u32)width/13U, age, window);
    cube_text(font, x, 357, title, 0xffffffU, 256U, width);
    u32 n = append_number(number, 0U, selection+1U);
    number[n++] = '/';
    append_number(number, n, count);
    int w = cube_width(&cube_small, number)+17;
    if (w < 56) w = 56;
    cube_outline(x, 378, w, 26, 0xc4bddfU);
    cube_middle(&cube_small, x+w/2, 391, w-6, number, 0xffffffU, 256U);
    if (note && *note) cube_text(&cube_small, x+w+11, 391, note, 0xeceafbU, 256U, width-w-11);
    look_chosen(335, 415);
}

static void cube_preview_art(u32 count, int art, float time, float enter) {
    if (art) {
        float w = (float)picture_width, h = (float)picture_height;
        float scale = w > h ? 228.0f/w : 227.0f/h;
        float amount = cube_sat((enter-.51f)*2.38f);
        scale *= amount*(2-amount);
        cube_box(514, 193, w*scale, h*scale, cube_full, (int)picture_width, (int)picture_height,
                 .15f*cube_sin(time*1.44f), -.064f, .039f*cube_cos(time*1.53f), 35.0f, 0);
    } else if (enter > .77f) {
        u32 first = selection/4U*4U;
        for (u32 i = 0; i < 4 && first+i < count; i++) {
            u32 item = item_on_row(first+i);
            char words[112];
            const char *name = item_name(item);
            if (!name) continue;
            name = look_system_name(name, words, sizeof(words));
            int lit = i+first == selection;
            cube_middle(&cube_small, 508, 128+42*(int)i, 277, name,
                        lit ? 0xffffffU : 0xaabbddU, 256U);
        }
    }
}

static void cube_board(u32 root, u32 count, u64 now, u32 age) {
    u32 item = cube_cells[cube_token].item;
    int art = view_takes_pictures() && item < ITEM_MEDIA && item == picture_item &&
              picture_width && picture_height;
    int waiting = view_takes_pictures() && item < ITEM_MEDIA && item != picture_item &&
                  pictures_installed && pictures_mode < PICTURES_OFF && age < 370U;
    float enter = cube_opened && look_may_animate() && CUBE_BURST_MS != 0U && CUBE_SWAY_MS != 0U ?
                  cube_sat((float)(now - cube_opened)/1050.0f) : 1.0f;
    float time = age*.001f;
    cube_runs = 1;
    cube_bank_title(208, cube_place(root), count, 1);
    if (view == VIEW_SYSTEMS)
        cube_bank_title(509, menu_node[MENU_NODE_MANAGE_GAMES].label, cube_preview, 0);
    else if (cube_columns == 4 && !waiting && enter > .55f) cube_preview_art(count, art, time, enter);
    else if (cube_columns > 4) cube_indexes(511, 51, selection, count, 0xe5e5ffU);
    if (enter < .486f) cube_landings(enter);
    int chosen_x = 0, chosen_y = 0, chosen_col = 0;
    for (u32 i = 0; i < CUBE_CELLS; i++) {
        u32 index = i;
        int preview = view == VIEW_SYSTEMS && i >= CUBE_BANK;
        if (cube_columns == 4 && i >= CUBE_BANK && !preview) break;
        u32 position = preview ? i-CUBE_BANK : i;
        int col = (int)(position % 4U);
        int bank = preview || position%cube_columns >= 4U;
        int x = 111 + col*64 + bank*302, y = 111 + (int)(position/cube_columns)*59;
        int used = preview ? position < cube_preview : i < cube_count;
        if (!used && enter >= .89f) cube_rest(x, y, 0, col);
        if (!used) continue;
        if (index == cube_token) {
            chosen_x = x, chosen_y = y, chosen_col = col;
        } else cube_slot(x, y, col, index, 0, enter, time);
    }
    cube_slot(chosen_x, chosen_y, chosen_col, cube_token, 1, enter, time);
    cube_banner(count, art, waiting, age);
}
