/* E11: actual native row painter, fictional remembered/current network labels.
 * No scan, join, credentials, files of the app or service. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#include "../../../launcher/bird-input-tester.c"
#undef pollfd
#undef timespec

long bird_test_syscall6(long n,long a,long b,long c,long d,long e,long f)
{ (void)n;(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;abort(); }
static u32 frame[BIRD_DEVICE_FB_HEIGHT*(BIRD_DEVICE_FB_STRIDE/4U)];
static char lang[256*1024];

static struct wifi_network original(const char *name)
{
    struct wifi_network n={0};
    n.ssid_length=strlen(name); assert(n.ssid_length<=WIFI_SSID_MAX);
    memcpy(n.ssid,name,n.ssid_length);
    n.signal=80; n.security=WIFI_OPEN;
    for(int i=0;i<n.ssid_length;i++)snprintf(n.hex+2*i,3,"%02X",n.ssid[i]);
    return n;
}

int main(int argc,char **argv)
{
    assert(argc==3);
    if(strcmp(argv[1],"-")){
        FILE *f=fopen(argv[1],"rb"); assert(f);
        size_t bytes=fread(lang,1,sizeof(lang)-1,f); fclose(f);
        assert(words_file(lang,(long)bytes));
    }
    FILE *out=fopen(argv[2],"wb"); assert(out);
    framebuffer=frame;
    struct wifi_screen s={0};
    struct wifi_network known=original("Original remembered network");
    struct wifi_network nearby=original("Original nearby network");
    wifi_saved[0]=known;
    s.saved_count=1; s.count=1; s.radio.scanning=1;
    struct wifi_item items[]={
        {WIFI_ITEM_SWITCH,0},{WIFI_ITEM_HEAD_MINE,0},{WIFI_ITEM_MINE,0},
        {WIFI_ITEM_MINE,0},{WIFI_ITEM_HEAD_OTHER,0},{WIFI_ITEM_OTHER,0},
        {WIFI_ITEM_CURRENT,0},{WIFI_ITEM_HIDDEN,0}
    };
    for(unsigned i=0;i<sizeof(items)/sizeof(*items);i++){
        const struct wifi_network *name=i==2||i==3?&known:i==5||i==6?&nearby:NULL;
        wifi_networks[0]=i==2||i==3?known:nearby;
        wifi_networks[0].remembered=i==2;
        wifi_networks[0].in_use=i==6;
        const struct wifi_network *heard=name?&wifi_networks[0]:NULL;
        const char *tag=wifi_item_selectable(&items[i])?
          wifi_item_tag(&s,&items[i],name,heard):wifi_head_tag(&s,&items[i]);
        if(i==2)assert(!*tag);
        if(i==3)assert(!strcmp(tag,"CONNECTING..."));
        if(i==4)assert(!strcmp(tag,"SEARCHING..."));
        if(i==6)assert(!strcmp(tag,"CONNECTED"));
        screen_clear();
        wifi_draw_item(&items[i],WIFI_LIST_Y,i%2,0,1,COLOR_MUTED,tag,name,heard);
        if(BIRD_DEVICE_FB_WIDTH==720){
            for(unsigned y=0;y<480;y++)
                for(unsigned x=0;x<720;x++)
                    if(x<40||x>=680)
                        assert(frame[y*(BIRD_DEVICE_FB_STRIDE/4U)+x]==WIFI_COLOR_BACKGROUND);
        }
        assert(fwrite(frame,1,sizeof(frame),out)==sizeof(frame));
    }
    return fclose(out)!=0;
}
