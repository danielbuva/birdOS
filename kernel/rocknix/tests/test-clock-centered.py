#!/usr/bin/env python3
"""Ordinary clock layouts from the actual native renderers, with a fixed time."""
import argparse
import os
import pathlib
import subprocess
import sys
import tempfile
from host_requirements import require_kit

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps/kit"))
import try_app

SOURCE = r"""
#define main clock_program_main
#include "clock.c"
#undef main
static int frame;
static const char *scenario;
static void capture(const char *name)
{
    char path[512];
    snprintf(path,sizeof(path),"%s/%s.raw",getenv("SHOTS"),name);
    FILE *f=fopen(path,"wb");
    if (!f || fwrite(kit_canvas(),sizeof(uint32_t),KIT_W*KIT_H,f)!=KIT_W*KIT_H || fclose(f))
        exit(2);
}
int __real_clock_gettime(clockid_t, struct timespec *);
int __wrap_clock_gettime(clockid_t id, struct timespec *ts)
{
    if (id==CLOCK_REALTIME) { *ts=(struct timespec){ 1767229323, 0 }; return 0; }
    return __real_clock_gettime(id,ts);
}
int64_t __wrap_clock_next(const struct clock_data *unused) { (void)unused; return -1; }
unsigned long __wrap_clock_saved_as(void) { return 1; }
int64_t __wrap_clock_timer_left(const struct clock_data *unused) { (void)unused; return 5025000; }
int64_t __wrap_clock_boot_ms(void) { return 5000; }
struct kit_event __wrap_kit_wait_press(int limit)
{
    (void)limit;
    if (!strcmp(scenario,"clock24") || !strcmp(scenario,"clock12")) {
        if (frame++==0) { capture(scenario); return (struct kit_event){KIT_PRESS,KIT_X}; }
        capture(!strcmp(scenario,"clock24")?"clock24-hidden":"clock12-hidden");
    } else if (!strcmp(scenario,"watch-laps")) {
        if(frame==0) capture(scenario);
        if(frame++<3) return (struct kit_event){KIT_PRESS,KIT_DOWN};
        capture("watch-laps-scroll");
    } else capture(scenario);
    return (struct kit_event){KIT_QUIT,0};
}
int main(int argc,char **argv)
{
    if(argc!=2) return 2;
    scenario=argv[1];
    data=(struct clock_data){.zone="UTC",.length=5025,.end=1767234348};
    clock_zone("UTC"); saved_as=1;
    if(!kit_open(0)) return 2;
    enum page page=CLOCK;
    if(!strncmp(scenario,"clock",5)) {
        data.twelve=!strcmp(scenario,"clock12");
        clock_page(&page);
    } else if(!strncmp(scenario,"timer",5)) {
        data.timer=!strcmp(scenario,"timer-edit")?TIMER_IDLE:!strcmp(scenario,"timer-running")?TIMER_RUNS:TIMER_PAUSED;
        page=TIMER; timer_page(&page);
    } else {
        watch.before=5000;
        if(!strcmp(scenario,"watch-running")) watch.start=1000;
        if(!strcmp(scenario,"watch-laps")) {watch.laps=4; for(int i=0;i<4;i++)watch.lap[i]=(i+1)*1000;}
        page=STOPWATCH; stopwatch_page(&page);
    }
    kit_close();
    return 0;
}
"""
def ink_y(pixels, scale):
    # Large glyphs have at least 30 foreground pixels per row; exclude the title,
    # footer, little date/captions, arrow tips and the lap list.
    background = pixels[0:4]
    rows = []
    for y in range(70, 295):
        row = pixels[y*720*4:(y+1)*720*4]
        ink = sum(row[x:x+4] != background for x in range(0,len(row),4))
        if ink >= 100:
            rows.append(y)
    runs = []
    for y in rows:
        if not runs or y != runs[-1][-1]+1:
            runs.append([])
        runs[-1].append(y)
    # All actual digit rows are solid runs (at least 7 times scale).
    full = [r for r in runs if len(r)>=7*scale]
    if len(full)!=1:
        raise AssertionError(f"expected one digit band, got {[(r[0],r[-1]) for r in runs]}")
    return full[0][0],full[0][-1]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--shots",type=pathlib.Path)
    a=p.parse_args()
    require_kit(os.environ.get("CC", "cc"))
    with tempfile.TemporaryDirectory(prefix="bird-clock-layout-") as tmp:
        work=pathlib.Path(tmp)
        src=work/"fixture.c";src.write_text(SOURCE)
        exe=work/"clock"
        clock=ROOT/"apps/clock";kit=ROOT/"apps/kit"
        subprocess.run([os.environ.get("CC","cc"),"-std=gnu11","-O1","-Wall","-Wextra",
                        "-I",str(clock),str(src),str(clock/"clock-data.c"),str(clock/"ring.c"),
                        str(kit/"bird-kit.c"),str(kit/"qrcodegen.c"),"-lm",
                        *["-Wl,--wrap="+n for n in ("clock_gettime","clock_next","clock_saved_as","clock_timer_left","clock_boot_ms","kit_wait_press")],
                        "-o",str(exe)],check=True)
        for case in ("clock24","clock12","timer-edit","timer-running","timer-paused","watch-empty","watch-running","watch-laps"):
            app=try_app.App([str(exe),case],env={"SHOTS":str(work),"HOME":str(work)})
            assert app.end()==0,case
        bands={}
        for f in sorted(work.glob("*.raw")):
            pixels=f.read_bytes()
            if a.shots:
                a.shots.mkdir(parents=True,exist_ok=True)
                try_app.png(a.shots/(f.stem+".png"),pixels)
            scale=13 if "clock24" in f.stem else 9 if "clock12" in f.stem else 12
            bands[f.stem]=ink_y(pixels,scale)
        def region(name, top, bottom):
            return (work/(name+".raw")).read_bytes()[top*720*4:bottom*720*4]
        for mode in ("clock12","clock24"):
            top,bottom=bands[mode]
            if bands[mode]==bands[mode+"-hidden"]:
                assert region(mode,top,bottom+1)==region(mode+"-hidden",top,bottom+1)
        assert region("watch-laps",294,426)!=region("watch-laps-scroll",294,426), "laps remain scrollable"
        print(bands)
        for name,(top,bottom) in bands.items():
            assert abs(top+bottom-479)<=1,(name,top,bottom)
if __name__=="__main__":
    main()
