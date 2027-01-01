/* Actual shortcuts renderer, in-memory valid button assignments only. */
#define main shortcuts_program_main
#include "../../../apps/shortcuts/shortcuts.c"
#undef main
#include <assert.h>
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static unsigned ink(int y,int h,uint32_t color) {
    unsigned n=0;
    for(int i=y*KIT_W;i<(y+h)*KIT_W;i++)n+=kit_canvas()[i]==color;
    return n;
}
static void check(void) {
    int r=list.selected,h=list.scale==3?44:32;
    int y=list.y+(r-list.top)*h, baseline=80+(h-4-7*list.scale)/2;
    const char *name=label(NULL,r);
    char v[64];snprintf(v,sizeof(v),"%s",value(NULL,r));
    if(kit_text_width(name,list.scale)+kit_text_width(v,list.scale)+6*list.scale>KIT_W-124){
        fprintf(stderr,"row %d %s / %s\\n",r,name,v);exit(4);
    }
    unsigned actual=ink(y,h-4,KIT_ACTIVE_TEXT);
    kit_fill(0,0,KIT_W,KIT_H,KIT_ACTIVE);
    kit_text(20,baseline,list.scale,KIT_ACTIVE_TEXT,name);
    unsigned expected=ink(80,h-4,KIT_ACTIVE_TEXT);
    kit_fill(0,0,KIT_W,KIT_H,KIT_ACTIVE);
    kit_text(20,baseline,list.scale,KIT_ACTIVE_TEXT,v);
    expected+=ink(80,h-4,KIT_ACTIVE_TEXT);
    if(actual!=expected){fprintf(stderr,"row %d: %u != %u\\n",r,actual,expected);exit(5);}
}
static void label_reference(void) {
    const int holds[]={KIT_SELECT,KIT_L3,KIT_R3};
    char expected[24];
    for(unsigned i=0;i<sizeof(holds)/sizeof(*holds);i++) {
        chosen[0]=holds[i];
        assert(!strcmp(value(NULL,0),button[pad_of(holds[i])].label));
        chosen[1]=0;assert(!strcmp(value(NULL,1),"NONE"));
        for(int j=0;j<PADS;j++) if(button[j].code!=holds[i]) {
            chosen[1]=button[j].code;
            snprintf(expected,sizeof(expected),"%s + %s",button[pad_of(holds[i])].label,button[j].label);
            assert(!strcmp(value(NULL,1),expected));
        }
    }
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    label_reference();
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    usual();
    for(int i=0;i<2;i++){
        if(i)chosen[6]=KIT_DOWN;
        list=(struct kit_list){.scale=SHORTCUT_SCALE,.count=ACTIONS,.label=label,.value=value};
        for(int r=0;r<ACTIONS;r++){
            list.selected=r;draw("");
            if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
            int height=list.scale==3?44:32;
            int y=list.y+(list.selected-list.top)*height;
            if(KIT_TALL) {
                /* Every original action is visible; no new scale or scrollbar. */
                if(list.top || list.rows<ACTIONS || list.scale!=3 || list.y+ACTIONS*height>KIT_H-84)return 6;
            }
            printf("%d %d\n",y,height);
            if(KIT_W<720)check();
        }
    }
    return fclose(out)!=0;
}
