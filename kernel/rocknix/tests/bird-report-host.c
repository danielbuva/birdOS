/* Host test for bird-report.h: each kind of private text is removed, and
 * ordinary kernel and menu lines pass unchanged. */
#include <stdio.h>
#include <string.h>

#include "../../../tools/system/bird-report.h"

static const struct { const char *in, *out; } cases[] = {
    /* Games, media and saves: folder kept, name gone, extension kept. */
    {"bird launch path=/storage/roms/gba/Pokemon Emerald (USA).gba core=mgba",
     "bird launch path=/storage/roms/gba/<private>.gba core=mgba"},
    {"open '/storage/bird-data/ROMS/psx/Final Fantasy VII (Disc 1).chd' failed",
     "open '/storage/bird-data/ROMS/psx/<private>.chd' failed"},
    {"/storage/bird-data/MEDIA/LISTEN/Dani Mix/01 Song.flac",
     "/storage/bird-data/MEDIA/<private>.flac"},
    /* Names have spaces, so only a quote, a tab or " key=" ends a path. */
    {"save /storage/bird-data/Saves/mgba/gba/Zelda.srm ok",
     "save /storage/bird-data/Saves/<private>"},
    {"save\t/storage/bird-data/States/mgba/Zelda.state1\tok",
     "save\t/storage/bird-data/States/<private>.state1\tok"},
    {"state=ROMS/snes/Chrono Trigger.sfc", "state=ROMS/snes/<private>.sfc"},
    {"/storage/roms/ports/My Port Folder/run.sh", "/storage/roms/ports/<private>.sh"},
    {"/storage/roms/A Long Personal Folder Name/x", "/storage/roms/<private>"},
    {"/storage/.config/retroarch/remappings/mGBA/Metroid.rmp",
     "/storage/.config/retroarch/remappings/<private>.rmp"},
    {"/home/dani/notes.txt", "/home/<private>.txt"},
    /* Quotes are part of names. Only the one that opened a path ends it. */
    {"open /storage/roms/gb/Link's Awakening DX.gbc failed", "open /storage/roms/gb/<private>"},
    {"open \"/storage/roms/gb/Link's Awakening.gbc\" failed",
     "open \"/storage/roms/gb/<private>.gbc\" failed"},
    {"open '/storage/roms/gb/Link's Awakening.gbc' failed",
     "open '/storage/roms/gb/<private>.gbc' failed"},
    {"/storage/roms/psp/'Splosion Man.iso", "/storage/roms/psp/<private>.iso"},
    {"/storage/roms/'Splosion/x.iso", "/storage/roms/<private>.iso"},
    {"bird import saves: /run/bird/save-import/0/MUOS/save/file/mGBA/My Game.srm changed",
     "bird import saves: /run/bird/save-import/<private>"},
    /* Paths that are not the user's stay. */
    {"/storage/bird-data/Bird/state/favorites.txt", "/storage/bird-data/Bird/state/favorites.txt"},
    {"mmc0: card read/write error -110", "mmc0: card read/write error -110"},
    {"exe=/usr/bin/retroarch", "exe=/usr/bin/retroarch"},
    /* Networks, secrets and identities. */
    {"wlan0: Connected to SSID \"Dani Home 5G\" rssi -40",
     "wlan0: Connected to SSID \"<private>"},
    {"wifi.ssid=Dani Home", "wifi.ssid=<private>"},
    {"wifi.key=hunter2", "wifi.key=<private>"},
    {"iwd: psk: abcdef", "iwd: psk: <private>"},
    {"usb 1-1: SerialNumber: 0123ABCD", "usb 1-1: SerialNumber: <private>"},
    {"Kernel command line: root=PARTUUID=1a2b3c4d-02 bird_release=v0.1 androidboot.serialno=XYZ quiet",
     "Kernel command line: root=PARTUUID=<private> bird_release=v0.1 androidboot.serialno=<private> quiet"},
    {"system.hostname=danis-handheld", "system.hostname=<private>"},
    {"global.retroachievements.username=dani", "global.retroachievements.username=<private>"},
    {"serial8250: ttyS0 at MMIO 0x5000000", "serial8250: ttyS0 at MMIO 0x5000000"},
    /* Addresses. */
    {"wlan0: authenticate with 3c:84:6a:12:34:56", "wlan0: authenticate with XX:XX:XX:XX:XX:XX"},
    {"hid-generic 0005:2DC8:6012.0003: input,hidraw2: BLUETOOTH HID v1.00 Gamepad [8BitDo] on E4:17:D8:AA:BB:CC",
     "hid-generic 0005:2DC8:6012.0003: input,hidraw2: BLUETOOTH HID v1.00 Gamepad [<private>] on XX:XX:XX:XX:XX:XX"},
    {"/org/bluez/hci0/dev_E4_17_D8_AA_BB_CC connected",
     "/org/bluez/hci0/dev_XX:XX:XX:XX:XX:XX connected"},
    /* Bluetooth names. Built-in and USB inputs keep theirs. */
    {"[    9.1] input: Dani's AirPods (AVRCP) as /devices/virtual/input/input7",
     "[    9.1] input: <private> as /devices/virtual/input/input7"},
    {"input: Dani pad as /devices/platform/soc/5000400.serial/bluetooth/hci0/hci0:11/input/input8",
     "input: <private> as /devices/platform/soc/5000400.serial/bluetooth/hci0/hci0:11/input/input8"},
    {"input: H700 Gamepad as /devices/platform/h700-gamepad/input/input1",
     "input: H700 Gamepad as /devices/platform/h700-gamepad/input/input1"},
    {"pairing Dani's Headphones", "pairing <private>"},
    {"pairing failed: org.bluez.Error.AuthenticationFailed",
     "pairing failed: org.bluez.Error.AuthenticationFailed"},
    {"EXT4-fs (mmcblk0p2): mounted filesystem 0123abcd-0000-4000-8000-000000000001 r/w",
     "EXT4-fs (mmcblk0p2): mounted filesystem <private> r/w"},
    {"got 192.168.1.23 from 192.168.1.1", "got <ip> from <ip>"},
    {"addr fe80::1c2:3ff:fe4d:5e6f/64", "addr <ip>/64"},
    /* Ordinary lines. */
    {"[   12.345678] sun50i-h616-pinctrl 300b000.pinctrl: initialized",
     "[   12.345678] sun50i-h616-pinctrl 300b000.pinctrl: initialized"},
    {"bird content result=0 class=normal uptime=123.45", "bird content result=0 class=normal uptime=123.45"},
    {"Linux version 7.0.11 (gcc 14.2.0) #1 SMP 12:34:56", "Linux version 7.0.11 (gcc 14.2.0) #1 SMP 12:34:56"},
    {"boot 0123abcd-0000-4000-8000-000000000001", "boot 0123abcd-0000-4000-8000-000000000001"},
    {"", ""},
};

