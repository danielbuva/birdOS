/* Q6e: exercise actual Calculator entry until its first requested wait,
 * using the kit's in-memory display inside an ordinary Back/QUIT owner. */
#include <assert.h>
#include <stdint.h>
#include "../../../apps/kit/bird-kit.h"

static unsigned opens, pages, helpers, fills, labels, widths, rights, waits, closes;
static struct kit_event no_input(int limit,void *data){
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static bool open_fixture(int flags){
    assert(flags==0);opens++;
    kit_open_inside(no_input,NULL);
    return true;
}
static void page_fixture(const char *title){pages++;kit_page(title);}
static void help_fixture(const char *text){helpers++;kit_help(text);}
static void fill_fixture(int x,int y,int w,int h,uint32_t c){fills++;kit_fill(x,y,w,h,c);}
static void text_fixture(int x,int y,int scale,uint32_t c,const char *text){
    labels++;kit_text(x,y,scale,c,text);
}
static int width_fixture(const char *text,int scale){widths++;return kit_text_width(text,scale);}
static void right_fixture(int x,int y,int scale,uint32_t c,const char *text){
    rights++;kit_text_right(x,y,scale,c,text);
}
static struct kit_event wait_fixture(int timeout){
    assert(timeout==-1);waits++;
    assert(opens==1 && pages==1 && helpers==1 && fills==21 && labels==20 && widths==20 && rights==2);
    uint32_t *pixels=kit_canvas();
    unsigned ink=0;
    for(int y=116;y<160;y++)for(int x=499;x<664;x++)ink+=pixels[y*KIT_W+x]==KIT_TEXT;
    assert(ink); /* initial zero value visibly drawn before waiting */
    return (struct kit_event){KIT_QUIT,0};
}
static void close_fixture(void){closes++;}

#define main calculator_entry
#define kit_open open_fixture
#define kit_page page_fixture
#define kit_help help_fixture
#define kit_fill fill_fixture
#define kit_text text_fixture
#define kit_text_width width_fixture
#define kit_text_right right_fixture
#define kit_wait_press wait_fixture
#define kit_close close_fixture
#include "../../../apps/calculator/calculator.c"
#undef main

int main(void){
    assert(!calculator_entry());
    assert(waits==1 && closes==1);
    printf("PASS initial page: %u keys, %u explicit fills, %u value lines, first wait only after visible zero\n",
           labels,fills,rights);
    return 0;
}
