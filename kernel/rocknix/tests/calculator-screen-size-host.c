/* Original positive expressions and every key; no external input or state. */
#include <stdlib.h>
#define main calculator_program_main
#include "../../../apps/calculator/calculator.c"
#undef main
#include "screen-text-audit.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static FILE *out;
static void capture(void) {
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)exit(3);
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    const char *examples[]={"12+34","1234567890123456789012345","123456789012345678901234567890123456789012345678901234567890123"};
    for(int i=0;i<3;i++){
        screen_text_frame("calculator");
        kit_page("CALCULATOR");
        snprintf(line,sizeof(line),"%s",examples[i]);
        snprintf(above,sizeof(above),"%s =",examples[i]);
        row=3;column=4;
        for(int r=0;r<ROWS;r++)for(int c=0;c<COLUMNS;c++)key(r,c);
        display();kit_help("A SELECT  X DELETE  Y =  SELECT AC  B BACK");screen_text_report("calculator",i);capture();
        kit_page("CALCULATOR");
        kit_text(40,82,1,KIT_QUIET,above);
        kit_text(40,116,1,KIT_TEXT,line);capture();
    }
    return fclose(out)!=0;
}
