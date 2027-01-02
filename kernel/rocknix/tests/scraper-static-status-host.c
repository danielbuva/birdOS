/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual status painter only. No scraper worker, library, data or transport. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#ifndef STATUS_SOURCE
#define STATUS_SOURCE "../../../apps/scraper/scraper-status.h"
#endif
#include STATUS_SOURCE
#ifdef SCRAPER_BASELINE
#define fixed_line line
#elif defined(SCRAPER_REFERENCE)
static bool reference;
#define fixed_line(y,scale,color,text) do { \
    if(reference)line((y),(scale),(color),(text)); \
    else line_text((y),(scale),(color),(text)); \
} while(0)
#else
#define fixed_line line_text
#endif
__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
#ifdef SCRAPER_FORMAT_COUNT
static bool measured;
static unsigned formats;
int __real_vsnprintf(char *,size_t,const char *,va_list);
int __wrap_vsnprintf(char *out,size_t size,const char *fmt,va_list a)
{
    if(measured)formats++;
    return __real_vsnprintf(out,size,fmt,a);
}
#endif
static struct kit_event idle(int limit,void *data)
{
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static void first(void)
{
    kit_page("SCRAPER");
    scraper_progress(3,5);
    line(364,3,KIT_TEXT,"%s OF %s GAMES","3","5");
    fixed_line(398,2,KIT_QUIET,"Checking your games");
    kit_help("B BACK");
}
int main(int argc,char **argv)
{
#ifdef SCRAPER_REFERENCE
    assert(argc==3||argc==4);
    reference=argc==4;
#else
    assert(argc==3);
#endif
    const char *kind=argv[1];
    bool is_first=!strcmp(kind,"first");
    bool empty=!strcmp(kind,"empty");
    bool clear=!strcmp(kind,"clear");
    bool dynamic=!strcmp(kind,"dynamic");
    kit_open_inside(idle,NULL);
    if(!is_first&&!empty)first();
    if(clear)fixed_line(398,2,KIT_QUIET,"For new games, open this again.");
    measure_begin();
#ifdef SCRAPER_FORMAT_COUNT
    measured=true;
#endif
    if(is_first)first();
#ifdef SCRAPER_REFERENCE
    else if(!strncmp(kind,"literal-",8)) {
        /* These are existing fixed display messages. No failure or service
         * is simulated; only the same text and color are painted. */
        const struct {
            int y,scale;uint32_t color;const char *text;
        } labels[]={
            {364,3,KIT_TEXT,"NO GAMES ON THIS CARD YET"},
            {398,2,KIT_BAD,"The card is full or can't be written to. Downloaded pictures are saved."},
            {398,2,KIT_ACTIVE,"Connect to Wi-Fi once, and it continues automatically."},
            {398,2,KIT_BAD,"This card has no Wi-Fi."},
            {398,2,KIT_ACTIVE,"The date is wrong, so the server can't be verified."},
            {398,2,KIT_ACTIVE,"No connection. Downloaded pictures are saved."},
            {398,2,KIT_QUIET,"The picture server is busy. Try again later."},
            {398,2,KIT_QUIET,"Connecting to Wi-Fi"},
            {398,2,KIT_QUIET,"Checking your games"},
            {398,2,KIT_QUIET,"One moment"}
        };
        unsigned i=(unsigned)atoi(kind+8);
        assert(i<sizeof(labels)/sizeof(labels[0]));
        assert(strlen(labels[i].text)<160);
        assert(!strchr(labels[i].text,'%'));
        fixed_line(labels[i].y,labels[i].scale,labels[i].color,labels[i].text);
    }
#endif
    else if(empty) {
        kit_page("SCRAPER");
        scraper_progress(1,1);
        fixed_line(364,3,KIT_TEXT,"NO GAMES ON THIS CARD YET");
        line(398,2,KIT_QUIET,"For new games, open this again.");
        kit_help("B BACK");
    } else if(clear)fixed_line(398,2,KIT_QUIET,"One moment");
    else {
        scraper_progress(4,5);
        line(364,3,KIT_TEXT,"%s OF %s GAMES","4","5");
        if(dynamic)line(398,2,KIT_QUIET,"Making video clip %d of %d",2,11);
        else fixed_line(398,2,KIT_QUIET,"Checking your games");
    }
    measure_end();
#ifdef SCRAPER_FORMAT_COUNT
    measured=false;
    printf("formats=%u\n",formats);
#endif
    FILE *out=fopen(argv[2],"wb");assert(out);
    assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
    assert(!fclose(out));
}
