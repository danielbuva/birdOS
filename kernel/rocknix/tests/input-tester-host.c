/* Host behavioral harness for the freestanding input tester. */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#include "../../../launcher/bird-input-tester.c"
#undef pollfd
#undef timespec

#define EBADF_LINUX 9

#ifdef TEST_SP
static char log_data[2049];
#endif
static int fake_contract;
static int fake_contract_mismatch;
static int fake_rumble;
static int fake_grab;
static int grabbed_value = -1;
static int rumble_uploads;
static int rumble_plays;
static int rumble_stops;
static int rumble_erases;
static int fake_battery;
static int fake_battery_rename;
static u8 fake_battery_record[4];
static u8 fake_battery_written[4];

static int check(int condition, const char *message) {
    if (condition) return 1;
    fprintf(stderr, "input-tester C test failure: %s\n", message);
    return 0;
}

long bird_test_syscall6(long number, long a0, long a1, long a2, long a3,
                        long a4, long a5) {
    (void)a0;
    (void)a3;
    (void)a4;
    (void)a5;
#ifdef TEST_SP
    if (number == 29 && a0 == 80 && (u64)a1 == EVIOCGKEY_768) return 0;
    if (number == 56 && strings_equal((const char *)a1, LOG_PATH)) return 81;
    if (number == 64 && a0 == 81 && (u64)a2 < sizeof(log_data)) {
        memcpy(log_data, (void *)a1, a2);
        log_data[a2] = 0;
        return a2;
    }
#endif
    if (fake_battery) {
        if (number == 56) {
            const char *path = (const char *)a1;
            if (strings_equal(path, BATTERY_NATIVE_READY)) return fake_battery == 2 ? 30 : -ENOENT;
            if (strings_equal(path, BATTERY_POLICY_READY)) return fake_battery == 1 ? 30 : -ENOENT;
            if (strings_equal(path, BATTERY_POLICY_PATH)) return 31;
            if (strings_equal(path, BATTERY_POLICY_TEMP)) return 32;
        }
        if (number == 57 || number == 35) return 0;
        if (number == 63 && a0 == 31 && a2 == 5) {
            memcpy((void *)a1, fake_battery_record, sizeof(fake_battery_record));
            return sizeof(fake_battery_record);
        }
        if (number == 64 && a0 == 32 && a2 == 4) {
            memcpy(fake_battery_written, (const void *)a1, sizeof(fake_battery_written));
            return a2;
        }
        if (number == 38 && strings_equal((const char *)a1, BATTERY_POLICY_TEMP) &&
            strings_equal((const char *)a3, BATTERY_POLICY_PATH))
            return fake_battery_rename;
    }
    if (number == 29 && fake_contract > 1) {
        if ((u64)a1 == EVIOCGNAME_128) {
            snprintf((char *)a2, 128U, "%s",
                     fake_contract == 2 ? "gpio-keys-volume" : "axp20x-pek");
            return 0;
        }
        if ((u64)a1 == EVIOCGBIT_KEY) {
            u64 *bits = (u64 *)a2;
            memset(bits, 0, sizeof(u64) * 12U);
            if (fake_contract == 2) {
                bits[KEY_VOLUMEDOWN / 64U] |=
                    1UL << (KEY_VOLUMEDOWN % 64U);
                bits[KEY_VOLUMEUP / 64U] |= 1UL << (KEY_VOLUMEUP % 64U);
            } else {
                bits[KEY_POWER / 64U] |= 1UL << (KEY_POWER % 64U);
            }
            return 0;
        }
        return -EBADF_LINUX;
    }
    if (number == 29 && fake_contract == 1) {
        static const u64 expected_key[BIRD_DEVICE_INPUT_KEY_BITMAP_WORD_COUNT] =
            BIRD_DEVICE_INPUT_KEY_BITMAP_WORDS;
        static const u64 expected_ff[BIRD_DEVICE_INPUT_FF_BITMAP_WORD_COUNT] =
            BIRD_DEVICE_INPUT_FF_BITMAP_WORDS;
        if ((u64)a1 == EVIOCGNAME_128)
            snprintf((char *)a2, 128U, "%s", BIRD_DEVICE_INPUT_NAME);
        else if ((u64)a1 == EVIOCGID) {
            struct input_id *id = (struct input_id *)a2;
            id->bus = BIRD_DEVICE_INPUT_BUS;
            id->vendor = BIRD_DEVICE_INPUT_VENDOR;
            id->product = BIRD_DEVICE_INPUT_PRODUCT;
            id->version = BIRD_DEVICE_INPUT_VERSION;
        } else if ((u64)a1 == EVIOCGBIT_EV)
            *(u64 *)a2 = BIRD_DEVICE_INPUT_EV_BITMAP;
        else if ((u64)a1 == EVIOCGBIT_KEY) {
            memcpy((void *)a2, expected_key, sizeof(expected_key));
            if (fake_contract_mismatch) ((u64 *)a2)[4] ^= 1U;
        } else if ((u64)a1 == EVIOCGBIT_ABS)
            *(u64 *)a2 = BIRD_DEVICE_INPUT_ABS_BITMAP;
        else if ((u64)a1 == EVIOCGBIT_FF)
            memcpy((void *)a2, expected_ff, sizeof(expected_ff));
        else
            return -EBADF_LINUX;
        return 0;
    }
    if (number == 29 && fake_rumble) {
        if ((u64)a1 == EVIOCSFF) {
            ((struct ff_effect *)a2)->id = 7;
            rumble_uploads++;
            return 0;
        }
        if ((u64)a1 == EVIOCRMFF) {
            if (*(int *)a2 == 7) rumble_erases++;
            return 0;
        }
    }
    if (number == 29 && fake_grab && (u64)a1 == EVIOCGRAB) {
        grabbed_value = *(int *)a2;
        return 0;
    }
    if (number == 64 && fake_rumble) {
        const struct input_event *event = (const struct input_event *)a1;
        if ((u64)a2 != sizeof(*event) || event->type != EV_FF ||
            event->code != 7)
            return -EBADF_LINUX;
        if (event->value == 1)
            rumble_plays++;
        else if (event->value == 0)
            rumble_stops++;
        return a2;
    }
    return -EBADF_LINUX;
}

