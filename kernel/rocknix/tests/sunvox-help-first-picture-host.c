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

int SDL_GetRenderDrawColor(SDL_Renderer *renderer,Uint8 *r,Uint8 *g,Uint8 *b,Uint8 *a)
{
    assert(!renderer);
    *r=fake_r;*g=fake_g;*b=fake_b;*a=fake_a;
    return 0;
}
int SDL_SetRenderDrawColor(SDL_Renderer *renderer,Uint8 r,Uint8 g,Uint8 b,Uint8 a)
{
    assert(!renderer);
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
    written+=(uint64_t)rect->w*(unsigned)rect->h;
#endif
    uint32_t *canvas=kit_canvas();
    for(int y0=rect->y;y0<rect->y+rect->h;y0++)
        for(int x0=rect->x;x0<rect->x+rect->w;x0++) canvas[y0*KIT_W+x0]=color;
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
    assert(written>0);
    printf("direct_pixels=%llu\n",(unsigned long long)written);
#else
    (void)written;
#endif
    return 0;
}
