/* Pure Moonlight display helpers with original fictional values, no pairing/stream. */
#define _GNU_SOURCE
#include "bird-kit-layout.h"
static unsigned canvas_calls;
static uint32_t *counted_canvas(void) { ++canvas_calls; return kit_canvas(); }
#define kit_canvas counted_canvas
#define main moonlight_program_main
#include "../../../apps/moonlight/app.c"
#undef main
#undef kit_canvas
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static FILE *out;
static void capture(void) {
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)exit(3);
}
static unsigned ink(int y,int end,uint32_t color) {
    unsigned n=0;
    for(int i=y*KIT_W;i<end*KIT_W;i++)n+=kit_canvas()[i]==color;
    return n;
}
static void check_pair(void) {
    if(KIT_W>=720)return;
    unsigned text=ink(68,400,KIT_TEXT), active=ink(68,400,KIT_ACTIVE);
    unsigned caption=ink(284,400,KIT_QUIET);
    unsigned black=0,white=0;
    for(int y=80;y<280;y++)for(int x=KIT_W-240;x<KIT_W-40;x++){
        uint32_t p=kit_canvas()[y*KIT_W+x];black+=p==0;white+=p==0xffffff;
    }
    if(!black||!white||black+white!=200*200)exit(4);
    kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
    kit_text_wrap(12,80,KIT_W-24,2,KIT_QUIET,"Or do it on your phone");
    if(caption!=ink(68,400,KIT_QUIET))exit(9);
    int y=kit_text_wrap(12,80,KIT_W-24,2,KIT_TEXT,"On the PC, open Sunshine from the tray icon, or this page in a browser:");
    kit_text_wrap(12,y+10,KIT_W-24,2,KIT_TEXT,"Your browser will show a warning once. This is normal. Then select this handheld and enter:");
    if(text!=ink(68,400,KIT_TEXT)){fprintf(stderr,"pair text %u != %u\n",text,ink(68,400,KIT_TEXT));exit(5);}
    kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
    kit_text(12,80,2,KIT_ACTIVE,"https://example.invalid/pin");
    kit_text(12,130,8,KIT_ACTIVE,"1234");
    if(active!=ink(68,400,KIT_ACTIVE)){fprintf(stderr,"PIN/link %u != %u\n",active,ink(68,400,KIT_ACTIVE));exit(6);}
}
static void check_help(void) {
    if(KIT_W>=720)return;
    unsigned actual=ink(66,426,KIT_TEXT),expected=0;
    for(size_t i=0;i<sizeof(help_text)/sizeof(*help_text);i++){
        kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
        kit_text_wrap(12,80,KIT_W-24,2,KIT_TEXT,help_text[i]);
        expected+=ink(76,400,KIT_TEXT);
    }
    if(actual!=expected){fprintf(stderr,"help %u != %u\n",actual,expected);exit(7);}
}
/* Real notice payload via an original local pipe, not a stream or PC. */
static unsigned old_calls, new_calls;
static int check_notice(FILE *commands, const char *text) {
    int w=(kit_text_width(text,2)+32)&~1, h=NOTICE_H;
    if(w>KIT_W){ w=KIT_W; h=KIT_W==640 ? NOTICE_H+22 : NOTICE_H; }
    uint8_t expected[KIT_W*56], actual[KIT_W*56];
    kit_fill(0,0,KIT_W,h,0);
    if(h>NOTICE_H) kit_text_wrap(16,8,w-32,2,0xffffff,text);
    else kit_text_cut(16,8,w-16,2,0xffffff,text);
    const uint32_t *ref=kit_canvas();
    for(int y=0;y<h;y++)for(int x=0;x<w;x++)expected[y*w+x]=(uint8_t)ref[y*KIT_W+x];
    kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
    canvas_calls=0;
    notice(text);
    char line[128]; int got_w,got_h,pid,fd,used=0;
    if(!fgets(line,sizeof(line),commands) ||
       sscanf(line,"notice %d %d /proc/%d/fd/%d%n",&got_w,&got_h,&pid,&fd,&used)!=4 ||
       line[used]!='\n' || got_w!=w || got_h!=h || pid!=getpid() ||
       pread(fd,actual,(size_t)w*h,0)!=w*h || memcmp(actual,expected,(size_t)w*h)) exit(11);
    old_calls+=(unsigned)(w*h); new_calls+=canvas_calls;
    if(canvas_calls!=1)exit(12);
    return fd;
}
static void check_notices(void) {
    int p[2]; if(pipe2(p,O_CLOEXEC))exit(13);
    FILE *commands=fdopen(p[0],"r");if(!commands)exit(13);
    job.fd=p[1];
    char details[96];
    snprintf(details,sizeof(details),kit_word("%u MS   %u FPS   NET %u   DECODE %u.%u   LOST %u   %d DBM"),34u,60u,14u,2u,3u,0u,-55);
    check_notice(commands,"60 FPS");
    check_notice(commands,"PRESS START + SELECT + L1 + R1 TO EXIT");
    check_notice(commands,details);
    check_notice(commands,"60 FPS   60 FPS   60 FPS   60 FPS   60 FPS   60 FPS   60 FPS   60 FPS   60 FPS");
    int fd=check_notice(commands,"60 FPS");
    char line[32];canvas_calls=0;notice(NULL);
    if(!fgets(line,sizeof(line),commands)||strcmp(line,"notice\n")||canvas_calls)exit(14);
    close(fd);close(p[1]);job.fd=-1;fclose(commands);
    printf("notice: 5 exact masks and remove, canvas borrows %u -> %u\n",old_calls,new_calls);
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    pair_picture("1234","https://example.invalid/pin","https://example.invalid/pin");capture();check_pair();
    help();capture();check_help();
    net=NET_OFF;kit_page("MOONLIGHT");net_list_status("Wi-Fi is off");kit_help("B BACK");capture();
    if(KIT_W<720){
        unsigned actual=ink(360,434,KIT_QUIET);
        kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
        kit_text(50,100,2,KIT_QUIET,"Wi-Fi is off");
        kit_text_wrap(50,122,KIT_W-100,2,KIT_QUIET,"Set up Wi-Fi in Settings > Network > Wi-Fi");
        if(actual!=ink(96,200,KIT_QUIET)){fprintf(stderr,"guide %u != %u\n",actual,ink(96,200,KIT_QUIET));return 8;}
    }
    kit_close(); check_notices();
    return fclose(out)!=0;
}
