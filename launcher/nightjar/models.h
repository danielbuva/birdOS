/* SPDX-License-Identifier: GPL-2.0-or-later
 * nightjar's things: a little machine for each system, the thing a game comes
 * on with the game's own picture on it, and one for each sort of media. All are
 * our own shapes, built from solid.h's parts. No maker's mark is drawn. */

/* shape, texture, move, rounding; middle; half sizes; turn; colour (0: own),
 * with how glossy in the top byte (0: a little) */
#define NS_P(s, t, m, r, x, y, z, w, h, d, rx, ry, rz, tone) \
    {s, t, m, r, x, y, z, w, h, d, rx, ry, rz, tone}
#define NS_BOXP(x, y, z, w, h, d, r, tone) NS_P(NS_BOX, 0, 0, r, x, y, z, w, h, d, 0, 0, 0, tone)
#define NS_BTN(m, x, y, z, rad, tone) NS_P(NS_DRUM, 0, m, 2, x, y, z, rad, rad, 3, 0, 0, 0, tone)
#define NS_DPAD(x, y, z, a, b, tone) \
    NS_BOXP(x, y, z, a, b, 3, 2, tone), NS_BOXP(x, y, z, b, a, 3, 2, tone)
#define NS_DONE {NS_END, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0}

#define NS_DARK 0x2a2c34U
#define NS_BLACK 0xc0181a20U
#define NS_PALE 0x80d9dbe2U
#define NS_GREY 0x70a9acb6U

/* Buttons take turns; a screen shows its little scene (the texture moves). */
static const struct ns_move ns_buttons[] = {
    {NS_PRESS, 4, 3, 0, 0, 0, 0}, {NS_PRESS, 4, 3, 512, 0, 0, 0}, {NS_PRESS, 4, 3, 256, 0, 0, 0}};

/* A tall handheld. */
static const struct ns_part ns_brick[] = {
    NS_BOXP(0, 0, 0, 34, 55, 11, 8, 0),
    NS_BOXP(0, -23, 10, 27, 24, 3, 3, 0x40545866U),
    NS_P(NS_BOX, 1, 0, 1, 0, -23, 12, 21, 19, 2, 0, 0, 0, 0x20ffffffU),
    NS_DPAD(-17, 18, 12, 12, 4, NS_BLACK),
    NS_BTN(1, 20, 14, 12, 7, 0xc0a8285aU), NS_BTN(2, 7, 23, 12, 7, 0xc0a8285aU),
    NS_P(NS_BOX, 0, 0, 2, -8, 40, 11, 8, 3, 2, 0, 0, -16, NS_GREY),
    NS_P(NS_BOX, 0, 0, 2, 10, 40, 11, 8, 3, 2, 0, 0, -16, NS_GREY),
    NS_P(NS_BOX, 0, 0, 1, 20, 47, 10, 11, 1, 1, 0, 0, -22, NS_DARK),
    NS_P(NS_BOX, 0, 0, 1, 24, 41, 10, 9, 1, 1, 0, 0, -22, NS_DARK),
    NS_DONE};

/* A wide handheld. */
static const struct ns_part ns_wide[] = {
    NS_BOXP(0, 0, 0, 60, 30, 10, 13, 0),
    NS_P(NS_BOX, 0, 0, 3, -36, -28, -1, 17, 6, 7, 0, 0, -5, NS_GREY),
    NS_P(NS_BOX, 0, 0, 3, 36, -28, -1, 17, 6, 7, 0, 0, 5, NS_GREY),
    NS_BOXP(0, -1, 9, 32, 25, 3, 3, NS_BLACK),
    NS_P(NS_BOX, 1, 0, 1, 0, -1, 11, 27, 20, 2, 0, 0, 0, 0x20ffffffU),
    NS_DPAD(-46, -2, 11, 10, 3, NS_DARK),
    NS_BTN(1, 49, -8, 11, 6, NS_PALE), NS_BTN(2, 39, 3, 11, 6, NS_PALE),
    NS_BOXP(-44, 19, 10, 5, 2, 2, 1, NS_DARK), NS_BOXP(44, 19, 10, 5, 2, 2, 1, NS_DARK),
    NS_DONE};

/* One that folds, its lid breathing. */
static const struct ns_move ns_clam_move[] = {{NS_SWING_X, 5, 80, 0, 0, -2, -6},
                                              {NS_PRESS, 4, 3, 0, 0, 0, 0},
                                              {NS_PRESS, 4, 3, 512, 0, 0, 0}};
static const struct ns_part ns_clam[] = {
    NS_P(NS_BOX, 0, 1, 7, 0, -29, -7, 46, 28, 5, 0, 0, 0, 0),
    NS_P(NS_BOX, 1, 1, 1, 0, -30, -2, 31, 21, 2, 0, 0, 0, 0x20ffffffU),
    NS_P(NS_BOX, 0, 0, 7, 0, 24, 4, 46, 28, 6, -26, 0, 0, 0),
    NS_P(NS_BOX, 2, 0, 1, 0, 22, 11, 26, 20, 2, -26, 0, 0, 0x20ffffffU),
    NS_DPAD(-35, 24, 12, 8, 3, NS_DARK),
    NS_BTN(2, 38, 20, 12, 5, NS_DARK), NS_BTN(3, 31, 30, 10, 5, NS_DARK),
    NS_DONE};

/* Home consoles. A cartridge in the top hops now and then. */
static const struct ns_move ns_cart_move[] = {{NS_HOP, 6, 18, 0, 0, 0, 0},
                                              {NS_PRESS, 4, 3, 0, 0, 0, 0}};
static const struct ns_part ns_box8[] = { /* a grey box with a front door */
    NS_BOXP(0, 12, 0, 56, 17, 40, 4, 0),
    NS_BOXP(0, -8, -4, 50, 5, 34, 2, 0x50c4c6ceU),
    NS_BOXP(-20, -14, -8, 24, 2, 24, 1, 0x505c606aU),
    NS_P(NS_BOX, 1, 1, 2, -20, -23, -12, 19, 17, 4, 0, 0, 0, NS_DARK),
    NS_BOXP(0, 19, 39, 48, 8, 3, 2, NS_DARK),
    NS_BTN(2, -34, 19, 43, 5, 0xc0c8303cU), NS_BTN(2, -20, 19, 43, 5, 0xc0c8303cU),
    NS_BOXP(24, 19, 42, 16, 2, 2, 1, NS_GREY),
    NS_DONE};
static const struct ns_part ns_round16[] = { /* rounded, two sliders, cartridge in */
    NS_BOXP(0, 13, 0, 56, 15, 42, 11, 0),
    NS_BOXP(0, -1, -8, 38, 6, 26, 5, 0x60b9bcc6U),
    NS_P(NS_BOX, 1, 1, 4, 0, -22, -12, 28, 20, 7, 0, 0, 0, NS_GREY),
    NS_BOXP(-24, -3, 25, 10, 4, 7, 3, 0xa07d68c8U), NS_BOXP(24, -3, 25, 10, 4, 7, 3, 0xa07d68c8U),
    NS_BTN(0, -20, 19, 42, 4, NS_DARK), NS_BTN(0, 20, 19, 42, 4, NS_DARK),
    NS_BOXP(0, 19, 41, 9, 5, 2, 2, NS_DARK),
    NS_DONE};
static const struct ns_part ns_hump64[] = { /* dark, humped, four colors in front */
    NS_BOXP(0, 14, 0, 55, 14, 40, 13, 0),
    NS_BOXP(-30, 2, -4, 21, 8, 30, 8, 0), NS_BOXP(30, 2, -4, 21, 8, 30, 8, 0),
    NS_P(NS_BOX, 1, 1, 6, 0, -17, -12, 24, 19, 7, 0, 0, 0, NS_GREY),
    NS_BTN(0, -21, 17, 40, 5, 0xc0d63a3aU), NS_BTN(0, -7, 17, 40, 5, 0xc02fa85bU),
    NS_BTN(0, 7, 17, 40, 5, 0xc0e8b62eU), NS_BTN(0, 21, 17, 40, 5, 0xc0356fd6U),
    NS_DONE};
static const struct ns_part ns_black16[] = { /* black, a ring round the slot */
    NS_BOXP(0, 13, 0, 56, 13, 42, 5, 0),
    NS_P(NS_POLE, 0, 0, 3, -8, -2, -2, 38, 4, 36, 0, 0, 0, 0xc0262830U),
    NS_P(NS_POLE, 0, 0, 1, -8, -6, -2, 30, 2, 28, 0, 0, 0, 0xc0b8303cU),
    NS_P(NS_POLE, 0, 0, 2, -8, -8, -2, 27, 2, 25, 0, 0, 0, 0xc0202228U),
    NS_P(NS_BOX, 1, 1, 6, -8, -24, -8, 25, 18, 5, 0, 0, 0, NS_DARK),
    NS_BOXP(40, -2, 12, 9, 3, 15, 2, NS_GREY),
    NS_BTN(2, 24, 16, 42, 5, 0xc0c8303cU), NS_BTN(0, 40, 16, 42, 4, NS_GREY),
    NS_BOXP(-28, 17, 41, 16, 3, 2, 1, NS_DARK),
    NS_DONE};

