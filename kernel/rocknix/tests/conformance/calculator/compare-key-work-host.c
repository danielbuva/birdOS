/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Calculator main: compare startup and ordinary press call counts. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "bird-kit.h"

static unsigned counts[4];
static bool measuring;
size_t __real_strlen(const char *s);
int __real_strcmp(const char *a,const char *b);
char *__real_strcat(char *a,const char *b);
int __real_kit_text_width(const char *s,int scale);
size_t __wrap_strlen(const char *s){if(measuring)++counts[0];return __real_strlen(s);}
int __wrap_strcmp(const char *a,const char *b){if(measuring)++counts[1];return __real_strcmp(a,b);}
char *__wrap_strcat(char *a,const char *b){if(measuring)++counts[2];return __real_strcat(a,b);}
int __wrap_kit_text_width(const char *s,int scale){if(measuring)++counts[3];return __real_kit_text_width(s,scale);}
void measure_begin(void){memset(counts,0,sizeof(counts));measuring=true;}
void measure_end(void){measuring=false;printf("%u %u %u %u\n",counts[0],counts[1],counts[2],counts[3]);}
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static int presses,code;
static bool open_fixture(int flags) {
    assert(flags==0);kit_open_inside(wait_one,NULL);return true;
}
static struct kit_event wait_fixture(int timeout) {
    assert(timeout==-1);
    if(!presses++) {
        measure_end();measure_begin();
        return (struct kit_event){KIT_PRESS,code};
    }
    measure_end();
    return (struct kit_event){KIT_PRESS,KIT_B};
}
static void close_fixture(void) {}
#define main calculator_entry
#define kit_open open_fixture
#define kit_wait_press wait_fixture
#define kit_close close_fixture
#include CALCULATOR_SOURCE
#undef main
#undef kit_open
#undef kit_wait_press
#undef kit_close

static const struct example {
    const char *name,*input,*prior,*want,*want_above;
    int r,c,code,wr,wc;
    bool start_fresh,end_fresh;
} cases[]={
    {"long","12345678901234567890123456789012345678901234567890123456789012","", "123456789012345678901234567890123456789012345678901234567890127","",0,0,KIT_A,0,0,false,false},
    {"fresh-digit","46","12+34 =", "7","12+34 =",0,0,KIT_A,0,0,true,false},
    {"fresh-plus","46","12+34 =", "46+","12+34 =",3,3,KIT_A,3,3,true,false},
    {"equal-key","12+34","", "46","12+34 =",3,2,KIT_A,3,2,false,true},
    {"delete-key","1234","", "123","",3,4,KIT_A,3,4,false,false},
    {"full","123456789012345678901234567890123456789012345678901234567890123","", "123456789012345678901234567890123456789012345678901234567890123","",0,0,KIT_A,0,0,false,false},
    {"move","12+3","", "12+3","",0,0,KIT_RIGHT,0,1,false,false},
    {"digit","12+","", "12+7","",0,0,KIT_A,0,0,false,false},
    {"equals","12+34","", "46","12+34 =",0,0,KIT_Y,0,0,false,true},
    {"delete","1234","", "123","",0,0,KIT_X,0,0,false,false},
    {"clear","46","12+34 =", "","",0,0,KIT_SELECT,0,0,true,false},
};
static void run_case(const struct example *e)
{
    row=e->r;column=e->c;fresh=e->start_fresh;presses=0;code=e->code;
    strcpy(line,e->input);strcpy(above,e->prior);
    measure_begin();assert(!calculator_entry() && presses==2);
    assert(row==e->wr && column==e->wc && fresh==e->end_fresh);
    assert(!strcmp(line,e->want) && !strcmp(above,e->want_above));
}
static void reference(const struct example *e)
{
    kit_page("CALCULATOR");
    kit_help("A SELECT  X DELETE  Y =  SELECT AC  B BACK");
    for(int r=0;r<ROWS;r++)for(int c=0;c<COLUMNS;c++)key(r,c);
    display();
    assert(row==e->wr && column==e->wc);
}
int main(int argc,char **argv)
{
    if(argc==4) {
        for(unsigned i=0;i<sizeof(cases)/sizeof(*cases);i++)if(!strcmp(argv[1],cases[i].name)) {
            run_case(&cases[i]);FILE *out=fopen(argv[3],"wb");assert(out);
            assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
            assert(!fclose(out));return 0;
        }
        return 2;
    }
    assert(argc==1);
    static uint32_t saved[KIT_W*KIT_H];
    for(unsigned i=0;i<sizeof(cases)/sizeof(*cases);i++) {
        run_case(&cases[i]);memcpy(saved,kit_canvas(),sizeof(saved));
        reference(&cases[i]);assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
    }
    printf("Calculator %dx%d: five actual press paths, exact state/full raster\n",KIT_W,KIT_H);
    return 0;
}
