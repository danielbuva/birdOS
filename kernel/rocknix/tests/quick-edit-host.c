/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Ordinary quick-panel customization in the actual menu with a made-up card. */
#define main old_recent_main
#include "recent-games-host.c"
#undef main

#if BIRD_EDITABLE_QUICK_PANEL
static const char old_picks[]="bird-quick 1\nsearch\nrandom\nsettings\nsleep\n";
static const char new_picks[]="bird-quick 1\nrandom\nsearch\nsleep\nbutton-type\n";
static void exact(const char *name,const char *value) {
    struct file *f=find(name,0);
    expect(f && f->size==strlen(value) && !memcmp(f->data,value,f->size),"file bytes changed");
}
static void other_settings(void) {
    exact("button-style","colour");
    exact("bar-battery","percent");
    expect(!find("button-layout",0),"old button layout written");
}
static void navigate(u32 row) {
    for(u32 n=0;n<=QUICK_CHOICE_COUNT && quick_edit_at!=row;n++)
        (void)quick_press(BTN_DPAD_DOWN);
    expect(quick_edit_at==row,"could not highlight row");
}
static void edits(void) {
    (void)quick_press(BTN_WEST);
    expect(quick_editing && quick_draft_count==4,"X did not open editor");
    navigate(1); (void)quick_press(H700_BTN_TL);
    expect(quick_draft[0]==1 && quick_draft[1]==0 && !quick_edit_at,"reorder failed");
    navigate(2); (void)quick_press(BTN_EAST);
    expect(quick_draft_count==3 && quick_draft[2]==5,"remove failed");
    for(u32 i=0;i<QUICK_CHOICE_COUNT;i++)if(quick_edit_id(i)==6){navigate(i);break;}
    (void)quick_press(BTN_EAST);
    expect(quick_draft_count==4 && quick_draft[3]==6,"append Type failed");
}
static void cancel_edits(void) {
    panel_open();shot("enabled-panel");
    u32 before=card->renames;
    edits();shot("editor");
    (void)quick_press(BTN_NORTH);
    expect(quick_draft_count==6 && quick_draft[0]==0 && quick_draft[5]==5,"reset draft failed");
    (void)quick_press(BTN_SOUTH);
    expect(!quick_editing && saver==SAVER_PANEL,"Cancel did not return to panel");
    exact("quick-settings",old_picks);other_settings();
    expect(card->renames==before,"Cancel wrote a file");
}
static void keep_edits(void) {
    panel_open();
    u32 before=card->renames;
    edits();navigate(QUICK_CHOICE_COUNT);shot("keep-choice");
    (void)quick_press(BTN_EAST);
    expect(!quick_editing && saver==SAVER_PANEL,"Keep did not reopen panel");
    exact("quick-settings",new_picks);other_settings();
    expect(card->renames==before+1U && !find("quick-settings.tmp",0),"not one saved record");
    expect(quick_count==4 && quick_row[0]==QUICK_RANDOM && quick_row[1]==MENU_NODE_PLAY_SEARCH &&
           quick_row[3]==MENU_NODE_MANAGE_CONTROLS_PAD,"saved order not shown");
    shot("kept-panel");
}
static void type_shortcut(void) {
    panel_open();
    expect(quick_count==4 && quick_row[0]==QUICK_RANDOM,"saved choices did not reopen");
    for(u32 i=0;i<3;i++)(void)quick_press(BTN_DPAD_DOWN);
    expect(quick_row[quick_at]==MENU_NODE_MANAGE_CONTROLS_PAD,"Type is not available");
    (void)quick_press(BTN_EAST);
    expect(!saver && view==VIEW_MENU && menu_page==menu_parent(MENU_NODE_MANAGE_CONTROLS_PAD) &&
           selected_node()==MENU_NODE_MANAGE_CONTROLS_PAD,"shortcut did not open Type");
    other_settings();exact("quick-settings",new_picks);shot("type-shortcut");
}
static void locked_panel(void) {
    panel_open();expect(!quick_edit_available,"locked panel offered edit");
    (void)quick_press(BTN_WEST);expect(!quick_editing,"locked panel entered editor");
    exact("quick-settings",old_picks);shot("locked");
}
static const char six_picks[]="bird-quick 1\nsearch\nrandom\nbrightness\nwifi\nsleep\nbutton-type\n";
static void music_panel(void) {
    panel_open();
    int music=0;
    for(u32 i=0;i<quick_count;i++)music+=quick_row[i]==QUICK_MUSIC;
    expect(quick_count<=6 && music==1,"music row did not fit");
    exact("quick-settings",six_picks);shot("music");
}
static const char locale_picks[]="bird-quick 1\nsearch\nrandom\nbrightness\nwifi\nsettings\nbutton-type\n";
static const char single_pick[]="bird-quick 1\nsearch\n";
static void one_pick(void) {
    panel_open();
    u32 before=card->renames;
    (void)quick_press(BTN_WEST);
    (void)quick_press(BTN_EAST);
    expect(quick_draft_count==1,"last selected shortcut removed");
    navigate(QUICK_CHOICE_COUNT);(void)quick_press(BTN_EAST);
    expect(!quick_editing && card->renames==before,"unchanged Keep wrote");
    exact("quick-settings",single_pick);
}
static void full_pick(void) {
    panel_open();
    u32 before=card->renames;
    (void)quick_press(BTN_WEST);navigate(6);
    (void)quick_press(BTN_EAST);
    expect(quick_draft_count==6 && quick_edit_id(6)==4,"full list added another item");
    (void)quick_press(BTN_SOUTH);
    expect(card->renames==before,"full list edited the card");
    exact("quick-settings",six_picks);
}
static u32 locale;
static const char *const code[]={"","pt","es","fr","de","ru","it","ja","zh","ko"};
static void locale_preview(void) {
    panel_open();
    expect(quick_edit_available,"editable panel missing");
    expect(language<menu_setting[SETTING_LANGUAGE].count &&
           string_equal(menu_setting[SETTING_LANGUAGE].choice[language].value,code[locale]),"locale not loaded");
    for(u32 i=0;i<QUICK_CHOICE_COUNT;i++)
        expect(string_length(quick_edit_label(quick_choices[i].node,0))*18U<=422U,"editor choice does not fit");
    for(u32 i=0;i<quick_count;i++)
        expect(string_length(quick_edit_label(quick_row[i],1))*18U<=480U,"panel choice does not fit");
    expect((string_length(menu_word[WORD_REMOVE])+string_length(menu_word[WORD_MOVE]))*12U+96U<=512U,
           "editor first footer does not fit");
    expect((string_length(menu_word[WORD_DEFAULT])+string_length(menu_word[WORD_CANCEL]))*12U+64U<=512U,
           "editor second footer does not fit");
    char name[40];snprintf(name,sizeof(name),"panel-%u",locale);shot(name);
    (void)quick_press(BTN_WEST);
    expect(quick_editing,"locale editor missing");
    snprintf(name,sizeof(name),"editor-%u",locale);shot(name);
    (void)quick_press(BTN_SOUTH);
    exact("quick-settings",locale_picks);
}
static void load_fixture_language(const char *lang) {
    char file[64],path[512];
    snprintf(file,sizeof(file),"%s.birdlang",lang);
    snprintf(path,sizeof(path),"%s/%s",BIRD_TEST_LANGUAGES,file);
    FILE *in=fopen(path,"rb");expect(in!=0,"no language pack");
    struct file *f=find(file,1);f->size=f->synced=(u32)fread(f->data,1,sizeof(f->data),in);fclose(in);
    put("language",lang);
}
#endif