/* The pads that go with them, a little to the front. */
static const struct ns_move ns_pad_move[] = {{NS_HOP, 7, 12, 0, 0, 0, 0},
                                             {NS_PRESS, 7, 3, 0, 0, 0, 0},
                                             {NS_PRESS, 7, 3, 400, 0, 0, 0}};
static const struct ns_part ns_pad_square[] = { /* a flat brick */
    NS_P(NS_BOX, 0, 1, 4, 0, 0, 0, 34, 17, 7, 0, 0, 0, 0x60b8bac2U),
    NS_P(NS_BOX, 0, 1, 1, 0, 0, 7, 30, 13, 2, 0, 0, 0, NS_DARK),
    NS_P(NS_BOX, 0, 1, 1, -18, 0, 10, 9, 3, 2, 0, 0, 0, NS_GREY),
    NS_P(NS_BOX, 0, 1, 1, -18, 0, 10, 3, 9, 2, 0, 0, 0, NS_GREY),
    NS_BTN(2, 11, 2, 10, 6, 0xc0d8303cU), NS_BTN(3, 24, 2, 10, 6, 0xc0d8303cU),
    NS_P(NS_BOX, 0, 0, 2, 6, -16, -22, 3, 3, 30, -14, -14, 0, NS_BLACK),
    NS_DONE};
static const struct ns_part ns_pad_dog[] = { /* rounded ends, four colours */
    NS_P(NS_BOX, 0, 1, 5, 0, 0, 0, 24, 15, 7, 0, 0, 0, 0x60c8cad4U),
    NS_P(NS_DRUM, 0, 1, 4, -22, 0, 0, 20, 20, 7, 0, 0, 0, 0x60c8cad4U),
    NS_P(NS_DRUM, 0, 1, 4, 22, 0, 0, 20, 20, 7, 0, 0, 0, 0x60c8cad4U),
    NS_P(NS_BOX, 0, 1, 1, -22, 0, 9, 10, 3, 2, 0, 0, 0, NS_DARK),
    NS_P(NS_BOX, 0, 1, 1, -22, 0, 9, 3, 10, 2, 0, 0, 0, NS_DARK),
    NS_BTN(2, 22, -9, 9, 5, 0xc04060d0U), NS_BTN(3, 22, 9, 9, 5, 0xc0e0b020U),
    NS_BTN(3, 13, 0, 9, 5, 0xc030a050U), NS_BTN(2, 31, 0, 9, 5, 0xc0c83040U),
    NS_P(NS_BOX, 0, 0, 2, 6, -16, -22, 3, 3, 30, -14, -14, 0, NS_BLACK),
    NS_DONE};
static const struct ns_part ns_pad_grips[] = { /* two long grips and two sticks */
    NS_P(NS_BOX, 0, 1, 7, 0, -4, 0, 34, 14, 7, 0, 0, 0, 0),
    NS_P(NS_BOX, 0, 1, 8, -30, 10, 0, 10, 24, 9, 0, 0, 24, 0),
    NS_P(NS_BOX, 0, 1, 8, 30, 10, 0, 10, 24, 9, 0, 0, -24, 0),
    NS_P(NS_DRUM, 0, 1, 2, -10, 5, 10, 8, 8, 4, 0, 0, 0, NS_BLACK),
    NS_P(NS_DRUM, 0, 1, 2, 10, 5, 10, 8, 8, 4, 0, 0, 0, NS_BLACK),
    NS_P(NS_BOX, 0, 1, 1, -23, -7, 9, 8, 3, 2, 0, 0, 0, NS_DARK),
    NS_P(NS_BOX, 0, 1, 1, -23, -7, 9, 3, 8, 2, 0, 0, 0, NS_DARK),
    NS_BTN(2, 23, -12, 9, 3, 0xc030a050U), NS_BTN(3, 23, -2, 9, 3, 0xc04060d0U),
    NS_BTN(3, 18, -7, 9, 3, 0xc0d860a0U), NS_BTN(2, 28, -7, 9, 3, 0xc0d83040U),
    NS_P(NS_BOX, 0, 0, 2, 6, -16, -22, 3, 3, 30, -14, -14, 0, NS_BLACK),
    NS_DONE};
static const struct ns_part ns_pad_trident[] = { /* three prongs */
    NS_P(NS_BOX, 0, 1, 7, 0, -10, 0, 38, 12, 8, 0, 0, 0, 0x70a8acb8U),
    NS_P(NS_BOX, 0, 1, 7, -30, 9, 0, 9, 20, 8, 0, 0, 18, 0x70a8acb8U),
    NS_P(NS_BOX, 0, 1, 7, 30, 9, 0, 9, 20, 8, 0, 0, -18, 0x70a8acb8U),
    NS_P(NS_BOX, 0, 1, 7, 0, 12, 0, 8, 24, 8, 0, 0, 0, 0x70a8acb8U),
    NS_P(NS_DRUM, 0, 1, 2, 0, 2, 11, 7, 7, 5, 0, 0, 0, NS_DARK),
    NS_BTN(2, 20, -8, 10, 5, 0xc02f9a5bU), NS_BTN(3, 30, -14, 10, 4, 0xc0e8b62eU),
    NS_P(NS_BOX, 0, 0, 2, 6, -16, -22, 3, 3, 30, -14, -14, 0, NS_BLACK),
    NS_DONE};

/* ---- little actors that stand by a game, after what sort it is ---- */

static const struct ns_move ns_act_move[] = {
    {NS_SWING_Z, 9, 230, 0, -16, 2, 0},  /* 1 left arm */
    {NS_SWING_Z, 9, 230, 512, 16, 2, 0}, /* 2 right arm */
    {NS_HOP, 9, 18, 0, 0, 0, 0},         /* 3 hop */
    {NS_SPIN_Y, 6, 0, 0, 0, 0, 0},       /* 4 spin */
    {NS_SWING_X, 6, 240, 0, 0, -2, -18}, /* 5 lid */
    {NS_SPIN_Z, 14, 0, 0, -24, 22, 0},   /* 6 wheel */
    {NS_SPIN_Z, 14, 0, 0, 24, 22, 0},    /* 7 wheel */
    {NS_SWING_Z, 8, 150, 0, 0, 30, 0},    /* 8 wag */
};
#define NS_EYES(m, y, z, gap) \
    NS_P(NS_BALL, 0, m, 0, -(gap), y, z, 6, 7, 4, 0, 0, 0, 0xa0f8f8ffU), \
    NS_P(NS_BALL, 0, m, 0, gap, y, z, 6, 7, 4, 0, 0, 0, 0xa0f8f8ffU), \
    NS_P(NS_BALL, 0, m, 0, 1 - (gap), (y) + 1, (z) + 4, 3, 3, 2, 0, 0, 0, NS_BLACK), \
    NS_P(NS_BALL, 0, m, 0, (gap) - 1, (y) + 1, (z) + 4, 3, 3, 2, 0, 0, 0, NS_BLACK)
static const struct ns_part ns_hero[] = {
    NS_P(NS_BALL, 0, 3, 0, 0, -22, 0, 27, 25, 24, 0, 0, 0, 0x30f0b888U),
    NS_P(NS_BALL, 0, 3, 0, 0, -36, -4, 30, 18, 28, 0, 0, 0, 0),
    NS_EYES(3, -20, 21, 10),
    NS_P(NS_BOX, 0, 3, 7, 0, 15, 0, 18, 18, 12, 0, 0, 0, 0),
    NS_P(NS_BOX, 0, 3, 2, 0, 27, 1, 19, 4, 13, 0, 0, 0, 0x60402818U),
    NS_P(NS_BOX, 0, 3, 1, 0, 27, 14, 5, 4, 1, 0, 0, 0, 0xf0f0c040U),
    NS_P(NS_BOX, 0, 3, 3, 0, 1, 8, 12, 4, 6, 0, 0, 0, NS_PALE),
    NS_P(NS_BOX, 0, 3, 1, 0, -10, 23, 7, 2, 2, 0, 0, 0, 0x40802028U),
    NS_P(NS_BOX, 0, 3, 3, -10, -50, 4, 6, 12, 6, 20, 0, -30, 0),
    NS_P(NS_BOX, 0, 3, 3, 4, -53, 2, 6, 14, 6, 10, 0, 6, 0),
    NS_P(NS_BOX, 0, 3, 3, 17, -47, 0, 6, 11, 6, 0, 0, 40, 0),
    NS_P(NS_BALL, 0, 1, 0, -33, 26, 0, 8, 8, 8, 0, 0, 0, 0x30f0b888U),
    NS_P(NS_BALL, 0, 2, 0, 33, 26, 0, 8, 8, 8, 0, 0, 0, 0x30f0b888U),
    NS_P(NS_BOX, 0, 1, 5, -25, 12, 0, 6, 17, 6, 0, 0, 30, 0x30f0b888U),
    NS_P(NS_BOX, 0, 2, 5, 25, 12, 0, 6, 17, 6, 0, 0, -30, 0x30f0b888U),
    NS_P(NS_BOX, 0, 0, 5, -11, 40, 3, 10, 11, 13, 0, 0, 0, 0x50604030U),
    NS_P(NS_BOX, 0, 0, 5, 11, 40, 3, 10, 11, 13, 0, 0, 0, 0x50604030U),
    NS_DONE};
