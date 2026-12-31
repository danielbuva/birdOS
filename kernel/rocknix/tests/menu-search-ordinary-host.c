/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Real launcher search ranking and keyboard geometry; invented strings only. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include <assert.h>

int main(void)
{
    const struct {const char *query,*title;u32 rank;} cases[]={
        {"BIRD","Bird Quest",0},{"BIRD","Original Bird Quest",1},{"BIRD","Oxbird",2},
        {"BIRD","Ox-bird",2},{"BIRD","B.I.R.D Quest",0},
        {"BIRD QUEST","Bird Quest",0},{"BIRD QUEST","Quest Bird",1},
        {"BIRD QUEST","Original Bird Quest",1},{"BIRD QUEST","Oxbird Quest",2},
        {"2","2 Original",0},{"2","Original 2",1},{"2","Original2",2}};
    for(unsigned i=0;i<sizeof(cases)/sizeof(*cases);i++) {
        strcpy(search_query,cases[i].query);search_length=(u32)strlen(search_query);
        struct search_pattern p;search_prepare(&p);
        assert(search_rank(cases[i].title,&p)==cases[i].rank);
    }
    for(u32 k=0;k<38;k++) {
        u32 row=k<36?k/10:3,col=k<36?k%10:k==36?6:8;
        assert(search_key_row(k)==row && search_key_column(k)==col && search_key_at(row,col)==k);
    }
    for(u32 row=0;row<4;row++) for(u32 col=0;col<10;col++) {
        u32 key=row*10+col;
        if(key>=36)key=col<8?36:37;
        assert(search_key_at(row,col)==key);
    }
    puts("search: twelve ordinary rank comparisons, 38 keys and 40 grid cells");
    return 0;
}