static void initialize_state(struct tester_state *state) {
    int index;
    memset(state, 0, sizeof(*state));
    for (index = 0; index < 4; index++) {
        state->axis_minimum[index] = -32768;
        state->axis_maximum[index] = 32767;
    }
    state->effect_id = -1;
    state->input_armed = 1;
}

#ifdef TEST_SP
int main(void) {
    static u32 frame[BIRD_DEVICE_FB_WIDTH * BIRD_DEVICE_FB_HEIGHT + 2];
    struct tester_state state;
    struct input_event event = {0};
    int ok = 1;
    initialize_state(&state);
    fake_contract = 1;
    ok &= check(h700_input_contract_matches(100), "match the full H700 bitmap");
    ok &= check(BUTTON_COUNT == 15 && TEST_TOTAL == 19, "SP checklist");
    ok &= check(resync_input(80, &state, 0), "resync needs only keys");
    event.type = EV_ABS;
    event.value = 32767;
    for (int i = 0; i < 4; ++i) {
        event.code = (u16[]){ABS_X, ABS_Y, ABS_RX, ABS_RY}[i];
        ok &= check(handle_event(&state, &event, 0) == HANDLE_NONE, "ignore virtual axes");
    }
    ok &= check(button_index_for_code(BTN_THUMBL) < 0 &&
                button_index_for_code(BTN_THUMBR) < 0 && !state.dirty &&
                !tested_count(&state), "no stick click or motion in history");
    ok &= check(button_layouts[BUTTON_X].y < button_layouts[BUTTON_Y].y &&
                button_layouts[BUTTON_Y].x < button_layouts[BUTTON_X].x, "X north, Y west");
    event.type = EV_KEY;
    event.value = 1;
    for (int i = 0; i < BUTTON_COUNT; ++i) {
        const struct button_layout *b = &button_layouts[i];
        ok &= check(b->x >= LAYOUT_SIDE && b->x + b->width <= (int)LAYOUT_W - LAYOUT_SIDE,
                    "full button on screen");
        event.code = button_codes[i];
        ok &= check(handle_event(&state, &event, 100) == HANDLE_CHANGED, "physical button");
    }
    for (int i = 0; i < AUXILIARY_COUNT; ++i) update_auxiliary(&state, i, 1);
    state.rumble_sent = 1;
    write_log_snapshot(&state, "test", 1);
    ok &= check(tested_count(&state) == 19 && strstr(log_data, "tested\t19/19\n") &&
                !strstr(log_data, "axis\t") && !strstr(log_data, "L3") &&
                !strstr(log_data, "R3"), "SP log matches the on-screen checklist");
    framebuffer = frame + 1;
    state.rumble_sent = 0;
    render_all(&state);
    state.dirty = DIRTY_ALL;
    render_dirty(&state);
    ok &= check(!frame[0] && !frame[sizeof(frame) / sizeof(frame[0]) - 1],
                "SP framebuffer guards");
    for (u32 y = 425; y < BIRD_DEVICE_FB_HEIGHT; ++y)
        for (u32 x = 0; x < BIRD_DEVICE_FB_WIDTH; ++x)
            if (framebuffer[y * BIRD_DEVICE_FB_WIDTH + x] != COLOR_BACKGROUND) {
                check(0, "no stick gauges on the SP");
                return 1;
            }
    return !ok;
}
#else
int main(void) {
    static u32 guarded_frame[(BIRD_DEVICE_FB_WIDTH * BIRD_DEVICE_FB_HEIGHT) + 2];
    struct tester_state state;
    struct input_event event = {0};
    u32 all_buttons = (1U << BUTTON_COUNT) - 1U;
    int index;
    int ok = 1;

    initialize_state(&state);
    ok &= check(BUTTON_COUNT == 17, "all seventeen digital controls modeled");
    ok &= check(button_index_for_code(BIRD_BUTTON_A) == BUTTON_A &&
                    button_index_for_code(BIRD_BUTTON_B) == BUTTON_B &&
                    button_index_for_code(BIRD_BUTTON_X) == BUTTON_X &&
                    button_index_for_code(BIRD_BUTTON_Y) == BUTTON_Y,
                "physical face-button legends map to H700 raw codes");
    ok &= check(BIRD_BUTTON_X == BTN_NORTH && BIRD_BUTTON_Y == BTN_WEST,
                "printed X north and Y west follow physical RG34XX-SP");
    ok &= check(button_layouts[BUTTON_L1].x < button_layouts[BUTTON_L2].x &&
                    button_layouts[BUTTON_R1].x > button_layouts[BUTTON_R2].x,
                "L1/R1 are outer and L2/R2 are inner");
    ok &= check(button_layouts[BUTTON_DPAD_LEFT].width >= 62 &&
                    button_layouts[BUTTON_DPAD_RIGHT].width >= 62,
                "large LEFT and RIGHT labels have full-width controls");
    ok &= check(button_layouts[BUTTON_L3].x +
                        button_layouts[BUTTON_L3].width <
                    button_layouts[BUTTON_R3].x,
                "L3 and R3 regions remain separated");
    ok &= check(button_index_for_code(BTN_THUMBL) == BUTTON_L3 &&
                    button_index_for_code(BTN_THUMBR) == BUTTON_R3,
                "both stick clicks modeled");

    for (index = 0; index < BUTTON_COUNT; index++) {
        event.type = EV_KEY;
        event.code = button_codes[index];
        event.value = 1;
        ok &= check(handle_event(&state, &event, 100U) == HANDLE_CHANGED,
                    "button press changes visible state");
        if (index == BUTTON_MENU) {
#ifdef TEST_SP
            ok &= check(strings_equal(state.last_event, "KEY M DOWN") &&
                        strings_equal(RUMBLE_HINT, "M RUMBLE"), "SP physical M label");
#else
            ok &= check(strings_equal(state.last_event, "KEY MENU DOWN") &&
                        strings_equal(RUMBLE_HINT, "MENU RUMBLE"), "Menu button label");
#endif
            ok &= check(strings_equal(button_log_names[index], "MENU"), "stable button log name");
        }
        if (index == BUTTON_X)
            ok &= check(strings_equal(state.last_event, "KEY X DOWN"),
                        "live event line names physical button press");
        event.value = 0;
        ok &= check(handle_event(&state, &event, 200U) == HANDLE_CHANGED,
                    "button release changes visible state");
    }
    ok &= check(state.seen_buttons == all_buttons && state.held_buttons == 0U,
                "every digital control retained in seen-ever checklist");

    initialize_state(&state);
    event.type = EV_KEY;
    event.code = BIRD_BUTTON_B;
    event.value = 1;
    (void)handle_event(&state, &event, 500U);
    ok &= check(!exit_hold_complete(&state, 500U + EXIT_HOLD_NS - 1U),
                "B tap cannot exit tester");
    ok &= check(exit_hold_complete(&state, 500U + EXIT_HOLD_NS),
                "one-second physical B hold exits tester");
    event.value = 0;
    (void)handle_event(&state, &event, 600U);
    ok &= check(!exit_hold_complete(&state, 500U + EXIT_HOLD_NS + 1U),
                "B release cancels exit hold");

    initialize_state(&state);
    begin_input_guard(&state, 1000U);
    ok &= check(!state.input_armed &&
                    state.input_accept_after_ns ==
                        1000U + INPUT_ACCEPT_DELAY_NS &&
                    INPUT_ACCEPT_DELAY_NS == 400000000UL,
                "startup guard defers accepted input for exactly 400 ms");
    event.type = EV_KEY;
    event.code = BIRD_BUTTON_A;
    event.value = 1;
    ok &= check(handle_event(&state, &event,
                             state.input_accept_after_ns - 1U) == HANDLE_NONE &&
                    state.seen_buttons == 0U,
                "activation A press is drained without entering test history");
    ok &= check(!arm_input_if_ready(&state,
                                    state.input_accept_after_ns - 1U) &&
                    arm_input_if_ready(&state,
                                       state.input_accept_after_ns) &&
                    state.input_armed,
                "input becomes armed at the exact acceptance deadline");
    ok &= check(handle_event(&state, &event,
                             state.input_accept_after_ns) == HANDLE_CHANGED &&
                    (state.seen_buttons & (1U << BUTTON_A)),
                "a fresh A press after the guard is accepted");

    state.seen_auxiliary = 0x7U;
    state.seen_axis_directions = 0xffU;
    state.rumble_sent = 1;
    event.code = BTN_TL;
    (void)handle_event(&state, &event, 500000000U);
    event.code = BTN_TR;
    (void)handle_event(&state, &event, 600000000U);
    ok &= check(state.reset_deadline_ns == 600000000U + RESET_HOLD_NS &&
                    !reset_hold_complete(&state,
                                         state.reset_deadline_ns - 1U) &&
                    reset_hold_complete(&state, state.reset_deadline_ns),
                "one-second L1 and R1 hold requests a reset");
    begin_input_guard(&state, state.reset_deadline_ns);
    ok &= check(state.seen_buttons == 0U && state.seen_auxiliary == 0U &&
                    state.seen_axis_directions == 0U && !state.rumble_sent &&
                    !state.input_armed,
                "manual reset clears test history and starts a fresh guard");
    state.input_armed = 1;
    event.code = BTN_TL;
    event.value = 1;
    (void)handle_event(&state, &event, 3000000000U);
    event.code = BTN_TR;
    (void)handle_event(&state, &event, 3000000100U);
    event.value = 0;
    (void)handle_event(&state, &event, 3000000200U);
    ok &= check(!state.reset_deadline_ns,
                "releasing either reset shoulder cancels the hold");

    initialize_state(&state);
    for (index = 0; index < 4; index++) {
        event.type = EV_ABS;
        event.code = index == 0 ? ABS_X : index == 1 ? ABS_Y :
                     index == 2 ? ABS_RX : ABS_RY;
        event.value = -32768;
        ok &= check(handle_event(&state, &event, 0U) == HANDLE_CHANGED,
                    "negative stick edge changes state");
        event.value = 32767;
        ok &= check(handle_event(&state, &event, 0U) == HANDLE_CHANGED,
                    "positive stick edge changes state");
    }
    ok &= check(state.seen_axis_directions == 0xffU,
                "all eight analog directions retained in checklist");
    ok &= check(strings_equal(state.last_event, "ABS RY 32767"),
                "live event line reports current analog value");
    ok &= check(state.axis_observed_minimum[0] == -32768 &&
                    state.axis_observed_maximum[0] == 32767,
                "session log retains observed analog extrema");

    event.type = EV_SYN;
    event.code = SYN_DROPPED;
    event.value = 0;
    ok &= check(handle_event(&state, &event, 0U) == HANDLE_NONE &&
                    state.discard_until_report,
                "SYN_DROPPED starts discarding the damaged report");
    event.type = EV_KEY;
    event.code = BIRD_BUTTON_A;
    event.value = 1;
    ok &= check(handle_event(&state, &event, 0U) == HANDLE_NONE,
                "records after SYN_DROPPED discarded");
    event.type = EV_SYN;
    event.code = SYN_REPORT;
    ok &= check(handle_event(&state, &event, 0U) == HANDLE_RESYNC &&
                    !state.discard_until_report,
                "same-batch synchronization boundary requests resync");

    for (index = 0; index < AUXILIARY_COUNT; index++) {
        ok &= check(update_auxiliary(&state, index, 1),
                    "auxiliary press changes visible state");
        ok &= check(update_auxiliary(&state, index, 0),
                    "auxiliary release changes visible state");
    }
    ok &= check(state.seen_auxiliary == 0x7U,
                "volume down, volume up and power retained in checklist");
    ok &= check(strings_equal(state.last_event, "KEY POWER UP"),
                "live event line reports auxiliary press and release");

    state.seen_buttons = all_buttons;
    state.seen_axis_directions = 0xffU;
    state.rumble_sent = 1;
    ok &= check(tested_count(&state) == TEST_TOTAL && TEST_TOTAL == 29,
                "completion covers buttons, auxiliaries, analog and rumble");
    state.held_buttons = all_buttons;
    clear_live_state(&state);
    ok &= check(state.held_buttons == 0U && state.seen_buttons == all_buttons &&
                    state.seen_axis_directions == 0xffU && state.rumble_sent,
                "reconnect clears live state but preserves completed checks");

    fake_contract = 1;
    fake_contract_mismatch = 0;
    ok &= check(h700_input_contract_matches(100),
                "exact generated H700 contract accepted");
    fake_contract_mismatch = 1;
    ok &= check(!h700_input_contract_matches(100),
                "nearby input device contract rejected");
    fake_contract = 0;

    fake_grab = 1;
    ok &= check(set_auxiliary_exclusive(100, 1) && grabbed_value == 1,
                "auxiliary device is exclusive while tester is open");
    ok &= check(set_auxiliary_exclusive(100, 0) && grabbed_value == 0,
                "auxiliary device exclusivity is released on return");
    fake_grab = 0;

    fake_contract = 2;
    ok &= check(auxiliary_contract_matches(100, "gpio-keys-volume",
                                           KEY_VOLUMEDOWN, KEY_VOLUMEUP),
                "exact volume-button device accepted without grabbing");
    fake_contract = 3;
    ok &= check(auxiliary_contract_matches(100, "axp20x-pek", KEY_POWER, 0),
                "exact power-button device accepted without grabbing");
    ok &= check(!auxiliary_contract_matches(100, "gpio-keys-volume",
                                            KEY_VOLUMEDOWN, KEY_VOLUMEUP),
                "auxiliary device name mismatch rejected");
    fake_contract = 0;

    initialize_state(&state);
    fake_rumble = 1;
    state.rumble_enabled = 1;
    ok &= check(upload_rumble(100, &state) && state.effect_id == 7 &&
                    state.rumble_sent && rumble_uploads == 1 &&
                    rumble_plays == 1 &&
                    strings_equal(state.last_event, "FF RUMBLE"),
                "bounded rumble effect uploads and plays once");
    ok &= check(upload_rumble(100, &state) && rumble_uploads == 1 &&
                    rumble_plays == 2,
                "later Menu press replays existing bounded effect");
    erase_rumble(100, &state);
    ok &= check(state.effect_id == -1 && rumble_stops == 1 &&
                    rumble_erases == 1,
                "rumble is stopped and erased on exit/reconnect");
    fake_rumble = 0;

    initialize_state(&state);
    state.connected = 1;
    state.dirty = DIRTY_ALL;
    guarded_frame[0] = 0x12345678U;
    guarded_frame[(BIRD_DEVICE_FB_WIDTH * BIRD_DEVICE_FB_HEIGHT) + 1] =
        0x87654321U;
    framebuffer = &guarded_frame[1];
    render_all(&state);
    ok &= check(guarded_frame[0] == 0x12345678U &&
                    guarded_frame[(BIRD_DEVICE_FB_WIDTH *
                                   BIRD_DEVICE_FB_HEIGHT) + 1] == 0x87654321U,
                "renderer stays inside fixed framebuffer mapping");
    ok &= check(framebuffer[12U * BIRD_DEVICE_FB_WIDTH + 22U] !=
                    COLOR_BACKGROUND,
                "INPUT TEST title begins at top-left");
    state.seen_axis_directions = 1U << 0;
    state.axes[0] = state.axis_minimum[0];
    render_axis_pair(&state, 0);
    ok &= check(framebuffer[411U * BIRD_DEVICE_FB_WIDTH + (270U - 34U)] ==
                    COLOR_ACTIVE &&
                    framebuffer[(411U - 34U) * BIRD_DEVICE_FB_WIDTH + 270U] ==
                    COLOR_UNTESTED,
                "stick history follows tested circular rim quadrants");
    state.axes[0] = 0;
    render_axis_pair(&state, 0);
    ok &= check(framebuffer[411U * BIRD_DEVICE_FB_WIDTH + (270U - 27U)] !=
                    COLOR_ACTIVE,
                "moving stick dot does not leave a linear rectangular trail");
    framebuffer[0] = 0xabcdef01U;
    state.dirty = 0U;
    render_dirty(&state);
    ok &= check(framebuffer[0] == 0xabcdef01U,
                "idle state performs no redraw");

    {
        struct battery_settings settings;
        for (int limit = 50; limit <= 100; limit += 5) {
            settings.limit = (u8)limit;
            for (int level = 0; level <= 100; level++) {
                for (int last = -1; last <= 1; last++) {
                    settings.passthrough = 1;
                    ok &= check(charge_enabled(settings, level, last) == 0,
                                "passthrough enabled charging");
                    settings.passthrough = 0;
                    int expected = limit == 100 ? 1 :
                        (level == limit - 1 ? last : level < limit);
                    ok &= check(charge_enabled(settings, level, last) == expected,
                                "charge hysteresis changed");
                }
            }
        }
        fake_battery = 1;
        memcpy(fake_battery_record, (u8[]){'B', '1', 85U, 1U}, 4U);
        ok &= check(read_battery_settings(&settings) && settings.limit == 85U &&
                        settings.passthrough == 1U,
                    "battery tool did not load saved settings");
        fake_battery = 2;
        ok &= check(read_battery_settings(&settings) && settings.limit == 85U &&
                    settings.passthrough, "native power owner not available");
        edit_battery_settings(&settings, 0, -1);
        edit_battery_settings(&settings, 1, 1);
        ok &= check(save_battery_settings(&settings) &&
                        memcmp(fake_battery_written, (u8[]){'B', '1', 80U, 0U}, 4U) == 0,
                    "battery tool did not save the fixed settings record");
        fake_battery_rename = -EBADF_LINUX;
        ok &= check(!save_battery_settings(&settings), "battery tool accepted failed publication");
        fake_battery_record[2] = 84U;
        ok &= check(!read_battery_settings(&settings), "battery tool accepted a malformed charge limit");
    }

    {
        draw_report_result();
        ok &= check(framebuffer[60U * BIRD_DEVICE_FB_WIDTH + 90U] == 0x00efe2d9U &&
                        framebuffer[140U * BIRD_DEVICE_FB_WIDTH + 90U] == 0x00240a12U,
                    "problem report screen did not draw its title and panel");
        draw_part_result("ARCADE", 0);
        ok &= check(framebuffer[60U * BIRD_DEVICE_FB_WIDTH + 90U] == 0x00efe2d9U &&
                        framebuffer[140U * BIRD_DEVICE_FB_WIDTH + 90U] == 0x00240a12U,
                    "missing part screen did not draw its title and panel");
        draw_part_result("BOOKS", 1);
        ok &= check(!draw_notice("Port", "one\n\ntwo", 0) &&
                        framebuffer[60U * BIRD_DEVICE_FB_WIDTH + 50U] == 0x00efe2d9U,
                    "a short notice needs one page");
        ok &= check(draw_notice("Port", "1\n2\n3\n4\n5\n6\n7\n8\n9\n10\n11\n12\n13\n14", 0) &&
                        !draw_notice("Port", "1\n2\n3\n4\n5\n6\n7\n8\n9\n10\n11\n12\n13\n14", 1),
                    "a long notice has a second page");
        ok &= check(!draw_notice("Port", "1\n2\n3\n4\n5\n6\n7\n8\n9\n10\n11\n12\n13", 0),
                    "a full page asks for no other");
        if (getenv("NOTICE_IMAGE") && getenv("NOTICE_TEXT")) {
            FILE *image = fopen(getenv("NOTICE_IMAGE"), "wb");
            draw_notice("A Tower in the Forest", getenv("NOTICE_TEXT"), 0);
            fwrite((const void *)framebuffer, 4, BIRD_DEVICE_FB_WIDTH * BIRD_DEVICE_FB_HEIGHT, image);
            fclose(image);
        }
    }

    if (!ok) return 1;
    printf("input-tester C tests: PASS\n");
    return 0;
}
#endif