static const struct ns_part ns_critter[] = {
    NS_P(NS_BALL, 0, 3, 0, 0, 8, 0, 38, 36, 30, 0, 0, 0, 0x60000000U),
    NS_P(NS_BALL, 0, 3, 0, -26, -28, 0, 10, 18, 9, 0, 0, -24, 0x60000000U),
    NS_P(NS_BALL, 0, 3, 0, 26, -28, 0, 10, 18, 9, 0, 0, 24, 0x60000000U),
    NS_EYES(3, -4, 27, 13),
    NS_P(NS_BALL, 0, 1, 0, -38, 14, 8, 9, 14, 9, 0, 0, 28, 0x60000000U),
    NS_P(NS_BALL, 0, 2, 0, 38, 14, 8, 9, 14, 9, 0, 0, -28, 0x60000000U),
    NS_P(NS_BALL, 0, 3, 0, 0, 24, 20, 22, 17, 14, 0, 0, 0, 0x40f0e0c0U),
    NS_P(NS_BOX, 0, 3, 1, -7, 17, 33, 3, 5, 2, 0, 0, 0, 0x80f8f8f8U),
    NS_P(NS_BOX, 0, 3, 1, 7, 17, 33, 3, 5, 2, 0, 0, 0, 0x80f8f8f8U),
    NS_P(NS_BOX, 0, 3, 3, 0, 18, 28, 16, 5, 3, 0, 0, 0, 0x80401820U),
    NS_P(NS_BALL, 0, 0, 0, -18, 44, 8, 13, 8, 16, 0, 0, 0, 0x60000000U),
    NS_P(NS_BALL, 0, 0, 0, 18, 44, 8, 13, 8, 16, 0, 0, 0, 0x60000000U),
    NS_DONE};
static const struct ns_part ns_car[] = {
    NS_P(NS_BOX, 0, 3, 9, 0, 12, 0, 48, 15, 24, 0, 0, 0, 0xe0000000U),
    NS_P(NS_BOX, 0, 3, 10, -6, -8, 0, 24, 14, 20, 0, 0, 0, 0xf0a0d0f0U),
    NS_P(NS_BOX, 0, 3, 3, -6, -21, 0, 20, 3, 18, 0, 0, 0, 0xe0000000U),
    NS_P(NS_DRUM, 0, 6, 3, -26, 24, 24, 15, 15, 7, 0, 0, 0, NS_BLACK),
    NS_P(NS_DRUM, 0, 7, 3, 26, 24, 24, 15, 15, 7, 0, 0, 0, NS_BLACK),
    NS_P(NS_BOX, 0, 6, 1, -26, 24, 32, 10, 3, 1, 0, 0, 0, NS_PALE),
    NS_P(NS_BOX, 0, 7, 1, 26, 24, 32, 10, 3, 1, 0, 0, 0, NS_PALE),
    NS_P(NS_BALL, 0, 3, 0, 46, 10, 14, 6, 6, 5, 0, 0, 0, 0xf0fff0a0U),
    NS_DONE};
static const struct ns_part ns_orb[] = { /* a ball */
    NS_P(NS_BALL, 0, 4, 0, 0, 6, 0, 36, 36, 36, 0, 0, 0, 0xa0eceef2U),
    NS_P(NS_BALL, 0, 4, 0, 0, 6, 31, 13, 13, 7, 0, 0, 0, NS_BLACK),
    NS_P(NS_BALL, 0, 4, 0, 30, -6, 12, 9, 12, 11, 0, 0, 0, NS_BLACK),
    NS_P(NS_BALL, 0, 4, 0, -30, -6, 12, 9, 12, 11, 0, 0, 0, NS_BLACK),
    NS_P(NS_BALL, 0, 4, 0, 0, -28, 14, 12, 8, 11, 0, 0, 0, NS_BLACK),
    NS_P(NS_POLE, 0, 0, 3, 0, 46, 0, 26, 5, 26, 0, 0, 0, 0),
    NS_DONE};
static const struct ns_part ns_ship[] = {
    NS_P(NS_BOX, 0, 3, 9, 0, 0, 0, 12, 42, 10, 0, 0, 0, 0xd0d8dce8U),
    NS_P(NS_BALL, 0, 3, 0, 0, -42, 0, 11, 16, 9, 0, 0, 0, 0xe0000000U),
    NS_P(NS_BALL, 0, 3, 0, 0, -12, 9, 7, 15, 6, 0, 0, 0, 0xf040a0e8U),
    NS_P(NS_BOX, 0, 3, 3, -25, 18, -2, 24, 8, 4, 0, 0, -18, 0xe0000000U),
    NS_P(NS_BOX, 0, 3, 3, 25, 18, -2, 24, 8, 4, 0, 0, 18, 0xe0000000U),
    NS_P(NS_DRUM, 0, 3, 2, -44, 22, 0, 6, 6, 10, 0, 0, 0, NS_GREY),
    NS_P(NS_DRUM, 0, 3, 2, 44, 22, 0, 6, 6, 10, 0, 0, 0, NS_GREY),
    NS_P(NS_BALL, 0, 8, 0, 0, 50, 0, 8, 14, 8, 0, 0, 0, 0xf0ffb030U),
    NS_DONE};
static const struct ns_part ns_blade[] = { /* a sword and a shield */
    NS_P(NS_BOX, 0, 3, 3, 14, -16, 0, 7, 36, 3, 0, 0, 34, 0xf0dce4f0U),
    NS_P(NS_BOX, 0, 3, 3, -2, 8, 1, 18, 5, 6, 0, 0, 34, 0xf0d8a830U),
    NS_P(NS_BOX, 0, 3, 3, -10, 21, 1, 5, 13, 4, 0, 0, 34, 0x40604030U),
    NS_P(NS_DRUM, 0, 8, 4, -12, 12, 12, 28, 30, 7, 0, 0, 0, 0xa0000000U),
    NS_P(NS_DRUM, 0, 8, 2, -12, 12, 19, 19, 21, 3, 0, 0, 0, 0xf0d8dce8U),
    NS_P(NS_BALL, 0, 8, 0, -12, 12, 22, 8, 8, 6, 0, 0, 0, 0xf0d8a830U),
    NS_DONE};
static const struct ns_part ns_chest[] = {
    NS_P(NS_BOX, 0, 0, 4, 0, 24, 0, 42, 20, 26, 0, 0, 0, 0x40905828U),
    NS_P(NS_BALL, 0, 3, 0, -12, 4, 0, 12, 12, 12, 0, 0, 0, 0xf0f0c030U),
    NS_P(NS_BALL, 0, 3, 0, 14, 2, 4, 10, 10, 10, 0, 0, 0, 0xf040c8f0U),
    NS_P(NS_BOX, 0, 5, 9, 0, -12, -2, 43, 12, 27, -26, 0, 0, 0x40a86830U),
    NS_BOXP(-26, 24, 27, 4, 20, 2, 1, 0xf0d8a830U), NS_BOXP(26, 24, 27, 4, 20, 2, 1, 0xf0d8a830U),
    NS_BOXP(0, 14, 28, 8, 9, 3, 2, 0xf0f0c858U),
    NS_DONE};
static const struct ns_part ns_glove[] = {
    NS_P(NS_BALL, 0, 8, 0, -2, -12, 0, 30, 32, 24, 0, 0, 0, 0xd0000000U),
    NS_P(NS_BALL, 0, 8, 0, -26, 2, 12, 13, 17, 12, 0, 0, 30, 0xd0000000U),
    NS_P(NS_BOX, 0, 8, 4, 2, 22, 0, 21, 9, 17, 0, 0, 0, 0x80eceef2U),
    NS_P(NS_BOX, 0, 8, 4, 2, 38, 0, 18, 9, 15, 0, 0, 0, 0xd0000000U),
    NS_DONE};
static const struct ns_part ns_blocks3[] = { /* three blocks, one dropping in */
    NS_P(NS_BOX, 0, 0, 4, -20, 26, 0, 19, 19, 19, 0, 0, 0, 0xb0e8b030U),
    NS_P(NS_BOX, 0, 0, 4, 20, 26, 0, 19, 19, 19, 0, 0, 0, 0xb02f9ad0U),
    NS_P(NS_BOX, 0, 3, 4, 2, -16, 0, 19, 19, 19, 0, 0, 8, 0xb0000000U),
    NS_DONE};
