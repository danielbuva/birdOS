/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual digit painter only: fictional ordinary times, no clock or settings. */
#define main clock_program_main
#include "../../../apps/clock/clock.c"
#undef main
#include <assert.h>
__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("":::"memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("":::"memory");}
static struct kit_event wait_one(int limit,void *data)
{ (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0}; }
static const struct test {
    const char *name,*before,*after;
    int scale;
} cases[]={
    {"first","","12:34:56",13},
    {"tick","12:34:56","12:34:57",13},
    {"same","12:34:57","12:34:57",13},
    {"minute","12:34:59","12:35:00",13},
    {"midnight","23:59:59","00:00:00",13},
    {"twelve","11:59:59 AM","12:00:00 PM",9},
    {"timer","10:01","10:00",13},
    {"stopwatch","59:59.9","1:00:00.0",12},
    {"lap","01:04.12","01:04.13",12},
    {"long","1000:00:00.00","1000:00:00.01",12},
};
static void exact(const struct test *t,bool measured)
{
    struct digits d={.scale=t->scale,.y=CENTER_DIGITS_Y(t->scale)};
    size_t n=strlen(t->after);assert(n<sizeof(d.shown));
    kit_page("");digits_draw(&d,t->before,KIT_TEXT);
    if(measured)measure_begin();
    digits_draw(&d,t->after,KIT_TEXT);
    if(measured)measure_end();
    assert(!strcmp(d.shown,t->after));
}
int main(int argc,char **argv)
{
    kit_open_inside(wait_one,NULL);
    if(argc==4){
        for(size_t i=0;i<sizeof(cases)/sizeof(*cases);i++)if(!strcmp(argv[1],cases[i].name)){
            exact(&cases[i],true);
            FILE *out=fopen(argv[3],"wb");assert(out);
            assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H&&!fclose(out));
            return 0;
        }
        return 2;
    }
    assert(argc==1);
    static uint32_t pixels[KIT_W*KIT_H];
    for(size_t i=0;i<sizeof(cases)/sizeof(*cases);i++){
        exact(&cases[i],false);
        memcpy(pixels,kit_canvas(),sizeof pixels);
        /* A full fresh render of the resulting clock text must equal the
         * incremental display even after the stopwatch gains an hour. */
        struct digits d={.scale=cases[i].scale,.y=CENTER_DIGITS_Y(cases[i].scale)};
        kit_page("");digits_draw(&d,cases[i].after,KIT_TEXT);
        assert(!memcmp(pixels,kit_canvas(),sizeof pixels));
    }
    printf("Clock digits %dx%d: %zu exact ordinary renders, cached text\n",KIT_W,KIT_H,sizeof(cases)/sizeof(*cases));
    return 0;
}
