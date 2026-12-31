/* Pure display of the PiP controls, separate from player/plane activity. */
#ifndef BIRD_PIP_HINTS_H
#define BIRD_PIP_HINTS_H
#include "bird-kit.h"
#include "../../apps/kit/bird-kit-layout.h"
#include <stdio.h>
#include <string.h>
static const char *const pip_hints[]={
    "STICK MOVE  DPAD CORNER  L1 R1 SIZE  A PAUSE",
    "L2 R2 SEEK  Y SWITCH AUDIO  X CLOSE  B BACK"
};
#if KIT_NARROW || KIT_TALL
static int pip_groups(const char *text, char groups[][96])
{
    int n=0;
    while (*text && n<4) {
        const char *end=strstr(text,"  ");
        if (!end) end=text+strlen(text);
        snprintf(groups[n++],96,"%.*s",(int)(end-text),text);
        text=end;
        while(*text==' ')text++;
    }
    return n;
}

static void pip_join(char *out,size_t size,char groups[][96],int count)
{
    *out=0;
    for(int i=0;i<count;i++) {
        size_t n=strlen(out);
        snprintf(out+n,size-n,"%s%.95s",n?"  ":"",groups[i]);
    }
}
#endif

static void pip_hint_picture(int free_move)
{
    (void)free_move;
#ifdef BIRD_DEVICE_NO_STICKS
    kit_fill(0, 0, KIT_W, BIRD_PIP_BAR_H, 0x101018);
#else
    kit_fill(0, 0, KIT_W, KIT_H, 0x101018);
#endif
#if KIT_NARROW || KIT_TALL
    const char *first=kit_word(pip_hints[0]), *second=kit_word(pip_hints[1]);
#ifdef BIRD_DEVICE_NO_STICKS
    /* The first two translated groups are STICK <move> and DPAD <corner>.
     * Name the current action first and the switch second. */
    char controls[192];
    const char *move=strchr(first,' '), *split=strstr(first,"  ");
    const char *rest=split ? strstr(split+2,"  ") : NULL;
    if (move && split && move<split && rest && !strncmp(split+2,"DPAD ",5)) {
        const char *corner=split+7;
        int n=(int)(split-move-1), m=(int)(rest-corner);
        snprintf(controls,sizeof(controls),"DPAD %.*s  M + X %.*s%s",
                 free_move?n:m,free_move?move+1:corner,
                 free_move?m:n,free_move?corner:move+1,rest);
        first=controls;
    }
#endif
    if (kit_hint_width(first)>KIT_W || kit_hint_width(second)>KIT_W) {
        char joined[384];
        snprintf(joined,sizeof(joined),"%s  %s",first,second);
        if (kit_hint_two_lines_gap(0,KIT_W,5,26,0xffffff,0x101018,joined))
            return;
        /* Try a single exchange of complete groups, retaining each caption
         * and keeping two rows within the existing bar. */
        char upper[4][96],lower[4][96],one[96],a[384],b[384];
        int n=pip_groups(first,upper),m=pip_groups(second,lower);
        for(int i=0;i<n;i++)for(int j=0;j<m;j++){
            strcpy(one,upper[i]);strcpy(upper[i],lower[j]);strcpy(lower[j],one);
            pip_join(a,sizeof(a),upper,n);pip_join(b,sizeof(b),lower,m);
            if(kit_hint_width(a)<=KIT_W && kit_hint_width(b)<=KIT_W){
                kit_hint_center(0,KIT_W,5,0xffffff,0x101018,a);
                kit_hint_center(0,KIT_W,31,0xffffff,0x101018,b);
                return;
            }
            strcpy(one,upper[i]);strcpy(upper[i],lower[j]);strcpy(lower[j],one);
        }
    }
    kit_hint_center(0,KIT_W,5,0xffffff,0x101018,first);
    kit_hint_center(0,KIT_W,31,0xffffff,0x101018,second);
#else
    kit_hint_center(0, KIT_W, 7, 0xffffff, 0x101018, pip_hints[0]);
    kit_hint_center(0, KIT_W, 31, 0xffffff, 0x101018, pip_hints[1]);
#endif
}
#endif