static const struct ns_part ns_cup[] = { /* a star on a stand */
    NS_P(NS_BOX, 0, 4, 4, 0, -10, 0, 9, 34, 6, 0, 0, 0, 0xf0f4c430U),
    NS_P(NS_BOX, 0, 4, 4, 0, -10, 0, 9, 34, 6, 0, 0, 51, 0xf0f4c430U),
    NS_P(NS_BOX, 0, 4, 4, 0, -10, 0, 9, 34, 6, 0, 0, 102, 0xf0f4c430U),
    NS_P(NS_POLE, 0, 0, 2, 0, 30, 0, 6, 10, 6, 0, 0, 0, 0xf0d8a830U),
    NS_P(NS_POLE, 0, 0, 3, 0, 44, 0, 24, 6, 24, 0, 0, 0, 0),
    NS_DONE};

/* A disc console: the lid stands open and the disc turns. */
static const struct ns_move ns_disc_move[] = {{NS_SPIN_Y, 8, 0, 0, 0, 0, 2},
                                              {NS_SWING_X, 4, 75, 0, 0, -4, -30}};
static const struct ns_part ns_cdbox[] = {
    NS_BOXP(0, 16, 0, 55, 12, 40, 5, 0),
    NS_P(NS_POLE, 0, 0, 1, 0, 3, 2, 33, 2, 31, 0, 0, 0, 0x202c2e36U),
    NS_P(NS_POLE, 1, 1, 1, 0, -1, 2, 29, 2, 29, 0, 0, 0, 0xf0dfe3eeU),
    NS_P(NS_POLE, 0, 0, 2, 0, -4, 2, 7, 2, 7, 0, 0, 0, NS_PALE),
    NS_P(NS_BOX, 0, 2, 6, 0, -28, -36, 37, 30, 4, 10, 0, 0, 0),
    NS_P(NS_DRUM, 2, 2, 2, 0, -28, -31, 25, 25, 3, 10, 0, 0, NS_PALE),
    NS_BOXP(-40, 3, 24, 9, 3, 9, 3, NS_GREY), NS_BOXP(40, 3, 24, 9, 3, 9, 3, NS_GREY),
    NS_BOXP(-20, 18, 40, 12, 3, 2, 1, NS_DARK), NS_BOXP(20, 18, 40, 12, 3, 2, 1, NS_DARK),
    NS_DONE};

/* An arcade cabinet: lit marquee, screen, a stick that moves. */
static const struct ns_move ns_cab_move[] = {{NS_SWING_Z, 9, 160, 0, -12, 17, 20},
                                             {NS_PRESS, 6, 3, 0, 0, 0, 0},
                                             {NS_PRESS, 6, 3, 512, 0, 0, 0}};
static const struct ns_part ns_cab[] = {
    NS_BOXP(0, 34, -6, 33, 24, 22, 3, 0),
    NS_BOXP(0, -20, -14, 33, 34, 14, 3, 0),
    NS_P(NS_BOX, 2, 0, 2, 0, -46, 4, 30, 10, 6, 0, 0, 0, NS_PALE),
    NS_P(NS_BOX, 0, 0, 2, 0, -16, 0, 29, 22, 4, -14, 0, 0, NS_BLACK),
    NS_P(NS_BOX, 1, 0, 1, 0, -16, 3, 24, 18, 3, -14, 0, 0, 0x30ffffffU),
    NS_P(NS_BOX, 0, 0, 3, 0, 14, 12, 35, 5, 14, -10, 0, 0, NS_DARK),
    NS_P(NS_POLE, 0, 1, 1, -12, 7, 19, 2, 9, 2, 0, 0, 0, NS_PALE),
    NS_P(NS_BALL, 0, 1, 0, -12, -3, 19, 7, 7, 7, 0, 0, 0, 0xf0d8303cU),
    NS_BTN(2, 8, 13, 26, 4, 0xc0e8b62eU), NS_BTN(3, 19, 11, 26, 4, 0xc0356fd6U),
    NS_BOXP(0, 36, 17, 13, 11, 2, 2, NS_DARK),
    NS_BOXP(-5, 33, 20, 2, 4, 1, 1, 0xc0f0a020U), NS_BOXP(5, 33, 20, 2, 4, 1, 1, 0xc0f0a020U),
    NS_DONE};

/* A home computer: keys in front, its screen behind. */
static const struct ns_part ns_computer[] = {
    NS_BOXP(0, -17, -24, 38, 31, 14, 7, NS_PALE),
    NS_BOXP(0, -18, -10, 32, 25, 3, 3, NS_DARK),
    NS_P(NS_BOX, 1, 0, 1, 0, -18, -8, 27, 20, 2, 0, 0, 0, 0x30ffffffU),
    NS_BOXP(0, 15, -20, 14, 5, 12, 2, NS_GREY),
    NS_P(NS_BOX, 0, 0, 5, 0, 30, 14, 54, 8, 26, -12, 0, 0, 0),
    NS_P(NS_BOX, 2, 0, 1, 0, 24, 18, 46, 4, 20, -12, 0, 0, 0x30ffffffU),
    NS_DONE};

/* A desktop machine with its monitor. */
static const struct ns_part ns_desktop[] = {
    NS_BOXP(0, -18, -8, 40, 32, 22, 8, 0),
    NS_BOXP(0, -19, 13, 33, 25, 3, 3, NS_DARK),
    NS_P(NS_BOX, 1, 0, 1, 0, -19, 15, 28, 20, 2, 0, 0, 0, 0x30ffffffU),
    NS_BOXP(0, 18, -4, 16, 5, 14, 2, NS_GREY),
    NS_BOXP(0, 34, 0, 50, 12, 30, 3, 0),
    NS_BOXP(18, 32, 30, 20, 2, 2, 1, NS_DARK), NS_BTN(0, -34, 36, 31, 4, 0xc040c060U),
    NS_DONE};

/* A wooden console and its stick. */
static const struct ns_move ns_wood_move[] = {{NS_SWING_Z, 6, 60, 0, 32, 30, 36}};
static const struct ns_part ns_wood[] = {
    NS_BOXP(-4, 6, -10, 54, 11, 30, 4, NS_DARK),
    NS_P(NS_BOX, 1, 0, 2, -4, 9, 21, 52, 8, 3, 0, 0, 0, 0x60a86a34U),
    NS_BOXP(-4, -8, -22, 40, 5, 16, 3, 0x80181a20U),
    NS_BOXP(-30, -15, -20, 3, 7, 3, 1, NS_PALE), NS_BOXP(-18, -15, -20, 3, 7, 3, 1, NS_PALE),
    NS_BOXP(12, -15, -20, 3, 7, 3, 1, NS_PALE), NS_BOXP(24, -15, -20, 3, 7, 3, 1, NS_PALE),
    NS_BOXP(32, 30, 36, 18, 9, 18, 4, NS_BLACK),
    NS_P(NS_POLE, 0, 1, 2, 32, 8, 36, 5, 17, 5, 0, 0, 0, NS_BLACK),
    NS_BTN(0, 21, 30, 55, 4, 0xc0d8303cU),
    NS_DONE};

/* A telephone with keys. */
static const struct ns_part ns_phone[] = {
    NS_BOXP(0, 0, 0, 28, 55, 9, 10, 0),
    NS_BOXP(0, -18, 8, 23, 29, 3, 3, NS_BLACK),
    NS_P(NS_BOX, 1, 0, 1, 0, -18, 10, 20, 25, 2, 0, 0, 0, 0x30ffffffU),
    NS_P(NS_BOX, 2, 0, 1, 0, 31, 9, 22, 18, 2, 0, 0, 0, 0x50ffffffU),
    NS_P(NS_POLE, 0, 0, 2, -18, -60, -2, 4, 8, 4, 0, 0, 0, NS_DARK),
    NS_DONE};

/* ---- what games come on: the game's picture is texture 1 ---- */

static const struct ns_move ns_ready_move[] = {{NS_HOP, 6, 9, 0, 0, 0, 0}};

/* A small square cartridge. */
static const struct ns_part ns_cart_small[] = {
    NS_BOXP(0, 2, 0, 46, 50, 9, 4, 0),
    NS_BOXP(-38, -52, 0, 8, 5, 9, 2, 0),
    NS_BOXP(12, -51, 0, 34, 4, 9, 2, 0),
    NS_P(NS_BOX, 1, 0, 2, 0, 3, 8, 37, 36, 3, 0, 0, 0, 0x20ffffffU),
    NS_P(NS_BOX, 1, 0, 2, 0, 3, -8, 37, 36, 3, 0, 0, 0, 0x20ffffffU),
    NS_BOXP(0, -41, 9, 30, 3, 2, 1, 0x30777b86U),
    NS_BOXP(0, 45, 9, 12, 2, 2, 1, 0x30777b86U),
    NS_DONE};
/* A wide low one. */
static const struct ns_part ns_cart_wide[] = {
    NS_BOXP(0, 2, 0, 56, 35, 9, 6, 0),
    NS_BOXP(0, -33, -1, 48, 5, 8, 3, 0),
    NS_P(NS_BOX, 1, 0, 2, 0, 4, 8, 45, 27, 3, 0, 0, 0, 0x20ffffffU),
    NS_P(NS_BOX, 1, 0, 2, 0, 4, -8, 45, 27, 3, 0, 0, 0, 0x20ffffffU),
    NS_BOXP(0, 36, 1, 40, 3, 6, 1, 0x40606470U),
    NS_DONE};
