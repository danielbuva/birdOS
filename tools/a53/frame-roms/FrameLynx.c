/* SPDX-License-Identifier: GPL-2.0-or-later
 * Original birdOS Lynx controller/graphics diagnostic; no external assets.
 * Verified with the Debian cc65 2.19-2 amd64 package.
 * Build: cl65 -t lynx -O -o diagnostic.lnx main.c
 */
#include <lynx.h>
#include <tgi.h>
#include <joystick.h>

/* Lynx's TGI driver reads 32 bytes, not 16! G high nibble byte per
 * entry followed by packed blue/red byte per entry. Use its own default
 * palette via tgi_getdefpalette() to avoid any format assumptions. */
#define BIRD_AUDIO (*(volatile struct _mikey_audio *)0xFD20)
#define BIRD_STEREO (*(volatile unsigned char *)0xFD50)

int main(void)
{
    unsigned char buttons, previous = 0, phase = 0;
    unsigned char x = 75, y = 45;
    tgi_install(tgi_static_stddrv);
    if (tgi_geterror() != TGI_ERR_OK) return 1;
    tgi_init();
    if (tgi_geterror() != TGI_ERR_OK) return 2;
    tgi_setpalette(tgi_getdefpalette());
    tgi_setframerate(60);
    tgi_setcollisiondetection(0);
    if (joy_install(joy_static_stddrv) != JOY_ERR_OK) return 3;
#ifndef FRAME_LYNX_SILENT
    /* Ordinary channel A square tone. Handy's selected Mikie implementation
     * maps feedback bit0 to LFSR tap0 and inverts the next bit, so the low
     * bit toggles on each timer event. Count/reload, no integrate, 16us
     * prescale (cc65's _mikey.h maps these standard audio registers). */
    BIRD_AUDIO.control = 0;
    BIRD_AUDIO.feedback = 1;
    BIRD_AUDIO.shiftlo = 0;
    BIRD_AUDIO.other = 0;
    BIRD_AUDIO.dac = 0;
    BIRD_AUDIO.reload = 119;
    BIRD_AUDIO.count = 119;
    BIRD_AUDIO.volume = 16;
    BIRD_STEREO = 0;
    BIRD_AUDIO.control = 0x1c;
#endif
    for (;;) {
        while (tgi_busy()) { }
        buttons = joy_read(JOY_1);
#ifndef FRAME_LYNX_SILENT
        if ((buttons & JOY_BTN_A_MASK) != (previous & JOY_BTN_A_MASK))
            BIRD_AUDIO.reload = JOY_BTN_A(buttons) ? 59 : 119;
#endif
        if (JOY_LEFT(buttons) && x > 3) --x;
        if (JOY_RIGHT(buttons) && x < 149) ++x;
        if (JOY_UP(buttons) && y > 3) --y;
        if (JOY_DOWN(buttons) && y < 91) ++y;
        tgi_clear();
        tgi_setcolor(2);
        tgi_bar(0, 0, 159, 2);
        tgi_bar(0, 99, 159, 101);
        tgi_setcolor(JOY_BTN_A(buttons) ? 7 : 15);
        tgi_bar(x, y, x + 6, y + 6);
        if (JOY_BTN_B(buttons) && !JOY_BTN_B(previous)) phase = 0;
        tgi_setcolor(4);
        tgi_bar(4 + (phase & 63), 95, 8 + (phase & 63), 97);
        ++phase;
        previous = buttons;
        tgi_updatedisplay();
    }
}
