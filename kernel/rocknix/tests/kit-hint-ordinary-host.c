/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual shared button-hint renderer through the kit's native include. */
#include "../../../apps/kit/bird-kit.c"
#include <assert.h>

static struct kit_event wait_one(int limit,void *data)
{
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}

int main(void)
{
    kit_open_inside(wait_one,NULL);
    const struct {const char *line;int size;} tokens[]={
        {"A OPEN",1},{"L1 R1 NEXT",2},{"START MENU",5},{"SELECT ITEM",6},
        {"DPAD PAN",4},{"DPADV YEAR",5},{"DPADH MONTH",5}};
    for(unsigned i=0;i<sizeof(tokens)/sizeof(*tokens);i++) assert(hint_name(tokens[i].line)==tokens[i].size);
    const uint32_t bg=0,button=0x303030,ink=0xf0f0f0,muted=0x606060;
    for(int axis=0;axis<=2;axis++) {
        kit_fill(0,0,KIT_W,KIT_H,bg);
        hint_dpad(80,80,button,bg,ink,axis);
        const uint32_t *pixels=kit_canvas();
        assert(pixels[86*KIT_W+91]==ink);
        assert(pixels[81*KIT_W+91]==(axis==2?muted:ink));
        assert(pixels[86*KIT_W+85]==(axis==1?muted:ink));
        for(int y=0;y<KIT_H;y++) for(int x=0;x<KIT_W;x++)
            if(x<80||x>=104||y<75||y>=99) assert(pixels[y*KIT_W+x]==bg);
    }
    const char *const lines[]={"A OPEN   B BACK","L1 R1 NEXT","M + DPAD PAN","DPADV YEAR   DPADH MONTH"};
    for(int pad=0;pad<2;pad++) {
        hint_layout=layout_row(pad?PAD_PLAYSTATION:PAD_NINTENDO,STYLE_PLAIN);
        for(unsigned i=0;i<sizeof(lines)/sizeof(*lines);i++) {
            int left,right;
            hint_span(lines[i],&left,&right);
            kit_fill(0,0,KIT_W,KIT_H,bg);
            hint_draw(100,150,ink,bg,button,ink,lines[i]);
            unsigned visible=0;
            for(int y=0;y<KIT_H;y++) for(int x=0;x<KIT_W;x++)
                if(kit_canvas()[y*KIT_W+x]!=bg) {
                    assert(x>=100+left && x<100+right);
                    ++visible;
                }
            assert(visible>0);
        }
    }
    puts("button hints: seven tokens, three axis drawings, eight measured renderings");
    return 0;
}
