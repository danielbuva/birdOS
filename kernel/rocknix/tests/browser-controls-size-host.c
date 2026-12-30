/* The actual standalone controls display, not the webview or network. */
#include <stdlib.h>
#include <stdio.h>
#include "../../../apps/browser/controls.h"
#include "screen-text-audit.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_PRESS,KIT_B};
}
static unsigned ink(int y,uint32_t color) {
    unsigned n=0;
    for(int i=y*KIT_W;i<(y+24)*KIT_W;i++)n+=kit_canvas()[i]==color;
    return n;
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    screen_text_frame("browser controls");show_buttons();screen_text_report("browser",0);
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    if(KIT_NARROW || KIT_TALL){
        static const char *const browser_controls[][2] = BROWSER_CONTROLS;
        unsigned actual[10][2];
        for(int i=0;i<10;i++){
            int y=84+(KIT_H-480)/2+i*32;
            actual[i][0]=ink(y,KIT_ACTIVE);
            actual[i][1]=ink(y,KIT_TEXT);
            if(CONTROL_X+kit_text_width(browser_controls[i][0],2)>CAPTION_X ||
               CAPTION_X+kit_text_width(browser_controls[i][1],2)>KIT_W){
                fprintf(stderr,"Row %d widths %d %d\n",i,kit_text_width(browser_controls[i][0],2),kit_text_width(browser_controls[i][1],2));return 4;
            }
        }
        for(int i=0;i<10;i++)for(int c=0;c<2;c++){
            uint32_t color=c?KIT_TEXT:KIT_ACTIVE;
            kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
            kit_text(20,100,2,color,browser_controls[i][c]);
            if(ink(100,color)!=actual[i][c]){
                fprintf(stderr,"Row %d column %d lost ink\n",i,c);return 5;
            }
        }
    }
    return fclose(out)!=0;
}
