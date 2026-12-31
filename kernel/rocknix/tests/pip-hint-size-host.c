/* Actual PiP help renderer only; no video, plane, input or shared device. */
#include <stdio.h>
#include <stdlib.h>
#include "../../../tools/system/bird-pip.h"
#include "../../../tools/pip/bird-pip-hints.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static unsigned ink(int top,int end) {
    unsigned n=0;
    for(int i=top*KIT_W;i<end*KIT_W;i++)n+=kit_canvas()[i]!=0x101018;
    return n;
}
int main(int argc,char **argv) {
    if(argc!=3)return 2;
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    kit_fill(0,0,KIT_W,KIT_H,0x101018);
    pip_hint_picture(atoi(argv[2]));
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    if(KIT_NARROW || KIT_TALL){
        if(ink(BIRD_PIP_BAR_H,KIT_H))return 4;
        printf("%u\n",ink(0,BIRD_PIP_BAR_H));
    }else{
        unsigned expected=0;
        for(int i=0;i<2;i++){
            kit_fill(0,0,KIT_W,KIT_H,0x101018);
            kit_hint_center(0,KIT_W,100,0xffffff,0x101018,pip_hints[i]);
            expected+=ink(90,135);
        }
        /* Measure the substitution on the full-width reference. In both
         * modes only the stick name becomes the Menu + X chord. */
        const char *line=kit_word(pip_hints[0]), *verb=strchr(line,' '), *end=strstr(line,"  ");
        char group[96];
        if (!verb || !end || end<=verb || end-line>=(int)sizeof(group)-8 || strncmp(end+2,"DPAD ",5))return 5;
        snprintf(group,sizeof(group),"%.*s",(int)(end-line),line);
        kit_fill(0,0,KIT_W,KIT_H,0x101018);
        kit_hint_center(0,KIT_W,100,0xffffff,0x101018,group);
        unsigned replacement=expected-ink(90,135);
        snprintf(group,sizeof(group),"M + X%.*s",(int)(end-verb),verb);
        kit_fill(0,0,KIT_W,KIT_H,0x101018);
        kit_hint_center(0,KIT_W,100,0xffffff,0x101018,group);
        printf("%u %u\n",expected,replacement+ink(90,135));
    }
    return fclose(out)!=0;
}
