/* Actual watch-title display only. No player, playlist, network or writes. */
#define main tv_program_main
#include "../../../apps/tv/app.c"
#undef main
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static unsigned ink(void) {
    unsigned n=0;
    for(int i=80*KIT_W;i<(KIT_H-20)*KIT_W;i++)n+=kit_canvas()[i]==KIT_TEXT;
    return n;
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    char long_name[160];
    memset(long_name,'A',159);long_name[159]=0;
    const char *titles[]={"Original Station","Original Fictional Channel Name Extra",long_name,
        "Original station 東京 日本語 가나다 abc Original Example"};
    for(int i=0;i<4;i++){
        watch_picture(titles[i]);
        if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
        if(KIT_NARROW || KIT_TALL){
            unsigned actual=ink();
            kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
            kit_text_wrap(24,100,KIT_W-48,3,KIT_TEXT,titles[i]);
            if(actual!=ink()){fprintf(stderr,"title %d %u != %u\n",i,actual,ink());return 4;}
        }
    }
    return fclose(out)!=0;
}
