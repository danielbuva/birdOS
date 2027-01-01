/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 birdOS
 *
 * SunVox reads a mouse and a keyboard and no game pad. This library is loaded in front of
 * SDL2 (LD_PRELOAD) and turns the pad into both, draws the pointer and shows the buttons.
 * It is MIT, not GPL, because a closed program loads it.
 *
 * Everything happens in SDL_PollEvent and SDL_RenderPresent, which SunVox calls itself:
 * no thread, and no work beyond what SunVox's own loop already wakes for.
 */
#define _GNU_SOURCE
#include <SDL.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>

/* ---- the next SDL2 in line ------------------------------------------------------ */

static int (*real_poll)(SDL_Event *);
static void (*real_present)(SDL_Renderer *);
static int (*real_copy)(SDL_Renderer *, SDL_Texture *, const SDL_Rect *, const SDL_Rect *);

static void resolve(void) {
    if (real_poll) return;
    *(void **)&real_present = dlsym(RTLD_NEXT, "SDL_RenderPresent");
    *(void **)&real_copy = dlsym(RTLD_NEXT, "SDL_RenderCopy");
    *(void **)&real_poll = dlsym(RTLD_NEXT, "SDL_PollEvent");
}

/* ---- events waiting to be handed to SunVox -------------------------------------- */

#define QUEUE 64
static SDL_Event queue[QUEUE];
static unsigned head, tail;

static void push(const SDL_Event *event) {
    if (tail - head < QUEUE) queue[tail++ % QUEUE] = *event;
}

static Uint32 window_id(void) {
    SDL_Window *window = SDL_GetKeyboardFocus();
    if (!window) window = SDL_GetMouseFocus();
    return window ? SDL_GetWindowID(window) : 1;
}

/* ---- pointer -------------------------------------------------------------------- */

#ifdef BIRD_PAD_SWITCH
static float x = 320, y = 240;
static int width = 640, height = 480;
#else
static float x = 360, y = 240;
static int width = 720, height = 480;
#endif
static int left_down, right_down, slow, moved;

static void mouse_motion(void) {
    SDL_Event e;
    SDL_zero(e);
    e.type = SDL_MOUSEMOTION;
    e.motion.timestamp = SDL_GetTicks();
    e.motion.windowID = window_id();
    e.motion.x = (int)x;
    e.motion.y = (int)y;
    e.motion.state = (left_down ? SDL_BUTTON_LMASK : 0) | (right_down ? SDL_BUTTON_RMASK : 0);
    push(&e);
}

static void mouse_button(Uint8 button, int down) {
    SDL_Event e;
    static Uint32 last_left;
    static int last_x, last_y;
    Uint32 now = SDL_GetTicks();
    if (button == SDL_BUTTON_LEFT) left_down = down;
    else right_down = down;
    if (down) mouse_motion();
    SDL_zero(e);
    e.type = down ? SDL_MOUSEBUTTONDOWN : SDL_MOUSEBUTTONUP;
    e.button.timestamp = now;
    e.button.windowID = window_id();
    e.button.button = button;
    e.button.state = down ? SDL_PRESSED : SDL_RELEASED;
    e.button.clicks = 1;
    if (down && button == SDL_BUTTON_LEFT) {
        if (now - last_left < 400 && abs((int)x - last_x) < 6 && abs((int)y - last_y) < 6) e.button.clicks = 2;
        last_left = now;
        last_x = (int)x;
        last_y = (int)y;
    }
    e.button.x = (int)x;
    e.button.y = (int)y;
    push(&e);
}

static void wheel(int steps) {
    SDL_Event e;
    SDL_zero(e);
    e.type = SDL_MOUSEWHEEL;
    e.wheel.timestamp = SDL_GetTicks();
    e.wheel.windowID = window_id();
    e.wheel.y = steps;
    e.wheel.preciseY = (float)steps;
    e.wheel.mouseX = (int)x;
    e.wheel.mouseY = (int)y;
    push(&e);
}

/* ---- keys ----------------------------------------------------------------------- */

static Uint16 modifiers;

