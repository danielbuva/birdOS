/* Q2: repeated positive native render/return routes; no shell, decoder,
 * worker, file action, actual notes, input or device. */
#define _GNU_SOURCE
#include "host-resource-sample.h"
#include <string.h>
#define main app_main
#if defined(FILES_CASE)
#define fstatvfs fixture_statvfs
#include "../../../apps/files/files.c"
#undef fstatvfs
int fixture_statvfs(int fd, struct statvfs *info) {
    (void)fd;
    memset(info, 0, sizeof *info);
    info->f_bavail = 1024; info->f_frsize = 1024;
    return 0;
}
static struct entry original[] = {
    {"Examples",0,1700000000,true,false},
    {"Original landscape.txt",128,1700000000,false,false},
    {"Original short note.txt",512,1700000000,false,false}
};
static void prepare(void) {
    entries=original;entry_count=3;
    list=(struct kit_list){.count=3,.label=row_label,.value=row_value};
}
static void render_step(unsigned i) {
    list.selected=(int)(i%3);
    snprintf(here,sizeof here,"%s",i%2?"Examples/Notes":"");
    draw();
}
#elif defined(PHOTOS_CASE)
#include "../../../apps/photos/photos.c"
static struct entry original[12];
static struct album example={"Example","ORIGINAL EXAMPLES",12};
static struct picture *swatch(uint32_t color) {
    struct picture *p=calloc(1,ROOM(80,60));
    assert(p);
    p->state=DONE;p->w=p->full_w=80;p->h=p->full_h=60;
    for (int i=0;i<80*60;i++)p->pixel[i]=color;
    return p;
}
static void prepare(void) {
    album=&example;album_count=1;entry=original;count=12;
    for(int i=0;i<count;i++){
        original[i]=(struct entry){"ORIGINAL SWATCH",i,NOTHING,0};
        thumb[i]=(struct place){.picture=swatch(0x223344U+(unsigned)i*0x080400U),
                               .entry=i,.box_w=CELL_W,.box_h=CELL_H};
    }
}
static void render_step(unsigned i) {
    chosen=i%12;
    level=0;
    if(i%2)draw_grid();else draw_picture();
}
static void cleanup(void) { for(int i=0;i<count;i++)free(thumb[i].picture); }
#elif defined(NOTES_CASE)
#include "../../../apps/notes/notes.c"
static void prepare(void) {
    strcpy(notes.text[0],"An original short note.");
    for(int n=0;n<10;n++)strcat(notes.text[1],"abcdefghijklmnopqrstuvw ");
    for(int n=0;n<20;n++)strcat(notes.text[2],"abcdefghijklmnopqrstuvw ");
}
static void render_step(unsigned i) { assert(!read_note(i%3)); }
#elif defined(TERMINAL_CASE)
/* The source's actual reviewable help function is extracted without
 * linking or starting the terminal's PTY/shell. */
