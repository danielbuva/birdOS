/* Actual system list with original valid in-memory compound choices. */
#define main picture_program_main
#include "../../../apps/picture/picture.c"
#undef main
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static unsigned ink(const uint32_t *pixels,int y,int end,uint32_t color) {
    unsigned n=0;
    for(int i=y*KIT_W;i<end*KIT_W;i++)n+=pixels[i]==color;
    return n;
}
static void check_rows(void) {
    if(KIT_W>=720)return;
    static uint32_t saved[KIT_W*KIT_H];
    memcpy(saved,kit_canvas(),sizeof(saved));
    for(int r=1;r<=2;r++){
        char value[64];snprintf(value,sizeof(value),"%s",list_value(NULL,r));
        if(!*value||kit_text_width(value,2)>KIT_W-124)exit(5);
        int y=80+r*44;
        uint32_t name_color=r==list.selected?KIT_ACTIVE_TEXT:KIT_TEXT;
        uint32_t value_color=r==list.selected?KIT_ACTIVE_TEXT:KIT_QUIET;
        uint32_t back=r==list.selected?KIT_ACTIVE:KIT_BACK;
        kit_fill(0,0,KIT_W,KIT_H,back);
        kit_text(62,82,2,name_color,list_label(NULL,r));
        kit_text_right(KIT_W-62,98,2,value_color,value);
        for(int row=80;row<120;row++){
            if(memcmp(saved+(y+row-80)*KIT_W+50,kit_canvas()+row*KIT_W+50,(KIT_W-100)*4U)){
                fprintf(stderr,"compound row %d differs\n",r);exit(6);
            }
        }
    }
    memcpy(kit_canvas(),saved,sizeof(saved));
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    for(int i=0;i<ALL;i++){
        if(!strcmp(all[i].folder,"ARDUBOY"))shown[0]=i;
        if(!strcmp(all[i].folder,"SUPERVISION"))shown[1]=i;
    }
    systems=2;
    now.data="arduboy.ratio=full\narduboy.integerscale=1\narduboy.smooth=1\nsupervision.ratio=squarepixel\nsupervision.integerscale=1\nsupervision.smooth=1\n";
    usual.data="";
    look.data="glow scanlines ARDUBOY\noff off SUPERVISION\n";
    list=(struct kit_list){.count=3,.label=list_label,.value=list_value,.selected=1};
#if KIT_NARROW
    list.stack_long_value=true;
#endif
    at=SYSTEMS;draw("");
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    check_rows();
    if(!kit_list_event(&list,(struct kit_event){KIT_PRESS,KIT_DOWN})||list.selected!=2)return 4;
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    check_rows();
    draw("");
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    check_rows();
    return fclose(out)!=0;
}
