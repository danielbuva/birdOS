/* Real Radio drawing helpers with fictional stations, no player, network or I/O. */
#define main radio_program_main
#include "../../../apps/radio/app.c"
#undef main
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static const char *marker(void *data,int row) {(void)data;return row==1?"*":NULL;}
static void station_picture(const char *title, struct kit_list *list, bool directory) {
    kit_page(title);
    list->count=count;
    if(count)kit_list_draw(list);
    else if(directory)empty_draw();
    else kit_text_center(220,2,KIT_QUIET,"Press Y on a station to add it to Favorites");
    station_footer();
}
static FILE *out;
static void capture(void) {
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)exit(3);
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    struct kit_list home_list={.label=home_label,.value=home_value};
    net=NET_NONE_SAVED;
    home_picture(&home_list);capture();
    strcpy(current.name,"Original Station");strcpy(current.url,"fictional");
    player.keeper="fictional";minutes=15;net=NET_UP;
    home_picture(&home_list);capture();
    struct kit_list stations_list={.label=station_label,.value=marker};
    count=0;station_picture("FAVORITES",&stations_list,false);capture();
    net=NET_NONE_SAVED;station_picture("COUNTRY",&stations_list,true);capture();
    net=NET_UP;count=2;
    strcpy(stations[0].name,"Original Alpha");strcpy(stations[1].name,"Original Beta");
    station_picture("FAVORITES",&stations_list,false);capture();
    struct kit_list choice={.label=choice_label};
    strcpy(choices[0].name,"Original Genre A");strcpy(choices[1].name,"Original Genre B");
    choice_picture("GENRE",&choice);capture();
    count=24;
    for(int i=0;i<count;i++)snprintf(stations[i].name,sizeof(stations[i].name),"Original station %02d",i+1);
    stations_list.top=0;stations_list.selected=2;stations_list.rows=0;
    station_picture("FAVORITES",&stations_list,false);capture();
    if(stations_list.rows!=(KIT_TALL?12:7))return 4;
    return fclose(out)!=0;
}
