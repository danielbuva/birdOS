/* Actual wrapped text and footer on a disposable canvas. No guide file or hardware. */
#define main guide_ordinary_main
#include "guide-text-ordinary-host.c"
#undef main

void fixture_kit_lazy(void);
static struct kit_event idle(int limit,void *data)
{ (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0}; }

int main(void)
{
    static char long_text[4096], empty[]="";
    size_t n=0;
    for(int i=0;i<64;i++) {
        int added=snprintf(long_text+n,sizeof(long_text)-n,"== Topic %d ==\nOriginal ember %d\n",i,i);
        assert(added>0 && (size_t)added<sizeof(long_text)-n);
        n+=(size_t)added;
    }
    const char *texts[]={long_text,original,empty};
    for(int lazy=0;lazy<2;lazy++)
        for(int big=0;big<2;big++)
            for(int kind=0;kind<3;kind++) {
                kit_open_inside(idle,NULL);
                if(lazy)fixture_kit_lazy();
                /* Leave a prior footer and text picture, then paint a new view. */
                struct text prior={.data=long_text,.size=(int)n};
                assert(wrap(&prior,big));
                draw_text(&prior,"Previous.txt",NULL,"B BACK");
                free(prior.line);free(prior.head);
                int x,y,w,h;
                assert(kit_damage(&x,&y,&w,&h));
                struct text t={.data=(char *)texts[kind],.size=(int)strlen(texts[kind])};
                assert(wrap(&t,big));
                if(kind==0) t.top=3;
                draw_text(&t,"Original guide.txt",kind!=2?"ember":NULL,"B BACK");
                assert(kit_damage(&x,&y,&w,&h) && x==0 && y==0 && w==KIT_W && h==KIT_H);
                assert(!kit_damage(&x,&y,&w,&h));
                assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,stdout)==(size_t)KIT_W*KIT_H);
                free(t.line);free(t.head);
            }
    return 0;
}
