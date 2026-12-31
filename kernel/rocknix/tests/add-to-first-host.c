/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Ordinary Add to navigation on the real menu with original generated titles. */
#define main old_recent_main
#include "recent-games-host.c"
#undef main

static void added_page(void)
{
    shot("add-to");
    expect(view==VIEW_ADD && selection==0 && add_item==games[1],"wrong initial Add to view");
    expect(add_item_on_row(0)==ITEM_NEW_COLLECTION && !add_row_is_member(0),"new not first");
    expect(add_item_on_row(1)==(ITEM_NODE|MENU_NODE_FAVORITES),"favorites not next");
    expect(add_row_is_member(1),"favorite mark missing");
    u32 a=find_collection("RPG"), b=find_collection("Trip");
    expect(a<collection_count && b<collection_count,"fixture collections absent");
    expect(add_item_on_row(2+a)==(ITEM_COLLECTION|a) && add_item_on_row(2+b)==(ITEM_COLLECTION|b),
           "collection identity changed");
    expect(add_row_is_member(2+a) && !add_row_is_member(2+b),"membership mark changed");
    expect(add_item_on_row(add_rows()-1)==(ITEM_HOME|HOME_ROW_ON),"Home shortcut moved");
    /* The actual footer must say Remove for the marked rows, Add for
     * the unmarked row, and Select for New. No list is changed here. */
    selection=1; expect(selected_action()==menu_word[WORD_REMOVE],"favorite action");
    selection=2+a; expect(selected_action()==menu_word[WORD_REMOVE],"marked collection action");
    selection=2+b; expect(selected_action()==menu_word[WORD_ADD],"unmarked collection action");
    selection=0; expect(selected_action()==menu_word[WORD_SELECT],"new collection action");
}
static void back_to_game(void)
{
    expect(view==VIEW_GAMES && selected_game()==games[1],"B did not keep exact row");
}
int main(void)
{
    card=shared_memory(sizeof(*card));
    if(!card)return 1;
    for(u32 i=0;i<8;i++)games[i]=(i*397U+3U)%catalog.entry_count;
    scenario="ordinary Add to";
    new_card();
    char a[CATALOG_PATH_MAX_BYTES+2],b[CATALOG_PATH_MAX_BYTES+2],request[CATALOG_PATH_MAX_BYTES+8];
    snprintf(a,sizeof a,"%s\n",catalog_entry_path(games[1]));
    snprintf(b,sizeof b,"%s\n",catalog_entry_path(games[2]));
    put("RPG.txt",a);put("Trip.txt",b);put("favorites.txt",a);
    start_row=1;
    RUN(0,{6000,at_game},{6001,press_y},{6002,added_page},{6003,press_b},{6004,back_to_game},{6005,done});
    RUN(ACTION_COLLECTIONS,{6000,at_game},{6001,press_y},{6002,added_page},{6003,press_a});
    snprintf(request,sizeof request,"new\n%s",a);
    struct file *r=find("bird-launch-request",0),*pa=find("RPG.txt",0),*pb=find("Trip.txt",0),*fav=find("favorites.txt",0);
    if(!r||r->size!=strlen(request)||memcmp(r->data,request,r->size)||
       !fav||fav->size!=strlen(a)||memcmp(fav->data,a,fav->size)||
       !pa||pa->size!=strlen(a)||memcmp(pa->data,a,pa->size)||
       !pb||pb->size!=strlen(b)||memcmp(pb->data,b,pb->size))return 1;
    /* A listable pinned tile gets the same first row. Non-listable roots
     * still offer only their Home controls in the original order. */
    add_tile=0U;add_heads=2U;add_head[0]=HOME_ROW_MOVE;add_head[1]=HOME_ROW_ON;
    add_listable=1U;collection_count=2U;
    if(add_rows()!=6U||add_item_on_row(0U)!=ITEM_NEW_COLLECTION||
       add_item_on_row(1U)!=(ITEM_HOME|HOME_ROW_MOVE)||
       add_item_on_row(2U)!=(ITEM_HOME|HOME_ROW_ON)||
       add_item_on_row(3U)!=(ITEM_NODE|MENU_NODE_FAVORITES))return 1;
    add_listable=0U;
    if(add_rows()!=2U||add_item_on_row(0U)!=(ITEM_HOME|HOME_ROW_MOVE)||
       add_item_on_row(1U)!=(ITEM_HOME|HOME_ROW_ON)||add_item_on_row(2U)!=ITEM_NONE||
       !add_row_is_member(1U))return 1;
    puts("ok - new collection first, existing files exact, pinned and Home-only order");
    return 0;
}
