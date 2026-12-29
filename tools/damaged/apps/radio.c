/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Internet radio (apps/radio): damaged lists from the directory, favorites on a
 * card that fails, and the whole app under any buttons with what it keeps. */
#include "fingers.h"
#define main radio_main
#include "../../../apps/radio/app.c"
#undef main

#define FAVORITES "/storage/media/LISTEN/Radio"

static size_t make_stations(char *out, int rows)
{
    size_t n = (size_t)sprintf(out, "changeuuid,stationuuid,name,url,url_resolved,homepage,tags,countrycode,codec,bitrate\n");
    for (int i = 0; i < rows; i++)
        n += (size_t)sprintf(out + n, "x,%08d-ab,\"Radio \"\"%d\"\", Paris\xc3\xa9\",http://a.example/%d,%s,,\"pop,jazz\",FR,MP3,%d\n",
                             i, i, i, i % 3 ? "" : "https://b.example/stream", 64 + i);
    return n;
}

static size_t make_countries(char *out, int rows)
{
    size_t n = (size_t)sprintf(out, "name,iso_3166_1,stationcount\n");
    for (int i = 0; i < rows; i++)
        n += (size_t)sprintf(out + n, "\"%c\xc3\xa4land, %d\",%c%c,%d\n", 'A' + i % 26, i, 'A' + i % 26, 'B' + i % 20, 500 - i);
    return n;
}

static const char *list_text;
static size_t list_size;
static bool of_stations;

static int parsing(void *data)
{
    int n = of_stations ? radio_parse_stations(list_text, list_size, stations, MAX_STATIONS) :
                          radio_parse_choices(RADIO_COUNTRIES, list_text, list_size, choices, MAX_CHOICES);
    for (int i = 0; i < n; i++) {
        char name[80];
        const char *text = of_stations ? stations[i].name : choices[i].name;
        if (!*text || strpbrk(text, "\n\r\t\x7f"))
            return 3;
        if (of_stations && (strncmp(stations[i].url, "http", 4) || strpbrk(stations[i].url, " \n")))
            return 4;
        radio_file_name(text, name, sizeof(name));
    }
    return n > 0 ? 0 : 2;
}

static void list_case(void)
{
    static char text[60000];
    of_stations = chance(2);
    size_t n = of_stations ? make_stations(text, 1 + (int)chance(300)) : make_countries(text, 1 + (int)chance(300));
    enum damage how = chance(DAMAGES);
    list_text = (char *)damaged(text, n, how, &list_size);
    /* Its own room, to the byte. */
    list_text = realloc((void *)list_text, list_size + !list_size);
    doing("%s: %s", of_stations ? "stations" : "countries", damage_names[how]);
    int result = in_child(parsing, NULL);
    if (result > 2)
        bad("a name or an address that must not get through (%d)", result);
    if (how == INTACT && result)
        bad("a good list is empty");
    free((void *)list_text);
}

static struct station liked = { "0001", "Night Radio", "http://night.example/live", "FR", "", "MP3", 128 };
static bool keep_it;

static int liking(void *data) { return radio_favorite(FAVORITES, &liked, keep_it) ? 0 : 3; }

static void favorite_case(void)
{
    static const char good[] = "#EXTM3U\n#BIRDRADIO:0001\n#EXTINF:-1,Night Radio\nhttp://night.example/live\n";
    static const char other[] = "#EXTM3U\n#EXTINF:-1,Night Radio\nhttp://another.example/live\n";
    size_t size;
    enum damage how = chance(DAMAGES);
    bool same = chance(2);
    uint8_t *bytes = damaged(same ? good : other, strlen(same ? good : other), how, &size);
    keep_it = chance(3);
    card_put(FAVORITES "/Night Radio.m3u", bytes, size);
    if (chance(2)) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(4);
        card.on = card.fault != POWER_CUT && chance(2);
    }
    doing("favorite: %s %s, fault %d at call %d", same ? "this one" : "another", damage_names[how], card.fault, card.at);
    in_child(liking, NULL);
    card.fault = NO_FAULT;
    if (!same && !card_is(FAVORITES "/Night Radio.m3u", bytes, size))
        bad("another favorite was changed");
    if (same && keep_it && how == INTACT && !card_is(FAVORITES "/Night Radio.m3u", bytes, size))
        bad("the favorite was changed");
    free(bytes);
}

static int listening(void *data)
{
    char *args[] = { "radio", data, NULL };
    presses_left = 60;
    return radio_main(data ? 2 : 1, args);
}

static void app_case(void)
{
    static char lists[2][60000];
    static const char last[] = "#EXTM3U\n#BIRDRADIO:0002\n#EXTINF:-1,Old Radio\nhttp://old.example/live\n";
    struct { const char *path; const void *bytes; size_t size; } files[] = {
        { "/storage/.config/bird-radio/cache/countries-.csv", lists[0], make_countries(lists[0], 40) },
        { "/storage/.config/bird-radio/cache/country-AB.csv", lists[1], make_stations(lists[1], 40) },
        { "/storage/.config/bird-radio/cache/styles-.csv", lists[0], strlen(lists[0]) },
        { "/storage/.config/bird-radio/last.m3u", last, sizeof(last) - 1 },
        { "/storage/.config/bird-radio/servers", "de2.api.radio-browser.info\nnl1.api.radio-browser.info\n", 54 },
        { "/storage/.config/bird-radio/country", "AB", 2 },
        { FAVORITES "/One.m3u", last, sizeof(last) - 1 },
        { "/run/bird/music.now", "playing\nOld Radio\n50\n\nhttp://old.example/live\n", 45 },
    };
    int count = sizeof(files) / sizeof(*files), which = (int)chance((uint32_t)count + 1);
    enum damage how = chance(DAMAGES);
    size_t size;
    setenv("BIRD_HOME", "/storage/.config/bird-radio", 1);
    setenv("BIRD_MEDIA", "/storage/media", 1);
    for (int i = 0; i < count; i++) {
        uint8_t *bytes = damaged(files[i].bytes, files[i].size, i == which || which == count ? how : INTACT, &size);
        card_put(files[i].path, bytes, size);
        free(bytes);
    }
    if (chance(2)) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(20);
        card.on = chance(2);
    }
    doing("app: file %d %s, fault %d at call %d", which, damage_names[how], card.fault, card.at);
    in_child(listening, chance(3) ? NULL : strdup(FAVORITES "/One.m3u"));
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { list_case, favorite_case, app_case };
    kinds[kind_of(3)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
