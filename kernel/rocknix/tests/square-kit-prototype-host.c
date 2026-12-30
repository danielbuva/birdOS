/* K1 host-only geometry experiment. The app kit draws ordinary memory pixels. */
#include "bird-kit.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>

static struct kit_event done(int ms,void *data) {
    (void)ms;(void)data;return (struct kit_event){KIT_PRESS,KIT_B};
}
static const char *label(void *data,int row) {
    (void)data;static char text[32];
    snprintf(text,sizeof(text),"Original row %02d",row+1);return text;
}
static const char *value(void *data,int row) {
    (void)data;return row&1?"ON":"OFF";
}
int main(int argc,char **argv) {
    assert(argc==2&&KIT_W==720&&(KIT_H==480||KIT_H==720));
    kit_open_inside(done,NULL);
    kit_page("SETTINGS");
    struct kit_list list={.count=24,.selected=2,.label=label,.value=value};
    kit_list_draw(&list);
    kit_status("CHOOSE ONE");kit_help("A SELECT   B BACK");
    FILE *out=fopen(argv[1],"wb");assert(out);
    assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
    assert(!fclose(out));
    printf("rows=%d top=%d selected=%d\n",list.rows,list.top,list.selected);
}