static void key(SDL_Keycode code, int down, int repeat) {
    SDL_Event e;
    Uint16 bit = code == SDLK_LSHIFT ? KMOD_LSHIFT : code == SDLK_LCTRL ? KMOD_LCTRL : 0;
    if (down) modifiers |= bit;
    else modifiers &= ~bit;
    SDL_zero(e);
    e.type = down ? SDL_KEYDOWN : SDL_KEYUP;
    e.key.timestamp = SDL_GetTicks();
    e.key.windowID = window_id();
    e.key.state = down ? SDL_PRESSED : SDL_RELEASED;
    e.key.repeat = (Uint8)repeat;
    e.key.keysym.sym = code;
    e.key.keysym.scancode = SDL_GetScancodeFromKey(code);
    e.key.keysym.mod = modifiers;
    push(&e);
}

/* ---- the buttons on screen ------------------------------------------------------ */

static int help;

#include "help-lines.h"

/* 5x7 letters, one byte a row, bit 4 is the left column. */
static const unsigned char font[128][7] = {
    ['A'] = {14, 17, 17, 31, 17, 17, 17}, ['B'] = {30, 17, 17, 30, 17, 17, 30},
    ['C'] = {14, 17, 16, 16, 16, 17, 14}, ['D'] = {30, 17, 17, 17, 17, 17, 30},
    ['E'] = {31, 16, 16, 30, 16, 16, 31}, ['F'] = {31, 16, 16, 30, 16, 16, 16},
    ['G'] = {14, 17, 16, 23, 17, 17, 14}, ['H'] = {17, 17, 17, 31, 17, 17, 17},
    ['I'] = {14, 4, 4, 4, 4, 4, 14},      ['K'] = {17, 18, 20, 24, 20, 18, 17},
    ['L'] = {16, 16, 16, 16, 16, 16, 31}, ['M'] = {17, 27, 21, 21, 17, 17, 17},
    ['N'] = {17, 25, 21, 19, 17, 17, 17}, ['O'] = {14, 17, 17, 17, 17, 17, 14},
    ['P'] = {30, 17, 17, 30, 16, 16, 16}, ['R'] = {30, 17, 17, 30, 20, 18, 17},
    ['S'] = {15, 16, 16, 14, 1, 1, 30},   ['T'] = {31, 4, 4, 4, 4, 4, 4},
    ['U'] = {17, 17, 17, 17, 17, 17, 14}, ['V'] = {17, 17, 17, 17, 17, 10, 4},
    ['W'] = {17, 17, 17, 21, 21, 21, 10}, ['X'] = {17, 17, 10, 4, 10, 17, 17},
    ['Y'] = {17, 17, 10, 4, 4, 4, 4},     ['1'] = {4, 12, 4, 4, 4, 4, 14},
    ['2'] = {14, 17, 1, 2, 4, 8, 31},     [','] = {0, 0, 0, 0, 12, 4, 8},
#ifdef BIRD_PAD_SWITCH
    ['+'] = {0, 4, 4, 31, 4, 4, 0},
#endif
    ['-'] = {0, 0, 0, 31, 0, 0, 0},       ['/'] = {1, 1, 2, 4, 8, 16, 16},
};

static void fill(SDL_Renderer *renderer, int left, int top, int w, int h, int grey) {
    SDL_Rect rect = {left, top, w, h};
    SDL_SetRenderDrawColor(renderer, (Uint8)grey, (Uint8)grey, (Uint8)grey, 255);
    SDL_RenderFillRect(renderer, &rect);
}

/* Read at most once, when the button list first appears. A missing or
 * incomplete picture leaves the built-in English labels in charge. */
#ifndef BIRD_PAD_LANGUAGE
#define BIRD_PAD_LANGUAGE "/storage/bird-data/Bird/state/language"
#endif
static unsigned char sheet[HELP_HEADER + 3 * HELP_RUNS + 1];
static int runs = -1;

