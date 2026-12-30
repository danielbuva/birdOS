#!/usr/bin/env python3
"""E8 app selection, original profile list and keyboard layouts, display only."""
from native_text_fixture import ROOT, audit


def store_draw():
    # The existing STORE_TEST seam supplies ample fictional free space. Native
    # draw_list and draw_entry are called directly; no store operation is used.
    return '#define STORE_TEST 1\n#include "'+str(ROOT/"tools/system/bird-store.c")+'"\n'


CASES = {
    "store": (store_draw, """
        setenv("STORE_FREE","9876543210",1);
        entry_count=2;
        strcpy(entries[0].app.name,"Original App");
        strcpy(entries[0].app.version,"1.2.3"); strcpy(entries[0].about,"Original example application");
        strcpy(entries[0].place,"tools"); strcpy(entries[0].license,"CC0"); entries[0].bytes=12000000; entries[0].offered=true;
        entries[0].least=1200000; entries[0].most=2000000;
        entries[1]=entries[0]; strcpy(entries[1].app.name,"Original Utility");
        entries[1].installed=1; strcpy(entries[1].version,"1.0");
        struct kit_list list={.label=row_label,.value=row_value};
        for(int i=0;i<2;i++){
            list.selected=i;
            screen_text_frame("store-list"); draw_list(&list); screen_text_report("store",2*i);
            screen_text_frame("store-details"); draw_entry(&entries[i]); screen_text_report("store",2*i+1);
        }
    """,4),
    "profiles": ("../tools/system/bird-players.c", """
        people[0]=(struct person){.id="1",.name="Original Player",.kind=PLAYER};
        people[1]=(struct person){.id="2",.name="Original Child",.kind=KID};
        people[2]=(struct person){.id="3",.name="Original Profile",.kind=REMOVED};
        people_count=3; strcpy(now,"1");
        struct kit_list list={.label=label,.value=value,.scale=KIT_W<720?2:0,.margin=KIT_W<720?12:0};
        fill_rows();
        for(int i=0;i<item_count();i++){
            list.selected=i;
            screen_text_frame("profile-list"); profiles_picture(&list); screen_text_report("profiles",i);
        }
    """,5),
    "keyboard": ("kit/bird-kit.h", """
        struct kit_keys k={.y=160,.action={"SPACE","DELETE","DONE"},
                           .code={' ',KIT_KEY_DELETE,KIT_KEY_ENTER},.actions=3};
        for(int p=0;p<3;p++)for(int r=0;r<5;r++){
            k.page=p;k.row=r;k.column=0;
            screen_text_frame("keyboard-page");
            kit_page("SEARCH BY NAME"); kit_keys_draw(&k);
            kit_help("A TYPE  B DELETE  Y PAGE  X SPACE  START DONE");
            screen_text_report("keyboard",p*5+r);
        }
    """,15),
}


def ceiling(name,width,lang,state):
    # Existing ordinary store-list cuts; no off-screen or overlap allowances.
    if name=="store" and state in (0,2):
        if (width==720 and lang=="fr") or (width==640 and lang in ("en","de","es","fr","it","ko","pt","ru")):
            return (0,0,0,0,1)
    return (0,0,0,0,0)


count, findings = audit(CASES, ceiling, extra=("-I",ROOT/"launcher"))
assert count==480
print(f"PASS {count} native ordinary displays; {len(findings)} existing store-list cuts, no increases")
