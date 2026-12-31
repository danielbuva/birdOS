/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Notes list/note rendering; original in-memory notes, no editing or files. */
#include "../../../apps/notes/notes.c"
#include <assert.h>

__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_PRESS,KIT_B};
}
enum {MOVE,SHORT,LONG,RETURN,MODES};
static const char *const names[]={"move","short","long","return"};
static struct kit_list list;
static void prepare(int mode)
{
    memset(&notes,0,sizeof(notes));
    strcpy(notes.name,"Original game");notes.count=3;notes.whole=true;
    strcpy(notes.text[0],"An original short note.");
    strcpy(notes.text[1],"Another ordinary note.");
    for(int i=0;i<20;i++)strcat(notes.text[2],"An original long note. ");
    kit_open_inside(wait_one,NULL);
    list=(struct kit_list){.label=label,.scale=3,.selected=ADD_ROWS};
    list_page(&list);
    if(mode==RETURN)assert(!read_note(0));
}
static void redraw(int mode)
{
    if(mode==MOVE)assert(kit_list_event(&list,(struct kit_event){KIT_PRESS,KIT_DOWN}));
    else if(mode==RETURN)list_page(&list);
    else assert(!read_note(mode==SHORT?0:2));
}
static void verify(int mode)
{
    assert(notes.count==3 && notes.whole && !notes.locked);
    assert(!strcmp(notes.text[0],"An original short note.") && !strcmp(notes.text[1],"Another ordinary note."));
    assert(strlen(notes.text[2])==20*strlen("An original long note. "));
    assert(list.selected==(mode==MOVE?ADD_ROWS+1:ADD_ROWS));
    /* The same complete ink check, outside the marked interval. The canvas
     * pointer stays valid; fetching it for every pixel needlessly fills the
     * bounded QEMU trace, particularly at square size. */
    const uint32_t *canvas=kit_canvas();
    unsigned ink=0;
    for(int y=80;y<KIT_H-76;y++)for(int x=30;x<KIT_W-30;x++)
        ink+=canvas[y*KIT_W+x]==KIT_TEXT;
    assert(ink);
}
int main(int argc,char **argv)
{
    if(argc==4) {
        for(int mode=0;mode<MODES;mode++)if(!strcmp(argv[1],names[mode])) {
            prepare(mode);measure_begin();redraw(mode);measure_end();verify(mode);
            FILE *out=fopen(argv[3],"wb");assert(out);
            assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
            assert(!fclose(out));return 0;
        }
        return 2;
    }
    assert(argc==1);
    static uint32_t saved[KIT_W*KIT_H];
    for(int mode=0;mode<MODES;mode++) {
        prepare(mode);redraw(mode);verify(mode);
        memcpy(saved,kit_canvas(),sizeof(saved));
        if(mode==MOVE||mode==RETURN)list_page(&list);
        else assert(!read_note(mode==SHORT?0:2));
        verify(mode);assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
    }
    printf("Notes %dx%d: four ordinary redraws, exact in-memory notes and raster\n",KIT_W,KIT_H);
    return 0;
}
