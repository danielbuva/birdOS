#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Hosted 720x480 text-review gallery, not a claim of layout conformance.

Uses the real menu, language generator, catalog reader and hosted film. The
scratch film selects real view/page/row states explicitly (not a navigation
test), waits for ordinary rendering, and saves exact checkpoint PNGs. Tests
long legal invented filenames/folders and the longest visible setting row
and note on each settings page. The checked-in, unreleased translations are
loaded through ordinary settings in a scratch-generated choice table. The
ASCII preview labels and notes are test markers, not production choices. Visual review is required: no OCR or
text bounding box heuristic can prove separation in every bespoke renderer.
The common literal text primitive records conservative clipping candidates.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
SIZE = (720, 480)
FRAME = SIZE[0] * SIZE[1] * 4
SPEC = importlib.util.spec_from_file_location("theme_matrix", HERE / "theme-host-matrix.py")
matrix = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(matrix)


def replace(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise RuntimeError("scratch adapter anchor changed: " + anchor[:100])
    return source.replace(anchor, replacement)


def language_files(repo, work):
    """Generate the shipped files, then preview choices in an isolated copy."""
    release = work / "release-languages"
    matrix.run([sys.executable, "-B", repo / "generate-launcher-menu.py", "--languages", release])
    scratch = work / "draft-generator"
    (scratch / "launcher").mkdir(parents=True)
    shutil.copy2(repo/"generate-launcher-menu.py",scratch/"generate-launcher-menu.py")
    shutil.copy2(repo/"launcher/menu.tsv",scratch/"launcher/menu.tsv")
    (scratch/"tools/system").mkdir(parents=True)
    shutil.copy2(repo/"tools/system/VERSION",scratch/"tools/system/VERSION")
    for directory in ("menu-text","screen-text"):
        shutil.copytree(repo/"launcher"/directory,scratch/"launcher"/directory)
    (scratch/"kernel/rocknix/provision").mkdir(parents=True)
    shutil.copy2(repo/"kernel/rocknix/provision/themes.py",scratch/"kernel/rocknix/provision/themes.py")
    locale_files=sorted((repo/"launcher/menu-text").glob("*.tsv"))
    released={p.stem for p in release.glob("*.birdlang")}
    locales={"en":"built-in"}
    for path in locale_files:
        locales[path.stem]="released-choice" if path.stem in released else "draft-only"
    # Existing translation values are untouched. These short ASCII ISO-code
    # labels and notes are explicit test markers, not a choice to publish.
    rows=(scratch/"launcher/menu.tsv").read_text().splitlines()
    last=max(i for i,row in enumerate(rows) if row.startswith("language\tword\t"))
    drafts=[k for k,v in locales.items() if v=="draft-only"]
    rows[last+1:last+1]=["language\tword\t"+k.upper()+"\t"+k+"\tDRAFT TEST "+k.upper() for k in drafts]
    (scratch/"launcher/menu.tsv").write_text("\n".join(rows)+"\n")
    preview=work/"preview-languages"
    matrix.run([sys.executable,"-B",scratch/"generate-launcher-menu.py"])
    matrix.run([sys.executable,"-B",scratch/"generate-launcher-menu.py","--languages",preview])
    assert {p.stem for p in preview.glob("*.birdlang")}==set(locales)-{"en"}
    g=runpy.run_path(str(scratch/"generate-launcher-menu.py"),run_name="text_review")
    home, settings, words=g["parse"](g["SOURCE"].read_text())
    order=g["live"](home,settings)
    slots=g["slots"](order,settings,words)
    keys=g["keys"](slots,g["texts"](order,settings,words))
    manage_key=keys[slots.index("row manage")]
    choices={code or "en":i for i,(_,code,_) in enumerate(settings["language"].choices)}
    expected={"en":"53455454494e4753"}  # SETTINGS, the row manage
    required={}
    sizes={}
    for code in locales:
        if code=="en": continue
        p=(preview if code in drafts else release)/(code+".birdlang")
        out=p.read_bytes()
        sizes[code]=len(out)
        required[code]=20+int.from_bytes(out[8:12],"little")
        count=int.from_bytes(out[20:24],"little")
        wire_keys=[int.from_bytes(out[i:i+4],"little") for i in range(24,24+4*count,4)]
        wire_text=out[24+4*count:].split(b"\0",count)
        expected[code]=wire_text[wire_keys.index(manage_key)].hex()
    return locales,expected,choices,required,sizes,release,preview,scratch/"launcher/menu.generated.h"


def adapter(repo, work, preview_header):
    ordinary = matrix.film_source(repo, work)
    launcher = work / "launcher"
    shutil.copytree(repo / "launcher", launcher)
    (work / "apps").symlink_to(repo / "apps", target_is_directory=True)
    # Normal test binary uses the exact shipped header. Draft test binary
    # deliberately uses only the generator's scratch expanded choice header.
    generated=launcher/"menu.generated.h"
    header=generated.read_text()
    shutil.copy2(preview_header,launcher/"menu.audit.generated.h")
    generated.write_text('#ifdef AUDIT_DRAFT_CHOICES\n#include "menu.audit.generated.h"\n#else\n'+header+'\n#endif\n')
    src = launcher / "bird-launcher.c"
    source = src.read_text()
    # Common fixed-cell primitive. This is a candidate detector, not a
    # declaration that a deliberately masked/scrolling renderer is wrong.
    anchor = "static void draw_text_limited(int x, int y, const char *text, int scale, u32 value, u32 limit) {"
    source = replace(source, anchor,
        "extern void audit_limited(int, int, const char *, int, u32, const volatile u8 *);\n"
        + anchor + "\n    audit_limited(x, y, text, scale, limit, fb);")
    source = replace(source, "static void draw_text(int x, int y, const char *text, int scale, u32 value) {",
        "extern void audit_limited(int, int, const char *, int, u32, const volatile u8 *);\n"
        "static void draw_text(int x, int y, const char *text, int scale, u32 value) {\n"
        "    audit_limited(x, y, text, scale, ~0U, fb);")
    source = replace(source,"static void framebuffer_store_barrier(void) {",
        "extern void audit_present(void);\nstatic void framebuffer_store_barrier(void) {\n    audit_present();")
    src.write_text(source)
    film = replace(ordinary.read_text(), str(repo / "launcher/bird-launcher.c"), str(src))
    film = replace(film,
        "        if (fwrite(film_screen, 1, sizeof(film_screen), film_video) != sizeof(film_screen)) exit(1);",
        "        /* No duplicate film frames: checkpoints stream exact pixels only. */")
    film = replace(film, "button[0] == 'p' || button[0] == 'j'",
                   "button[0] == 'p' || button[0] == 'j' || button[0] == 'v'")
    hook = r'''
static unsigned int audit_loaded, audit_clip, audit_out, audit_overlap, audit_log_count, audit_home_expected;
static unsigned int audit_hashes[256];
static struct audit_box { int x,y,right,bottom; unsigned hash; } audit_boxes[256];
static unsigned audit_box_count;
void audit_present(void) { audit_box_count=0U; }
static void audit_hex(const char *s) {
    if (!s) { fputc('-',stderr); return; }
    for (; *s; s++) fprintf(stderr, "%02x", (unsigned int)(u8)*s);
}
void audit_limited(int x,int y,const char *s,int scale,u32 limit,const volatile u8 *dest) {
    u32 len=string_length(s), cells=len<limit?len:limit;
    int outside=dest==film_screen && (x<0 || y<0 || x+6*(int)cells*scale>720 || y+7*scale>480);
    unsigned text_hash=2166136261U;
    for(const char *p=s;*p;p++) text_hash=(text_hash^(u8)*p)*16777619U;
    int overlap=0;
    if (dest==film_screen && cells && audit_box_count<256U) {
        struct audit_box b={x,y,x+6*(int)cells*scale,y+7*scale,text_hash};
        for(unsigned i=0;i<audit_box_count;i++){
            struct audit_box a=audit_boxes[i];
            if(a.hash!=b.hash && a.right>b.x && b.right>a.x && a.bottom>b.y && b.bottom>a.y)
                overlap=1;
        }
        audit_boxes[audit_box_count++]=b;
    }
    if(overlap) audit_overlap++;
    if (len<=limit && !outside && !overlap) return;
    if (len>limit) audit_clip++;
    if (outside) audit_out++;
    unsigned h=(unsigned)x*31U+(unsigned)y*101U+(unsigned)scale*137U+limit;
    for (const char *p=s; *p; p++) h=(h^(u8)*p)*16777619U;
    for (unsigned i=0; i<audit_log_count; i++) if (audit_hashes[i]==h) return;
    if (audit_log_count>=256) return;
    audit_hashes[audit_log_count++]=h;
    fprintf(stderr,"CANDIDATE %d %d %d %u %u %d %d %d ",x,y,scale,limit,len,dest==film_screen,outside,overlap);
    audit_hex(s);
    fputc('\n',stderr);
}
static void audit_longest(void) {
    size_t max=0;
    for (u32 i=0; i<current_count(); i++) {
        const char *n=item_name(item_on_row(i));
        if (n && strlen(n)>max) { max=strlen(n);selection=i; }
    }
}
static void audit_menu(u32 page) {
    (void)go_to_menu_page(page,0U);
    audit_longest();
}
static u32 audit_home_root(void) {
    u32 node=view_node();
    if(view==VIEW_MENU && !menu_page) return selected_node();
    while(node && menu_parent(node)) node=menu_parent(node);
    return node;
}
static void audit_route(const char *name) {
    if (!audit_loaded) {
        fprintf(stderr,"LOCALE %u %d ",language,menu_glyphs!=0);
        audit_hex(menu_node[MENU_NODE_MANAGE].label); fputc('\n',stderr);
        audit_loaded=1;
    }
    audit_clip=audit_out=audit_overlap=audit_log_count=audit_box_count=0;
    fprintf(stderr,"ROUTE %s\n",name);
    if (!strcmp(name,"selftest")) {
        /* Three synthetic positive controls for the candidate detector. */
        audit_limited(4,4,"SHORT",2,8U,film_screen);
        if(audit_clip||audit_out||audit_overlap) exit(5);
        audit_limited(710,100,"LONGER",2,4U,film_screen);
        if(audit_clip!=1||audit_out!=1||audit_overlap) exit(5);
        audit_limited(6,6,"OTHER",2,8U,film_screen);
        if(audit_overlap!=1) exit(5);
        fprintf(stderr,"DETECTOR_SELFTEST_PASS\n");
        exit(0);
    }
    else if (!strcmp(name,"home")) (void)go_to_menu_page(MENU_NODE_HOME,MENU_NODE_PLAY);
    else if (!strcmp(name,"home-long")) audit_menu(MENU_NODE_HOME);
    else if (!strcmp(name,"play")) audit_menu(MENU_NODE_PLAY);
    else if (!strcmp(name,"manage")) audit_menu(MENU_NODE_MANAGE);
    else if (!strcmp(name,"systems")) {
        open_place(ITEM_NODE|MENU_NODE_PLAY_SYSTEMS);audit_longest();
    } else if (!strcmp(name,"long-game")) {
        open_place(ITEM_NODE|MENU_NODE_PLAY_SYSTEMS);
        u32 best=ITEM_NONE; size_t longest=0;
        for (u32 i=0;i<current_count();i++) {
            u32 item=item_on_row(i);
            const char *n=item_name(item);
            if (n && string_equal(n,"GAME BOY ADVANCE")) best=item;
        }
        if(best==ITEM_NONE) { fprintf(stderr,"NO_GBA\n");exit(4); }
        open_place(best);audit_longest();
    } else if (!strcmp(name,"long-folder") || !strcmp(name,"long-media")) {
        open_place(ITEM_NODE|MENU_NODE_LISTEN);audit_longest();
        if (!strcmp(name,"long-media")) {
            u32 item=item_on_row(selection);
            if (item<ITEM_CATEGORY || item>=ITEM_COLLECTION) { fprintf(stderr,"NO_FOLDER\n");exit(4); }
            open_place(item);audit_longest();
        }
    } else if (!strncmp(name,"settings-",9)) {
        u32 page=(u32)strtoul(name+9,NULL,10);
        (void)go_to_menu_page(page,0U);
        size_t highest=0;u32 best=selection;
        for (u32 i=0;i<current_count();i++) {
            selection=i;
            if (selected_kind()!=MENU_KIND_SETTING) continue;
            const char *label=item_name(item_on_row(i)),*note=selected_note();
            size_t len=label?strlen(label):0;
            if(note && strlen(note)>len) len=strlen(note);
            if(len>highest) highest=len,best=i;
        }
        selection=best;
        if (!highest || menu_page!=page) { fprintf(stderr,"NO_SETTING\n");exit(4); }
    } else if (!strcmp(name,"kids-favorite")) {
        if(menu_lock!=2U || view!=VIEW_FAVORITES) {fprintf(stderr,"NOT_KIDS\n");exit(4);}
        audit_longest();
    } else { fprintf(stderr,"BAD_ROUTE\n");exit(4); }
    audit_home_expected=(!strcmp(name,"home") || !strcmp(name,"home-long"))?audit_home_root():0;
    reset_selected_text_scroll();
    show_view();
}
static void audit_checkpoint(void) {
    const char *selected=current_count()?item_name(item_on_row(selection)):NULL;
    fprintf(stderr,"TEXT_STATE %s %u %u %u %u %u %u %u %u %u %u %u %u ",
        film_note,view,menu_page,selection,current_count(),language,menu_lock,
        audit_clip,audit_out,audit_overlap,LOOK_DRAWS,audit_home_expected,audit_home_root());
    audit_hex(selected); fputc('\n',stderr);
    if(fwrite(film_screen,1,sizeof(film_screen),film_video)!=sizeof(film_screen)) exit(4);
    fflush(film_video);
}
'''
    # Hook after all real launcher/film functions are declared, before
    # film_wait consumes a script command. No production file is edited.
    film = replace(film, "static long film_wait(struct pollfd *polls, u64 count, const struct timespec *timeout) {",
                   hook + "\nstatic long film_wait(struct pollfd *polls, u64 count, const struct timespec *timeout) {")
    film = replace(film, "        film_press();\n        film_button = 0;",
                   "        if (film_button == 'v') audit_route(film_note);\n"
                   "        else if (film_button == 'p') audit_checkpoint();\n"
                   "        else film_press();\n        film_button = 0;")
    path = work / "text-film.c"
    path.write_text(film)
    return path


def make_card(repo, path, look, language_dir):
    g = runpy.run_path(str(repo / "tools/look/demo.py"), run_name="text_fixture")
    g["make_card"](path / "storage")
    card = path / "storage"
    script = repo / "tools" / look / "card.py"
    if script.is_file():
        matrix.run([sys.executable, "-B", script, card])
    state = card / "bird-data/Bird/state"
    if look == "duckling":
        (state / "lock").unlink(missing_ok=True)
    long_game = "000 " + "Wide invented title - " * 9 + "日本語 Café.gba"
    long_folder = "000 " + "Long invented folder - " * 9 + "日本語 Café"
    long_media = "000 " + "Long invented recording - " * 8 + "Café.mp3"
    for n in (long_game, long_folder, long_media):
        assert len(n.encode()) < 255
    (card / "roms/GBA" / long_game).touch()
    folder = card / "media/LISTEN" / long_folder
    folder.mkdir(parents=True)
    (folder / long_media).touch()
    # Keep sibling names and existing authored art available, add a long
    # favorite without relying on an existing user card.
    with (state / "favorites.txt").open("a") as stream:
        stream.write("/storage/roms/GBA/" + long_game + "\n")
    matrix.index(repo, card)
    shutil.copytree(language_dir, card / "bird-data/Bird/languages")
    matrix.runtime(path)


def settings_pages(repo):
    g = runpy.run_path(str(repo / "generate-launcher-menu.py"), run_name="text_pages")
    home, settings, words = g["parse"](g["SOURCE"].read_text())
    order = g["live"](home, settings)
    # Parent is the numeric node index in generated order.
    return sorted({node.parent for node in order if node.kind == "setting"})


def photo_sheet(images, output):
    cols = 3
    thumb = (360, 240)
    result = Image.new("RGB", (cols * thumb[0], ((len(images)+cols-1)//cols)*(thumb[1]+18)), "#191919")
    draw = ImageDraw.Draw(result)
    for i, (label, path) in enumerate(images):
        x,y=(i%cols)*thumb[0], (i//cols)*(thumb[1]+18)
        with Image.open(path) as image: result.paste(image.resize(thumb,Image.Resampling.LANCZOS),(x,y+18))
        draw.text((x+4,y+2), label, fill="white")
    result.save(output)


def run_one(binary, base, temp, look, lang, kind, routes, output, expected_word, expected_choice, preview_languages, kids=False):
    root = temp / "card"
    shutil.copytree(base, root, symlinks=True)
    state=root/"storage/bird-data/Bird/state"
    (state/"language").unlink(missing_ok=True)
    if kind!="built-in": (state/"language").write_text(lang+"\n")
    if kind=="draft-only":
        langdir=root/"storage/bird-data/Bird/languages"
        shutil.rmtree(langdir)
        shutil.copytree(preview_languages,langdir)
    if kids: (state/"lock").write_text("kids\n")
    plan=temp/"plan"
    plan.write_text("2000 .\n" + "".join("0 v "+r+"\n1200 p "+r+"\n" for r in routes)+"0 q\n")
    env=os.environ.copy()
    # At most 11 MiB for the ordinary route set. Do not save a film stream.
    p=subprocess.run([str(binary),str(root),str(plan)],capture_output=True,env=env,timeout=45)
    log=p.stderr.decode(errors="replace")
    output.mkdir(parents=True)
    (output/"film.log").write_text(log)
    found=re.findall(r"^TEXT_STATE (\S+) ((?:\d+ ){12})(\S+)$",log,re.M)
    locale=re.findall(r"^LOCALE (\d+) (\d+) (\S+)$",log,re.M)
    result={"look":look,"language":lang,"locale_scope":kind,"kids":kids,"exit":p.returncode,
            "expected_routes":routes,"observed_routes":[x[0] for x in found],"locale":locale,
            "scratch_draft_choices":kind=="draft-only","expected_manage_word":expected_word,"expected_choice":expected_choice,
            "captures":[],"candidates":len(re.findall(r"^CANDIDATE ",log,re.M))}
    if p.returncode or len(p.stdout)!=FRAME*len(found) or len(locale)!=1 or locale[0][2]!=expected_word or int(locale[0][0])!=expected_choice:
        result["status"]="UNVERIFIED";return result
    imgs=[]
    for i,(label, numbers, text) in enumerate(found):
        fields=dict(zip("view page selection count choice lock limited_calls bounds_calls overlap_calls look_draws expected_home_root observed_home_root".split(),map(int,numbers.split())))
        data=p.stdout[FRAME*i:FRAME*(i+1)]
        image=Image.frombytes("RGB",SIZE,data,"raw","BGRX")
        path=output/(label+".png");image.save(path)
        imgs.append((label,path))
        fields.update(route=label,selected_hex=text,sha256=hashlib.sha256(data).hexdigest(),image=path.name)
        # Check the real route and long selection, not simply the scripted label.
        expected_view={"home":0,"home-long":0,"play":0,"manage":0,"systems":2,"long-game":3,
                       "long-folder":5,"long-media":6,"kids-favorite":4}.get(label,0)
        # Root-oriented looks may enter the chosen top-level category
        # during their own draw. Verify the actual menu ancestor against the
        # selected root before drawing, rather than assuming view==HOME.
        root_match=(fields["expected_home_root"]>0 and fields["expected_home_root"]==fields["observed_home_root"])
        fields["route_verified"]=((root_match if label in ("home","home-long") else fields["view"]==expected_view) and fields["count"]>0
            and (not label.startswith("settings-") or fields["page"]==int(label[9:]))
            and (not label.startswith("long-") or (text!="-" and len(bytes.fromhex(text))>=80)))
        result["captures"].append(fields)
    if imgs: photo_sheet(imgs,output/"gallery.png")
    result["status"]=("REVIEW" if [x[0] for x in found]==routes
                      and all(x["route_verified"] for x in result["captures"]) else "PARTIAL")
    if (root/"run/bird/bird-launch-request").exists(): result["status"]="UNVERIFIED"
    return result


def candidate_map(out, work, locales, release, preview):
    """Map exact encoded primitive inputs to the existing translation key(s).

    Unmatched text (including user filenames, combined or transformed labels)
    remains explicitly unknown instead of fuzzy-matching a wrong translation.
    Pictures are full-size checkpoint PNGs, not proof a transient draw still
    exists after settling. Candidate records are not a defect count.
    """
    g=runpy.run_path(str(work/"draft-generator/generate-launcher-menu.py"),run_name="text_key_review")
    home,settings,words=g["parse"](g["SOURCE"].read_text())
    order=g["live"](home,settings)
    english=g["texts"](order,settings,words)
    slots=g["slots"](order,settings,words)
    keys=g["keys"](slots,english)
    slot_by_key={k:(slot,e) for k,slot,e in zip(keys,slots,english) if k}
    maps={}
    for code,kind in locales.items():
        current={}
        if code=="en":
            for _,(slot,e) in slot_by_key.items():
                current.setdefault(g["packed"](e)[:-1].hex(),[]).append((slot,e,e))
        else:
            data=((preview if kind=="draft-only" else release)/(code+".birdlang")).read_bytes()
            count=int.from_bytes(data[20:24],"little")
            wire_keys=[int.from_bytes(data[i:i+4],"little") for i in range(24,24+count*4,4)]
            texts=data[24+4*count:].split(b"\0",count)
            own=g["translated"](code+".tsv",(g["TEXTS"]/(code+".tsv")).read_text(),order,settings,words)
            own_by_key=dict(zip(keys,own))
            for k,t in zip(wire_keys,texts):
                if k in slot_by_key:
                    slot,eng=slot_by_key[k]
                    current.setdefault(t.hex(),[]).append((slot,eng,own_by_key[k]))
        maps[code]=current
    rows=[]
    for log in sorted(out.glob("*/*/film.log")):
        look,lang=log.parent.parent.name,log.parent.name
        route="startup"
        if lang not in maps: continue
        for line in log.read_text().splitlines():
            if line.startswith("ROUTE "): route=line.split()[1]
            elif line.startswith("CANDIDATE "):
                parts=line.split()
                if len(parts)!=10: raise RuntimeError("candidate log format changed: "+line[:120])
                x,y,scale,limit,length,screen,bounds,overlap=map(int,parts[1:9])
                raw=parts[9]
                picture=log.parent/(route+".png")
                rows.append(dict(look=look,language=lang,route=route,x=x,y=y,scale=scale,
                    limit=limit,length=length,direct=bool(screen),bounds=bool(bounds),overlap=bool(overlap),
                    encoded_text=raw, keys=maps[lang].get(raw,[]),
                    picture=str(picture.relative_to(out)) if picture.is_file() else None))
    (out/"candidate-keys.json").write_text(json.dumps(rows,ensure_ascii=False,indent=1)+"\n")
    return {"primitive_candidates":len(rows),"exact_key_matches":sum(bool(r["keys"]) for r in rows)}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("repo",type=Path);ap.add_argument("out",type=Path);ap.add_argument("looks",nargs="*")
    ap.add_argument("--cc",default="clang");ap.add_argument("--expect-head",required=True)
    ap.add_argument("--languages",nargs="+")
    ap.add_argument("--candidate-map-only",action="store_true",help="rebuild only the candidate-to-key table from existing exact-source captures")
    a=ap.parse_args()
    repo,out=a.repo.resolve(),a.out.resolve()
    if repo==out or repo in out.parents: ap.error("use scratch output outside checkout")
    head=matrix.run(["git","-C",repo,"rev-parse","HEAD"]).stdout.strip()
    if not head.startswith(a.expect_head): ap.error("source identity mismatch")
    looks=sorted(x.parent.name for x in (repo/"launcher").glob("*/look.h"))
    if set(a.looks)-set(looks): ap.error("unknown look")
    if a.candidate_map_only:
        previous=json.loads((out/"results.json").read_text())
        if previous["source"]!=head: ap.error("matrix source identity mismatch")
        with tempfile.TemporaryDirectory(dir=out,prefix="candidate-map-") as tmp:
            work=Path(tmp)
            langs,_,_,_,_,release,preview,_=language_files(repo,work)
            for directory,key in ((release,"shipped_file_sha256"),(preview,"preview_file_sha256")):
                hashes={f.stem:hashlib.sha256(f.read_bytes()).hexdigest() for f in directory.glob("*.birdlang")}
                if hashes!=previous[key]: ap.error("matrix language bytes differ")
            print(json.dumps(candidate_map(out,work,langs,release,preview)))
        return 0
    out.mkdir(exist_ok=False)
    meta={"source":head,"tool_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),"launcher_diff_sha256":hashlib.sha256(subprocess.check_output(["git","-C",repo,"diff","--binary","HEAD","--","launcher","apps"])).hexdigest(),"compiler":matrix.run([a.cc,"--version"]).stdout.splitlines()[0],
          "scope":"host film; explicit states; visual REVIEW, not conformance", "rows":[]}
    with tempfile.TemporaryDirectory(dir=out,prefix="scratch-") as tmp:
        work=Path(tmp)
        langs,expected_words,choices,required,sizes,release,preview,preview_header=language_files(repo,work)
        if set(a.languages or [])-set(langs): ap.error("unknown language")
        meta["locales"]=langs
        meta["draft_reader"]={"original_capacity":int(re.search(r"#define MENU_TEXT_BYTES (\d+)U",(repo/"launcher/menu.generated.h").read_text())[1]),
                              "preview_capacity":int(re.search(r"#define MENU_TEXT_BYTES (\d+)U",preview_header.read_text())[1]),
                              "required_menu_bytes":required,"file_bytes":sizes,"choices":choices,
                              "preview_header_sha256":hashlib.sha256(preview_header.read_bytes()).hexdigest()}
        meta["shipped_file_sha256"]={p.stem:hashlib.sha256(p.read_bytes()).hexdigest() for p in release.glob("*.birdlang")}
        meta["preview_file_sha256"]={p.stem:hashlib.sha256(p.read_bytes()).hexdigest() for p in preview.glob("*.birdlang")}
        source=adapter(repo,work,preview_header)
        chosen=a.languages or list(langs)
        drafts={l for l,k in langs.items() if k=="draft-only"}
        routes=["home","home-long","play","systems","long-game","long-folder","long-media","manage"]
        routes+=["settings-"+str(p) for p in settings_pages(repo)]
        meta["routes"]=routes
        detector_checked=False
        for look in a.looks or looks:
            if look=="plumage":
                for lang in a.languages or langs:
                    meta["rows"].append(dict(look=look,language=lang,status="UNAVAILABLE",reason=matrix.EXTERNAL[look]))
                continue
            try:
                with tempfile.TemporaryDirectory(dir=work,prefix=look+"-") as tmp2:
                    looktmp=Path(tmp2);binary=looktmp/"film"
                    flags=[a.cc,"-O2","-std=gnu11","-w",f'-DBIRD_LOOK="{look}/look.h"']
                    matrix.run([*flags,"-o",binary,source],timeout=180)
                    widebin=looktmp/"film-draft"
                    if drafts.intersection(chosen): matrix.run([*flags,"-DAUDIT_DRAFT_CHOICES=1","-o",widebin,source],timeout=180)
                    base=looktmp/"base";make_card(repo,base,look,release)
                    if not detector_checked:
                        control=looktmp/"control";shutil.copytree(base,control,symlinks=True)
                        plan=looktmp/"control.txt";plan.write_text("2000 v selftest\n")
                        proc=subprocess.run([str(binary),str(control),str(plan)],capture_output=True,timeout=20)
                        if proc.returncode or b"DETECTOR_SELFTEST_PASS" not in proc.stderr:
                            raise RuntimeError("candidate detector positive controls failed")
                        meta["detector_selftest"]="PASS (normal/clipped+offscreen/overlap)"
                        detector_checked=True
                    for lang in a.languages or langs:
                        modes=(False,True) if look=="duckling" else (False,)
                        for kids in modes:
                            label=look+"-kids" if kids else look
                            with tempfile.TemporaryDirectory(dir=looktmp) as tmp3:
                                try:
                                    row=run_one(widebin if lang in drafts else binary,base,Path(tmp3),label,lang,langs[lang],
                                                ["kids-favorite"] if kids else routes,out/label/lang,expected_words[lang],choices[lang],preview,kids)
                                except (OSError,ValueError,subprocess.SubprocessError) as exc:
                                    row=dict(look=label,language=lang,status="UNVERIFIED",reason=str(exc))
                            if look=="artbook": row["art"]="plain fallback only"
                            if look=="duckling" and not kids: row["art"]="unlocked plain fallback"
                            meta["rows"].append(row)
                            print(label,lang,row["status"],len(row.get("captures",[])),row.get("candidates",0),flush=True)
            except (OSError,RuntimeError,subprocess.SubprocessError) as exc:
                print(look,"UNVERIFIED",str(exc),flush=True)
                for lang in a.languages or langs:
                    meta["rows"].append(dict(look=look,language=lang,status="UNVERIFIED",reason=str(exc),stderr=(getattr(exc,"stderr","") or "")[-1500:]))
            (out/"results.json").write_text(json.dumps(meta,indent=2)+"\n")
        meta["candidate_summary"]=candidate_map(out,work,langs,release,preview)
    (out/"results.json").write_text(json.dumps(meta,indent=2)+"\n")
    with (out/"matrix.tsv").open("w") as stream:
        stream.write("look\tlanguage\tstatus\tcaptures\tverified_routes\tclipping_candidates\n")
        for row in meta["rows"]:
            stream.write("\t".join(map(str,[row["look"],row["language"],row["status"],len(row.get("captures",[])),
                sum(x["route_verified"] for x in row.get("captures",[])),row.get("candidates",0)]))+"\n")
    return int(any(x["status"] in ("PARTIAL","UNVERIFIED") for x in meta["rows"]))

if __name__=="__main__":
    sys.exit(main())
