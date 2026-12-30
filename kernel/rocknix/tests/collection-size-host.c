/* Original collection names. Display only, no collection operations. */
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
int main(int argc,char **argv) {
    if(argc!=3)return 2;
    if(strcmp(argv[1],"-")){
        FILE *f=fopen(argv[1],"rb");if(!f)return 2;
        size_t bytes=fread(lang,1,sizeof(lang)-1,f);fclose(f);
        if(!words_file(lang,(long)bytes))return 2;
    }
    FILE *out=fopen(argv[2],"wb");if(!out)return 2;
    framebuffer=frame;
    const char *names[]={"Original list","Original collection of fictional favourites for a rainy afternoon"};
    for(unsigned i=0;i<sizeof(names)/sizeof(*names);i++){
        struct collection_screen screen={0};
        snprintf(screen.value,sizeof(screen.value),"%s",names[i]);
        for(int view=COLLECTION_ROWS;view<=COLLECTION_ASK;view++){
            if(view!=COLLECTION_ROWS&&view!=COLLECTION_ASK)continue;
            collection_show(&screen,view);
            if(BIRD_DEVICE_FB_WIDTH<720){
                static u32 saved[sizeof(frame)/sizeof(*frame)];
                memcpy(saved,frame,sizeof(frame));
                screen_clear();
                int y=view==COLLECTION_ROWS?76:200;
                if(i){
                    char first[52];memcpy(first,screen.value,51);first[51]=0;
                    label_text(50,y,first,2,COLOR_TEXT);
                    label_text(50,y+24,screen.value+51,2,COLOR_TEXT);
                }else label_text(50,y,screen.value,3,COLOR_TEXT);
                for(int r=y-4;r<y+48;r++){
                    unsigned row=r*(BIRD_DEVICE_FB_STRIDE/4U);
                    if(memcmp(saved+row,frame+row,BIRD_DEVICE_FB_WIDTH*4U))return 4;
                }
                memcpy(frame,saved,sizeof(frame));
            }
            if(fwrite(frame,1,sizeof(frame),out)!=sizeof(frame))return 3;
        }
    }
    return fclose(out)!=0;
}
