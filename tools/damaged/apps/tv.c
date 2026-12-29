/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * TV over damaged channel lists, links, favorites and guides (apps/tv), with a
 * card that fails while a list is open, and its screens under any buttons. */
#include "fingers.h"
#define main tv_main
#include "../../../apps/tv/app.c"
#undef main

#define FOLDER "/storage/media/WATCH/TV"
#define HOME "/storage/.config/bird-apps/tv"

static const char links[] = "https://one.example/list.m3u?user=a&key=b\nhttp://two.example/x\nhttps://three.example/"
                            "a/long/one/get.php?username=somebody&password=secret&type=m3u_plus\nhttp://four.example/4\n";
static const char *const each_link[] = { "https://one.example/list.m3u?user=a&key=b", "http://two.example/x",
    "https://three.example/a/long/one/get.php?username=somebody&password=secret&type=m3u_plus", "http://four.example/4" };

static size_t make_list(char *out, int count)
{
    size_t n = (size_t)sprintf(out, "#EXTM3U url-tvg=\"https://guide.example/x.xml.gz\"\n");
    for (int i = 0; i < count; i++)
        n += (size_t)sprintf(out + n, "#EXTINF:-1 tvg-id=\"ch%d.de\" group-title=\"Group %d\",Channel \xc3\xa4 %d\n"
                             "%shttp://tv.example/%d.m3u8%s\n", i, i % 7, i,
                             i % 5 ? "" : "#EXTVLCOPT:http-user-agent=Some agent/1\n", i, i % 6 ? "" : "|User-Agent=x&Referer=y");
    return n;
}

static size_t make_guide(char *out, int count)
{
    size_t n = 0;
    for (int i = 0; i < count; i++)
        n += (size_t)sprintf(out + n, "ch%d.de\t%lld\t%lld\tProgram %d\n", i / 3, (long long)time(NULL) - 3000 + i % 3 * 3600,
                             (long long)time(NULL) + 600 + i % 3 * 3600, i);
    return n;
}

static void folders(void)
{
    card_put_folder(FOLDER);
    card_put_folder(HOME);
    card_put_folder("/run/bird");
    setenv("BIRD_HOME", HOME, 1);
}

/* ---- One file, read and looked at whole ---- */

static int read_all(void *path)
{
    static char text[1000], url[TV_URL];
    const char *on, *next;
    struct tv_list l;
    if (tv_is_list(path)) {}
    if (tv_link_read(path, url, sizeof(url)) && !tv_web(url))
        return 5;
    if (!tv_list_open(&l, path))
        return 4;
    struct tv_guide *g = tv_guide_open("/storage/guide");
    for (int i = 0; i < l.channels; i++) {
        const struct tv_channel *c = &l.channel[i];
        printf("%s\n", tv_copy(&l, c->name, text, sizeof(text)));
        tv_url(&l, c, url, sizeof(url));
        tv_match(&l, c, "nel");
        tv_guide_at(g, tv_copy(&l, c->id, text, sizeof(text)), time(NULL), &on, &next);
        printf("%s shows %s\n", text, on);
        if (c->group)
            tv_copy(&l, l.group[c->group].name, text, sizeof(text));
    }
    tv_guide_close(g);
    struct tv_ids *ids = tv_ids(&l);
    int in = open("/storage/guide.xml", O_RDONLY);
    FILE *out = fopen("/dev/null", "w");
    tv_guide_filter(in, ids, time(NULL), out);
    if (l.channels)
        tv_favorite(FOLDER, &l, &l.channel[0], true);
    tv_list_close(&l);
    return 0;
}

static void half(const char *path) { (void)! truncate(path, 5000); }

static void read_case(void)
{
    static char list_text[300000], guide_text[100000], xml[60000];
    int count = 1 + (int)chance(chance(5) ? 40 : 900), status;
    size_t n = make_list(list_text, count), size, small;
    enum damage how = chance(DAMAGES);
    uint8_t *bytes = damaged(list_text, n, how, &size);
    card_put("/storage/list.m3u", bytes, size);
    n = make_guide(guide_text, 3 * (count < 200 ? count : 200));
    enum damage guide_how = chance(DAMAGES);
    uint8_t *other = damaged(guide_text, n, guide_how, &small);
    card_put("/storage/guide", other, small);
    size_t small_guide = small;
    char *guide_now = card_get("/storage/guide", NULL);
    free(other);
    n = (size_t)sprintf(xml, "<?xml version=\"1.0\"?><tv>");
    for (int i = 0; i < 100; i++)
        n += (size_t)sprintf(xml + n, "<programme start=\"20261222%02d0000 +0100\" stop=\"20261222%02d0000 +0100\" channel=\"ch%d.de\">"
                             "<title lang=\"de\">A &amp; B %d</title></programme>\n", i % 24, (i + 1) % 24, i, i);
    other = damaged(xml, n, chance(DAMAGES), &small);
    card_put("/storage/guide.xml", other, small);
    free(other);
    doing("list: %s, %d channels", damage_names[how], count);
    folders();
    if (!chance(6) && size > 9000) {
        /* A sector that can't be read is the same signal as a file cut under us. */
        card.shrink = half;
        doing("list: cut while it is opened");
    } else
        card.shrink = NULL;
    child_says = "/tmp/said";
    status = in_child(read_all, "/storage/list.m3u");
    child_says = NULL;
    if (status > 0 && status != 4)
        bad("exit %d", status);
    char *said = card_get("/tmp/said", NULL), want[200];
    for (int i = 0; !card.shrink && status == 0 && how != LONG_LINE && i < count; i++) {
        size_t length = (size_t)sprintf(want, "\n#EXTINF:-1 tvg-id=\"ch%d.de\" group-title=\"Group %d\",Channel \xc3\xa4 %d\n"
                                        "%shttp://tv.example/%d.m3u8%s\n", i, i % 7, i,
                                        i % 5 ? "" : "#EXTVLCOPT:http-user-agent=Some agent/1\n", i,
                                        i % 6 ? "" : "|User-Agent=x&Referer=y");
        if (!memmem(bytes, size, want, length))
            continue;
        sprintf(want, "Channel \xc3\xa4 %d\n", i);
        if (!strstr(said, want))
            bad("channel %d is not in the list", i);
        /* Its first program is on now. */
        char *from = guide_text, *to, line[400];
        for (int k = 0; from && k < 3 * i; k++)
            from = strchr(from, '\n'), from = from && from[1] ? from + 1 : NULL;
        if (!from || guide_how == TWICE)
            continue;
        to = strchr(strchr(strchr(from, '\n') + 1, '\n') + 1, '\n') + 1;
        length = (size_t)snprintf(line, sizeof(line), "\n%.*s", (int)(to - from), from);
        sprintf(want, "ch%d.de shows Program %d\n", i, 3 * i);
        if (guide_now && memmem(guide_now, small_guide, line, length) && !strstr(said, want))
            bad("the program of channel %d is not in the guide", i);
    }
    card.shrink = NULL;
    free(guide_now);
    free(said);
    free(bytes);
}