/* Tall, with ridges beside the picture. */
static const struct ns_part ns_cart_tall[] = {
    NS_BOXP(0, 0, 0, 45, 54, 9, 4, 0),
    NS_P(NS_BOX, 1, 0, 1, 6, -10, 8, 30, 36, 3, 0, 0, 0, 0x20ffffffU),
    NS_P(NS_BOX, 1, 0, 1, 6, -10, -8, 30, 36, 3, 0, 0, 0, 0x20ffffffU),
    NS_BOXP(-33, -36, 9, 7, 2, 2, 1, 0x30767a84U), NS_BOXP(-33, -27, 9, 7, 2, 2, 1, 0x30767a84U),
    NS_BOXP(-33, -18, 9, 7, 2, 2, 1, 0x30767a84U), NS_BOXP(-33, -9, 9, 7, 2, 2, 1, 0x30767a84U),
    NS_BOXP(-33, 0, 9, 7, 2, 2, 1, 0x30767a84U), NS_BOXP(0, 44, 9, 36, 3, 2, 1, 0x30767a84U),
    NS_DONE};
/* Shoulders rounded, grooves below. */
static const struct ns_part ns_cart_round[] = {
    NS_BOXP(0, 8, 0, 52, 38, 10, 5, 0),
    NS_P(NS_DRUM, 0, 0, 3, -28, -28, 0, 24, 18, 10, 0, 0, 0, 0),
    NS_P(NS_DRUM, 0, 0, 3, 28, -28, 0, 24, 18, 10, 0, 0, 0, 0),
    NS_BOXP(0, -36, 0, 30, 10, 10, 4, 0),
    NS_P(NS_BOX, 1, 0, 2, 0, -6, 9, 36, 30, 3, 0, 0, 0, 0x20ffffffU),
    NS_P(NS_BOX, 1, 0, 2, 0, -6, -9, 36, 30, 3, 0, 0, 0, 0x20ffffffU),
    NS_BOXP(0, 34, 10, 40, 2, 2, 1, 0x20000000U), NS_BOXP(0, 41, 10, 40, 2, 2, 1, 0x20000000U),
    NS_DONE};
/* A thin card, contacts below. */
static const struct ns_part ns_card_game[] = {
    NS_BOXP(0, 0, 0, 40, 50, 6, 5, 0),
    NS_P(NS_BOX, 1, 0, 2, 0, -8, 5, 33, 36, 2, 0, 0, 0, 0x30ffffffU),
    NS_P(NS_BOX, 1, 0, 2, 0, -8, -5, 33, 36, 2, 0, 0, 0, 0x30ffffffU),
    NS_BOXP(-24, 40, 6, 4, 8, 1, 1, 0xf0d8b040U), NS_BOXP(-12, 40, 6, 4, 8, 1, 1, 0xf0d8b040U),
    NS_BOXP(0, 40, 6, 4, 8, 1, 1, 0xf0d8b040U), NS_BOXP(12, 40, 6, 4, 8, 1, 1, 0xf0d8b040U),
    NS_BOXP(24, 40, 6, 4, 8, 1, 1, 0xf0d8b040U),
    NS_DONE};
/* A disc case, its disc looking out and turning. */
static const struct ns_move ns_case_move[] = {{NS_SPIN_Z, 5, 0, 0, 22, -2, -3},
                                              {NS_SLIDE_X, 2, 6, 0, 0, 0, 0}};
static const struct ns_part ns_case[] = {
    NS_P(NS_DRUM, 2, 1, 1, 22, -2, -3, 42, 42, 2, 0, 0, 0, 0xf0ffffffU),
    NS_BOXP(-10, 0, 0, 46, 48, 12, 4, 0x90c8ccd8U),
    NS_BOXP(-52, 0, 1, 5, 48, 13, 3, 0xc0202228U),
    NS_P(NS_BOX, 1, 0, 1, -6, 0, 11, 39, 45, 3, 0, 0, 0, 0x30ffffffU),
    NS_P(NS_BOX, 1, 0, 1, -6, 0, -11, 39, 45, 3, 0, 0, 0, 0x30ffffffU),
    NS_DONE};
/* A small disc in its shell. */
static const struct ns_move ns_shell_move[] = {{NS_SPIN_Z, 6, 0, 0, 0, 0, 0}};
static const struct ns_part ns_shell[] = {
    NS_P(NS_DRUM, 0, 0, 3, 0, 0, -4, 52, 52, 4, 0, 0, 0, 0xc0303440U),
    NS_P(NS_DRUM, 1, 1, 1, 0, 0, 2, 43, 43, 2, 0, 0, 0, 0xa0ffffffU),
    NS_P(NS_DRUM, 0, 0, 2, 0, 0, 5, 9, 9, 2, 0, 0, 0, NS_PALE),
    NS_BOXP(44, 30, -1, 8, 16, 6, 3, 0xc0303440U),
    NS_DONE};
/* A floppy disk, labelled. */
static const struct ns_part ns_floppy[] = {
    NS_BOXP(0, 0, 0, 50, 52, 5, 3, 0x70383c4cU),
    NS_P(NS_BOX, 1, 0, 1, 0, -18, 5, 36, 29, 1, 0, 0, 0, 0x20ffffffU),
    NS_BOXP(4, 34, 5, 28, 17, 2, 1, 0xf0b9bfccU),
    NS_BOXP(-6, 34, 7, 8, 12, 1, 1, NS_DARK),
    NS_DONE};
/* A little cabinet for one arcade game: its picture on the screen. */
static const struct ns_part ns_cab_game[] = {
    NS_BOXP(0, 40, -6, 34, 17, 22, 3, 0),
    NS_BOXP(0, -12, -14, 38, 42, 13, 3, 0),
    NS_BOXP(0, -50, -2, 40, 8, 14, 3, 0xc0f0c040U),
    NS_P(NS_BOX, 1, 0, 1, 0, -12, 0, 32, 34, 3, -8, 0, 0, 0x30ffffffU),
    NS_P(NS_BOX, 0, 0, 3, 0, 28, 10, 38, 5, 15, -8, 0, 0, NS_DARK),
    NS_P(NS_BALL, 0, 0, 0, -16, 19, 18, 6, 6, 6, 0, 0, 0, 0xf0d8303cU),
    NS_BTN(0, 6, 25, 24, 4, 0xc0e8b62eU), NS_BTN(0, 18, 24, 24, 4, 0xc0356fd6U),
    NS_DONE};

/* ---- media and the rest ---- */

static const struct ns_move ns_note_move[] = {{NS_HOP, 4, 7, 0, 0, 0, 0},
                                              {NS_SPIN_Z, 4, 0, 0, 14, 8, -10}};
static const struct ns_part ns_song[] = { /* a disc with a note before it */
    NS_P(NS_DRUM, 2, 2, 1, 14, 8, -10, 44, 44, 3, 0, 0, 0, 0xf0ffffffU),
    NS_P(NS_BALL, 0, 1, 0, -30, 30, 8, 15, 12, 11, 0, 0, 0, 0),
    NS_P(NS_BALL, 0, 1, 0, 14, 20, 8, 15, 12, 11, 0, 0, 0, 0),
    NS_P(NS_BOX, 0, 1, 2, -19, -6, 8, 4, 36, 4, 0, 0, 0, 0),
    NS_P(NS_BOX, 0, 1, 2, 25, -16, 8, 4, 36, 4, 0, 0, 0, 0),
    NS_P(NS_BOX, 0, 1, 3, 3, -44, 8, 26, 7, 5, 0, 0, -10, 0),
    NS_DONE};
static const struct ns_move ns_book_move[] = {{NS_SWING_Y, 5, 130, 700, -38, 0, 14}};
static const struct ns_part ns_book[] = { /* its cover opens a little */
    NS_BOXP(-40, 0, 0, 6, 54, 15, 4, 0),
    NS_BOXP(1, 0, -12, 40, 54, 3, 1, 0),
    NS_P(NS_BOX, 1, 0, 1, 0, 0, 0, 37, 50, 9, 0, 0, 0, 0x10f0ead8U),
    NS_P(NS_BOX, 2, 1, 1, 1, 0, 13, 40, 54, 3, 0, 0, 0, 0),
    NS_DONE};
static const struct ns_move ns_reel_move[] = {{NS_SPIN_Z, 4, 0, 0, 0, -6, 0}};
static const struct ns_part ns_reel[] = { /* a film reel with its strip */
    NS_P(NS_DRUM, 0, 1, 2, 0, -6, -8, 46, 46, 3, 0, 0, 0, 0xc0aab0bcU),
    NS_P(NS_DRUM, 0, 1, 2, 0, -6, 0, 36, 36, 6, 0, 0, 0, NS_BLACK),
    NS_P(NS_DRUM, 1, 1, 2, 0, -6, 8, 46, 46, 3, 0, 0, 0, 0xc0d4d8e0U),
    NS_P(NS_BOX, 2, 0, 1, 16, 45, 2, 46, 11, 2, 0, 0, 6, 0x30ffffffU),
    NS_DONE};
