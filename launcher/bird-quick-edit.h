/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Experimental editable panel. Included only in builds that explicitly opt in.
 * A small ordered list of stable choices, separate from generated node numbers.
 * Nothing is read at boot or written before Keep. */
#define QUICK_PICK_PATH LIVE_STORAGE_ROOT "/bird-data/Bird/state/quick-settings"
#define QUICK_PICK_TEMP QUICK_PICK_PATH ".tmp"
#define QUICK_PICK_MAX 6U
static const struct { const char *word; u8 node; } quick_choices[] = {
    {"search", MENU_NODE_PLAY_SEARCH}, {"random", QUICK_RANDOM},
    {"brightness", QUICK_BRIGHTNESS}, {"wifi", MENU_NODE_MANAGE_NETWORK_WIFI},
    {"settings", MENU_NODE_MANAGE}, {"sleep", MENU_NODE_QUIT_SLEEP},
    {"button-type", MENU_NODE_MANAGE_CONTROLS_PAD},
};
#define QUICK_CHOICE_COUNT ((u32)(sizeof(quick_choices)/sizeof(quick_choices[0])))
static u8 quick_pick[QUICK_PICK_MAX], quick_draft[QUICK_PICK_MAX];
static u32 quick_pick_count, quick_draft_count, quick_edit_at;
static int quick_edit_available, quick_editing, quick_edit_unsaved;

static void quick_defaults(u8 *items, u32 *count) {
    *count = QUICK_PICK_MAX;
    for (u32 i = 0; i < *count; i++) items[i] = (u8)i;
}

static int quick_has_pick(const u8 *items, u32 count, u32 id) {
    for (u32 i = 0; i < count; i++) if (items[i] == id) return 1;
    return 0;
}

static void quick_read_picks(void) {
    char text[128];
    long n = read_small_file(QUICK_PICK_PATH, text, sizeof(text));
    u8 found[QUICK_PICK_MAX];
    u32 count = 0, at = 0;
    const char *header = "bird-quick 1\n";
    quick_defaults(quick_pick, &quick_pick_count);
    if (n <= 0 || n >= (long)sizeof(text)-1 || text[n-1] != '\n') return;
    while (header[at] && text[at] == header[at]) at++;
    if (header[at]) return;
    while (at < (u32)n) {
        u32 first = at, id = 0;
        while (at < (u32)n && text[at] != '\n') at++;
        if (at == (u32)n || count == QUICK_PICK_MAX) return;
        text[at++] = 0;
        while (id < QUICK_CHOICE_COUNT && !string_equal(quick_choices[id].word, text+first)) id++;
        if (id == QUICK_CHOICE_COUNT || quick_has_pick(found, count, id)) return;
        found[count++] = (u8)id;
    }
    if (count) {
        quick_pick_count = count;
        for (u32 i = 0; i < count; i++) quick_pick[i] = found[i];
    }
}

static u32 quick_edit_id(u32 row) {
    if (row < quick_draft_count) return quick_draft[row];
    row -= quick_draft_count;
    for (u32 i = 0; i < QUICK_CHOICE_COUNT; i++) {
        if (quick_has_pick(quick_draft, quick_draft_count, i)) continue;
        if (!row--) return i;
    }
    return QUICK_CHOICE_COUNT; /* Keep */
}

static const char *quick_edit_label(u32 node, int status) {
    static char type[64];
    if (node == QUICK_RANDOM) return menu_word[WORD_RANDOM_GAME];
    if (node == QUICK_BRIGHTNESS) return menu_word[WORD_BRIGHTNESS];
    if (node == QUICK_MUSIC) return quick_music_word();
#ifdef LOOK_WAY_BACK
    if (node == QUICK_WAY_BACK) return menu_word[WORD_BUILT_IN_MENU];
#endif
    if (node == MENU_NODE_MANAGE_NETWORK_WIFI && status) return quick_wifi_label();
    if (node == MENU_NODE_MANAGE_CONTROLS_PAD) {
        u32 n=append_text(type,0,menu_node[MENU_NODE_MANAGE_CONTROLS].label);
        n=append_text(type,n," / ");
        (void)append_text(type,n,menu_node[node].label);
        return type;
    }
    return menu_node[node].label;
}

/* The editor is 720 wide in the middle of the screen. */
#define QUICK_EDIT_X ((SCREEN_W - 720) / 2)

static void quick_edit_title(int y, const char *left, const char *right, u32 ink) {
    int width=(int)string_length(left)*18;
    if (width+(int)string_length(right)*12+24>504)
        draw_text(QUICK_EDIT_X+120,y,left,2,ink);
    else
        draw_item_text(QUICK_EDIT_X+120,y-3,left,ink);
    draw_text(QUICK_EDIT_X+600-(int)string_length(right)*12,y,right,2,ink);
}

static int quick_edit_hint(int x,int y,char key,const char *word,const struct launcher_palette *p) {
    draw_face_button(x,y,key,p);
    draw_text(x+20,y,word,2,p->primary);
    return x+20+(int)string_length(word)*12;
}

