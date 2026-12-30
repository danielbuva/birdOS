/* Actual clock renderers on a fixed, fictional time and in-memory canvas.
 * No alarm rings, no settings are saved, no real input or audio device. */
#define main clock_program_main
#include "../../../apps/clock/clock.c"
#undef main
static FILE *out;
static void frame(void) {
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
    clock_page(&p);
    quit=false;data.twelve=true;clock_page(&p);
    quit=false;data.twelve=false;data.alarms=1;
    data.alarm[0]=(struct alarm){true,7,15,0x3e,1767234348};
    p=ALARM;alarm_page(&p);
    quit=false;alarm_edit(&data.alarm[0],true);
    quit=false;data.timer=TIMER_IDLE;p=TIMER;timer_page(&p);
    quit=false;data.timer=TIMER_RUNS;timer_page(&p);
    quit=false;watch.before=5025;p=STOPWATCH;stopwatch_page(&p);
    quit=false;watch.before=3723456;stopwatch_page(&p);
    quit=false;struct tm today={.tm_year=126,.tm_mon=0,.tm_mday=3,.tm_hour=12};
    mktime(&today);month_draw(56*12,&today);frame();
    return fclose(out)!=0;
}
