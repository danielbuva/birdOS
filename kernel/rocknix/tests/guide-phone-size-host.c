/* Actual Guide phone instructions display with fictional text and URL only. */
#include "../../../apps/guide/guide.c"
#include "screen-text-audit.h"
#include <assert.h>
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static unsigned ink(int x,int top,int end,uint32_t color) {
    unsigned n=0;
    for(int y=top;y<end;y++)for(int col=x;col<KIT_W;col++)n+=kit_canvas()[y*KIT_W+col]==color;
    return n;
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    char text[400];
    static const char *types[]={"text file","text, PDF or EPUB"};
    const char *stem="Original Fictional Game With an Extended Title for the Test";
    for(int i=0;i<2;i++){
        snprintf(text,sizeof(text),"Scan to search on your phone. Save a %s as \"%.60s\" in MEDIA/Read/Guides, with File sharing or a computer.",types[i],stem);
        screen_text_frame("guide phone");
        phone_heading("Search on your phone","https://example.invalid/original");
        phone_instructions(text);
        screen_text_report("guide",i);
        if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
        if(KIT_W<720){
            unsigned actual=ink(354,80,426,KIT_TEXT);
            kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
            int end=kit_text_wrap(24,84,KIT_W-48,2,KIT_TEXT,text);
            if(end>=426||actual!=ink(24,80,426,KIT_TEXT)){
                fprintf(stderr,"phone instructions %u != %u\n",actual,ink(24,80,426,KIT_TEXT));return 4;
            }
        }
    }
    char lines[4096];int n=0;
    for(int i=0;i<60;i++)n+=snprintf(lines+n,sizeof(lines)-n,"Original guide line %02d, made for this test.\n",i+1);
    struct text view={.data=lines,.size=n};
    for(int big=0;big<=1;big++){
        assert(wrap(&view,big));
        assert(view.rows==(KIT_H-28)/(big?24:16));
        screen_text_frame("guide reader");
        draw_text(&view,"Original guide.txt",NULL,"B BACK");
        screen_text_report("guide",2+big);
        assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
    }
    free(view.line);free(view.head);
    return fclose(out)!=0;
}