static void quick_edit_pair(int y,char a,const char *aa,char b,const char *bb,
                            const struct launcher_palette *p) {
    int w=40+24+((int)string_length(aa)+(int)string_length(bb))*12;
    int x=(SCREEN_W-w)/2;
    x=quick_edit_hint(x,y,a,aa,p)+24;
    (void)quick_edit_hint(x,y,b,bb,p);
}

/* The enabled experiment has its own small renderer. Never cover a theme's
 * A/B footer or change its custom panel ABI. Off and locked use the old draw. */
static void quick_edit_draw(void) {
    volatile u8 *hold=fb;
    struct launcher_palette p;
    load_launcher_palette(&p);
    p.primary=0xd9d9d9U; p.ink=0x111111U;
    quick_area=(struct quick_rect){0,0,(int)RG34XX_FB_WIDTH,(int)RG34XX_FB_HEIGHT};
    fb=saver_display;
    if (quick_editing) {
        rectangle(0,0,SCREEN_W,480,0x0a0e14U);
        rectangle(QUICK_EDIT_X+90,34,540,412,0x272727U);
        rectangle(QUICK_EDIT_X+94,38,532,404,0x111111U);
        rectangle(QUICK_EDIT_X+104,48,512,38,0xd9d9d9U);
        char title[64], count[4]={(char)('0'+quick_draft_count),'/',(char)('0'+QUICK_PICK_MAX),0};
        u32 n=append_text(title,0,menu_word[WORD_EDIT]);
        n=append_text(title,n," / ");
        (void)append_text(title,n,menu_word[WORD_QUICK_TITLE]);
        quick_edit_title(60,title,count,p.ink);
        for (u32 row=0;row<=QUICK_CHOICE_COUNT;row++) {
            int y=96+(int)row*34, lit=row==quick_edit_at;
            u32 ink=lit?p.ink:0xf1f1f1U;
            if (lit) rectangle(QUICK_EDIT_X+104,y,512,31,p.primary);
            u32 id=quick_edit_id(row);
            const char *label=id==QUICK_CHOICE_COUNT?menu_word[WORD_KEEP]:quick_edit_label(quick_choices[id].node,0);
            char number[2]={row<quick_draft_count?(char)('1'+row):'-',0};
            draw_item_text(QUICK_EDIT_X+120,y+5,label,ink);
            if(row<QUICK_CHOICE_COUNT)draw_text(QUICK_EDIT_X+558,y+8,number,2,ink);
        }
        const char *action=quick_edit_at==QUICK_CHOICE_COUNT?menu_word[WORD_KEEP]:
                           quick_edit_at<quick_draft_count?menu_word[WORD_REMOVE]:menu_word[WORD_ADD];
        const char *move=menu_word[WORD_MOVE];
        int can_pick=quick_edit_at==QUICK_CHOICE_COUNT ||
            (quick_edit_at<quick_draft_count?quick_draft_count>1U:quick_draft_count<QUICK_PICK_MAX);
        int w=20+6+20+6+(int)string_length(move)*12;
        if(can_pick)w+=20+(int)string_length(action)*12+24;
        int x=(SCREEN_W-w)/2;
        if(can_pick)x=quick_edit_hint(x,377,'A',action,&p)+24;
        draw_shoulder_button(x,377,'L',&p);x+=26;
        draw_shoulder_button(x,377,'R',&p);x+=26;
        draw_text(x,377,move,2,p.primary);
        quick_edit_pair(409,'Y',menu_word[WORD_DEFAULT],'B',menu_word[WORD_CANCEL],&p);
        if(quick_edit_unsaved)
            draw_text((SCREEN_W-(int)string_length(menu_word[WORD_NOT_SAVED])*12)/2,453,
                      menu_word[WORD_NOT_SAVED],2,p.primary);
    } else {
        copy_screen((volatile u32 *)saver_display,saver_hold);
        int height=16+40+(int)quick_count*34+68, top=(480-height)/2;
        rectangle(QUICK_EDIT_X+90,top,540,height,0x272727U);
        rectangle(QUICK_EDIT_X+94,top+4,532,height-8,0x111111U);
        rectangle(QUICK_EDIT_X+104,top+8,512,38,0xd9d9d9U);
        quick_edit_title(top+20,quick_title(),"",p.ink);
        for(u32 row=0;row<quick_count;row++) {
            int y=top+52+(int)row*34;
            u32 ink=row==quick_at?p.ink:0xf1f1f1U;
            if(row==quick_at)rectangle(QUICK_EDIT_X+104,y,512,31,p.primary);
            draw_item_text(QUICK_EDIT_X+120,y+5,quick_edit_label(quick_row[row],1),ink);
            if(quick_row[row]==QUICK_BRIGHTNESS) {
                char value[12];quick_level_text(value,quick_row[row]);
                draw_text(QUICK_EDIT_X+600-(int)string_length(value)*12,y+8,value,2,ink);
            }
        }
        quick_edit_pair(top+height-57,'A',menu_word[quick_is_level(quick_row[quick_at])?WORD_CHANGE:WORD_OPEN],
                        'B',menu_word[WORD_BACK],&p);
        int w=20+(int)string_length(menu_word[WORD_EDIT])*12;
        (void)quick_edit_hint((SCREEN_W-w)/2,top+height-27,'X',menu_word[WORD_EDIT],&p);
    }
    framebuffer_barrier();
    fb=hold;
}