static int sheet_runs(void) {
    const char *app = getenv("BIRD_APP");
    if (!app) return 0;
    int fd = open(BIRD_PAD_LANGUAGE, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return 0;
    char code[8];
    ssize_t got = read(fd, code, sizeof(code) - 1);
    close(fd);
    if (got <= 0) return 0;
    code[got] = 0;
    code[strcspn(code, " \r\n")] = 0;
    if (strlen(code) != 2 || strspn(code, "abcdefghijklmnopqrstuvwxyz") != 2) return 0;
    char path[512];
    int len = snprintf(path, sizeof(path), "%s/bin/help/%s.ink", app, code);
    if (len <= 0 || (size_t)len >= sizeof(path)) return 0;
    fd = open(path, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return 0;
    got = read(fd, sheet, sizeof(sheet));
    close(fd);
    if (got < HELP_HEADER || memcmp(sheet, "BSV\1", 4) ||
        !sheet[4] || !sheet[5] || sheet[4] > HELP_W || sheet[5] > HELP_H) return 0;
    int n = sheet[6] + 256 * sheet[7];
    if (n > HELP_RUNS || got != HELP_HEADER + n * 3) return 0;
    for (int i = 0; i < n; i++) {
        const unsigned char *p = sheet + HELP_HEADER + i * 3;
        if (!p[2] || p[0] + p[2] > sheet[4] || p[1] >= sheet[5]) return 0;
    }
    return n;
}

struct ink_batch {
    SDL_Renderer *renderer;
    SDL_Rect rects[128];
    int used;
};

static void flush_ink(struct ink_batch *batch) {
    if (batch->used) {
        SDL_RenderFillRects(batch->renderer, batch->rects, batch->used);
        batch->used = 0;
    }
}

static void ink(struct ink_batch *batch, int left, int top, int dots) {
    batch->rects[batch->used++] = (SDL_Rect){left, top, dots * 2, 2};
    if (batch->used == (int)(sizeof batch->rects / sizeof *batch->rects))
        flush_ink(batch);
}

static void draw_text(struct ink_batch *batch, int left, int top, const char *text) {
    /* The built-in labels are all ASCII. */
    for (; *text; text++, left += 12) {
        unsigned c = (unsigned char)*text;
        if (c == ' ' || c >= 128) continue;
        for (int row = 0; row < 7; row++) {
            unsigned bits = font[c][row];
            for (int column = 0; column < 5;) {
                if (!(bits & (16U >> column))) {
                    column++;
                    continue;
                }
                int first = column++;
                while (column < 5 && (bits & (16U >> column))) column++;
                ink(batch, left + first * 2, top + row * 2, column - first);
            }
        }
    }
}

static void draw_help(SDL_Renderer *renderer) {
    if (runs < 0) runs = sheet_runs();
    int translated = runs && width >= 2 * sheet[4] + 32 && height >= 2 * sheet[5] + 32;
    int count = (int)(sizeof help_lines / sizeof *help_lines);
    int w = translated ? sheet[4] : 216, h = translated ? sheet[5] : count * 11;
    int left = width / 2 - w, top = height / 2 - h;
    /* Only the two-pixel edge is light. Do not paint under the panel. */
    SDL_Rect edge[] = {
        {left - 16, top - 16, w * 2 + 32, 2},
        {left - 16, top + h * 2 + 6, w * 2 + 32, 2},
        {left - 16, top - 14, 2, h * 2 + 20},
        {left + w * 2 + 14, top - 14, 2, h * 2 + 20},
    };
    SDL_SetRenderDrawColor(renderer, 200, 200, 200, 255);
    SDL_RenderFillRects(renderer, edge, 4);
    fill(renderer, left - 14, top - 14, w * 2 + 28, h * 2 + 20, 16);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 255);
    struct ink_batch batch;
    batch.renderer = renderer;
    batch.used = 0;
    if (translated) {
        for (int i = 0; i < runs; i++) {
            const unsigned char *p = sheet + HELP_HEADER + i * 3;
            ink(&batch, left + p[0] * 2, top + p[1] * 2, p[2]);
        }
    } else {
        for (int i = 0; i < count; i++)
            draw_text(&batch, left, top + i * 22, help_lines[i]);
    }
    flush_ink(&batch);
}

/* ---- drawing -------------------------------------------------------------------- */

/* What SunVox last put on screen, to draw it again when only the pointer moved. */
static SDL_Renderer *screen;
static SDL_Texture *picture;
static SDL_Rect source, target;
static int has_source, has_target;

int SDL_RenderCopy(SDL_Renderer *renderer, SDL_Texture *texture, const SDL_Rect *from, const SDL_Rect *to) {
    resolve();
    picture = texture;
    if ((has_source = from != NULL)) source = *from;
    if ((has_target = to != NULL)) target = *to;
    return real_copy(renderer, texture, from, to);
}

static void draw_overlay(SDL_Renderer *renderer) {
    Uint8 r, g, b, a;
    SDL_GetRenderDrawColor(renderer, &r, &g, &b, &a);
    SDL_GetRendererOutputSize(renderer, &width, &height);
    if (help) {
        draw_help(renderer);
    } else {
        /* An arrow, white with a black edge. */
        for (int row = 0; row < 16; row++) {
            int w = row < 12 ? row + 1 : (16 - row) * 2;
            fill(renderer, (int)x, (int)y + row, w + 1, 1, 0);
            if (row > 0 && row < 15 && w > 1) fill(renderer, (int)x + 1, (int)y + row, w - 1, 1, 255);
        }
    }
    SDL_SetRenderDrawColor(renderer, r, g, b, a);
}

void SDL_RenderPresent(SDL_Renderer *renderer) {
    resolve();
    screen = renderer;
    draw_overlay(renderer);
    real_present(renderer);
    moved = 0;
}

static void redraw(void) {
    if (!screen || !picture) return;
    SDL_RenderClear(screen);
    real_copy(screen, picture, has_source ? &source : NULL, has_target ? &target : NULL);
    SDL_RenderPresent(screen);
}

/* ---- the pad -------------------------------------------------------------------- */

static Sint16 axis[SDL_CONTROLLER_AXIS_MAX];
static SDL_Keycode arrow;      /* the direction held, repeated as a keyboard repeats */
static Uint32 arrow_next;
static int trigger_held[2];

#ifdef BIRD_PAD_SWITCH
_Static_assert(SDL_CONTROLLER_BUTTON_MAX <= 32, "one bit for each button");
static int menu_held, scroll;
static Uint32 scroll_next;

/* The system changes the pad mode. X can be any SDL face button after a
 * layout change. Keep both edges of a chord here, even if Menu comes up
 * first. A key already held before Menu or help still gets its release. */
static int pad_shortcut(int which, int down) {
    static Uint32 consumed;
    if (which != SDL_CONTROLLER_BUTTON_GUIDE && !menu_held && !help && !slow && !consumed)
        return 0;
    if ((unsigned)which >= SDL_CONTROLLER_BUTTON_MAX) return 1;
    if (which == SDL_CONTROLLER_BUTTON_GUIDE) {
        menu_held = down;
        return 1;
    }
    Uint32 bit = 1U << which;
    int step = which == SDL_CONTROLLER_BUTTON_DPAD_UP ? 1 :
               which == SDL_CONTROLLER_BUTTON_DPAD_DOWN ? -1 : 0;
    if (!down) {
        if (which == SDL_CONTROLLER_BUTTON_LEFTSHOULDER || (step && step == scroll)) scroll = 0;
        if (!(consumed & bit)) return 0;
        consumed &= ~bit;
        return 1;
    }
    if (consumed & bit) return 1;
    if (menu_held && which <= SDL_CONTROLLER_BUTTON_Y) {
        consumed |= bit;
        return 1;
    }
    if (help) {
        help = 0;
        moved = 1;
    } else if (slow && step) {
        scroll = step;
        wheel(step);
        scroll_next = SDL_GetTicks() + 300;
    } else {
        return 0;
    }
    consumed |= bit;
    return 1;
}
#endif

static void button(int which, int down) {
    static const SDL_Keycode arrows[] = {SDLK_UP, SDLK_DOWN, SDLK_LEFT, SDLK_RIGHT};
#ifdef BIRD_PAD_SWITCH
    if (pad_shortcut(which, down)) return;
#else
    if (help) {
        if (down) {
            help = 0;
            moved = 1;
        }
        return;
    }
#endif
    switch (which) {
    case SDL_CONTROLLER_BUTTON_A: mouse_button(SDL_BUTTON_LEFT, down); break;
    case SDL_CONTROLLER_BUTTON_RIGHTSHOULDER: mouse_button(SDL_BUTTON_RIGHT, down); break;
    case SDL_CONTROLLER_BUTTON_LEFTSHOULDER: slow = down; break;
    case SDL_CONTROLLER_BUTTON_B: key(SDLK_ESCAPE, down, 0); break;
    case SDL_CONTROLLER_BUTTON_X: key(SDLK_DELETE, down, 0); break;
    case SDL_CONTROLLER_BUTTON_Y: key(SDLK_LSHIFT, down, 0); break;
    case SDL_CONTROLLER_BUTTON_START: key(SDLK_F9, down, 0); break;
    case SDL_CONTROLLER_BUTTON_BACK:
        if (down) {
#ifdef BIRD_PAD_SWITCH
            scroll = 0;
            arrow = 0;
#endif
            help = 1;
            moved = 1;
        }
        break;
    case SDL_CONTROLLER_BUTTON_DPAD_UP:
    case SDL_CONTROLLER_BUTTON_DPAD_DOWN:
    case SDL_CONTROLLER_BUTTON_DPAD_LEFT:
    case SDL_CONTROLLER_BUTTON_DPAD_RIGHT: {
        SDL_Keycode code = arrows[which - SDL_CONTROLLER_BUTTON_DPAD_UP];
        key(code, down, 0);
        if (down) {
            arrow = code;
            arrow_next = SDL_GetTicks() + 300;
        } else if (arrow == code) {
            arrow = 0;
        }
        break;
    }
    }
}

/* A trigger is an axis; past half way it is a button: L2 undo (Ctrl+Z), R2 edit mode (space). */
static void trigger(int side, int value) {
    int down = value > 16000;
    if (down == trigger_held[side]) return;
    trigger_held[side] = down;
    if (help) {
        if (down) {
            help = 0;
            moved = 1;
        }
        return;
    }
    if (down) {
        SDL_Keycode code = side ? SDLK_SPACE : SDLK_z;
        if (!side) key(SDLK_LCTRL, 1, 0);
        key(code, 1, 0);
        key(code, 0, 0);
        if (!side) key(SDLK_LCTRL, 0, 0);
    }
}

static int pad_event(const SDL_Event *event) {
    switch (event->type) {
    case SDL_CONTROLLERDEVICEADDED: SDL_GameControllerOpen(event->cdevice.which); return 1;
    case SDL_CONTROLLERBUTTONDOWN:
    case SDL_CONTROLLERBUTTONUP:
        button(event->cbutton.button, event->type == SDL_CONTROLLERBUTTONDOWN);
        return 1;
    case SDL_CONTROLLERAXISMOTION:
        if (event->caxis.axis < SDL_CONTROLLER_AXIS_MAX) axis[event->caxis.axis] = event->caxis.value;
        if (event->caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERLEFT) trigger(0, event->caxis.value);
        if (event->caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERRIGHT) trigger(1, event->caxis.value);
        return 1;
    }
    /* The raw joystick events of the same pad. */
    return event->type >= SDL_JOYAXISMOTION && event->type < SDL_CONTROLLERAXISMOTION;
}

#include "pad-tilt.h"

/* What the sticks and a held direction have done since the last time round. */
static void tick(void) {
    static Uint32 last, wheel_next, draw_next;
    Uint32 now = SDL_GetTicks();
    Uint32 passed = now - last;
    if (passed < 8) return;
    last = now;
    if (passed > 50) passed = 50;

    float dx = tilt(axis[SDL_CONTROLLER_AXIS_LEFTX]), dy = tilt(axis[SDL_CONTROLLER_AXIS_LEFTY]);
    if (!help && (dx != 0 || dy != 0)) {
        float step = (slow ? 0.18f : 0.7f) * passed;
        int was_x = (int)x, was_y = (int)y;
        x += dx * step;
        y += dy * step;
        if (x < 0) x = 0;
        if (y < 0) y = 0;
        if (x > width - 1) x = width - 1;
        if (y > height - 1) y = height - 1;
        if ((int)x != was_x || (int)y != was_y) {
            mouse_motion();
            moved = 1;
        }
    }
    float roll = tilt(axis[SDL_CONTROLLER_AXIS_RIGHTY]);
    if (!help && roll != 0 && (Sint32)(now - wheel_next) >= 0) {
        wheel(roll < 0 ? 1 : -1);
        wheel_next = now + (Uint32)(200 - 160 * (roll < 0 ? -roll : roll));
    }
#ifdef BIRD_PAD_SWITCH
    if (scroll && (Sint32)(now - scroll_next) >= 0) {
        wheel(scroll);
        scroll_next = now + 60;
    }
#endif
    if (arrow && (Sint32)(now - arrow_next) >= 0) {
        key(arrow, 1, 1);
        arrow_next = now + 60;
    }
    /* SunVox draws only when its picture changes; the pointer asks for its own, 60 a second. */
    if (moved && (Sint32)(now - draw_next) >= 0) {
        draw_next = now + 16;
        redraw();
    }
}

int SDL_PollEvent(SDL_Event *event) {
    static int ready;
    resolve();
    if (!event) return real_poll(event);
    if (!ready) {
        ready = 1;
        SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER);
        help = getenv("BIRD_PAD_HELP") != NULL;
    }
    SDL_Event real;
    while (head == tail && real_poll(&real)) {
        if (pad_event(&real)) continue;
        *event = real;
        return 1;
    }
    if (head == tail) tick();
    if (head == tail) return 0;
    *event = queue[head++ % QUEUE];
    return 1;
}
