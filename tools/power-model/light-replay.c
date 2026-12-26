/* The real menu (launcher/bird-launcher.c), its whole loop, left alone and touched at random times. Prints
 * each run as a Blood test that asks light.blood for the same. The pretend console with a clock that only
 * moves while the menu waits is the menu's own test, menu-dim-host.c. Built and run by light-replay.py. */
/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "dim-host.inc"

static struct step script[2];
static int left_steps, stored;

static int one_of(int n) { return rand() / 7 % n; }
static const char *bool_of(int value) { return value ? "true" : "false"; }

static void uevent_light(void) {
    power_bytes = sizeof("change@/x\0SUBSYSTEM=backlight");
    memcpy(power, "change@/x\0SUBSYSTEM=backlight", power_bytes);
}
static void stand(void) {
    printf("    s = until(s, %lu)\n    assert s.level == %d && s.record == %d && s.over == .%s && s.asked is .None\n",
           (unsigned long)clock_ms, brightness, atoi(record),
           !saver ? "Nothing" : saver == SAVER_PICTURE ? "Screensaver" : "Panel");
}
static void something(void) {
    char what[32];
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888; /* only this screen has a screensaver and a panel */
    storage_ready = 1;
    stand();
    if (!left_steps--) { puts("}"); fflush(stdout); _exit(0); }
    switch (asleep ? 4 + one_of(3) : one_of(7)) {
    case 0:
        if (!saver && !menu_dim_level && !record[0]) {
            strcpy(what, "OpenPanel");
            event(EV_KEY, BTN_MODE, 1);
            event(EV_KEY, BTN_MODE, 0);
            event(0, 0, 0);
            break;
        } /* fall through */
    case 1:
        strcpy(what, "Press");
        event(EV_KEY, one_of(2) ? BTN_DPAD_DOWN : BTN_DPAD_UP, 1);
        event(0, 0, 0);
        break;
    case 2:
        brightness = 30 + one_of(3) * 100;
        record[0] = 0;
        snprintf(what, sizeof(what), "Volume(%d)", brightness);
        uevent_light();
        break;
    case 3: case 4:
        if (asleep) {
            strcpy(what, "Wake");
            asleep = 0;
            brightness = stored;
            record[0] = 0;
            uevent_light();
        } else {
            strcpy(what, "Sleep");
            asleep = 1;
            stored = record[0] ? atoi(record) : brightness;
        }
        break;
    default:
        strcpy(what, usb[0] == '0' ? "Plug" : "Unplug");
        usb[0] ^= 1;
    }
    printf("    s = touch(s, .%s, %lu)\n", what, (unsigned long)clock_ms);
    script[0].at = clock_ms + (one_of(3) ? 1000U + (u32)one_of(100000) : 60000U + (u32)one_of(1500000));
    steps = script;
}

int main(int argc, char **argv) {
    static const char *const waits[] = {"0", "5", "10", "30", "10"};
    if (argc != 3) return 2;
    puts("// SPDX-License-Identifier: GPL-2.0-or-later\nnamespace pw\n");
    for (int run = 0; run < atoi(argv[1]); run++) {
        int status;
        fflush(stdout);
        pid_t pid = fork();
        if (!pid) {
            srand((unsigned)(atoi(argv[2]) * 100003 + run));
            strcpy(auto_sleep, waits[one_of(5)]);
            strcpy(setting, one_of(4) ? "" : "D10");
            brightness = one_of(5) ? 250 : 25;
            saver_on = one_of(2);
            left_steps = 12;
            script[0] = (struct step){ 6000 + (u64)one_of(58000), something };
            script[1] = (struct step){ (u64)-1, something };
            steps = script;
            fb_var = (struct fb_var_screeninfo){ .xres = RG34XX_FB_WIDTH, .yres = RG34XX_FB_HEIGHT,
                .xres_virtual = RG34XX_FB_WIDTH, .yres_virtual = RG34XX_FB_HEIGHT, .bits_per_pixel = 32,
                .red = { 16, 8, 0 }, .green = { 8, 8, 0 }, .blue = { 0, 8, 0 } };
            fb_fix = (struct fb_fix_screeninfo){ .smem_len = sizeof(pixels), .type = FB_TYPE_PACKED_PIXELS,
                .visual = FB_VISUAL_TRUECOLOR, .line_length = RG34XX_FB_WIDTH * 4 };
            printf("test \"run %d\" {\n    let s = fresh(.{ level: %d, dim_on: %s, sleep_minutes: %s, saver_on: %s }, %lu)\n", run,
                   brightness, bool_of(!setting[0]), auto_sleep, bool_of(saver_on), (unsigned long)clock_ms);
            if (application() != ACTION_SLEEP) _exit(1);
            printf("    s = until(s, %lu)\n    assert s.asked == .Some(%lu)\n}\n", (unsigned long)clock_ms + 1,
                   (unsigned long)clock_ms);
            fflush(stdout);
            _exit(0);
        }
        if (waitpid(pid, &status, 0) != pid || status) return 1;
    }
    return 0;
}
