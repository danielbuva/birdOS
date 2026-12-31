/* Actual clock renderers on a fixed, fictional time and in-memory canvas.
 * No alarm rings, no settings are saved, no real input or audio device. */
#define main clock_program_main
#include "../../../apps/clock/clock.c"
#undef main
#include "screen-text-audit.h"
pid_t sound_start(int sound,bool timer) { (void)sound;(void)timer;abort(); }
void sound_stop(pid_t sound) { (void)sound;abort(); }
int ring_away(const char *lock) { (void)lock;abort(); }
static FILE *out;
static int audit_state;
static void frame(void) {
    screen_text_report("clock",audit_state++);
    if (fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H) exit(3);
}
static struct kit_event wait_one(int limit, void *data) {
    (void)limit; (void)data;
    frame();
    return (struct kit_event){KIT_QUIT,0};
}
int __real_clock_gettime(clockid_t, struct timespec *);
int __wrap_clock_gettime(clockid_t id, struct timespec *ts) {
    if (id==CLOCK_REALTIME) { *ts=(struct timespec){1767229323,0}; return 0; }
    return __real_clock_gettime(id,ts);
}
int64_t __wrap_clock_next(const struct clock_data *unused) { (void)unused; return -1; }
unsigned long __wrap_clock_saved_as(void) { return 1; }
int64_t __wrap_clock_timer_left(const struct clock_data *unused) { (void)unused; return 5025000; }
int64_t __wrap_clock_boot_ms(void) { return 5000; }
bool __wrap_clock_wakes(void) { return false; }
int main(int argc,char **argv) {
    if(argc!=2) return 2;
    out=fopen(argv[1],"wb"); if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    data=(struct clock_data){.zone="UTC",.length=5025,.end=1767234348};
    clock_zone("UTC"); saved_as=1;
    enum page p=CLOCK;
    screen_text_frame("clock face");clock_page(&p);
    quit=false;data.twelve=true;screen_text_frame("12 hour");clock_page(&p);
    quit=false;data.twelve=false;data.alarms=1;
    data.alarm[0]=(struct alarm){true,7,15,0x3e,1767234348};
    p=ALARM;screen_text_frame("alarm list");alarm_page(&p);
    quit=false;screen_text_frame("alarm edit");alarm_edit(&data.alarm[0],true);
    quit=false;data.timer=TIMER_IDLE;p=TIMER;screen_text_frame("timer");timer_page(&p);
    quit=false;data.timer=TIMER_RUNS;screen_text_frame("timer running");timer_page(&p);
    quit=false;watch.before=5025;p=STOPWATCH;screen_text_frame("stopwatch");stopwatch_page(&p);
    quit=false;watch.before=3723456;screen_text_frame("long stopwatch");stopwatch_page(&p);
    quit=false;struct tm today={.tm_year=126,.tm_mon=0,.tm_mday=3,.tm_hour=12};
    mktime(&today);screen_text_frame("calendar");month_draw(56*12,&today);frame();
    quit=false;watch.laps=3;watch.lap[0]=5000;watch.lap[1]=10000;watch.lap[2]=20000;
    screen_text_frame("stopwatch laps");stopwatch_page(&p);
    /* All valid months and both ordinary week starts, audit-only. */
    for(int monday=0;monday<=1;monday++){
        data.monday=monday!=0;
        for(int month=0;month<12;month++){
            screen_text_frame("calendar month");
            month_draw(56*12+month,&today);
            screen_text_report("clock",audit_state++);
        }
    }
    return fclose(out)!=0;
}
