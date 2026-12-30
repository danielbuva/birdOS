#!/usr/bin/env python3
"""E9 (ordinary states only): render valid empty lists and offline guidance.

Inputs are fictional metadata or ordinary display state. No real media,
card, network, reading/writing a user's files, fault injection, or app action.
"""
from native_text_fixture import audit

CASES = {
    "notes-empty": ("notes/notes.c", """
        strcpy(notes.name,"Original example");
        struct kit_list items={.label=label};
        for(int i=0;i<2;i++){
            notes.locked=i!=0;notes.count=0;
            screen_text_frame("ordinary empty notes");
            list_page(&items);screen_text_report("notes-empty",i);
        }
    """,2),
    "photos-empty": ("photos/photos.c", """
        screen_text_frame("no pictures");
        nothing();screen_text_report("photos-empty",0);
    """,1),
    "patches-empty": ("patches/patches.c", """
        struct kit_list items={.label=label_of,.value=value_of,.scale=3};
        const char *game="Original example";
        for(int i=0;i<3;i++){
            p.count=i?1:0;p.shown=0;
            screen_text_frame("ordinary empty patch results");
            results_picture(&items,i==1?game:NULL);
            screen_text_report("patches-empty",i);
        }
    """,3),
    "moonlight-empty": ("moonlight/app.c", """
        const char *messages[]={"Wi-Fi is off","No PC found. Is Sunshine running on it?"};
        for(int i=0;i<2;i++){
            net=i?NET_UP:NET_OFF;
            screen_text_frame("ordinary offline or empty PC list");
            kit_page("MOONLIGHT");net_list_status(messages[i]);kit_help("B BACK");
            screen_text_report("moonlight-empty",i);
        }
    """,2),
    "radio-empty": ("radio/app.c", """
        for(int i=0;i<3;i++){
            net=i==0?NET_NONE_SAVED:i==1?NET_NO_WIFI:NET_OFF;
            screen_text_frame("ordinary empty radio directory");
            kit_page("COUNTRY");empty_draw();station_footer();
            screen_text_report("radio-empty",i);
        }
    """,3),
}
count,findings=audit(CASES,lambda *_:(0,0,0,0,0))
assert count==220 and not findings
print("PASS 220 ordinary empty/offline display states, all ten languages and both widths")
