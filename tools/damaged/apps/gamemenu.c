/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The menu inside a game (apps/game-menu): the cards of earlier games with the
 * scraper's pictures damaged, the small files it reads, and what the host makes
 * of a menu's answers. */
#include "fingers.h"
#define MENU_HOST
#define MENU_NO_GUIDE
#include "../../../apps/game-menu/game-menu.h"
#define main menu_main
#define card one_card
#include "../../../apps/game-menu/game-menu.c"
#undef main
#undef card

#define ART "/storage/bird-data/Bird/app-files/scraper/SNES"

static struct { struct art_head head; struct art_entry entry[40]; } table;
static uint8_t blocks[400000];

static void make_art(void)
{
    char path[100];
    memset(&table, 0, sizeof(table));
    table.head.magic = ART_MAGIC, table.head.serial = 1 + chance(5), table.head.count = 40;
    for (int i = 0; i < 40; i++) {
        struct art_entry *e = &table.entry[i];
        sprintf(path, "/storage/roms/SNES/Game %d.sfc", i % 8);
        e->game = art_hash(path);
        e->width = (art_u16)(1 + chance(ART_WIDTH)), e->height = (art_u16)(1 + chance(ART_HEIGHT));
        e->at = chance(400);
        if (!chance(4)) {       /* a whole table with numbers that mean nothing */
            static const art_u32 wide[] = { 0, 1, 2, 65535, 289, 273, 0xffffffff, 0x80000000 };
            *(chance(2) ? &e->width : &e->height) = (art_u16)wide[chance(8)];
            e->at = wide[chance(8)];
        }
    }
    for (int i = 1; i < 40; i++)
        for (int k = i; k && table.entry[k].game < table.entry[k - 1].game; k--) {
            struct art_entry other = table.entry[k];
            table.entry[k] = table.entry[k - 1], table.entry[k - 1] = other;
        }
    table.head.sum = art_sum(&table.head);
}

static int cards(void *data)
{
    static char names[8][40], paths[8][60];
    presses_left = 30;
    kit_open(0);
    music_read();
    told_twice();
    battery(names[0], sizeof(names[0]));
    strcpy(game, "/storage/roms/SNES/Game 1 (USA).sfc");
    name_game();
    other_count = 8;
    for (int i = 0; i < 8; i++) {
        sprintf(names[i], "GAME %d\xc3\xa9", i), sprintf(paths[i], "/storage/roms/SNES/Game %d.sfc", i);
        others[i] = (struct other){ .kind = i ? CARD_PAST : CARD_MUSIC, .name = names[i], .path = paths[i] };
    }
    away = others[7];
    for (other_at = 0; other_at < 8; other_at++)
        draw_switcher((float)other_at + (float)chance(100) / 100 - .5f, (float)chance(100) / 100, (float)chance(150) / 100);
    return 0;
}

static void cards_case(void)
{
    enum damage how = chance(DAMAGES);
    size_t size;
    for (int i = 0; i < 2; i++) {
        make_art();
        uint8_t *bytes = damaged(&table, sizeof(table), chance(2) ? how : INTACT, &size);
        if (chance(2) && size >= sizeof(table)) {       /* and the sum is right all the same */
            struct art_head *head = (void *)bytes;
            head->magic = ART_MAGIC;
            if (head->count <= (size - sizeof(*head)) / sizeof(struct art_entry))
                head->sum = art_sum(head);
        }
        card_put(i ? ART ".b" : ART ".a", bytes, size);
        free(bytes);
    }
    for (size_t i = 0; i < sizeof(blocks); i += 97)
        blocks[i] = (uint8_t)chance(256);
    card_put(ART ".pix", blocks, chance(sizeof(blocks)));
    uint8_t *bytes = damaged("playing\nSome Song\n50\nquiet\nhttp://a/b\n", 39, how, &size);
    card_put(BIRD_MUSIC_NOW, bytes, size);
    free(bytes);
    bytes = damaged("123456789\n", 10, how, &size);
    card_put("/run/bird/battery-left", bytes, size);
    free(bytes);
    if (!chance(4)) {
        card.fault = READ_FAILS + chance(2);
        card.at = 1 + (int)chance(12);
        card.on = chance(2);
    }
    doing("cards: %s, fault %d at call %d", damage_names[how], card.fault, card.at);
    in_child(cards, NULL);
}

