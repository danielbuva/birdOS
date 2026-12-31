/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual list movement in memory, never committing the reordered list. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include <assert.h>

static void check_view(u32 which)
{
    const u32 favorites[]={ITEM_NODE+1,ITEM_NODE+2,ITEM_NODE+3,ITEM_NODE+4,ITEM_NODE+5};
    const u32 collection[]={0,1,2,3,4};
    favorite_place_count=open_count=5;
    view=which;
    for(u32 from=0;from<5;from++) for(u32 to=0;to<5;to++) {
        memcpy(favorite_places,favorites,sizeof(favorites));
        memcpy(open_items,collection,sizeof(collection));
        const u32 *before=which==VIEW_FAVORITES?favorites:collection;
        const u32 *inactive=which==VIEW_FAVORITES?open_items:favorite_places;
        const u32 *other=which==VIEW_FAVORITES?collection:favorites;
        u32 kept[4],expected[5],n=0,j=0,count;
        for(u32 i=0;i<5;i++) if(i!=from) kept[n++]=before[i];
        for(u32 i=0;i<5;i++) expected[i]=i==to?before[from]:kept[j++];
        selection=from;
        assert(move_index()==from && move_count()==5);
        u32 *list=move_list(&count);
        assert(count==5 && list==(which==VIEW_FAVORITES?favorite_places:open_items));
        move_shift(from,to);
        assert(!memcmp(list,expected,sizeof(expected)) && !memcmp(inactive,other,sizeof(expected)));
        move_shift(to,from);
        assert(!memcmp(list,before,sizeof(expected)) && !memcmp(inactive,other,sizeof(expected)));
        assert(move_count()==5 && favorite_place_count==5 && open_count==5);
    }
}

int main(void)
{
    check_view(VIEW_FAVORITES);
    check_view(VIEW_COLLECTION);
    puts("list movement: 50 ordinary moves and reversals, exact active and inactive order");
    return 0;
}
