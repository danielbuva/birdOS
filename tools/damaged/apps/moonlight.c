/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Moonlight's screens (apps/moonlight): the files of paired PCs, damaged or on
 * a card that fails, what a PC says, and the app under any buttons. */
#include "fingers.h"
#include "../../../apps/moonlight/pc.c"
#define main moonlight_main
#define put app_put
#define now app_now
#include "../../../apps/moonlight/app.c"
#undef main

#define HOME "/storage/.config/bird-moonlight"
#define PC_FILE HOME "/pcs/0123-ABCD"
#define ID_FILE HOME "/keys/uniqueid.dat"

static struct pc one;

static void make_pc(int apps, const char *last)
{
    memset(&one, 0, sizeof(one));
    strcpy(one.id, "0123-ABCD"), strcpy(one.name, "Living room"), strcpy(one.address, "10.0.0.7");
    strcpy(one.mac, "00:11:22:33:44:55"), strcpy(one.last, last);
    one.port = PC_PORT, one.apps = apps;
    for (int i = 0; i < apps; i++) {
        one.app[i].id = i + 1;
        sprintf(one.app[i].name, "Game %d with a name that is about as long as they get, really", i);
    }
}

static size_t make_file(char *out, const struct pc *pc)
{
    size_t n = (size_t)sprintf(out, "pc\t%s\t%s\t%d\t%s\nlast\t%s\n", pc->address, pc->mac, pc->port, pc->name, pc->last);
    for (int i = 0; i < pc->apps; i++)
        n += (size_t)sprintf(out + n, "app\t%d\t%s\n", pc->app[i].id, pc->app[i].name);
    return n;
}

static int saving(void *data) { return pc_save(HOME "/pcs", &one) ? 0 : 3; }

/* The file of a PC is the old one or the new one, never a part. */
static void saving_case(void)
{
    static char old[16000], new[16000];
    int apps = (int)chance(MAX_APPS);
    size_t now = 0;
    make_pc(apps, "Old game");
    size_t was = make_file(old, &one);
    card_put(PC_FILE, old, was);
    make_pc(apps, "New game");
    size_t want = make_file(new, &one);
    card.fault = WRITE_FAILS + chance(3);
    card.at = 1 + (int)chance(9);
    card.on = card.fault != POWER_CUT && chance(2);
    doing("saving %d apps, fault %d at call %d%s", apps, card.fault, card.at, card.on ? " and on" : "");
    int result = in_child(saving, NULL);
    card.fault = NO_FAULT;
    char *text = card_get(PC_FILE, &now);
    if (!text || !((now == was && !memcmp(text, old, was)) || (now == want && !memcmp(text, new, want))))
        bad("the file of a PC is a part of one");
    else if (!result && now == want && memcmp(text, new, want))
        bad("said to be saved, and is not");
    free(text);
}

static const uint8_t *heard;
static size_t heard_size;
static int hearing(void *data)
{
    char *text = strndup((const char *)heard, heard_size);
    struct pc pc = { 0 };
    struct second s;
    uint8_t *packet = malloc(heard_size + !heard_size);
    memcpy(packet, heard, heard_size);
    pc_parse_info(text, &pc);
    second_parse(&s, text);
    trouble(text);
    pc_parse_mdns(packet, heard_size);
    pc_parse_line(text, &pc);
    return 0;
}

static void hearing_case(void)
{
    static const char info[] = "<root status_code=\"200\"><hostname>My &amp; PC</hostname><appversion>7.1</appversion><uniqueid>0123-ABCD</uniqueid></root>";
    static const char line[] = "pc\t0123-ABCD\t10.0.0.7\t47989\tLiving room";
    static const char second[] = "video shown=60 dropped=0 host_us=5 receive_us=6 wait_us=7 decode_us=8 display_us=9 total_us=10 worst_us=11";
    static const char mdns[] = "\0\0\x84\0\0\1\0\2\0\0\0\0\11_nvstream\4_tcp\5local\0\0\14\0\1"
                               "\300\14\0\14\0\1\0\0\0\170\0\5\2pc\300\14\300\60\0\41\0\1\0\0\0\170\0\10\0\0\0\0\273\165\300\14";
    static const struct { const char *bytes; size_t size; } said[] = {
        { info, sizeof(info) - 1 }, { line, sizeof(line) - 1 }, { second, sizeof(second) - 1 }, { mdns, sizeof(mdns) - 1 } };
    int which = (int)chance(4);
    enum damage how = chance(DAMAGES);
    heard = damaged(said[which].bytes, said[which].size, how, &heard_size);
    doing("what a PC says %d: %s", which, damage_names[how]);
    in_child(hearing, NULL);
    free((void *)heard);
}

static int streaming(void *data)
{
    presses_left = 60;
    setenv("BIRD_HOME", HOME, 1);
    setenv("BIRD_APP", "/storage/app", 1);
    return moonlight_main();
}

static void app_case(void)
{
    static char text[16000];
    size_t size;
    enum damage how = chance(DAMAGES);
    int which = (int)chance(4);
    make_pc((int)chance(20), "Game 3");
    size_t n = make_file(text, &one);
    struct { const char *path; const void *bytes; size_t size; } files[] = {
        { PC_FILE, text, n }, { HOME "/settings", "2 1 1\n", 6 }, { ID_FILE, "0123456789ABCDEF", 16 } };
    for (int i = 0; i < 3; i++) {
        uint8_t *bytes = damaged(files[i].bytes, files[i].size, i == which || which == 3 ? how : INTACT, &size);
        card_put(files[i].path, bytes, size);
        free(bytes);
    }
    if (chance(2)) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(9);
        card.on = chance(2);
    }
    bool first = !chance(3);    /* the first time on a handheld */
    if (first) {
        __real_unlink(card_path(ID_FILE));
        card.only = card.fault == POWER_CUT ? NULL : "/uniqueid.dat.new";
        card.at = 1 + (int)chance(card.fault == POWER_CUT ? 6 : 3);
    }
    bool unread = how == INTACT || !chance(4);
    if (unread) {
        card_put_text(HOME "/settings", "2 1 1\n");
        card.fault = READ_FAILS + chance(2);
        card.at = 1, card.on = chance(2), card.only = "/settings";
    }
    doing("app: file %d %s, fault %d at call %d", which, damage_names[how], card.fault, card.at);
    in_child(streaming, NULL);
    card.fault = NO_FAULT;
    if (how == INTACT && !first && !card_is(ID_FILE, "0123456789ABCDEF", 16))
        bad("the handheld has another name now");
    size_t length = 0;
    char *id = card_get(ID_FILE, &length);
    if (first && id && (length != 16 || strspn(id, "0123456789ABCDEF") != 16))
        bad("the handheld got half a name: %s", id);
    free(id);
    if (unread && !card_is(HOME "/settings", "2 1 1\n", 6))
        bad("settings that could not be read were written over");
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { saving_case, hearing_case, app_case };
    kinds[kind_of(3)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