static const struct ns_move ns_folder_move[] = {{NS_SWING_X, 3, 40, 0, 0, 40, 10},
                                                {NS_HOP, 5, 9, 200, 0, 0, 0}};
static const struct ns_part ns_folder[] = {
    NS_BOXP(0, 2, -10, 54, 40, 3, 3, 0),
    NS_BOXP(-28, -40, -10, 24, 8, 3, 3, 0),
    NS_P(NS_BOX, 1, 2, 1, 2, -8, -1, 44, 34, 2, 0, 0, -4, 0x10f2f4f8U),
    NS_P(NS_BOX, 0, 1, 3, 0, 14, 10, 55, 31, 3, 0, 0, 0, 0),
    NS_DONE};
static const struct ns_move ns_cube_move[] = {{NS_SPIN_Y, 4, 0, 0, 0, 0, 0}};
static const struct ns_part ns_app[] = { /* a tool: a glossy cube on a plate */
    NS_P(NS_BOX, 1, 1, 9, 0, -6, 0, 30, 30, 30, 0, 0, 0, 0xc0000000U),
    NS_P(NS_POLE, 0, 0, 3, 0, 42, 0, 40, 6, 40, 0, 0, 0, NS_GREY),
    NS_DONE};
static const struct ns_move ns_stack_move[] = {{NS_SWING_Y, 3, 24, 0, 0, 0, 0},
                                               {NS_SWING_Y, 3, 40, 300, 0, 0, 0}};
static const struct ns_part ns_stack[] = {
    NS_P(NS_BOX, 0, 0, 5, 0, 34, 0, 46, 13, 30, 0, 0, 0, 0),
    NS_P(NS_BOX, 0, 1, 5, 0, 6, 0, 43, 13, 28, 0, 18, 0, NS_PALE),
    NS_P(NS_BOX, 0, 2, 5, 0, -22, 0, 40, 13, 26, 0, -14, 0, 0),
    NS_DONE};
static const struct ns_move ns_plus_move[] = {{NS_SPIN_Y, 4, 0, 0, 0, 0, 0}};
static const struct ns_part ns_plus[] = {
    NS_P(NS_BOX, 0, 1, 7, 0, 0, 0, 44, 13, 13, 0, 0, 0, 0xc0b8c0d0U),
    NS_P(NS_BOX, 0, 1, 7, 0, 0, 0, 13, 44, 13, 0, 0, 0, 0xc0b8c0d0U),
    NS_DONE};

enum ns_kind {
    NS_K_BRICK, NS_K_WIDE, NS_K_CLAM, NS_K_BOX8, NS_K_ROUND16, NS_K_HUMP64, NS_K_BLACK16,
    NS_K_CDBOX, NS_K_CAB, NS_K_COMPUTER, NS_K_DESKTOP, NS_K_WOOD, NS_K_PHONE,
    NS_K_CART_SMALL, NS_K_CART_WIDE, NS_K_CART_TALL, NS_K_CART_ROUND, NS_K_CARD, NS_K_CASE,
    NS_K_SHELL, NS_K_FLOPPY, NS_K_CAB_GAME,
    NS_K_SONG, NS_K_BOOK, NS_K_REEL, NS_K_FOLDER, NS_K_APP, NS_K_STACK, NS_K_PLUS,
    NS_K_PAD_SQUARE, NS_K_PAD_DOG, NS_K_PAD_GRIPS, NS_K_PAD_TRIDENT,
    NS_K_HERO, NS_K_CRITTER, NS_K_CAR, NS_K_ORB, NS_K_SHIP, NS_K_BLADE, NS_K_CHEST, NS_K_GLOVE,
    NS_K_BLOCKS, NS_K_CUP, NS_K_COUNT
};

static const struct { const struct ns_part *part; const struct ns_move *move; } ns_kinds[NS_K_COUNT] = {
    {ns_brick, ns_buttons}, {ns_wide, ns_buttons}, {ns_clam, ns_clam_move}, {ns_box8, ns_cart_move},
    {ns_round16, ns_cart_move}, {ns_hump64, ns_cart_move}, {ns_black16, ns_cart_move},
    {ns_cdbox, ns_disc_move}, {ns_cab, ns_cab_move}, {ns_computer, 0}, {ns_desktop, 0},
    {ns_wood, ns_wood_move}, {ns_phone, 0},
    {ns_cart_small, ns_ready_move}, {ns_cart_wide, ns_ready_move}, {ns_cart_tall, ns_ready_move},
    {ns_cart_round, ns_ready_move}, {ns_card_game, ns_ready_move}, {ns_case, ns_case_move},
    {ns_shell, ns_shell_move}, {ns_floppy, ns_ready_move}, {ns_cab_game, ns_ready_move},
    {ns_song, ns_note_move}, {ns_book, ns_book_move}, {ns_reel, ns_reel_move},
    {ns_folder, ns_folder_move}, {ns_app, ns_cube_move}, {ns_stack, ns_stack_move},
    {ns_plus, ns_plus_move},
    {ns_pad_square, ns_pad_move}, {ns_pad_dog, ns_pad_move}, {ns_pad_grips, ns_pad_move},
    {ns_pad_trident, ns_pad_move},
    {ns_hero, ns_act_move}, {ns_critter, ns_act_move}, {ns_car, ns_act_move}, {ns_orb, ns_act_move},
    {ns_ship, ns_act_move}, {ns_blade, ns_act_move}, {ns_chest, ns_act_move}, {ns_glove, ns_act_move},
    {ns_blocks3, ns_act_move}, {ns_cup, ns_act_move},
};

/* ---- which machine a system is ---- */

struct ns_system {
    const char *name;                /* the folder's name (the catalog's code) */
    u8 machine, medium;
    u32 shell, media;                /* the machine's colour, the medium's */
};

