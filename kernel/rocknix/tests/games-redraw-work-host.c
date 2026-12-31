/* Q9q: actual shelf cursor/scroll repaint using original generated metadata.
 * No present(), download, card access, network, game or worker. */
#define main games_program_main
#include "../../../apps/games/games.c"
#undef main
#include <assert.h>
__attribute__((noinline,used)) void measure_begin(void){__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void){__asm__ volatile("" ::: "memory");}
static struct kit_event idle(int limit,void *data)
{(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
int main(int argc,char **argv)
{
    assert(argc==4);
    kit_open_inside(idle,NULL);
    struct shelf shelf=shelves[0];
    assert(shelf.count==24);
    struct kit_list list={.count=shelf.count,.label=game_label,.value=game_value,.data=&shelf};
    bool guidance=false;
    here[0]=true;here[1]=false;here[2]=true;
    struct game g=game_at(&shelf,0);
    shelf_picture(&shelf,&list,&g,NULL,true,true,&guidance);
    assert(!strcmp(argv[1],"move"));
    int previous=list.selected;
    measure_begin();
    assert(kit_list_event(&list,(struct kit_event){KIT_PRESS,KIT_DOWN}));
    g=game_at(&shelf,list.selected);
    shelf_picture(&shelf,&list,&g,NULL,false,true,&guidance);
    measure_end();
    assert(list.selected==previous+1 && !guidance && here[0]&&!here[1]&&here[2]);
    static uint32_t saved[KIT_W*KIT_H];
    memcpy(saved,kit_canvas(),sizeof saved);
    shelf_picture(&shelf,&list,&g,NULL,true,true,&guidance);
    assert(!memcmp(saved,kit_canvas(),sizeof saved));
    FILE *out=fopen(argv[3],"wb");assert(out);
    assert(fwrite(saved,1,sizeof saved,out)==sizeof saved);
    assert(!fclose(out));assert(wifi_in==-1&&!wifi);
    return 0;
}
