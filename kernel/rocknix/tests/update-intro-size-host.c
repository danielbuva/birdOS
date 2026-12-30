/* Display only, not an updater. */
#define main bird_ask_main
#include "../../../apps/kit/bird-ask.c"
#undef main
static FILE *out;
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;
    if(KIT_W<720){
        static uint32_t saved[KIT_W*KIT_H];
        memcpy(saved,kit_canvas(),sizeof(saved));
        kit_page(preview_words[0].title);
        int y=kit_text_wrap(50,110,KIT_W-100,2,KIT_TEXT,preview_words[0].first);
        int end=kit_text_wrap(50,y+20,KIT_W-100,2,KIT_QUIET,preview_words[0].second);
        if(end>420)exit(5);
        kit_help(preview_help);
        if(memcmp(saved,kit_canvas(),sizeof(saved)))exit(6);
    }
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)exit(3);
    return (struct kit_event){KIT_PRESS,KIT_B};
}
int main(int argc,char **argv){
    if(argc!=2)return 2;
    out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    rows[0]="preview";rows[1]="update";
    if(screen(2)!=1)return 4;
    return fclose(out)!=0;
}