#define NS_S(n, m, g, shell, media) {n, NS_K_##m, NS_K_##g, shell, media}
static const struct ns_system ns_systems[] = {
    NS_S("GB", BRICK, CART_SMALL, 0x60c9c6b8U, 0x609a9da6U),
    NS_S("GBC", BRICK, CART_SMALL, 0xb02aa8a0U, 0xa07a5ac0U),
    NS_S("GBA", WIDE, CART_WIDE, 0xb0584cb0U, 0x80565a66U),
    NS_S("GG", WIDE, CART_SMALL, 0x902c2e38U, 0x80303238U),
    NS_S("PSP", WIDE, SHELL, 0xd0202228U, 0xc0303440U),
    NS_S("NGP", WIDE, CART_WIDE, 0xa02f62b0U, 0x80404450U),
    NS_S("LYNX", WIDE, CARD, 0x80383a42U, 0x80303238U),
    NS_S("ARDUBOY", BRICK, CARD, 0x80404450U, 0x80404450U),
    NS_S("MEGADUCK", BRICK, CART_SMALL, 0x70d8b83cU, 0x7090909aU),
    NS_S("NDS", CLAM, CARD, 0xc0b4bac6U, 0x60464a54U),
    NS_S("GW", CLAM, CARD, 0x80b84a3cU, 0x80b84a3cU),
    NS_S("FC", BOX8, CART_TALL, 0x60a8aab4U, 0x605c606cU),
    NS_S("MS", BLACK16, CARD, 0x90282a32U, 0x80303238U),
    NS_S("A5200", BOX8, CART_TALL, 0x70303238U, 0x70383a42U),
    NS_S("A7800", WOOD, CART_TALL, 0x70404048U, 0x70383a42U),
    NS_S("A2600", WOOD, CART_TALL, 0x70404048U, 0x70383a42U),
    NS_S("COLECO", BOX8, CART_TALL, 0x80303238U, 0x70383a42U),
    NS_S("INTV", WOOD, CART_TALL, 0x70584030U, 0x70383a42U),
    NS_S("ODYSSEY2", COMPUTER, CART_TALL, 0x60787c86U, 0x60505460U),
    NS_S("CHANNELF", WOOD, CART_TALL, 0x70584030U, 0x60b8a070U),
    NS_S("SNES", ROUND16, CART_WIDE, 0x70c4c6d0U, 0x70b8bac4U),
    NS_S("MD", BLACK16, CART_ROUND, 0xa0282a34U, 0xa0282a32U),
    NS_S("32X", BLACK16, CART_ROUND, 0xa0282a34U, 0xa0282a32U),
    NS_S("N64", HUMP64, CART_ROUND, 0xa0363844U, 0x608c909cU),
    NS_S("PS", CDBOX, CASE, 0x70b4b6c0U, 0x70b4b6c0U),
    NS_S("DREAMCAST", CDBOX, CASE, 0xa0e4e4eaU, 0xa0e4e4eaU),
    NS_S("NEOCD", CDBOX, CASE, 0xa0282a32U, 0xa0282a32U),
    NS_S("3DO", CDBOX, CASE, 0x90303440U, 0x90303440U),
    NS_S("NEOGEO", CAB, CAB_GAME, 0xa0b8303cU, 0xa0b8303cU),
    NS_S("FBNEO", CAB, CAB_GAME, 0x902a5ab0U, 0x902a5ab0U),
    NS_S("MAME", CAB, CAB_GAME, 0x903a3e4cU, 0x903a3e4cU),
    NS_S("HBMAME", CAB, CAB_GAME, 0x90307a5cU, 0x90307a5cU),
    NS_S("CPS1", CAB, CAB_GAME, 0x90304a9cU, 0x90304a9cU),
    NS_S("CPS2", CAB, CAB_GAME, 0x906a3c9cU, 0x906a3c9cU),
    NS_S("CPS3", CAB, CAB_GAME, 0x90a85a28U, 0x90a85a28U),
    NS_S("NAOMI", CAB, CAB_GAME, 0x90d06028U, 0x90d06028U),
    NS_S("ATOMISWAVE", CAB, CAB_GAME, 0x90a83040U, 0x90a83040U),
    NS_S("DAPHNE", CAB, CASE, 0x90484c5cU, 0x90484c5cU),
    NS_S("OUTRUN", CAB, CAB_GAME, 0x90b82c34U, 0x90b82c34U),
    NS_S("C64", COMPUTER, FLOPPY, 0x60b8a888U, 0x60383c48U),
    NS_S("C128", COMPUTER, FLOPPY, 0x60c8c0a8U, 0x60383c48U),
    NS_S("VIC20", COMPUTER, FLOPPY, 0x60d8d0bcU, 0x60383c48U),
    NS_S("PLUS4", COMPUTER, FLOPPY, 0x70383a44U, 0x60383c48U),
    NS_S("PET", COMPUTER, FLOPPY, 0x60b0b4bcU, 0x60383c48U),
    NS_S("AMIGA", COMPUTER, FLOPPY, 0x60ccc6b4U, 0x60383c48U),
    NS_S("ATARIST", COMPUTER, FLOPPY, 0x60b0b2baU, 0x60383c48U),
    NS_S("ATARI800", COMPUTER, FLOPPY, 0x60b8a888U, 0x60383c48U),
    NS_S("APPLE2", COMPUTER, FLOPPY, 0x60c4bca4U, 0x60383c48U),
    NS_S("CPC", COMPUTER, FLOPPY, 0x70484c58U, 0x60383c48U),
    NS_S("MSX", COMPUTER, CART_WIDE, 0x90b83c48U, 0x60484c58U),
    NS_S("X1", COMPUTER, FLOPPY, 0x80b03848U, 0x60383c48U),
    NS_S("PC88", COMPUTER, FLOPPY, 0x60b8b4a8U, 0x60383c48U),
    NS_S("PC98", DESKTOP, FLOPPY, 0x60c4c0b0U, 0x60383c48U),
    NS_S("DOS", DESKTOP, FLOPPY, 0x60c8c2aeU, 0x60383c48U),
    NS_S("J2ME", PHONE, CARD, 0x90385078U, 0x80404450U),
    NS_S("SCUMMVM", DESKTOP, CASE, 0x60b4b0a4U, 0x60b4b0a4U),
    NS_S("EASYRPG", DESKTOP, CASE, 0x6090a8c0U, 0x6090a8c0U),
    NS_S("CAVESTORY", DESKTOP, FLOPPY, 0x70804048U, 0x60383c48U),
    NS_S("WOLF", DESKTOP, FLOPPY, 0x70788068U, 0x60383c48U),
    NS_S("DOOM", DESKTOP, FLOPPY, 0x70886450U, 0x60383c48U),
    NS_S("ONSCRIPTER", DESKTOP, CASE, 0x6098a0b4U, 0x6098a0b4U),
    NS_S("CHIP8", DESKTOP, FLOPPY, 0x70505868U, 0x60383c48U),
};

/* ---- pictures painted on them ---- */

static void ns_paint(u32 *tex, int x0, int y0, int x1, int y1, u32 tone) {
    for (int y = y0 < 0 ? 0 : y0; y < y1 && y < NS_TEX; y++)
        for (int x = x0 < 0 ? 0 : x0; x < x1 && x < NS_TEX; x++) tex[y * NS_TEX + x] = tone;
}

static void ns_fade(u32 *tex, int y0, int y1, u32 top, u32 bottom) {
    for (int y = y0; y < y1; y++)
        ns_paint(tex, 0, y, NS_TEX, y + 1, nj_mix(top, bottom, (u32)(y - y0) * 256U / (u32)(y1 - y0)));
}

static void ns_spot(u32 *tex, int cx, int cy, int r, u32 tone) {
    for (int y = cy - r; y <= cy + r; y++)
        for (int x = cx - r; x <= cx + r; x++)
            if ((x - cx) * (x - cx) + (y - cy) * (y - cy) <= r * r && (u32)x < NS_TEX && (u32)y < NS_TEX)
                tex[y * NS_TEX + x] = tone;
}

/* A screen with a tiny game on it, at moment t. */
static void ns_hills(u32 *tex, u32 seed, u32 t) {
    static const u32 sky[] = {0x3a86e0U, 0x6a5ad0U, 0x2aa8a8U, 0xe0884aU};
    static const u32 land[] = {0x46b03cU, 0xc07a3cU, 0x3c8a58U, 0xa04a60U};
    u32 which = seed & 3U;
    ns_fade(tex, 0, 46, sky[which], nj_mix(sky[which], 0xffffffU, 170U));
    u32 run = t / 24U;
    for (int i = 0; i < 3; i++) { /* clouds */
        int x = 80 - (int)((run / 3U + (u32)i * 31U + seed % 17U) % 96U);
        ns_spot(tex, x, 10 + i * 5, 5, 0xf4f8ffU);
        ns_spot(tex, x + 6, 11 + i * 5, 4, 0xf4f8ffU);
    }
    ns_paint(tex, 0, 46, NS_TEX, NS_TEX, land[which]);
    ns_paint(tex, 0, 46, NS_TEX, 49, nj_mix(land[which], 0xffffffU, 90U));
    for (int i = 0; i < 6; i++) {
        int x = 72 - (int)((run + (u32)i * 14U) % 84U);
        ns_paint(tex, x, 52, x + 7, 58, nj_mix(land[which], 0U, 70U));
    }
    int block = 70 - (int)((run + seed % 40U) % 90U);
    ns_paint(tex, block, 24, block + 10, 34, 0xe8b030U);
    ns_paint(tex, block + 3, 27, block + 7, 31, 0x8a5a10U);
    int s = nj_sin(t / 2U);
    int hop = (s < 0 ? -s : s) * 14 >> 14;
    ns_paint(tex, 16, 33 - hop, 26, 46 - hop, 0xd8343cU);
    ns_paint(tex, 18, 30 - hop, 25, 36 - hop, 0xf4c8a0U);
    ns_paint(tex, 22, 32 - hop, 24, 34 - hop, 0x202028U);
}

static void ns_space(u32 *tex, u32 seed, u32 t) {
    ns_fade(tex, 0, NS_TEX, 0x0a0c2aU, 0x241850U);
    u32 run = t / 20U;
    for (u32 i = 0U; i < 22U; i++) {
        u32 h = (seed + i * 2654435761U);
        int y = (int)((h >> 8) % NS_TEX), x = (int)(((h & 63U) + NS_TEX * 4U - run / (1U + i % 3U)) % NS_TEX);
        ns_paint(tex, x, y, x + 2, y + 1, i % 3U ? 0x8890c0U : 0xffffffU);
    }
    int y = 32 + (nj_sin(t / 3U) * 14 >> 14);
    ns_paint(tex, 8, y - 3, 22, y + 3, 0xe0e4f0U);
    ns_paint(tex, 12, y - 8, 18, y + 8, 0x40a0e0U);
    ns_paint(tex, 4, y - 1, 8, y + 2, 0xf8a030U);
    int shot = 24 + (int)(t / 8U % 44U);
    ns_paint(tex, shot, y - 1, shot + 8, y + 1, 0xfff070U);
    ns_spot(tex, 50, 20 + (int)(seed % 24U), 7, 0x50c050U);
    ns_spot(tex, 48, 18 + (int)(seed % 24U), 2, 0x101018U);
}

