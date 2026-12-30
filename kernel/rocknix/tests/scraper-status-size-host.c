/* Actual status text as ordinary display labels. No worker/card/network. */
#include <stdlib.h>
#include <string.h>
#include "../../../apps/scraper/scraper-status.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static FILE *out;
static void capture(void) {
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)exit(3);
}
static const char *const messages[]={
    "The card is full or can't be written to. Downloaded pictures are saved.",
    "Connect to Wi-Fi once, and it continues automatically.",
    "No connection. Downloaded pictures are saved.",
    "The picture server is busy. Try again later.",
    "Checking your games"
};
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    kit_page("SCRAPER");kit_help("B BACK");
    line(364,3,KIT_TEXT,"YOUR GAME HAS A PICTURE");
    if(KIT_W<720)scraper_progress(3,5);
    static uint32_t first[KIT_W*KIT_H],saved[KIT_W*KIT_H];
    memcpy(first,kit_canvas(),sizeof(first));
    for(int i=0;i<5;i++){
        line(398,2,KIT_QUIET,"%s",messages[i]);kit_help("B BACK");capture();
        if(KIT_W<720){
            memcpy(saved,kit_canvas(),sizeof(saved));
            if(memcmp(first,saved,377*KIT_W*4U)||
                memcmp(first+425*KIT_W,saved+425*KIT_W,(KIT_H-425)*KIT_W*4U))return 4;
            kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
            int end=kit_text_wrap_spacing(12,80,KIT_W-24,2,24,KIT_QUIET,messages[i]);
            if(end>128){fprintf(stderr,"message needs more than two lines %d\n",i);return 5;}
            if(memcmp(saved+377*KIT_W,kit_canvas()+78*KIT_W,48*KIT_W*4U)){
                fprintf(stderr,"message %d differs from complete independent band\n",i);return 6;
            }
            memcpy(kit_canvas(),saved,sizeof(saved));
        }
    }
    return fclose(out)!=0;
}
