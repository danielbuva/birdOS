/* Normal protocol list display only; Back, no package operations. */
#define main bird_ask_main
#include "../../../apps/kit/bird-ask.c"
#undef main
static FILE *out;
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;
    if(KIT_W<720){
        static uint32_t saved[KIT_W*KIT_H];
        memcpy(saved,kit_canvas(),sizeof(saved));
        kit_fill(0,0,KIT_W,KIT_H,KIT_ACTIVE);
        kit_text(62,87,2,KIT_ACTIVE_TEXT,"Java phone games");
        kit_text_right(KIT_W-62,87,2,KIT_ACTIVE_TEXT,"NOT INSTALLED");
        for(int y=80;y<108;y++)
            if(memcmp(saved+y*KIT_W+50,kit_canvas()+y*KIT_W+50,(KIT_W-100)*4U))exit(5);
        memcpy(kit_canvas(),saved,sizeof(saved));
    }
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)exit(3);
    return (struct kit_event){KIT_PRESS,KIT_B};
}
int main(int argc,char **argv){
    if(argc!=2)return 2;
    out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    char *fields[]={"list","ADD OR DELETE EMULATORS","A SELECT   X ADD 2   B BACK","0",
        "Java phone games","NOT INSTALLED","Nintendo DS","SELECTED","Game Boy","ON CARD"};
    for(int i=0;i<10;i++)rows[i]=fields[i];
    if(screen(10)!=1)return 4;
    return fclose(out)!=0;
}
