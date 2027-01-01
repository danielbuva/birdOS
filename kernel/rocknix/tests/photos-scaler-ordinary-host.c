/* Actual Photos scaler, original RGB rows. Independent area reference;
 * allocation/dispatch observation covers scaler_open/row/close only. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <sys/resource.h>
#include "decode.h"
static int active;
static size_t allocations, allocation_bytes;
void *__real_malloc(size_t);
void *__real_calloc(size_t,size_t);
void *__wrap_malloc(size_t n) { if(active){allocations++;allocation_bytes+=n;}return __real_malloc(n); }
void *__wrap_calloc(size_t n,size_t b) { if(active){allocations++;allocation_bytes+=n*b;}return __real_calloc(n,b); }
__attribute__((noinline,used)) void measure_begin(void){__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void){__asm__ volatile("" ::: "memory");}
static uint32_t sample(int x,int y)
{
    return (uint32_t)((x*17+y*31)&255)<<16 | (uint32_t)((x*7+y*13+128)&255)<<8 | (uint32_t)((x*3+y*19+255)&255);
}
static void orient(int x,int y,int w,int h,int orientation,int turn,int *ox,int *oy)
{
    int dx=x,dy=y;
    switch(orientation){
    case 2:dx=w-1-x;break;case 3:dx=w-1-x;dy=h-1-y;break;case 4:dy=h-1-y;break;
    case 5:dx=y;dy=x;break;case 6:dx=h-1-y;dy=x;break;case 7:dx=h-1-y;dy=w-1-x;break;case 8:dx=y;dy=w-1-x;break;
    }
    if(orientation>4){int t=w;w=h;h=t;}
    while(turn--){int t=dx;dx=h-1-dy;dy=t;t=w;w=h;h=t;}
    *ox=dx;*oy=dy;
}
static uint32_t reference(const uint8_t *rgb,int iw,int ih,int ow,int oh,int x,int y)
{
    if(iw==ow&&ih==oh)return sample(x,y);
    int x0=x*iw*256/ow,x1=(x+1)*iw*256/ow,y0=y*ih*256/oh,y1=(y+1)*ih*256/oh;
    if(x1<=x0)x1=x0+1;
    uint32_t value=0;
    for(int c=0;c<3;c++){
        uint64_t sum=0;
        for(int j=y0/256;j<=(y1-1)/256;j++){
            int wy=(y1<(j+1)*256?y1:(j+1)*256)-(y0>j*256?y0:j*256);
            uint64_t a=0;
            for(int i=x0/256;i<=(x1-1)/256;i++){
                int wx=(x1<(i+1)*256?x1:(i+1)*256)-(x0>i*256?x0:i*256);
                a+=(uint64_t)rgb[((size_t)j*iw+i)*3+c]*wx;
            }
            sum+=(a*256/(x1-x0))*wy;
        }
        uint64_t by=((UINT64_C(1)<<32)+(uint64_t)(y1-y0)*128)/((uint64_t)(y1-y0)*256);
        uint64_t pixel=(sum*by+(UINT64_C(1)<<31))>>32;
        value=value<<8|(uint32_t)(pixel>255?255:pixel);
    }
    return value;
}
int main(int argc,char **argv)
{
    assert(argc==7||argc==9);
    int w=atoi(argv[1]),h=atoi(argv[2]),bw=atoi(argv[3]),bh=atoi(argv[4]),o=atoi(argv[5]),turn=atoi(argv[6]);
    int fw=argc==9?atoi(argv[7]):w,fh=argc==9?atoi(argv[8]):h;
    int boxmax=bw>bh?bw:bh;
    struct picture *out=calloc(1,sizeof(*out)+(size_t)boxmax*boxmax*4);
    uint8_t *rgb=malloc((size_t)w*h*3);
    assert(out&&rgb);
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        uint32_t px=sample(x,y);size_t pos=((size_t)y*w+x)*3;
        rgb[pos]=px>>16;rgb[pos+1]=px>>8;rgb[pos+2]=px;
    }
    struct job job={.out=out,.box_w=bw,.box_h=bh,.turn=turn};
    struct scaler s;
    active=1;measure_begin();
    assert(scaler_open(&s,&job,fw,fh,w,h,o));
    for(int y=0;y<h;y++)scaler_row(&s,rgb+(size_t)y*w*3);
    scaler_close(&s);
    measure_end();active=0;
    struct rusage usage;
    assert(!getrusage(RUSAGE_SELF,&usage));
    assert(s.row==h&&s.line==s.out_h);
    int rw,rh;
    scaler_size(&job,fw,fh,o,&rw,&rh);
    assert(rw==s.out_w&&rh==s.out_h);
    bool side=(o>4)^(turn&1);
    assert(out->w==(side?rh:rw)&&out->h==(side?rw:rh));
    assert(out->full_w==(side?fh:fw)&&out->full_h==(side?fw:fh));
    for(int y=0;y<rh;y++)for(int x=0;x<rw;x++){
        int dx,dy;orient(x,y,rw,rh,o,turn,&dx,&dy);
        assert(out->pixel[dy*out->w+dx]==reference(rgb,w,h,rw,rh,x,y));
    }
    uint64_t hash=UINT64_C(14695981039346656037);
    for(int i=0;i<out->w*out->h;i++){hash^=out->pixel[i];hash*=UINT64_C(1099511628211);}
    printf("%d %d %d %d %016llx %zu %zu %ld\n",out->w,out->h,out->full_w,out->full_h,
           (unsigned long long)hash,allocations,allocation_bytes,usage.ru_maxrss);
    free(rgb);free(out);
}
