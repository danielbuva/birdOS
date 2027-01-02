/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Original in-memory Guide contents and percent jump list. No reader I/O. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdarg.h>
#ifndef GUIDE_SOURCE
#define GUIDE_SOURCE "../../../apps/guide/guide.c"
#endif
#include GUIDE_SOURCE
__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
#ifdef GUIDE_COUNT_FORMAT
static unsigned label_formats;
static bool measure_formats;
int __wrap_snprintf(char *out,size_t size,const char *fmt,...)
{
    if(measure_formats && (!strcmp(fmt,"%.*s")||!strcmp(fmt,"%d%%")))label_formats++;
    va_list ap;va_start(ap,fmt);
    int n=vsnprintf(out,size,fmt,ap);va_end(ap);return n;
}
#endif
static int steps,waits;
static FILE *output;
static struct kit_event press(int timeout,void *unused)
{
    (void)unused;assert(timeout==-1);
    if(waits==steps) {
        measure_end();
#ifdef GUIDE_COUNT_FORMAT
        measure_formats=false;
#endif
        assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,output)==(size_t)KIT_W*KIT_H);
        waits++;
        return (struct kit_event){KIT_PRESS,steps?KIT_A:KIT_B};
    }
    if(waits==steps-1) {
        measure_begin();
#ifdef GUIDE_COUNT_FORMAT
        measure_formats=true;
#endif
    }
    waits++;
    return (struct kit_event){KIT_PRESS,KIT_DOWN};
}
#ifdef GUIDE_REFERENCE
static const char *reference_section(void *data,int row)
{
    static char name[96];
    const struct text *t=data;
    struct line l=t->line[t->head[row]];
    int n=l.length>6?l.length-6:l.length;
    snprintf(name,sizeof(name),"%.*s",n>90?90:n,t->data+l.at+3);
    return name;
}
static const char *reference_percent(void *data,int row)
{
    static char name[16];
    (void)data;
    snprintf(name,sizeof(name),"%d%%",row*10);
    return name;
}
#endif
static char original[24000];
static void prepare(struct text *t,bool headers)
{
    int n=0;
    for(int i=0;i<24;i++) {
        int used=snprintf(original+n,sizeof(original)-(size_t)n,headers?
            "== Original café 鳥 topic %02d ==\nLine of fictional text %02d\nA second ordinary line\n":
            "Original line %02d\nLine of fictional text %02d\nA second ordinary line\n",i,i);
        assert(used>0 && (size_t)used<sizeof(original)-(size_t)n);
        n+=used;
    }
    t->data=original;t->size=n-1;assert(wrap(t,0));
    assert(t->heads==(headers?24:0));
}
int main(int argc,char **argv)
{
    assert(argc==3);
    bool headers=!strncmp(argv[1],"heading",7);
    bool first=strstr(argv[1],"first")!=NULL;
    bool scroll=strstr(argv[1],"scroll")!=NULL;
    steps=first?0:1;
    struct text t={0};
    prepare(&t,headers);
    for(int i=0;i<t.heads;i++) {
        struct line l=t.line[t.head[i]];
        int length=l.length>6?l.length-6:l.length;
        char expected[96];snprintf(expected,sizeof(expected),"%.*s",length>90?90:length,t.data+l.at+3);
        assert(!strcmp(section_name(&t,i),expected));
    }
#ifdef GUIDE_REFERENCE
    /* The precision is a byte count, including the original 90-byte cap:
     * a long multibyte heading and a wrapped heading must retain those bytes. */
    static char long_title[]="== 鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥鳥 birds ==";
    struct text long_text={.data=long_title,.size=sizeof(long_title)-1};
    assert(wrap(&long_text,0) && long_text.heads==1);
    assert(!strcmp(section_name(&long_text,0),reference_section(&long_text,0)));
    assert(strlen(section_name(&long_text,0))==90);
    assert(wrap(&long_text,1) && long_text.heads==1);
    assert(!strcmp(section_name(&long_text,0),reference_section(&long_text,0)));
    free(long_text.line);free(long_text.head);
#endif
    for(int i=0;i<11;i++) {
        char expected[16];snprintf(expected,sizeof(expected),"%d%%",i*10);
        assert(!strcmp(percent_name(NULL,i),expected));
    }
    int last=t.lines-t.rows;
    int selected=scroll?(headers?22:9):0;
    if(scroll)t.top=headers?t.head[selected]:(last*selected+9)/10;
    if(first)t.top=headers?t.head[13]:last/2;
    int before_top=t.top;
    output=fopen(argv[2],"wb");assert(output);
    kit_open_inside(press,NULL);
    if(first) {
        measure_begin();
#ifdef GUIDE_COUNT_FORMAT
        measure_formats=true;
#endif
    }
#ifdef GUIDE_REFERENCE
    if(strstr(argv[1],"reference")) {
        if(headers) {
            int chosen=0;
            for(int i=0;i<t.heads;i++)
                if(t.head[i]<=t.top)chosen=i;
            chosen=pick("Contents",t.heads,chosen,reference_section,&t);
            if(chosen>=0)t.top=t.head[chosen];
        } else {
            int chosen=pick("Jump to",11,last?t.top*10/last:0,reference_percent,NULL);
            if(chosen>=0)t.top=(int)((long long)last*chosen/10);
        }
    } else
#endif
        contents(&t);
    assert(waits==steps+1);
    int final_row=selected+steps;
    int expected=first?before_top:headers?t.head[final_row]:(int)((long long)last*final_row/10);
    assert(t.top==expected);
    assert(!fclose(output));
#ifdef GUIDE_COUNT_FORMAT
    printf("label_formats=%u ",label_formats);
#endif
    printf("top=%d sections=%d\n",t.top,t.heads);
    free(t.line);free(t.head);
    return 0;
}
