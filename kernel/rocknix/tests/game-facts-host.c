/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Real launcher metadata helpers, with fictional metadata only. */
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include <assert.h>

static void expect(const struct art_about *about, const char *year, const char *maker,
                   const char *genre, const char *players)
{
    struct game_facts facts;
    assert(facts_words(about, &facts));
    assert(!strcmp(facts.year, year));
    assert(!strcmp(facts.maker, maker));
    assert(!strcmp(facts.genre, genre));
    assert(!strcmp(facts.players, players));
}

int main(void)
{
    struct art_about about = {.year=2003, .players=1, .genre="Puzzle",
                              .developer="Original Studio", .publisher="Original Publisher"};
    expect(&about,"2003","Original Studio","Puzzle","1 PLAYER");
    struct game_facts facts;
    assert(facts_words(&about,&facts));
    raise_facts(&facts);
    assert(!strcmp(facts.maker,"ORIGINAL STUDIO") && !strcmp(facts.genre,"PUZZLE"));
    assert(!strcmp(facts.year,"2003") && !strcmp(facts.players,"1 PLAYER"));
    about=(struct art_about){.year=1999,.players=2,.publisher="Example Press",.genre="Adventure"};
    expect(&about,"1999","Example Press","Adventure","2 PLAYERS");
    about=(struct art_about){.genre="Puzzle"};
    expect(&about,"","","Puzzle","");
    about=(struct art_about){.year=2015};
    expect(&about,"2015","","","");
    char out[56];
    assert(!strcmp(join_facts(out,sizeof(out),"Original Studio",", ","2003"),"Original Studio, 2003"));
    assert(!strcmp(join_facts(out,sizeof(out),"Original Studio",", ",""),"Original Studio"));
    assert(!strcmp(join_facts(out,sizeof(out),"",", ","2003"),"2003"));
    assert(!strcmp(in_small("2 PLAYERS",out,sizeof(out)),"2 players"));
    puts("game facts: four ordinary records, exact optional fields, casing and joins");
    return 0;
}
