/* V3: actual Guide bitmap page paint with original synthetic pixels.
 * No decoder, network, saved reading position or document I/O. */
#include "../../../apps/guide/guide.c"
#include <assert.h>
#include "first-picture-fixture.h"

static struct kit_event no_input(int limit,void *data)
{
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static uint32_t pattern(int x,int y)
{
    return 0x00400000U|((uint32_t)(y%17)<<10)|(uint32_t)x;
}
int main(int argc,char **argv)
{
    assert(argc==2);
    struct pages p={.count=30,.page=0,.width=KIT_W+36,.height=VIEW+58};
    p.pixels=malloc((size_t)p.width*p.height*4);assert(p.pixels);
    /* Original fixed repeated rows, construction outside the first paint. */
    for(int y=0;y<p.height;y++) {
        uint32_t *to=p.pixels+(size_t)y*p.width;
        if(y<17)for(int x=0;x<p.width;x++)to[x]=pattern(x,y);
        else memcpy(to,p.pixels+(size_t)(y%17)*p.width,(size_t)p.width*4);
    }
    pages_clamp(&p);
    first_picture_begin(argv[1]);
    kit_open_inside(no_input,NULL);
    pages_draw(&p,"Original guide.pdf","B BACK");
    measure_end();
    const uint32_t *pixels=kit_canvas();
    for(int y=0;y<VIEW;y++)for(int x=0;x<KIT_W;x++)
        assert(pixels[(size_t)y*KIT_W+x]==pattern(x,y));
    free(p.pixels);
    first_picture_capture();
#ifdef KIT_FIRST_PICTURE_PIXELS
    assert(guide_first_picture_direct_pixels==(uint64_t)KIT_W*VIEW);
    printf("direct_pixels=%llu\n",(unsigned long long)guide_first_picture_direct_pixels);
#endif
    return 0;
}
