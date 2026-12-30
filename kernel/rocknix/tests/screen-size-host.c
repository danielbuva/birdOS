/* Screen colors app display only; no register access or settings writes. */
#define main screen_program_main
#include "../../../apps/screen/screen.c"
#undef main
#include "screen-text-audit.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static unsigned ink(int y, int h, uint32_t color) {
    unsigned n=0;
    for(int i=y*KIT_W;i<(y+h)*KIT_W;i++)n+=kit_canvas()[i]==color;
    return n;
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    list=(struct kit_list){.count=SETTINGS,.label=label,.value=value};
    int audit_state=0;
    for(int r=0;r<SETTINGS;r++)for(int v=0;v<setting_count[r];v++){
        list.selected=r;screen.value[r]=v;
        screen_text_frame("screen setting");draw(NULL);screen_text_report("screen",audit_state++);
        if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
        if(KIT_W<720){
            if(kit_text_width(label(NULL,r),3)+kit_text_width(value(NULL,r),3)+18>KIT_W-124)return 4;
            unsigned actual=ink(80+r*44,40,KIT_ACTIVE_TEXT);
            kit_fill(0,0,KIT_W,KIT_H,KIT_ACTIVE);
            kit_text(20,89,3,KIT_ACTIVE_TEXT,label(NULL,r));
            unsigned expected=ink(80,40,KIT_ACTIVE_TEXT);
            kit_fill(0,0,KIT_W,KIT_H,KIT_ACTIVE);
            kit_text(20,89,3,KIT_ACTIVE_TEXT,value(NULL,r));
            expected+=ink(80,40,KIT_ACTIVE_TEXT);
            if(actual!=expected){fprintf(stderr,"row %d choice %d: %u != %u\n",r,v,actual,expected);return 5;}
        }
    }
    return fclose(out)!=0;
}