static void ns_road(u32 *tex, u32 seed, u32 t) {
    ns_fade(tex, 0, 24, 0x302870U, 0xf08858U);
    ns_spot(tex, 32, 22, 9, 0xffe070U);
    ns_paint(tex, 0, 24, NS_TEX, NS_TEX, 0x2c7840U);
    for (int y = 24; y < NS_TEX; y++) {
        int w = (y - 22) * 5 / 8;
        int stripe = (int)((u32)(2600 / (y - 20)) + t / 40U) & 1;
        ns_paint(tex, 32 - w - 3, y, 32 + w + 3, y + 1, stripe ? 0xe8e8e8U : 0xd03030U);
        ns_paint(tex, 32 - w, y, 32 + w, y + 1, stripe ? 0x50505aU : 0x46464eU);
        if (stripe) ns_paint(tex, 31, y, 33, y + 1, 0xf0f0f0U);
    }
    int x = 32 + (nj_sin(t / 5U + seed) * 9 >> 14);
    ns_paint(tex, x - 8, 48, x + 8, 56, 0xd8303cU);
    ns_paint(tex, x - 5, 43, x + 5, 48, 0x90c8f0U);
    ns_paint(tex, x - 10, 53, x - 6, 59, 0x101014U);
    ns_paint(tex, x + 6, 53, x + 10, 59, 0x101014U);
}

static void ns_bricks(u32 *tex, u32 seed, u32 t) {
    static const u32 row[] = {0xe84848U, 0xf0a030U, 0xf0e040U, 0x48c050U};
    ns_paint(tex, 0, 0, NS_TEX, NS_TEX, 0x101028U);
    for (int j = 0; j < 4; j++)
        for (int i = 0; i < 4; i++)
            if ((seed >> (j * 4 + i) & 7U) != 7U)
                ns_paint(tex, 1 + i * 16, 6 + j * 7, 15 + i * 16, 11 + j * 7, row[j]);
    int across = (int)(t / 16U % 96U), down = (int)(t / 22U % 44U);
    int x = across < 48 ? 8 + across : 104 - across, y = down < 22 ? 34 + down : 78 - down;
    ns_spot(tex, x, y, 3, 0xffffffU);
    int paddle = x + (nj_sin(t / 4U) * 5 >> 14);
    ns_paint(tex, paddle - 10, 58, paddle + 10, 62, 0x50b0f0U);
}

static void ns_scene(u32 *tex, u32 seed, u32 t) {
    switch (seed >> 5 & 3U) {
    case 0: ns_space(tex, seed, t); break;
    case 1: ns_road(tex, seed, t); break;
    case 2: ns_bricks(tex, seed, t); break;
    default: ns_hills(tex, seed, t); break;
    }
}

/* A label for a game without a picture, or a cover for a book: bands and a
 * little emblem, all from the name. */
static void ns_label(u32 *tex, u32 seed, u32 own) {
    u32 tone = own & 0xffffffU;
    u32 other = nj_tint(seed >> 7);
    ns_fade(tex, 0, NS_TEX, nj_mix(tone, 0xffffffU, 60U), nj_mix(tone, 0x000000U, 120U));
    ns_paint(tex, 0, 0, NS_TEX, 13, 0xf0f2f6U);
    for (int i = 0, x = 4; i < 4 && x < 58; i++) { /* a title as blocks of letters */
        int w = 6 + (int)(seed >> (i * 5) & 7U);
        ns_paint(tex, x, 4, x + w > 60 ? 60 : x + w, 9, 0x20242eU);
        x += w + 3;
    }
    switch (seed % 3U) {
    case 0: /* a sun over hills */
        ns_spot(tex, 44, 28, 9, 0xffd860U);
        for (int y = 36; y < NS_TEX; y++) {
            ns_paint(tex, 0, y, (y - 30) * 2, y + 1, nj_mix(other, 0U, 60U));
            ns_paint(tex, 64 - (y - 36) * 3, y, NS_TEX, y + 1, other);
        }
        break;
    case 1: /* a star */
        for (int i = -18; i <= 18; i++) {
            int w = (18 - (i < 0 ? -i : i)) / 3;
            ns_paint(tex, 32 - w - 1, 39 + i, 32 + w + 1, 40 + i, 0xfff2b0U);
            ns_paint(tex, 32 + i, 39 - w - 1, 33 + i, 39 + w + 1, 0xfff2b0U);
        }
        ns_spot(tex, 32, 39, 6, other);
        break;
    default: /* rings */
        ns_spot(tex, 32, 40, 19, 0xf0f2f6U);
        ns_spot(tex, 32, 40, 14, other);
        ns_spot(tex, 32, 40, 8, 0xf0f2f6U);
        ns_spot(tex, 32, 40, 4, nj_mix(other, 0U, 90U));
        break;
    }
    ns_paint(tex, 0, 57, NS_TEX, 60, other);
}

/* A disc's shine: colors round the middle. */
static void ns_platter(u32 *tex) {
    for (int y = 0; y < NS_TEX; y++)
        for (int x = 0; x < NS_TEX; x++) {
            int dx = x - 32, dy = y - 32, r2 = dx * dx + dy * dy;
            int ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
            int bend = ax + ay ? (dy >= 0 ? dx >= 0 ? ay * 256 / (ax + ay) : 512 - ay * 256 / (ax + ay)
                                          : dx < 0 ? 512 + ay * 256 / (ax + ay) : 1024 - ay * 256 / (ax + ay))
                               : 0;
            u32 a = (u32)bend * 2U;
            u32 red = (u32)(190 + (nj_sin(a) * 60 >> 14));
            u32 green = (u32)(196 + (nj_sin(a + 341U) * 55 >> 14));
            u32 blue = (u32)(214 + (nj_sin(a + 682U) * 41 >> 14));
            u32 tone = red << 16 | green << 8 | blue;
            if (r2 < 90) tone = 0x8890a0U;
            else if (r2 < 150) tone = 0xf0f4fcU;
            else if (r2 > 840 && r2 < 900) tone = 0xf8fbffU;
            tex[y * NS_TEX + x] = tone;
        }
}

/* Rows of keys. */
static void ns_keys(u32 *tex, int columns, int rows, u32 ground, u32 key) {
    ns_paint(tex, 0, 0, NS_TEX, NS_TEX, ground);
    for (int j = 0; j < rows; j++)
        for (int i = 0; i < columns; i++) {
            int x = 2 + i * 60 / columns + (j & 1) * 2, y = 4 + j * 56 / rows;
            ns_paint(tex, x, y, x + 60 / columns - 2, y + 56 / rows - 3, key);
        }
}

static void ns_wood_grain(u32 *tex) {
    for (int y = 0; y < NS_TEX; y++) {
        int wave = nj_sin((u32)y * 170U) * 3 >> 14;
        for (int x = 0; x < NS_TEX; x++) {
            u32 band = (u32)(nj_sin((u32)(y * 90 + wave * 60 + (nj_sin((u32)x * 23U) * 90 >> 14))) + 16384);
            tex[y * NS_TEX + x] = nj_mix(0x6a3a18U, 0xc08048U, band * 256U / 32768U);
        }
    }
}

/* Film along a strip: holes, and frames with something on them. */
static void ns_film(u32 *tex) {
    ns_paint(tex, 0, 0, NS_TEX, NS_TEX, 0x1c1c22U);
    for (int x = 2; x < NS_TEX; x += 8) {
        ns_paint(tex, x, 4, x + 4, 12, 0xd8dce4U);
        ns_paint(tex, x, 52, x + 4, 60, 0xd8dce4U);
    }
    for (int i = 0; i < 3; i++) {
        int x = 2 + i * 21;
        ns_paint(tex, x, 17, x + 18, 47, 0x7890b8U);
        ns_paint(tex, x, 36, x + 18, 47, 0x506848U);
        ns_spot(tex, x + 5 + i * 3, 27, 4, 0xf8e0a0U);
    }
}

/* The reel's face: three holes and a hub, painted. */
static void ns_reel_face(u32 *tex) {
    ns_paint(tex, 0, 0, NS_TEX, NS_TEX, 0xd4d8e0U);
    ns_spot(tex, 32, 15, 10, 0x22242cU);
    ns_spot(tex, 17, 41, 10, 0x22242cU);
    ns_spot(tex, 47, 41, 10, 0x22242cU);
    ns_spot(tex, 32, 32, 7, 0x70788aU);
    ns_spot(tex, 32, 32, 3, 0xf0f4fcU);
}

/* A game's own picture, the middle of it, cut to the shape of its label. */
static void ns_picture(u32 *tex, const u32 *art, u32 w, u32 h, u32 want_w, u32 want_h) {
    u32 cw = w, ch = w * want_h / want_w;
    if (ch > h) ch = h, cw = h * want_w / want_h;
    u32 left = (w - cw) / 2U, top = (h - ch) / 2U;
    for (u32 y = 0U; y < NS_TEX; y++)
        for (u32 x = 0U; x < NS_TEX; x++) {
            /* The mean of four places, so a small label stays smooth. */
            u32 rb = 0U, g = 0U;
            for (u32 j = 0U; j < 2U; j++)
                for (u32 i = 0U; i < 2U; i++) {
                    u32 p = art[(top + (y * 2U + j) * ch / (NS_TEX * 2U)) * w + left +
                                (x * 2U + i) * cw / (NS_TEX * 2U)];
                    rb += p & 0xff00ffU, g += p & 0x00ff00U;
                }
            tex[y * NS_TEX + x] = (rb >> 2 & 0xff00ffU) | (g >> 2 & 0x00ff00U);
        }
}
