/* Actual page composition, without publication or any bus operation. */
#define main bluetooth_program_main
#include "../../../tools/system/bird-bluetooth.c"
#undef main
#include <assert.h>

static char lang[256*1024];
int main(int argc,char **argv)
{
    assert(argc==5);
    if(strcmp(argv[1],"-")){
        FILE *f=fopen(argv[1],"rb");assert(f);
        size_t n=fread(lang,1,sizeof lang-1,f);assert(!fclose(f));
        assert(words_file(lang,(long)n));
    }
    devices[0]=(struct bird_device){.path="/original/one",.address="02:00:00:00:00:01",
        .name="Pad A",.icon="input-gaming",.paired=true,.connected=true};
    devices[1]=(struct bird_device){.path="/original/two",.address="02:00:00:00:00:02",
        .name="Pad B",.icon="input-gaming",.paired=true};
    devices[2]=(struct bird_device){.path="/original/three",.address="02:00:00:00:00:03",
        .name="Pad C",.icon="input-gaming",.seen=true};
    if(atoi(argv[4])) strcpy(devices[0].name,"Original Fictional Controller With A Longer Name");
    screen_on=atoi(argv[2])!=0;
    devices[0].connected=screen_on;
    selected=0;
    page_compose();
    assert(page_now.rows==(screen_on?6:4));
    FILE *f=fopen(argv[3],"wb");assert(f);
    assert(fwrite(page_now.text,1,page_now.length,f)==page_now.length);
    assert(!fclose(f));
    return 0;
}
