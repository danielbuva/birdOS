/* Actual patch information view only, no patch application or downloads. */
#include "../../../apps/patches/patches.c"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static unsigned ink(int y,int end,uint32_t color) {
    unsigned n=0;
    for(int i=y*KIT_W;i<end*KIT_W;i++)n+=kit_canvas()[i]==color;
    return n;
}
static void check(const struct row *r) {
    if(KIT_W>=720)return;
    unsigned about=ink(76,426,KIT_TEXT),quiet=ink(76,426,KIT_QUIET);
    if(*r->page){
        unsigned black=0,white=0;
        for(int y=80;y<240;y++)for(int x=KIT_W-180;x<KIT_W-20;x++){
            uint32_t p=kit_canvas()[y*KIT_W+x];
            black+=p==0;white+=p==0xffffff;
        }
        if(!black||!white||black+white!=160*160){fprintf(stderr,"QR square %u %u\n",black,white);exit(4);}
    }
    kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
    kit_text_wrap(24,80,KIT_W-48,2,KIT_TEXT,r->about);
    unsigned expected=ink(76,426,KIT_TEXT);
    if(about!=expected){fprintf(stderr,"about %u != %u\n",about,expected);exit(5);}
    if(*r->page){
        kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
        int y=kit_text_wrap(24,80,KIT_W-48,2,KIT_QUIET,r->page)+8;
        kit_text_wrap(24,y,KIT_W-48,2,KIT_QUIET,
          "Download the patch there. Put it next to the game with the same file name, and it's added automatically.");
        unsigned wanted=ink(76,426,KIT_QUIET);
        if(quiet!=wanted){fprintf(stderr,"quiet %u != %u\n",quiet,wanted);exit(6);}
    }
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    struct row r={.title="ORIGINAL PATCH"};
    for(int i=0;i<7;i++)strcat(r.about,"Original example change. ");
    strcat(r.about,"Original example change.");
    strcpy(r.page,"example.invalid/original/");
    memset(r.page+strlen(r.page),'a',91-strlen(r.page));r.page[91]=0;
    details_draw(&r);
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    check(&r);
    *r.page=0;
    details_draw(&r);
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    check(&r);
    return fclose(out)!=0;
}
