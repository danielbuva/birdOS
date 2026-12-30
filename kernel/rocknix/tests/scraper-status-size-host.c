/* Actual status text as ordinary display labels. No worker/card/network. */
#include <stdlib.h>
#include <string.h>
#include "../../../apps/scraper/scraper-status.h"
#include <pthread.h>
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
#include "wall.h"

static void check_wall(void)
{
    const int cells = WALL_COLUMNS * WALL_ROWS;
    for (int i = 0; i < cells; i++) {
        wall[i].width = wall[i].height = 80;
        for (int j = 0; j < 80 * 80; j++)
            wall[i].pixel[j] = KIT_TEXT;
    }
    wall_in = cells;
    draw_wall(true);
    const int margin = (KIT_W - WALL_COLUMNS * CELL) / 2;
    const int top = KIT_NARROW ? 66 : 70;
    const uint32_t *pixels = kit_canvas();
    for (int y = 0; y < KIT_H; y++)
        for (int x = 0; x < KIT_W; x++) {
            int dx = x - margin, dy = y - top;
            bool picture = dx >= 0 && dx < WALL_COLUMNS * CELL && dx % CELL >= 4 && dx % CELL < 84 &&
                           dy >= 0 && dy < WALL_ROWS * CELL && dy % CELL >= 4 && dy % CELL < 84;
            if (pixels[y * KIT_W + x] != (picture ? KIT_TEXT : KIT_BACK))
                exit(7);
        }
}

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
    check_wall();
    kit_page("SCRAPER");kit_help("B BACK");
    line(364,3,KIT_TEXT,"YOUR GAME HAS A PICTURE");
#if KIT_NARROW
    scraper_progress(3,5);
    static uint32_t first[KIT_W*KIT_H],saved[KIT_W*KIT_H];
    memcpy(first,kit_canvas(),sizeof(first));
#endif
    for(int i=0;i<5;i++){
        line(398,2,KIT_QUIET,"%s",messages[i]);kit_help("B BACK");capture();
#if KIT_NARROW
        {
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
#endif
    }
    return fclose(out)!=0;
}
