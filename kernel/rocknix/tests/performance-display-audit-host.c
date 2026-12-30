/* Actual performance panel in memory, with original scalar readings only.
 * No DRM calls are linked, no game, thread, plane, device or telemetry read. */
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include "bird-frame.h"
#include "bird-stats.h"
static unsigned full_ink(const char *text){
    unsigned n=0;
    for(const unsigned char *c=(const unsigned char *)text;*c;c++){
        if(*c<32||*c>=127)abort();
        unsigned one=0;
        for(int y=0;y<9;y++)one+=__builtin_popcount((unsigned)label_font[*c-32][y]);
        if(!one&&*c!=' ')abort();
        n+=4*one;
    }
    return n;
}
int main(void){
    const struct bird_stats_reading readings[]={
        {.fps=60,.slowest_ms=17,.cpu_mhz=1200,.gpu_mhz=600,.heat_c=55,.free_mb=896,.battery=75,.centivolts=397,.late=1,.late_now=true},
        {.fps=120,.slowest_ms=34,.cpu_mhz=1800,.gpu_mhz=850,.heat_c=85,.free_mb=2048,.battery=100,.centivolts=420,.late=119,.late_now=true},
        {.fps=0,.slowest_ms=0,.cpu_mhz=-1,.gpu_mhz=-1,.heat_c=-1,.free_mb=-1,.battery=-1,.centivolts=-1,.late=0,.late_now=false}
    };
    unsigned panels=0,lines=0;
    for(int width=640;width<=720;width+=80)
        for(unsigned i=0;i<sizeof(readings)/sizeof(*readings);i++)
            for(int level=BIRD_STATS_SMALL;level<=BIRD_STATS_LARGE;level++){
                const struct bird_stats_reading *r=&readings[i];
                char words[BIRD_STATS_LINES][40];
                int height=bird_stats_height(level);
                int x=width-BIRD_STATS_W-BIRD_STATS_EDGE;
                if(x<0||x+BIRD_STATS_W>width||height+BIRD_STATS_EDGE>480)return 2;
                bird_stats_text(r,level,words);
                bird_stats_draw(r,level);
                for(int line=0;line<bird_stats_rows[level];line++){
                    unsigned actual=0;
                    uint16_t ink=bird_frame_pixel(!line&&r->late_now?0xffd24a:0xffffff,15);
                    for(int y=BIRD_STATS_EDGE+line*BIRD_STATS_LINE;y<BIRD_STATS_EDGE+(line+1)*BIRD_STATS_LINE;y++)
                        for(int col=0;col<BIRD_STATS_W;col++)
                            actual+=bird_stats_canvas[y*BIRD_STATS_W+col]==ink;
                    unsigned expected=full_ink(words[line]);
                    if(!expected||actual!=expected){
                        fprintf(stderr,"width %d reading %u level %d line %d: %u != %u: %s\n",width,i,level,line,actual,expected,words[line]);
                        return 3;
                    }
                    lines++;
                }
                panels++;
            }
    printf("PASS %u in-memory performance panels, %u complete native text lines on both widths\n",panels,lines);
    return 0;
}
