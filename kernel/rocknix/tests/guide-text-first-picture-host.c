/* Actual Guide text first picture with the original T3 text fixture.
 * No files, network, decoder, saved position or device. */
#define main guide_ordinary_main
#include "guide-text-ordinary-host.c"
#undef main
#include "first-picture-fixture.h"

static struct kit_event idle(int limit,void *data)
{(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}

int main(int argc,char **argv)
{
    assert(argc==2);
    struct text t={.data=original,.size=sizeof(original)-1};
    char saved[sizeof(original)];memcpy(saved,original,sizeof(original));
    first_picture_begin(argv[1]);
    kit_open_inside(idle,NULL);
    assert(wrap(&t,fitting_size(&t)));
    draw_text(&t,"Original guide.txt",NULL,"B BACK");
    measure_end();
    assert(t.lines==6 && t.heads==2 && t.big==0 && t.top==0);
    assert(!memcmp(saved,original,sizeof(original)));
    /* Inspection must leave shared background rows intact. The final
     * capture still checks the entire picture, including blank rows. */
    unsigned ink=0,footer=0;
    for(int y=0;y<100;y++) {
        const uint32_t *row=kit_read_row(y);
        for(int x=0;x<KIT_W;x++)ink+=row[x]!=KIT_BACK;
    }
    for(int y=KIT_H-24;y<KIT_H;y++) {
        const uint32_t *row=kit_read_row(y);
        for(int x=0;x<KIT_W;x++)footer+=row[x]==KIT_BAR_TEXT;
    }
    assert(ink && footer);
    free(t.line);free(t.head);
    first_picture_capture();
#ifdef KIT_FIRST_PICTURE_PIXELS
    assert(guide_text_first_picture_direct_pixels);
    printf("direct_pixels=%llu\n",(unsigned long long)guide_text_first_picture_direct_pixels);
#endif
    return 0;
}