static const uint8_t *said;
static size_t said_size;
static int answering(void *data)
{
    int ends[2], part[4];
    char text[MENU_MESSAGE], *id;
    if (socketpair(AF_UNIX, SOCK_SEQPACKET, 0, ends))
        return 1;
    (void)!send(ends[1], said, said_size < 1000 ? said_size : 1000, 0);
    __real_close(ends[1]);
    struct menu_host m = { ends[0], 0 };
    while (menu_hear(&m, text, sizeof(text), &id))
        if (menu_part(id, part) && (part[0] < 0 || part[1] < 0 || part[0] + part[2] > 720 || part[1] + part[3] > 480))
            return 3;
    menu_age(text, sizeof(text), "SAVED", (time_t)(chance(2) ? chance(2000000000) : 0x7fffffffffffffffLL - chance(99)));
    menu_replaces(text, sizeof(text), (time_t)chance(2000000000));
    return 0;
}

static void answers_case(void)
{
    enum damage how = chance(2) ? NUMBER : chance(DAMAGES);
    said = damaged("show\t100\t50\t520\t300", 19, how, &said_size);
    doing("answer: %s", damage_names[how]);
    if (in_child(answering, NULL) == 3)
        bad("a part outside of the picture");
    free((void *)said);
}

/* A game's power mode is kept in play-choices, beside the choices for other games. */
static const char *own_game;
static int keeping(void *data) { return power_keep(own_game, "saver") ? 0 : 1; }

static void power_case(void)
{
    static char list[POWER_MOST];
    char name[60], line[100];
    size_t n = 0, size, now_size = 0;
    enum damage how = chance(DAMAGES);
    int games = 1 + (int)chance(chance(2) ? 300 : 6);     /* also longer than one read of the card */
    for (int i = 0; i < games; i++)
        n += (size_t)sprintf(list + n, "/storage/roms/GB/Game %03d.gb\tmgba\tperformance\n", i);
    sprintf(name, "/storage/roms/GB/Game %03d.gb", chance(2) ? (int)chance((uint32_t)games) : 999);
    own_game = name;
    char *bytes = (char *)damaged(list, n, how, &size);
    card_put(POWER_CHOICES, bytes, size);
    if (chance(2)) {
        card.fault = READ_FAILS + chance(5);
        card.at = 1 + (int)chance(card.fault <= OPEN_FAILS ? 2 : 6);
        card.on = card.fault != POWER_CUT && chance(2);
        if (card.fault == READ_FAILS)
            card_short = 4096;
    }
    enum fault fault = card.fault;
    doing("power mode, %d choices: %s, fault %d at call %d", games, damage_names[how], card.fault, card.at);
    int result = in_child(keeping, NULL);
    card.fault = NO_FAULT, card_short = 0;
    char *now = card_get(POWER_CHOICES, &now_size);
    for (int i = 0; i < games; i++) {
        size_t length = (size_t)sprintf(line, "\n/storage/roms/GB/Game %03d.gb\tmgba\tperformance\n", i);
        bool was = !memcmp(bytes, line + 1, size < length - 1 ? size : length - 1) && size >= length - 1;
        was = was || memmem(bytes, size, line, length);
        bool is = now && ((now_size >= length - 1 && !memcmp(now, line + 1, length - 1)) || memmem(now, now_size, line, length));
        if (was && !is && strncmp(line + 1, name, strlen(name))) {
            bad("the choice for game %d is gone", i);
            break;
        }
    }
    snprintf(line, sizeof(line), "%s\t", name);
    if (!result && !(now && memmem(now, now_size, line, strlen(line)) && memmem(now, now_size, "\tsaver", 6)))
        bad("said to be kept, but isn't");
    if (result == 1 && !fault && size < POWER_MOST - 100)
        bad("not kept, and nobody knows why");
    free(now), free(bytes);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { cards_case, answers_case, power_case };
    kinds[kind_of(3)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
