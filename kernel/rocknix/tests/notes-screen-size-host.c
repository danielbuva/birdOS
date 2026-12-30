/* Render original synthetic notes directly; no editing or file operations. */
#define main notes_program_main
#include "../../../apps/notes/notes.c"
#undef main
#include "screen-text-audit.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_PRESS,KIT_B};
}
static FILE *out;
static void capture(void) {
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)exit(3);
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    strcpy(notes.text[0],"An original short note.");
    for(int n=0;n<10;n++)strcat(notes.text[1],"abcdefghijklmnopqrstuvw ");
    for(int n=0;n<20;n++)strcat(notes.text[2],"abcdefghijklmnopqrstuvw ");
    for(int i=0;i<3;i++){
        screen_text_frame("note");read_note(i);screen_text_report("notes",i);capture();
        kit_page("NOTE");
        kit_text_wrap(50,80,KIT_W-100,1,KIT_TEXT,notes.text[i]);
        capture();
    }
    return fclose(out)!=0;
}
