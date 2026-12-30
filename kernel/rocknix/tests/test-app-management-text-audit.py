#!/usr/bin/env python3
"""E7 ordinary app-management displays; no actions, media, cards or services."""
import subprocess
import sys
from native_text_fixture import ROOT, audit


def achievements_help():
    # The exact standalone draw/help routine does not depend on the unavailable
    # rcheevos SDK. Only its normal synthetic Back event is exercised.
    source = (ROOT/"apps/achievements/screen.c").read_text()
    start = source.index("static void what_counts(void)")
    end = source.index("/* ---- The first page ---- */",start)
    return '#include "bird-kit.h"\n'+source[start:end]


def transfer_progress():
    # Exact display functions, with just the counters used by that display.
    # No generated HTTP page, server, credential or real transferred file.
    source = (ROOT/"apps/file-transfer/transfer.c").read_text()
    amount = source[source.index("static const char *amount("):source.index("static void server_end(")]
    progress = source[source.index("static void show_progress("):source.index("static int screen(void)")]
    return ('#include "bird-kit.h"\n'
            'static struct {unsigned long long done,whole,count,bytes; '
            'bool phone,full,moving; char file[256];} show;\n'+amount+progress)


CASES = {
    "scraper": ("scraper/scraper-status.h", """
        for(int i=0;i<3;i++){
            screen_text_frame("scraper-progress");
            kit_page("SCRAPER"); kit_help("B BACK");
            scraper_progress(i+1,5);
            line(364,3,KIT_TEXT,"YOUR GAME HAS A PICTURE");
            line(398,2,KIT_QUIET,"%s","Checking your games");
            screen_text_report("scraper",i);
        }
    """,3),
    "patches": ("patches/patches.c", """
        struct row r={.title="ORIGINAL PATCH"};
        for(int i=0;i<7;i++)strcat(r.about,"Original example change. ");
        strcat(r.about,"Original example change.");
        strcpy(r.page,"example.invalid/original/");
        memset(r.page+strlen(r.page),'a',91-strlen(r.page));r.page[91]=0;
        for(int i=0;i<2;i++){
            if(i)*r.page=0;
            screen_text_frame("patch-information"); details_draw(&r);
            screen_text_report("patches",i);
        }
    """,2),
    "shortcuts": ("shortcuts/shortcuts.c", """
        usual();
        for(int i=0;i<2;i++){
            if(i)chosen[6]=KIT_DOWN;
            list=(struct kit_list){.scale=SHORTCUT_SCALE,.count=ACTIONS,.label=label,.value=value};
            for(int r=0;r<ACTIONS;r++){
                list.selected=r; screen_text_frame("shortcut-row"); draw("");
                screen_text_report("shortcuts",i*ACTIONS+r);
            }
        }
    """,22),
    "games": ("games/games.c", """
        struct shelf shelf=shelves[0];
        struct kit_list list={.count=shelf.count,.label=game_label,.value=game_value,.data=&shelf};
        bool guidance=false; here[0]=true;
        for(int i=0;i<3;i++){
            list.selected=i;
            struct game g=game_at(&shelf,i);
            screen_text_frame("free-games-shelf");
            shelf_picture(&shelf,&list,&g,NULL,true,true,&guidance);
            screen_text_report("games",i);
        }
    """,3),
    "achievements": (achievements_help, """
        screen_text_frame("achievements-help");
        what_counts(); screen_text_report("achievements",0);
    """,1),
    "backup-sync": ("kit/bird-ask.c", """
        const char *titles[]={"BACKUP","SYNC"};
        for(int i=0;i<2;i++){
            rows[0]="progress"; rows[1]=(char*)titles[i]; rows[2]="Copying";
            rows[3]="2"; rows[4]="5";
            screen_text_frame("sync-progress");
            if(screen(5)!=1)return 2;
            screen_text_report("backup-sync",i);
        }
    """,2),
    "file-sharing": (transfer_progress, """
        for(int i=0;i<2;i++){
            show.count=i+1; show.bytes=1234567;
            screen_text_frame("transfer-summary");
            kit_page("FILE SHARING"); show_progress(); kit_help("B DONE");
            screen_text_report("file-sharing",i);
        }
    """,2),
    "remote": ("remote-access/remote.c", """
        /* Ordinary off-page only. No credentials or network operation. */
        screen_text_frame("remote-off");
        draw(); screen_text_report("remote",0);
    """,1),
}
def prepare(at):
    catalog = at/"catalog.tsv"
    catalog.write_text("".join(f"GB\tOriginal{i}.gb\t1\t"+("0"*64)+
        f"\tCC0\tOriginal game {i}\tOriginal author\thttps://example.invalid/game{i}\t-\n"
        for i in range(10)))
    with (at/"games-catalog.h").open("wb") as header:
        subprocess.run([sys.executable,"-B",ROOT/"apps/games/pack.py",catalog],stdout=header,check=True)


def ceiling(name, width, lang, state):
    # Review-tree baseline; not permission to introduce new cuts or overflows.
    if name == "shortcuts" and width == 720 and state >= 11 and lang in ("en","de","fr","ko","ru"):
        return (0,0,0,0,1)
    if name == "games" and width == 640 and lang == "es":
        return (0,0,0,0,1)
    if name == "achievements" and width == 640:
        outside = {"en":2,"de":2,"es":1,"fr":2,"it":2,"ja":5,"pt":4,"zh":2}.get(lang,0)
        return (outside,outside,0,0,int(lang == "ru"))
    if name == "remote" and width == 640:
        outside = {"de":2,"es":1,"fr":1,"it":1,"ja":2,"ko":2,"pt":1,"zh":1}.get(lang,0)
        return (outside,outside,0,0,0)
    return (0,0,0,0,0)


count, findings = audit(CASES, ceiling, prepare)
assert count == 720
outside = sum(bool(values[0]) for values in findings.values())
print(f"PASS {count} ordinary native displays, {len(findings)} existing findings ({outside} off-screen states), no increases")
