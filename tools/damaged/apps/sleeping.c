/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * What a sleeping handheld reads from the card: the volume to wake up with
 * (tools/system/bird-gain.c), and the game to come back to after it switched
 * itself off (bird-standby.c), with damaged settings and lists. */
#include "card.h"
#define main gain_main
#include "../../system/bird-gain.c"
#undef main
#undef STANDBY
static bool cut_tail;
static ssize_t read_tail(int fd, void *to, size_t n, off_t at)
{
    return pread(fd, to, cut_tail && n ? n - 1 : n, at);
}
#define pread read_tail
#define main standby_main
#define percentage standby_percentage
#include "../../system/bird-standby.c"
#undef main
#undef pread

#define SETTINGS "/storage/.config/system/configs/system.cfg"
#define RECENT "/storage/bird-data/Bird/state/recent.txt"

static int volume(void *unused)
{
    int level = wake_level();
    return level < 0 ? 110 : level;
}

/* A line that is there whole counts, the last one of its key. */
static void volume_case(void)
{
    static const char good[] = "audio.volume=35\nclouddrive.mounted=0\ndisplay.brightness=80\nsystem.hostname=H700\n"
                               "system.language=en_US\nsystem.suspendmode=off\nwifi.enabled=1\nzz.last=1\n";
    enum damage how = chance(DAMAGES);
    size_t size;
    uint8_t *bytes = damaged(good, sizeof(good) - 1, how, &size);
    card_put(SETTINGS, bytes, size);
    /* The handheld sleeps, and its owner holds the note that says so. */
    card_put_text("/run/bird/standby.state", "x");
    int held = __real_open(card_path("/run/bird/standby.state"), O_RDONLY);
    dup2(held, 0);
    __real_close(held);
    doing("volume: %s", damage_names[how]);
    int level = in_child(volume, NULL);
    bool there = memmem(bytes, size, "\naudio.volume=35\n", 17) || (size > 16 && !memcmp(bytes, good, 16));
    bool other = false;         /* damage can write a line that counts, too */
    for (size_t at = 0; at + 13 <= size; at++)
        other |= !memcmp(bytes + at, "audio.volume=", 13) && (at + 16 > size || memcmp(bytes + at, good, 16));
    if (level >= 0 && there && !other && level != 35)
        bad("wakes with %d, not 35", level);
    if (level > 100 && size)
        bad("stays silent");
    free(bytes);
}

static int recalls(void *unused)
{
    static char line[4600];
    return last_game(line, sizeof(line)) ? strcmp(line, "/storage/roms/GB/Now.gb") ? 2 : 0 : 1;
}

static void game_case(void)
{
    char text[2000] = "";
    int there = 1 + (int)chance(12);
    for (int i = 0; i < there; i++)
        sprintf(text + strlen(text), "/storage/roms/GB/Game %d.gb\n", i);
    enum damage how = chance(DAMAGES);
    size_t size;
    uint8_t *bytes = damaged(text, strlen(text), how, &size);
    bytes = realloc(bytes, size + 100);
    size += (size_t)sprintf((char *)bytes + size, "\n/storage/roms/GB/Now.gb\n");
    card_put(RECENT, bytes, size);
    card_put_text(SESSION, "x");
    card_put_text(OSD, "retroarch\n");
    doing("the running game: %s, %d games", damage_names[how], there);
    int result = in_child(recalls, NULL);
    if (result > 0)
        bad(result == 2 ? "another game would open" : "the game that runs is not found");
    free(bytes);
}

static void lost_tail(void)
{
    static const char old[] = "/storage/roms/GB/Old.gb\n\0\0\r\n";
    card_put_text(SESSION, "x");
    card_put_text(OSD, "retroarch\n");
    doing("a lost last line");
    card_put(RECENT, old, sizeof(old) - 1);
    if (in_child(recalls, NULL) != 1)
        bad("an older game took the place of a lost line");
    card_put_text(RECENT, "/storage/roms/GB/Old.gb\nX");
    cut_tail = true;
    if (in_child(recalls, NULL) != 1)
        bad("a short read offered an older game");
    cut_tail = false;
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { volume_case, game_case, lost_tail };
    kinds[kind_of(3)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