int main(void)
{
    static char out[BIRD_REPORT_OUT];
    int failed = 0;
    for (size_t i = 0; i < sizeof cases / sizeof *cases; i++) {
        bird_redact(cases[i].in, out, sizeof out);
        if (strcmp(out, cases[i].out)) {
            printf("not ok - %s\n  got  %s\n  want %s\n", cases[i].in, out, cases[i].out);
            failed = 1;
        }
    }
    /* A line too long to judge as a whole is left out, never split. */
    static char long_line[BIRD_REPORT_LINE + 40];
    memset(long_line, 'a', sizeof long_line - 1);
    memcpy(long_line + BIRD_REPORT_LINE - 4, "/roms/gba/Secret Name.gba", 25);
    bird_redact(long_line, out, sizeof out);
    if (strcmp(out, "<long line left out>")) {
        printf("not ok - long line\n");
        failed = 1;
    }
    /* A small buffer truncates and stays terminated. */
    char tiny[8];
    bird_redact("wlan0: authenticate with 3c:84:6a:12:34:56", tiny, sizeof tiny);
    if (strlen(tiny) != 7) {
        printf("not ok - tiny buffer\n");
        failed = 1;
    }
    char plain[16];
    bird_plain(plain, sizeof plain, "SD\n128\x1b[");
    if (strcmp(plain, "SD?128??")) {
        printf("not ok - plain %s\n", plain);
        failed = 1;
    }
    if (!failed)
        printf("ok - %zu redaction cases\n", sizeof cases / sizeof *cases + 3);
    return failed;
}
