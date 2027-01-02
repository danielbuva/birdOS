#define main battery_program_main
#include "apps/battery/battery.c"
#undef main
#include <assert.h>
static struct kit_event wait_one(int limit,void *data){(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
int main(void) {
    enum { SESSIONS=6, STEPS=10 };
    history.play_count=SESSIONS;
    history.count=(STEPS+1)*SESSIONS;
    history.plays=calloc(SESSIONS,sizeof *history.plays);
    history.marks=calloc(history.count,sizeof *history.marks);
    assert(history.plays&&history.marks);
    for(int i=0;i<SESSIONS;i++){
        struct play *p=&history.plays[i];
        snprintf(p->boot,9,"%08x",1+i/3);
        p->from=(long)(i%3)*4000+300;
        p->to=p->from+2400;
        char title[100];snprintf(title,sizeof title,"/storage/roms/GB/Original %d.gb",i);
        p->path=strdup(title);assert(p->path);
        for(int j=0;j<=STEPS;j++){
            struct mark *m=history.marks+i*(STEPS+1)+j;
            m->type='a';m->state='d';m->percent=100-(i%3)*10-j;
            memcpy(m->boot,p->boot,9);
            m->up=(long)(i%3)*4000+j*300;
            m->epoch=1800000000-86400+(i/3)*18000+m->up;
        }
    }
    history_sum(&history);
    epoch=1800000000;percent=63;
    assert(history.title_count==6);
    kit_open_inside(wait_one,NULL);
    for(int page=0;page<PAGES;page++){
        draw(page);
        uint64_t h=1469598103934665603ULL;
        const uint32_t *canvas=kit_canvas();
        for(int i=0;i<KIT_W*KIT_H;i++)h=(h^canvas[i])*1099511628211ULL;
        printf("%d %016llx\n",page,(unsigned long long)h);
    }
    assert(kit_list_event(&list,(struct kit_event){KIT_PRESS,KIT_DOWN}));
    uint64_t h=1469598103934665603ULL;
    for(int i=0;i<KIT_W*KIT_H;i++)h=(h^kit_canvas()[i])*1099511628211ULL;
    printf("move %016llx\n",(unsigned long long)h);
    return 0;
}
