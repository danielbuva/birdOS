/* Real pre-clip glyph ink; a non-text paint clears previous text ownership.
 * A new full frame clears all accounting. Images/direct writes are not
 * observed: a fixture must start a new frame or clear its box before redrawing. */
#include <stdio.h>
#include <string.h>
#include "bird-kit.h"
#include "bird-kit-audit.h"
#include "screen-text-audit.h"

static unsigned ink[KIT_W*KIT_H];
static struct screen_text_result result;
static const char *frame;
static char current[61];
static int left,top,right,bottom,origin_x,origin_y;
static unsigned run;
static bool lettering,allow_cut,off_screen,off_box,overlap;

void screen_text_frame(const char *name) {
    memset(ink,0,sizeof(ink));
    memset(&result,0,sizeof(result));
    frame=name;current[0]=0;run=0;lettering=false;allow_cut=false;
    screen_text_box(0,0,KIT_W,KIT_H);
}
void screen_text_box(int x,int y,int w,int h) {
    left=x;top=y;right=x+w;bottom=y+h;
}
void screen_text_allow_cut(bool allow) { allow_cut=allow; }
struct screen_text_result screen_text_result(void) { return result; }
void screen_text_report(const char *fixture,int state) {
    printf("TEXT_AUDIT %s %d %u %u %u %u %u %u %u %u\n",fixture,state,
           result.runs,result.screen,result.box,result.overlaps,result.missing,
           result.substitutes,result.cuts,result.allowed_cuts);
}

void kit_audit_begin(int x,int y,int scale,const char *text,int cells) {
    (void)scale;
    /* Some menu spans (rotated/limited) are not NUL-terminated. Never read
     * past their declared byte count solely for a diagnostic. */
    size_t bound=cells>=0&&cells<60?(size_t)cells:60;
    size_t n=0;
    while(n<bound&&text[n])n++;
    memcpy(current,text,n);current[n]=0;
    origin_x=x;origin_y=y;
    lettering=true;off_screen=off_box=overlap=false;
    run++;result.runs++;
}
void kit_audit_end(void) {
    lettering=false;
    if(off_screen)result.screen++;
    if(off_box)result.box++;
    if(overlap)result.overlaps++;
}
static void show_text(const char *text,int limit) {
    for(int i=0;i<limit&&text[i];i++){
        unsigned char c=(unsigned char)text[i];
        if(c>=0x20&&c<0x7f)fputc(c,stderr);
        else fprintf(stderr,"\\x%02X",c);
    }
}
static void say(const char *kind,int x,int y) {
    fprintf(stderr,"%s: %s at %d,%d (text starts %d,%d: ",
            frame?frame:"frame",kind,x,y,origin_x,origin_y);
    show_text(current,60);
    fputs(")\n",stderr);
}
void kit_audit_paint(int x,int y,int w,int h) {
    int r=x+w,b=y+h;
    if(lettering){
        if(!off_screen&&(x<0||y<0||r>KIT_W||b>KIT_H)){
            off_screen=true;say("text outside screen",x,y);
        }
        if(!off_box&&(x<left||y<top||r>right||b>bottom)){
            off_box=true;say("text outside declared box",x,y);
        }
    }
    if(x<0)x=0;
    if(y<0)y=0;
    if(r>KIT_W)r=KIT_W;
    if(b>KIT_H)b=KIT_H;
    for(int yy=y;yy<b;yy++)for(int xx=x;xx<r;xx++){
        unsigned *at=&ink[yy*KIT_W+xx];
        if(lettering){
            if(*at && *at!=run && !overlap){overlap=true;say("text ink overlap",xx,yy);}
            *at=run;
        }else *at=0;
    }
}
void kit_audit_fallback(unsigned code,unsigned replacement,int wide) {
    if(!lettering)return;
    if(replacement=='?'||wide){
        result.missing++;
        fprintf(stderr,"%s: missing glyph U+%04X (",frame,code);
        show_text(current,60);fputs(")\n",stderr);
    }else result.substitutes++;
}
void kit_audit_cut(const char *text,int shown,int total) {
    if(allow_cut)result.allowed_cuts++;
    else{
        result.cuts++;
        fprintf(stderr,"%s: cut text (%d/%d cells): ",frame,shown,total);
        show_text(text,60);fputc('\n',stderr);
    }
}
