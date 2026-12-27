/* The real controls (bird-fixed-controls.c) through random presses in a game. Prints each run as a Blood
 * test that asks model.blood for the same. replay.py takes the functions out that would start a program. */
/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _DEFAULT_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#include "controls.inc"
#undef pollfd
#undef timespec

static const char *asked;       /* the last request, as the model names it */
static const char *told;        /* the word about the menu that is drawn ahead. The request has to come after it */
static int trial, recording, retro, writing, choosers;

long bird_test_syscall6(long number, long a0, long a1, long a2, long a3, long a4, long a5) {
    (void)number; (void)a0; (void)a1; (void)a2; (void)a3; (void)a4; (void)a5;
    return -EINTR;
}
static void run_brightness(int direction) { asked = direction > 0 ? "Brighter" : "Dimmer"; }
static void run_volume(int direction) { (void)direction; }
static void light_menu(void) {}
static void run_exit(void) { asked = "Exit"; }
static void run_emergency(void) { asked = "Recovery"; }
static void run_switch(void) { choosers++; }
static void run_clip(void) { asked = "Clip"; }
static void change_dpad(void) { asked = "Stick"; }
static void say_twice(void) { writing = 1; }
static int menu_down(const struct control_state *state) { return state->menu_held; }
static long sys_faccessat(const char *path) {
    return !strcmp(path, SWITCH_ENABLED) ? (trial ? 0 : -2) : !strcmp(path, CLIP_ENABLED) ? (recording ? 0 : -2) : -2;
}
static int find_player(struct player *player) {
    player->family = retro ? AF_INET : AF_UNIX;
    return 1;
}
static void tell_player(const struct player *player, const char *text, const char *end) {
    static const struct { const char *text, *name; } words[] = {
        {"BIRD_MENU game", "Menu"}, {"MENU\n", "Menu"}, {"BIRD_MENU guide", "Guide"}, {"GUIDE\n", "Guide"},
        {"BIRD_ZOOM in", "ZoomIn"}, {"BIRD_ZOOM out", "ZoomOut"}, {"BIRD_ZOOM up", "PanUp"},
        {"BIRD_ZOOM down", "PanDown"}, {"BIRD_ZOOM left", "PanLeft"}, {"BIRD_ZOOM right", "PanRight"}};
    static const struct { const char *text, *name; } early[] = {{"BIRD_MENU ready", "Ready"}, {"BIRD_MENU no", "No"}, {"now", "Now"}};
    size_t size = (size_t)(end - text);
    for (unsigned i = 0; i < sizeof(early) / sizeof(early[0]); i++)
        if (strlen(early[i].text) == size && !memcmp(text, early[i].text, size)) {
            int thread = player->family == AF_UNIX && !memcmp(player->address + 3, MENU_NOW_SOCKET, sizeof(MENU_NOW_SOCKET) - 1);
            told = strcmp(told, "None") ? "Twice" : strcmp(asked, "None") ? "Late" : thread != (i == 2) ? "Astray" : early[i].name;
            return;
        }
    for (unsigned i = 0; i < sizeof(words) / sizeof(words[0]); i++)
        if (strlen(words[i].text) == (size_t)(end - text) && !strncmp(text, words[i].text, (size_t)(end - text)))
            asked = words[i].name;
}

static int one_of(int n) { return rand() / 7 % n; }

int main(int argc, char **argv) {
    static const struct { const char *down, *up; u16 code; } keys[] = {
        {"Menu", "Release", BTN_MODE}, {"Select", "SelectUp", BTN_SELECT}, {"Start", "StartUp", BTN_START},
        {"VolumeUp", 0, KEY_VOLUMEUP}, {"VolumeDown", 0, KEY_VOLUMEDOWN}, {"B", 0, BTN_B}, {"X", 0, BTN_X},
        {"Y", 0, BTN_Y}, {"L3", 0, BTN_THUMBL}, {"R3", 0, BTN_THUMBR}, {"Left", 0, BTN_DPAD_LEFT},
        {"Right", 0, BTN_DPAD_RIGHT}, {"Up", 0, BTN_DPAD_UP}, {"Down", 0, BTN_DPAD_DOWN}};
    enum { KEYS = sizeof(keys) / sizeof(keys[0]) };
    if (argc != 3) return 2;
    srand((unsigned)atoi(argv[2]));
    puts("// SPDX-License-Identifier: GPL-2.0-or-later\nnamespace button\n");
    for (int run = 0; run < atoi(argv[1]); run++) {
        struct control_state state;
        int held[KEYS] = {0};
        s64 now = 1000;
        memset(&state, 0, sizeof(state));
        trial = one_of(3) > 0;
        recording = one_of(2);
        retro = one_of(2);
        writing = 0;
        printf("test \"run %d\" {\n    let s = State { page: .Game, trial: %s, retro: %s }\n    let was = s\n", run,
               trial ? "true" : "false", retro ? "true" : "false");
        for (int i = 0; i < 30; i++) {
            int k = one_of(5) < 3 ? 0 : one_of(3) ? 1 + one_of(2) : 3 + one_of(KEYS - 3);
            struct input_event event = {.type = EV_KEY, .code = keys[k].code};
            static const int waits[] = {1, 40, 200, 349, 350, 351, 500, 501, 900};
            now += waits[one_of(9)];
            recording = one_of(6) ? recording : !recording;
            event.seconds = now / 1000;
            event.microseconds = now % 1000 * 1000;
            event.value = !held[k];
            held[k] = !held[k];
            asked = "None";
            told = "None";
            choosers = 0;
            if (k == 3 || k == 4) handle_volume(&event, &state);
            else handle_gamepad(&event, &state);
            if (!event.value && !keys[k].up) continue;
            printf("    was = s\n    s = step(State { recording: %s, ..s }, .%s, %ld)\n", recording ? "true" : "false",
                   event.value ? keys[k].down : keys[k].up, (long)now);
            /* RetroArch hears Menu + Start itself. */
            if (!strcmp(asked, "None") && k == 2 && event.value && state.menu_held && retro) asked = "QuitHotkey";
            printf("    assert s.request == .%s && s.writing == %s && s.latched == %s\n", asked, writing ? "true" : "false",
                   state.switch_latched ? "true" : "false");
            printf("    assert s.told == .%s && (s.press == .Prepared) == %s\n", told, state.menu_ready ? "true" : "false");
            printf("    assert (s.latched && !was.latched) == %s\n", choosers ? "true" : "false");
            printf("    assert s.exit_sent == %s && s.recovery_sent == %s && (s.press == .Alone || s.press == .Prepared) == %s\n",
                   state.exit_latched ? "true" : "false", state.emergency_latched ? "true" : "false",
                   state.menu_alone ? "true" : "false");
        }
        puts("}");
    }
    return 0;
}
