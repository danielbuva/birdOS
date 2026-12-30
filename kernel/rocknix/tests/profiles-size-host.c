/* Actual Profiles list drawing only, entirely original in-memory persons. */
#define main profiles_program_main
#include "../../../tools/system/bird-players.c"
#undef main
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
int main(int argc,char **argv){
    if(argc!=2)return 2;
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    people[0]=(struct person){.id="1",.name="Original Player",.kind=PLAYER};
    people[1]=(struct person){.id="2",.name="Original Child",.kind=KID};
    people[2]=(struct person){.id="3",.name="我的原创角色我的原创角色我的原创",.kind=REMOVED};
    people_count=3;
    strcpy(now,"1");
    struct kit_list list={.label=label,.value=value,.scale=KIT_W<720?2:0,.margin=KIT_W<720?12:0};
    fill_rows();
    for(int i=0;i<item_count();i++){
        list.selected=i;profiles_picture(&list);
        if(KIT_W<720){
            static uint32_t saved[KIT_W*KIT_H];
            memcpy(saved,kit_canvas(),sizeof(saved));
            char v[64];snprintf(v,sizeof(v),"%s",value(NULL,i)?value(NULL,i):"");
            const char *name=label(NULL,i);
            if(kit_text_width(name,2)+(*v?kit_text_width(v,2)+12:0)>KIT_W-48) return 5;
            kit_fill(0,0,KIT_W,KIT_H,KIT_ACTIVE);
            int y=80+i*32;
            kit_text(24,y+7,2,KIT_ACTIVE_TEXT,name);
            if(*v)kit_text_right(KIT_W-24,y+7,2,KIT_ACTIVE_TEXT,v);
            for(int r=y;r<y+28;r++)
                if(memcmp(saved+r*KIT_W+12,kit_canvas()+r*KIT_W+12,(KIT_W-24)*4U))return 6;
            memcpy(kit_canvas(),saved,sizeof(saved));
        }
        if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    }
    return fclose(out)!=0;
}
