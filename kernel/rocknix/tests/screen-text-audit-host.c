/* Actual kit renderer with an observer. Controlled valid text verifies each
 * diagnostic independently; ordinary original pages must have no findings. */
#include <stdio.h>
#include <stdlib.h>
#include "bird-kit.h"
#include "screen-text-audit.h"

static struct kit_event none(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static int clean(struct screen_text_result r) {
    return !r.screen&&!r.box&&!r.overlaps&&!r.missing&&!r.cuts;
}
int main(void) {
    kit_open_inside(none,NULL);
    screen_text_frame("ordinary");
    kit_page("PROFILES");
    screen_text_box(20,70,KIT_W-40,300);
    kit_text(24,80,2,KIT_TEXT,"Original title");
    kit_text_right(KIT_W-24,112,2,KIT_TEXT,"Original value");
    kit_text_wrap(24,145,KIT_W-48,2,KIT_TEXT,"An original description that wraps naturally across the available space.");
    screen_text_box(0,0,KIT_W,KIT_H);
    kit_help("A SELECT   B BACK");
    struct screen_text_result r=screen_text_result();
    if(!clean(r)||r.runs<4)return 3;
    screen_text_frame("box");
    kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
    screen_text_box(20,70,20,40);
    kit_text(24,80,2,KIT_TEXT,"ORIGINAL");
    r=screen_text_result();
    if(r.box!=1||r.screen||r.overlaps||r.missing||r.cuts)return 4;
    screen_text_frame("screen");
    kit_text(KIT_W-4,80,2,KIT_TEXT,"ORIGINAL");
    r=screen_text_result();
    if(r.screen!=1||r.box!=1||r.overlaps||r.missing||r.cuts)return 5;
    screen_text_frame("overlap");
    kit_text(24,80,2,KIT_TEXT,"ORIGINAL");
    kit_text(24,80,2,KIT_TEXT,"ORIGINAL");
    r=screen_text_result();
    if(r.overlaps!=1||r.screen||r.box||r.missing||r.cuts)return 6;
    screen_text_frame("redraw");
    kit_text(24,80,2,KIT_TEXT,"ORIGINAL");
    kit_fill(20,76,160,30,KIT_BACK);
    kit_text(24,80,2,KIT_TEXT,"ORIGINAL");
    if(!clean(screen_text_result()))return 7;
    screen_text_frame("glyph");
    kit_text(24,80,2,KIT_TEXT,"Original 🦄");
    r=screen_text_result();
    if(r.missing!=1||r.overlaps||r.screen||r.box||r.cuts)return 8;
    screen_text_frame("cut");
    kit_text_cut(24,80,48,2,KIT_TEXT,"ORIGINAL LONG TITLE");
    r=screen_text_result();
    if(r.cuts!=1||r.missing||r.overlaps||r.box||r.screen)return 9;
    screen_text_frame("allowed cut");
    screen_text_allow_cut(true);
    kit_text_cut(24,80,48,2,KIT_TEXT,"ORIGINAL LONG TITLE");
    r=screen_text_result();
    if(!clean(r)||r.allowed_cuts!=1)return 10;
    puts("PASS ordinary page, box, screen, ink overlap, cleared redraw, missing glyph, cut and allowed cut");
    return 0;
}
