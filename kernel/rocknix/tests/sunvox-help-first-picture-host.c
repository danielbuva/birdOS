/* Actual SunVox help overlay through a fake in-memory rectangle sink.
 * No SDL session, graphics driver, renderer setup, audio or application. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "bird-kit.h"
#ifdef BIRD_DEVICE_NO_STICKS
#define BIRD_PAD_SWITCH
#endif
#include "../../../apps/sunvox/pad.c"
#include "first-picture-fixture.h"

static Uint8 fake_r=11,fake_g=22,fake_b=33,fake_a=44;
static uint64_t written;
#ifdef KIT_FIRST_PICTURE_PIXELS
static unsigned color_sets, fills;
#endif

int SDL_GetRenderDrawColor(SDL_Renderer *renderer,Uint8 *r,Uint8 *g,Uint8 *b,Uint8 *a)
{
    assert(!renderer);
    *r=fake_r;*g=fake_g;*b=fake_b;*a=fake_a;
    return 0;
}
int SDL_SetRenderDrawColor(SDL_Renderer *renderer,Uint8 r,Uint8 g,Uint8 b,Uint8 a)
{
    assert(!renderer);
#ifdef KIT_FIRST_PICTURE_PIXELS
    color_sets++;
#endif
    fake_r=r;fake_g=g;fake_b=b;fake_a=a;
    return 0;
}
int SDL_GetRendererOutputSize(SDL_Renderer *renderer,int *w,int *h)
{
    assert(!renderer);
    *w=KIT_W;*h=KIT_H;
    return 0;
}
int SDL_RenderFillRect(SDL_Renderer *renderer,const SDL_Rect *rect)
{
    assert(!renderer && rect && rect->w>0 && rect->h>0);
    assert(rect->x>=0 && rect->x+rect->w<=KIT_W && rect->y>=0 && rect->y+rect->h<=KIT_H);
    uint32_t color=((uint32_t)fake_r<<16)|((uint32_t)fake_g<<8)|fake_b;
#ifdef KIT_FIRST_PICTURE_PIXELS
    fills++;
    written+=(uint64_t)rect->w*(unsigned)rect->h;
#endif
    uint32_t *canvas=kit_canvas();
    for(int y0=rect->y;y0<rect->y+rect->h;y0++)
        for(int x0=rect->x;x0<rect->x+rect->w;x0++) canvas[y0*KIT_W+x0]=color;
    return 0;
}
static int batches;
int SDL_RenderFillRects(SDL_Renderer *renderer,const SDL_Rect *rects,int count)
{
    assert(count>0 && count<=128 && rects);
    batches++;
    for(int i=0;i<count;i++) SDL_RenderFillRect(renderer,rects+i);
    return 0;
}

int main(int argc,char **argv)
{
    assert(argc==2);
    kit_open_inside(NULL,NULL);
    kit_fill(0,0,KIT_W,KIT_H,0x254366);
    help=1;
    first_picture_begin(argv[1]);
    draw_overlay(NULL);
    measure_end();
    assert(width==KIT_W && height==KIT_H);
#ifdef BIRD_HELP_CHECK
    if (runs) {
        assert(batches==1+(runs+127)/128);
        first_picture_capture();
        return 0;
    }
#endif
    assert(batches==16);
    assert(fake_r==11 && fake_g==22 && fake_b==33 && fake_a==44);
    uint32_t *canvas=kit_canvas();
    const int top=KIT_H/2-(int)(sizeof help_lines/sizeof *help_lines)*11;
    for(unsigned i=0;i<sizeof help_lines/sizeof *help_lines;i++){
        unsigned ink=0;
        for(int yy=top+(int)i*22;yy<top+(int)i*22+14;yy++)
            for(int xx=KIT_W/2-216;xx<KIT_W/2+216;xx++) ink+=canvas[yy*KIT_W+xx]==0xffffff;
        assert(!!ink==!!help_lines[i][0]);
    }
    assert(canvas[0]==0x254366 && canvas[KIT_W*KIT_H-1]==0x254366);
    first_picture_capture();
#ifdef KIT_FIRST_PICTURE_PIXELS
    /* The D-pad page has one fewer line and more text in each shortcut. */
#ifdef BIRD_PAD_SWITCH
    assert(written==185804 && fills==1918 && color_sets==4 && batches==16);
#else
    assert(written==196032 && fills==1879 && color_sets==4 && batches==16);
#endif
    printf("direct_pixels=%llu\n",(unsigned long long)written);
#else
    (void)written;
#endif
#ifdef KIT_FIRST_PICTURE_PIXELS
    /* Check the ordinary pointer in the separately run profile fixture,
     * outside the measured help interval and saved raster. This keeps the
     * bounded instruction trace limited to the help page. */
    kit_fill(0,0,KIT_W,KIT_H,0x254366);
    x=20; y=20; help=0;
    color_sets=fills=0;
    draw_overlay(NULL);
    assert(fake_r==11 && fake_g==22 && fake_b==33 && fake_a==44);
    assert(fills==30 && color_sets==31);
    for(int yy=0;yy<KIT_H;yy++)
        for(int xx=0;xx<KIT_W;xx++) {
            uint32_t expected=0x254366;
            int row=yy-20, column=xx-20;
            if(row>=0 && row<16) {
                int wide=row<12?row+1:(16-row)*2;
                if(column>=0 && column<=wide) expected=0;
                if(row>0 && row<15 && column>0 && column<wide)
                    expected=0xffffff;
            }
            assert(canvas[yy*KIT_W+xx]==expected);
        }
#endif
    return 0;
}