static void original_panel(void) {panel_open();shot("original-panel");}

int main(void) {
    card=shared_memory(sizeof(*card));if(!card)return 1;
    for(u32 i=0;i<8;i++)games[i]=(i*397U+3U)%catalog.entry_count;
    scenario="ordinary quick panel";
    new_card();
#if BIRD_EDITABLE_QUICK_PANEL
    put("quick-settings",old_picks);put("button-style","colour");put("bar-battery","percent");
    RUN(0,{6000,press_menu},{6001,cancel_edits},{6002,press_b},{6003,done});
    RUN(0,{6000,press_menu},{6001,keep_edits},{6002,press_b},{6003,done});
    RUN(0,{6000,press_menu},{6001,type_shortcut},{6002,done});
    new_card();put("quick-settings",old_picks);
    RUN(0,{6000,kid_locked},{6001,press_menu},{6002,locked_panel},{6003,press_b},{6004,done});
    new_card();put("quick-settings",six_picks);put("music.now","playing\nOriginal track\n");
    RUN(0,{6000,press_menu},{6001,music_panel},{6002,press_b},{6003,done});
    new_card();put("quick-settings",single_pick);
    RUN(0,{6000,press_menu},{6001,one_pick},{6002,press_b},{6003,done});
    new_card();put("quick-settings",six_picks);
    RUN(0,{6000,press_menu},{6001,full_pick},{6002,press_b},{6003,done});
    for(locale=0;locale<sizeof(code)/sizeof(*code);locale++){
        new_card();put("quick-settings",locale_picks);
        if(locale)load_fixture_language(code[locale]);
        RUN(0,{6000,press_menu},{6001,locale_preview},{6002,press_b},{6003,done});
    }
    puts("actual quick panel edit, reset, cancel, Keep, reopening, Type, lock and music, 10 locale previews");
#else
    RUN(0,{6000,press_menu},{6001,original_panel},{6002,press_b},{6003,at_home},{6004,done});
    expect(!find("quick-settings",0),"disabled panel wrote preferences");
#endif
    return 0;
}
