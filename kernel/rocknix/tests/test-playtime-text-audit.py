#!/usr/bin/env python3
"""E follow-up: ordinary playtime summary/history screens from invented totals.

Invented history and an empty art directory. No device data or photos.
"""
from native_text_fixture import audit

CASES={
    "playtime":("playtime/screen.c", """
        struct kit_list list=empty_list;
        now_epoch=1797940800; /* fictional Dec 22, 2026 */
        int state=0;
        for(int v=GAMES;v<=YEAR;v++){
            screen_text_frame("ordinary empty playtime");
            draw_view(&list,v,ALL,BY_DAY,0,false);
            screen_text_report("playtime",state++);
        }
        char first[]="/storage/roms/GB/Original Moon.gb";
        char second[]="/storage/roms/GBA/Original Star.gba";
        *day_of(20261222)=(struct day){20261222,7200,3600};
        *day_of(20261221)=(struct day){20261221,3600,1800};
        PUSH(totals.titles, ((struct title){.path=first,.total=4200,.sessions=3}));
        PUSH(totals.titles, ((struct title){.path=second,.total=1200,.sessions=1}));
        PUSH(totals.title_days, ((struct title_day){20261222,2400,first}));
        PUSH(totals.title_days, ((struct title_day){20261222,1200,second}));
        PUSH(totals.title_days, ((struct title_day){20261221,1800,first}));
        for(int v=GAMES;v<=SYSTEMS;v++)
            for(int p=ALL;p<=TODAY;p++){
                build(v,p,BY_DAY);list=empty_list;
                screen_text_frame("ordinary totals by game/system");
                draw_view(&list,v,p,BY_DAY,0,false);
                screen_text_report("playtime",state++);
            }
        for(int b=BY_DAY;b<=BY_MONTH;b++){
            build(HISTORY,ALL,b);list=empty_list;
            screen_text_frame("ordinary calendar history");
            draw_view(&list,HISTORY,ALL,b,0,false);
            screen_text_report("playtime",state++);
        }
        build_played(20261222,20261222);system_rows(&inside);
        for(int systems=0;systems<=1;systems++){
            list=empty_list;
            screen_text_frame("ordinary selected day");
            draw_period(&list,"Original day",3600,7200,systems);
            screen_text_report("playtime",state++);
        }
        setenv("BIRD_PLAYTIME_ART", "empty", 1);
        screen_text_frame("year with games");
        draw_view(&list,YEAR,ALL,BY_DAY,2026,true);
        screen_text_report("playtime",state++);
        screen_text_frame("details with dates");
        totals.titles.at[1].first=totals.titles.at[1].last=now_epoch;
        details(second);
        screen_text_report("playtime",state++);
        free(totals.days.at);free(totals.titles.at);free(totals.title_days.at);
        free(played.at);free(rows.at);free(inside.at);free(past.at);
    """,17),
}
count,findings=audit(CASES,lambda *_:(0,0,0,0,0))
assert count==340 and not findings
print("PASS 340 ordinary playtime text displays, ten languages and both widths")