/* ---- One link removed ---- */

static int remove_one(void *url)
{
    snprintf(home, sizeof(home), "%s", HOME);
    snprintf(files, sizeof(files), "%s", HOME);
    snprintf(folder, sizeof(folder), "%s", FOLDER);
    read_sources();
    remove_link(url);
    return 0;
}

static void links_case(void)
{
    enum damage how = chance(2) ? chance(DAMAGES) : INTACT;
    int gone = (int)chance(4);
    size_t size, now = 0, n = sizeof(links) - 1;
    char many[20000];
    memcpy(many, links, sizeof(links));
    for (int i = chance(2) ? 0 : 150; i--;)
        n += (size_t)sprintf(many + n, "https://more.example/a/list/number/%d.m3u\n", i);
    uint8_t *bytes = damaged(many, n, how, &size);
    folders();
    card_put(HOME "/links", bytes, size);
    if (how == INTACT) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(8);
        card.on = card.fault != POWER_CUT && chance(2);
        card.only = card.fault < WRITE_FAILS ? "/links" : NULL;
    }
    doing("links: %s, fault %d at call %d%s", damage_names[how], card.fault, card.at, card.on ? " and on" : "");
    in_child(remove_one, (void *)each_link[gone]);
    card.fault = NO_FAULT;
    char *after = card_get(HOME "/links", &now), line[200];
    for (int i = 0; i < 4; i++) {
        size_t length = (size_t)sprintf(line, "%s\n", each_link[i]);
        const uint8_t *at = memmem(bytes, size, line, length);
        if (i != gone && at && (at == bytes || at[-1] == '\n') && (!after || !memmem(after, now, line, length)))
            bad("link %d is gone as well", i);
    }
    if (memchr(bytes, 0, size) && !card_is(HOME "/links", bytes, size) && !card_is(HOME "/links.damaged", bytes, size))
        bad("no copy of the damaged links");
    free(after);
    free(bytes);
}

/* ---- The screens ---- */

static int screens(void *data)
{
    static char *args[] = { "tv", NULL };
    presses_left = 150;
    return tv_main(1, args);
}

static void screens_case(void)
{
    static const struct { const char *path, *text; } small[] = {
        { HOME "/links", links }, { HOME "/quality", "best\n" }, { HOME "/source", "https://one.example/list.m3u?user=a&key=b\n" },
        { HOME "/last", "Channel\nhttp://tv.example/1.m3u8\n" }, { FOLDER "/link.txt", "https://five.example/5\n" },
        { FOLDER "/A.url", "[InternetShortcut]\nURL=https://six.example/6\n" },
        { FOLDER "/One.m3u", "#EXTM3U\n#EXTINF:-1 tvg-id=\"x\",One\nhttp://tv.example/one\n" },
        { FOLDER "/Two.m3u", "#EXTM3U\n#EXTINF:-1,Two\n#EXTVLCOPT:http-referrer=x\nhttp://tv.example/two\n" } };
    static char text[60000];
    size_t size;
    folders();
    for (size_t i = 0; i < sizeof(small) / sizeof(*small); i++)
        if (chance(8)) {
            uint8_t *bytes = damaged(small[i].text, strlen(small[i].text), chance(2) ? INTACT : chance(DAMAGES), &size);
            card_put(small[i].path, bytes, size);
            free(bytes);
        }
    for (int i = 0; i < 2; i++) {
        size_t n = make_list(text, 1 + (int)chance(200));
        uint8_t *bytes = damaged(text, n, chance(DAMAGES), &size);
        card_put(i ? FOLDER "/Many.m3u" : FOLDER "/More.m3u8", bytes, size);
        free(bytes);
    }
    if (!chance(3)) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(60);
        card.on = chance(2);
    }
    doing("screens, fault %d at call %d", card.fault, card.at);
    in_child(screens, NULL);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { read_case, links_case, screens_case };
    kinds[kind_of(3)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
