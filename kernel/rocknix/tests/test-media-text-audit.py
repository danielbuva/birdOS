#!/usr/bin/env python3
"""E6: native positive display-only text audit, independent of network/media."""
from native_text_fixture import audit

# Separate executables isolate each app's static state. Only drawing routines
# are retained; neither the app's main function nor any service is launched.
CASES = {
    "radio": ("radio/app.c", """
        net=NET_UP;
        strcpy(current.name,"Original Station With Extended Name");
        strcpy(current.url,"fictional");
        minutes=120; player.keeper="fictional";
        struct kit_list home_list={.label=home_label,.value=home_value};
        screen_text_frame("radio-home");
        home_picture(&home_list); screen_text_report("radio",0);
        count=2; strcpy(choices[0].name,"Original Genre A");
        strcpy(choices[1].name,"Original Genre B");
        struct kit_list choice={.label=choice_label};
        screen_text_frame("radio-genre");
        choice_picture("GENRE",&choice); screen_text_report("radio",1);
    """, 2),
    "tv": ("tv/app.c", """
        const char *titles[]={"Original Station","Original Fictional Channel Name Extra",
                              "Original station 東京 日本語 가나다 abc"};
        for(int i=0;i<3;i++){
            screen_text_frame("tv-title"); watch_picture(titles[i]); screen_text_report("tv",i);
        }
    """, 3),
    "moonlight": ("moonlight/app.c", """
        screen_text_frame("moonlight-help");
        help(); screen_text_report("moonlight",0);
    """, 1),
    "browser": ("browser/controls.h", """
        screen_text_frame("browser-controls");
        show_buttons(); screen_text_report("browser",0);
    """, 1),
    "guide": ("guide/guide.c", """
        char text[400];
        const char *types[]={"text file","text, PDF or EPUB"};
        for(int i=0;i<2;i++){
            snprintf(text,sizeof(text),"Scan to search on your phone. Save a %s as \\"%.60s\\" in MEDIA/Read/Guides, with File sharing or a computer.",types[i],"Original Fictional Game With an Extended Title for the Test");
            screen_text_frame("guide-phone");
            kit_page("Search on your phone");
            kit_qr(50,84,280,"https://example.invalid/original");
            phone_instructions(text);
            screen_text_report("guide",i);
        }
    """, 2),
}

def ceiling(name, width, lang, state):
    # Known marks retained from the previous review and checked on the merged base. Improvements can pass;
    # the base's 720px pixels and production fonts have not been changed.
    if name == "radio" and state == 0:
        return (0, 0, 0, 0, 1)  # the long station name in the home row
    if name == "tv" and state == 2:
        # Mixed-script station name: the installed locale font does not contain
        # every other script. This is not a missing translated interface glyph.
        return (0, 0, 0, {"ja": 5, "ko": 5, "zh": 6}.get(lang, 8), 0)
    if name == "browser" and width == 720 and lang == "pt":
        return (0, 0, 2, 0, 0)  # stick labels overlap the descriptions
    return (0, 0, 0, 0, 0)


count, findings = audit(CASES, ceiling)
assert count == 180
print(f"PASS {count} ordinary native displays; {len(findings)} existing findings, no increases")
