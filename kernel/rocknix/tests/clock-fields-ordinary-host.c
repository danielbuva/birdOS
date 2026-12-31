/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Numeric editor and stopwatch display; no clock or alarm operation. */
#define main clock_program_main
#include "../../../apps/clock/clock.c"
#undef main
#include <assert.h>

static unsigned events;

static void check_fields(const struct field *original,int count)
{
    const int types[]={KIT_PRESS,KIT_REPEAT};
    for(int i=0;i<count;i++) {
        for(int value=original[i].first;value<=original[i].last;value++) {
            for(int t=0;t<2;t++) for(int down=0;down<2;down++) {
                struct field f[3];memcpy(f,original,(size_t)count*sizeof(*f));
                f[i].value=value;
                int at=i, expected=down?(value==f[i].first?f[i].last:value-1):(value==f[i].last?f[i].first:value+1);
                assert(fields_event(f,count,&at,(struct kit_event){types[t],down?KIT_DOWN:KIT_UP}));
                assert(at==i && f[i].value==expected);
                for(int j=0;j<count;j++) {
                    assert(f[j].first==original[j].first && f[j].last==original[j].last && f[j].width==original[j].width && f[j].after==original[j].after);
                    if(j!=i) assert(f[j].value==original[j].value);
                }
                events++;
            }
        }
        for(int t=0;t<2;t++) for(int left=0;left<2;left++) {
            struct field f[3];memcpy(f,original,(size_t)count*sizeof(*f));
            int at=i;
            assert(fields_event(f,count,&at,(struct kit_event){types[t],left?KIT_LEFT:KIT_RIGHT}));
            assert(at==(left?(i==0?count-1:i-1):(i==count-1?0:i+1)));
            assert(!memcmp(f,original,(size_t)count*sizeof(*f)));
            events++;
        }
        struct field f[3];memcpy(f,original,(size_t)count*sizeof(*f));
        int at=i;
        assert(!fields_event(f,count,&at,(struct kit_event){KIT_RELEASE,KIT_UP}));
        assert(at==i && !memcmp(f,original,(size_t)count*sizeof(*f)));
        events++;
    }
}

int main(void)
{
    const struct field dates[]={{2027,2026,2099,4,"-"},{3,1,12,2,"-"},{14,1,31,2,""}};
    const struct field times[]={{12,0,23,2,":"},{15,0,59,2,""}};
    const struct field timer[]={{1,0,23,2,":"},{20,0,59,2,":"},{30,0,59,2,""}};
    check_fields(dates,3);check_fields(times,2);check_fields(timer,3);
    for(int i=0;i<PAGES;i++) {
        enum page page=i;
        assert(turn((struct kit_event){KIT_PRESS,KIT_R1},&page) && page==(i==PAGES-1?0:i+1));
        assert(turn((struct kit_event){KIT_PRESS,KIT_L1},&page) && page==i);
        events+=2;
    }
    const struct {int64_t ms;const char *fine,*plain;} watches[]={
        {0,"00:00.00","00:00.0"},{59999,"00:59.99","00:59.9"},{60000,"01:00.00","01:00.0"},
        {3599999,"59:59.99","59:59.9"},{3600000,"1:00:00.00","1:00:00.0"},{3661250,"1:01:01.25","1:01:01.2"}};
    char text[24];
    for(unsigned i=0;i<sizeof(watches)/sizeof(*watches);i++) {
        watch_text(text,sizeof(text),watches[i].ms,true);assert(!strcmp(text,watches[i].fine));
        watch_text(text,sizeof(text),watches[i].ms,false);assert(!strcmp(text,watches[i].plain));
    }
    printf("Clock fields: %u ordinary edits/navigation events, 12 literal stopwatch strings\n",events);
    return 0;
}
