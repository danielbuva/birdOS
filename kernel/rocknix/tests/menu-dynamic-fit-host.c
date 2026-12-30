/* Ordinary generated menu list states. No actions, game, media or card writes. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include "screen-text-audit.h"

static unsigned frames,runs,allowed,issues;
static void audit(const char *name) {
    struct screen_text_result r=screen_text_result();
    runs+=r.runs;allowed+=r.allowed_cuts;
    if(r.overlaps){
        printf("OVERLAP %s %u %u %u %u %u %u %u %u\n",
               name,language,view,selection,choices.small,choices.starts,choices.core,choices.power,r.overlaps);
    }
    if(r.box){
        printf("BOX %s %u %u %u %u %u %u %u %u\n",
               name,language,view,selection,choices.small,choices.starts,choices.core,choices.power,r.box);
    }
    if(r.screen||r.missing||r.cuts||((r.box||r.overlaps)&&
       (view!=VIEW_CHOICES||strcmp(name,"content")))){
        fprintf(stderr,"dynamic audit %s language=%u view=%u selection=%u box=%u screen=%u overlap=%u glyph=%u cut=%u\n",
                name,language,view,selection,r.box,r.screen,r.overlaps,r.missing,r.cuts);
        issues++;
    }
}
static void picture(const struct launcher_palette *pal,const char *name) {
    reset_selected_text_scroll();
    screen_text_frame(name);
    rectangle(0,0,RG34XX_FB_WIDTH,RG34XX_FB_HEIGHT,pal->background);
    screen_text_box(SIDEBAR_X,SIDEBAR_Y,SIDEBAR_WIDTH,MENU_CONTENT_H);
    screen_text_allow_cut(true); /* long library label, sidebar is deliberately shortened */
    draw_sidebar_label(pal);
    audit("sidebar");
    screen_text_frame(name);
    screen_text_box(MENU_TOP_BAR_X,MENU_TOP_BAR_Y,MENU_TOP_BAR_WIDTH,MENU_TOP_BAR_H);
    draw_breadcrumb(pal);
    audit("breadcrumb");
    screen_text_frame(name);
    screen_text_box(MENU_ROW_LEFT,MENU_CONTENT_Y,MENU_ROW_WIDTH,MENU_CONTENT_H);
    screen_text_allow_cut(view==VIEW_GAMES||view==VIEW_FAVORITES||view==VIEW_RECENT||
        view==VIEW_COLLECTIONS||view==VIEW_COLLECTION||view==VIEW_MEDIA_ENTRIES||
        view==VIEW_SEARCH||view==VIEW_CHOICES||view==VIEW_ADD);
    draw_content(pal);
    audit("content");
    screen_text_frame(name);
    screen_text_box(0,MENU_HELP_TOP,RG34XX_FB_WIDTH,RG34XX_FB_HEIGHT-MENU_HELP_TOP);
    draw_help(pal);
    audit("help");
    frames++;
}
static void edges(const struct launcher_palette *pal,const char *name) {
    u32 count=current_count();
    if(!count){fprintf(stderr,"no rows in %s\n",name);issues++;return;}
    selection=0;picture(pal,name);
    if(count>1){selection=count-1;picture(pal,name);}
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    film_root=argv[1];fb=film_screen;framebuffer_path=FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    storage_ready=1;catalog_load_result=1;pictures_mode=PICTURES_OFF;
    collections_read=1;favorites_loaded=1;recent_loaded=1;
    collection_count=2;
    strcpy(collection_file[0],"Original List");strcpy(collection_label[0],"ORIGINAL LIST");
    strcpy(collection_file[1],"Original Long List of Fictional Adventures");
    strcpy(collection_label[1],"ORIGINAL LONG LIST OF FICTIONAL ADVENTURES");
    strcpy(open_name,collection_file[0]);open_count=3;
    open_items[0]=0;open_items[1]=1;open_items[2]=ITEM_MEDIA;
    recent_count=3;recent_items[0]=0;recent_items[1]=1;recent_items[2]=ITEM_MEDIA;
    set_favorite(0,1);set_favorite(1,1);
    add_item=0;add_heads=0;add_listable=1;add_tile=HOME_MAX;add_members=1;
    strcpy(search_query,"ORIGINAL");search_length=strlen(search_query);
    search_count=3;search_result[0]=0;search_result[1]=1;search_result[2]=2;search_key=0;
    u32 gba=0;
    for(u32 i=0;i<catalog.system_count;i++)if(!strcmp(catalog_system_name(i),"GAME BOY ADVANCE"))gba=i;
    if(!gba||catalog.entry_count<3||catalog.media_entry_count<1)return 3;
    struct launcher_palette pal;load_launcher_palette(&pal);
    for(unsigned l=0;l<menu_setting[SETTING_LANGUAGE].count;l++){
        if(!use_language(l))return 4;
        view=VIEW_SYSTEMS;edges(&pal,"systems");
        view=VIEW_GAMES;
        for(active_system=0;active_system<catalog.system_count;active_system++)edges(&pal,"games");
        view=VIEW_FAVORITES;edges(&pal,"favorites");
        view=VIEW_RECENT;edges(&pal,"recent");
        view=VIEW_COLLECTIONS;edges(&pal,"collections");
        view=VIEW_COLLECTION;edges(&pal,"collection");
        view=VIEW_ADD;edges(&pal,"add to");
        view=VIEW_MEDIA_CATEGORIES;
        for(media_section=CATALOG_MEDIA_SECTION_LISTEN;media_section<=CATALOG_MEDIA_SECTION_WATCH;media_section++)
            edges(&pal,"media categories");
        view=VIEW_MEDIA_ENTRIES;
        for(active_media_category=0;active_media_category<catalog.media_category_count;active_media_category++){
            media_section=catalog_media_category_section(active_media_category);
            edges(&pal,"media entries");
        }
        view=VIEW_SEARCH;selection=SEARCH_KEYS;picture(&pal,"search keys");
        selection=0;picture(&pal,"search results");
        view=VIEW_CHOICES;
        memset(&choices,0,sizeof(choices));choices.item=catalog_system_first(gba);
        choices.emulators=&play_systems[4];
        for(choices.small=0;choices.small<=1;choices.small++)
            for(choices.starts=0;choices.starts<=1;choices.starts++)
                for(choices.core=0;choices.core<=2;choices.core++)
                    for(choices.power=0;choices.power<CHOICES_POWERS;choices.power++)
                        for(selection=0;selection<CHOICES_ROWS;selection++)
                            if(choices_row(selection))picture(&pal,"game choices");
    }
    printf("dynamic frames=%u text_runs=%u allowed_cuts=%u issues=%u\n",frames,runs,allowed,issues);
    return issues!=0||!frames;
}
