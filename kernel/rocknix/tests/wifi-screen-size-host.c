/* Original display names, no service, credentials or real network. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#include "../../../launcher/bird-input-tester.c"
#undef pollfd
#undef timespec
long bird_test_syscall6(long n,long a,long b,long c,long d,long e,long f) {
    (void)n;(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;abort();
}
static u32 frame[BIRD_DEVICE_FB_HEIGHT*(BIRD_DEVICE_FB_STRIDE/4U)];
static char lang[256*1024];
static void check_rectangles(void) {
    static const int boxes[][4]={
        {0,0,720,480},{-4,-5,52,32},{39,99,2,2},{680,4,40,2},
        {678,478,43,10},{700,-1,50,500},{-100,200,58,80},
        {70,475,600,0},{120,80,-2,9},{350,-8,22,10},{390,480,7,31}
    };
    for(size_t i=0;i<sizeof(boxes)/sizeof(*boxes);i++){
        const int *b=boxes[i];
        memset(frame,0,sizeof(frame));
        rectangle(b[0],b[1],b[2],b[3],COLOR_TEXT);
        for(int y=0;y<(int)BIRD_DEVICE_FB_HEIGHT;y++){
            for(int x=0;x<(int)BIRD_DEVICE_FB_WIDTH;x++){
                int layout_x=x+(720-(int)BIRD_DEVICE_FB_WIDTH)/2;
                int inside=layout_x>=b[0] && layout_x<b[0]+b[2] && y>=b[1] && y<b[1]+b[3];
                assert(frame[y*(BIRD_DEVICE_FB_STRIDE/4U)+x]==(inside?COLOR_TEXT:0));
            }
        }
    }
    memset(frame,0,sizeof(frame));
}
int main(int argc,char **argv) {
    if(argc!=3)return 2;
    if(strcmp(argv[1],"-")){
        FILE *f=fopen(argv[1],"rb");if(!f)return 2;
        size_t bytes=fread(lang,1,sizeof(lang)-1,f);fclose(f);
        if(!words_file(lang,(long)bytes))return 2;
    }
    FILE *out=fopen(argv[2],"wb");if(!out)return 2;
    framebuffer=frame;
    check_rectangles();
    const char *names[]={"Original demo","Original fictional display name!"};
    for(unsigned i=0;i<sizeof(names)/sizeof(*names);i++){
        struct wifi_network network={0};
        struct wifi_screen screen={0};
        network.ssid_length=strlen(names[i]);
        memcpy(network.ssid,names[i],network.ssid_length);
        wifi_draw_keyboard(&screen,&network);
        if(BIRD_DEVICE_FB_WIDTH<720){
            static u32 saved[sizeof(frame)/sizeof(*frame)];
            memcpy(saved,frame,sizeof(frame));
            screen_clear();
            label_text(50,50,"PASSWORD FOR",2,COLOR_MUTED);
            wifi_draw_name(50,76,&network,51,2,COLOR_TEXT);
            for(int y=40;y<104;y++){
                unsigned row=y*(BIRD_DEVICE_FB_STRIDE/4U);
                if(memcmp(saved+row,frame+row,BIRD_DEVICE_FB_WIDTH*4U)){
                    fprintf(stderr,"label or display name differs on row %d\n",y);return 4;
                }
            }
            memcpy(frame,saved,sizeof(frame));
        }
        if(fwrite(frame,1,sizeof(frame),out)!=sizeof(frame))return 3;
    }
    return fclose(out)!=0;
}