#include "bird-kit.h"
#include <string.h>
static bool typing, control;
static int back;
#define KEY_ROW 28
#define KEYS_Y (KIT_H - 5 * (KEY_ROW + 6))
#define HELP_H 24
#include "terminal-help-fixture.h"
static void prepare(void) {}
static void render_step(unsigned i) {
    typing=i%3!=1;
    back=i%3==2?2000:0;
    control=i%5==0;
    kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
    draw_help();
}
#elif defined(CLOCK_CASE)
#include "../../../apps/clock/clock.c"
int __real_clock_gettime(clockid_t,struct timespec *);
int __wrap_clock_gettime(clockid_t id,struct timespec *ts) {
    if(id==CLOCK_REALTIME){*ts=(struct timespec){1767229323,0};return 0;}
    return __real_clock_gettime(id,ts);
}
int64_t __wrap_clock_next(const struct clock_data *unused){(void)unused;return -1;}
unsigned long __wrap_clock_saved_as(void){return 1;}
int64_t __wrap_clock_timer_left(const struct clock_data *unused){(void)unused;return 5025000;}
int64_t __wrap_clock_boot_ms(void){return 5000;}
bool __wrap_clock_wakes(void){return false;}
static struct tm today={.tm_year=126,.tm_mon=0,.tm_mday=3,.tm_hour=12};
static void prepare(void) {
    data=(struct clock_data){.zone="UTC",.length=5025,.end=1767234348};
    clock_zone("UTC");saved_as=1;mktime(&today);
}
static void render_step(unsigned i) {
    quit=false;
    enum page p=CLOCK;
    if(i%2){data.twelve=(i%4==1);clock_page(&p);}
    else {data.monday=(i%4==2);month_draw(56*12+(i/2)%12,&today);}
}
#elif defined(CALCULATOR_CASE)
#include "../../../apps/calculator/calculator.c"
static void prepare(void) {}
static void render_step(unsigned i) {
    static const char *examples[]={"12+34","1234567890123456789012345","98765432101234567890"};
    kit_page("CALCULATOR");
    snprintf(line,sizeof line,"%s",examples[i%3]);
    snprintf(above,sizeof above,"%s =",examples[i%3]);
    row=i%ROWS;column=i%COLUMNS;
    for(int r=0;r<ROWS;r++)for(int c=0;c<COLUMNS;c++)key(r,c);
    display();kit_help("A SELECT  X DELETE  Y =  SELECT AC  B BACK");
}
#elif defined(PICTURE_CASE)
#include "../../../apps/picture/picture.c"
static void prepare(void) {
    for(int i=0;i<ALL;i++){
        if(!strcmp(all[i].folder,"ARDUBOY"))shown[0]=i;
        if(!strcmp(all[i].folder,"SUPERVISION"))shown[1]=i;
    }
    systems=2;
    now.data="arduboy.ratio=full\narduboy.integerscale=1\narduboy.smooth=1\nsupervision.ratio=squarepixel\n";
    usual.data="";look.data="glow scanlines ARDUBOY\noff off SUPERVISION\n";
    list=(struct kit_list){.count=3,.label=list_label,.value=list_value};
}
static void render_step(unsigned i) {
    if(i%2){at=SYSTEMS;list.selected=i%3;}
    else {
        at=PAGE;open_row=(i/2)%3;
        page=(struct kit_list){.count=open_row?ROWS:ONE_GAME,.label=page_label,.value=page_value};
        page.selected=(i/2)%page.count;
    }
    draw("");
}
#elif defined(SCREEN_CASE)
#include "../../../apps/screen/screen.c"
static void prepare(void){list=(struct kit_list){.count=SETTINGS,.label=label,.value=value};}
static void render_step(unsigned i){
    list.selected=i%SETTINGS;
    screen.value[list.selected]=(i/SETTINGS)%setting_count[list.selected];
    draw(NULL);
}
#elif defined(BATTERY_CASE)
#include "../../../apps/battery/battery.c"
static struct mark marks[] = {
    {.type='a',.boot="original",.state='d',.percent=100,.epoch=1799913600},
    {.type='a',.boot="original",.state='d',.percent=74,.epoch=1799956800},
    {.type='a',.boot="original",.state='c',.percent=63,.epoch=1800000000}
};
static void prepare(void) {
    percent=63;epoch=1800000000;
    history.games=(struct use){7200,20};history.menu=(struct use){10800,12};
    history.asleep=(struct use){14400,3};history.marks=marks;history.count=3;
    history.title_count=2;
    history.titles[0]=(struct title_use){"/original/Original Alpha",{7200,20}};
    history.titles[1]=(struct title_use){"/original/Original Beta",{7200,10}};
}
static void render_step(unsigned i) {
    cable=(i%2)!=0;list.label=NULL;draw(i%PAGES);
}
#elif defined(RADIO_CASE)
#include "../../../apps/radio/app.c"
static void prepare(void) {
    strcpy(current.name,"Original Station");
    strcpy(current.url,"fictional");
    player.keeper="fictional";
    net=NET_UP;
}
static void render_step(unsigned i) {
    struct kit_list list={.label=home_label,.value=home_value};
    minutes=i%2?15:0;
    home_picture(&list);
}
#elif defined(TV_CASE)
#include "../../../apps/tv/app.c"
static void prepare(void){}
static void render_step(unsigned i) {
    watch_picture(i%2?"Original fictional channel":"Original Station");
}
#elif defined(MOONLIGHT_CASE)
#include "../../../apps/moonlight/app.c"
static void prepare(void){}
static void render_step(unsigned i) { (void)i; assert(help()); }
#elif defined(BROWSER_CASE)
#include "../../../apps/browser/controls.h"
static void prepare(void){}
static void render_step(unsigned i){(void)i;show_buttons();}
#elif defined(GUIDE_CASE)
#include "../../../apps/guide/guide.c"
static void prepare(void){}
static void render_step(unsigned i){
    kit_page("Search on your phone");
    kit_qr(50,84,280,"https://example.invalid/original");
    char text[400];
    snprintf(text,sizeof text,"Scan to search on your phone. Save a %s as \"Original Fictional Game\" in "
             "MEDIA/Read/Guides, with File sharing or a computer.",
             i%2 ? "text file" : "text, PDF or EPUB");
    phone_instructions(text);
}
#elif defined(SCRAPER_CASE)
#include "../../../apps/scraper/scraper-status.h"
static void prepare(void){}
static void render_step(unsigned i){
    kit_page("SCRAPER");
    int got=1+(int)(i%37),game_count=40;
    scraper_progress(got,game_count);
    line(364,3,KIT_TEXT,"%d OF %d GAMES",got,game_count);
    line(398,2,KIT_QUIET,"Checking your games");
    kit_help("X STOP   START SETTINGS   B LEAVE IT RUNNING");
}
#elif defined(PATCHES_CASE)
#include "../../../apps/patches/patches.c"
static void prepare(void){}
static void render_step(unsigned i){
    struct row original={.title="Original patch information",.about="An original display fixture."};
    if(i%2)snprintf(original.page,sizeof original.page,"example.invalid/original");
    details_draw(&original);
}
#elif defined(SHORTCUTS_CASE)
#include "../../../apps/shortcuts/shortcuts.c"
static void prepare(void){usual();list=(struct kit_list){.count=ACTIONS,.label=label,.value=value};}
static void render_step(unsigned i){list.selected=i%ACTIONS;draw("");}
#elif defined(GAMES_CASE)
#include "../../../apps/games/games.c"
static void prepare(void){roms=getenv("BIRD_GAMES_FIXTURE");assert(roms);}
static void render_step(unsigned i){
    (void)i;
    /* B-only event source: read-only catalogue display, never GET or GET ALL. */
    shelf_screen(shelves[0]);
}
#elif defined(ACHIEVEMENTS_HOME_CASE)
#include "../../../apps/achievements/screen.c"
static void prepare(void) {}
static void render_step(unsigned i) {
    static const int expected[][6]={{SIGN_IN_ROW,COUNTS_ROW},
        {SYNC_ROW,ALL_ROW,COUNTS_ROW},
        {SIGN_IN_ROW,GAMES_ROW,COUNTS_ROW,OUT_ROW},
        {SYNC_ROW,GAMES_ROW,ALL_ROW,COUNTS_ROW,OUT_ROW}};
    static const int counts[]={2,3,4,5};
    unsigned state=i%4;
    memset(&me,0,sizeof me);
    me.on=(state&2)!=0;
    me.account=(state&1)!=0;
    if(me.on){strcpy(me.user,"Example Player");strcpy(me.score,"120");}
    me.waiting=i%19;game_count=(int)(i%47);
    struct kit_list list={.label=home_label,.value=home_value,.y=160,.selected=(int)((i/4)%counts[state])};
    home_picture(&list);
    assert(list.count==counts[state]);
    for(int row=0;row<list.count;row++)assert(rows[row]==expected[state][row]);
}
#elif defined(ACHIEVEMENTS_HELP_CASE)
#include "../../../apps/achievements/achievements-help.h"
static unsigned help_returns;
static void prepare(void) {}
static void render_step(unsigned i) {
    (void)i;
    unsigned before=help_returns;
    what_counts();
    assert(help_returns==before+1);
}
#elif defined(FILE_TRANSFER_CASE)
#include "../../../apps/file-transfer/transfer.c"
static void prepare(void){}
static void render_step(unsigned i){
    kit_page("FILE SHARING");
    show.phone=true;show.moving=i%2!=0;show.count=2;show.bytes=12800;
    show.done=1024+(i%10)*1024;show.whole=16384;
    snprintf(show.file,sizeof show.file,"Original example.txt");
    show_progress();
}
#elif defined(REMOTE_OFF_CASE)
#include "../../../apps/remote-access/remote.c"
static void prepare(void){show.on=false;}
static void render_step(unsigned i){(void)i;draw();}
#else
#error choose an app
#endif
#undef main
static struct kit_event back_event(int limit,void *data) {
    (void)limit;(void)data;
#ifdef CLOCK_CASE
    return (struct kit_event){KIT_QUIT,0};
#else
#ifdef ACHIEVEMENTS_HELP_CASE
    help_returns++;
#endif
    return (struct kit_event){KIT_PRESS,KIT_B};
#endif
}
int main(void)
{
    kit_open_inside(back_event,NULL);
    prepare();
    for(unsigned i=0;i<1000;i++)render_step(i);
    struct sample base=sample();
    printf("warm fd=%u heap=%zu rss_kb=%lu\n",base.fds,base.heap,base.rss_kb);
    for(unsigned batch=0;batch<10;batch++){
        for(unsigned i=0;i<1000;i++)render_step(i);
        struct sample now=sample();
        printf("%u fd=%u heap=%zu rss_kb=%lu\n",1000*(batch+1),now.fds,now.heap,now.rss_kb);
        assert(now.fds==base.fds && now.heap<=base.heap+16384);
    }
#ifdef PHOTOS_CASE
    cleanup();
#endif
    return 0;
}
