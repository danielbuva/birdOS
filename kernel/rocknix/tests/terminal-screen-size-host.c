/* Only original Terminal help panels, never a shell or a PTY. */
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
static bool typing, control;
static int back;
#include "../../../apps/terminal/terminal-layout.h"
#include "../../../apps/terminal/terminal-help.h"
#include "screen-text-audit.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static unsigned ink(void) {
    unsigned n=0;
    for(int i=0;i<KIT_W*KIT_H;i++) {
        uint32_t p=kit_canvas()[i];
        n+=p!=KIT_BACK && p!=KIT_PANEL;
    }
    return n;
}
static unsigned reference(int mode) {
    char text[96];
    if(mode==2)snprintf(text,sizeof(text),kit_word("%d LINES BACK   R2 DOWN   L2 UP   B GO TO END"),15);
    else if(mode==3)snprintf(text,sizeof(text),"%s",kit_word("CTRL: PRESS ANOTHER KEY   L1 CANCEL"));
    else snprintf(text,sizeof(text),"%s",kit_word(mode==0?"A TYPE  B DELETE  START ENTER  X LIST  Y SHIFT  SELECT HIDE":"A ENTER  B ESC  Y CTRL+C  X LIST  SELECT KEYS  MENU EXIT"));
    uint32_t color=mode>=2?KIT_ACTIVE:KIT_QUIET;
    kit_fill(0,0,KIT_W,KIT_H,KIT_PANEL);
    if(kit_hint_width(text)<=KIT_W){
        kit_hint_center(0,KIT_W,100,color,KIT_PANEL,text);
        return ink();
    }
    char *best=NULL;
    int width=KIT_W+1;
    for(char *split=text;(split=strstr(split,"  "));){
        char *right=split+2;while(*right==' ')right++;
        char saved=*split;*split=0;
        int left_width=kit_hint_width(text),right_width=kit_hint_width(right);
        *split=saved;
        int widest=left_width>right_width?left_width:right_width;
        if(*right && widest<width){best=split;width=widest;}
        split=right;
    }
    if(!best || width>KIT_W)return 0;
    *best++=0;while(*best==' ')best++;
    kit_hint_center(0,KIT_W,100,color,KIT_PANEL,text);
    unsigned n=ink();
    kit_fill(0,0,KIT_W,KIT_H,KIT_PANEL);
    kit_hint_center(0,KIT_W,100,color,KIT_PANEL,best);
    n+=ink();
    return n;
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    assert(ROWS==(KIT_TALL ? 45 : 30));
    assert(COLUMNS==90 && KIT_W/8<=COLUMNS);
    static const int expected[3][2][2] = {
        {{19,28},{11,17}}, /* original 720×480 */
        {{17,26},{10,16}}, /* narrow 640×480 */
        {{27,41},{20,31}}, /* synthetic square */
    };
    unsigned shape=KIT_TALL?2:KIT_NARROW?1:0;
    for(int keyboard=0;keyboard<2;keyboard++)
        for(int tiny=0;tiny<2;tiny++){
            int rows=terminal_rows(keyboard,HELP_H,tiny);
            assert(rows==expected[shape][keyboard][tiny] && rows<=ROWS);
        }
    for(int i=0;i<4;i++){
        kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
        typing=i!=1;back=i==2?15:0;control=i==3;
        screen_text_frame("terminal help");
        screen_text_box(0,typing?KEYS_Y-HELP_H:KIT_H-HELP_H,KIT_W,HELP_H);
        draw_help();
        screen_text_report("terminal",i);
        if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
        if(KIT_NARROW || KIT_TALL){
            unsigned actual=ink(),expected=reference(i);
            if(actual!=expected){fprintf(stderr,"hint %d: %u != %u\n",i,actual,expected);return 4;}
        }
    }
    typing=false;back=2000;control=false;  /* existing retained-line limit */
    screen_text_frame("terminal long history");
    screen_text_box(0,KIT_H-HELP_H,KIT_W,HELP_H);
    draw_help();
    screen_text_report("terminal",4);
    return fclose(out)!=0;
}
