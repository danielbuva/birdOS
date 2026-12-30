/* Native menu/catalogue operations over an original generated library.
 * The test reads its expected rows using libc; the menu cannot use syscalls. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#include "../../../launcher/bird-launcher.c"
#undef pollfd
#undef timespec

long bird_test_syscall6(long n,long a,long b,long c,long d,long e,long f) {
    (void)n;(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;
    fprintf(stderr,"unexpected launcher syscall\n");
    abort();
}

int main(int argc,char **argv) {
    if(argc!=2)return 2;
    FILE *expected=fopen(argv[1],"r");
    if(!expected)return 2;
    char text[1024],line[CATALOG_PATH_MAX_BYTES+1U];
    unsigned rows_checked=0,pages=0;
    view=VIEW_GAMES;
    for(u32 system=0;system<catalog.system_count;system++){
        active_system=system;
        if(!fgets(text,sizeof(text),expected))return 3;
        text[strcspn(text,"\n")]=0;
        if(strcmp(text,catalog_system_name(system))||current_count()!=3500U)return 4;
        for(u32 row=0;row<current_count();row++){
            if(!fgets(text,sizeof(text),expected))return 3;
            text[strcspn(text,"\n")]=0;
            char *path=strchr(text,'\t');
            if(!path)return 3;
            *path++=0;
            selection=row;
            u32 item=item_on_row(row);
            if(item==ITEM_NONE||!item_exists(item)||strcmp(item_name(item),text)||
               strcmp(catalog_entry_path(item),path))return 5;
            u32 bytes=item_line(item,line);
            if(bytes!=strlen(path)||memcmp(line,path,bytes)||
               find_item(line,bytes)!=item)return 6;
            u32 first=viewport_first(view,row);
            if(first>row||row-first>=MENU_PAGE_ROWS||first%MENU_PAGE_ROWS)return 7;
            if(row==first)pages++;
            if(row!=0&&item==item_on_row(row-1))return 8;
            rows_checked++;
        }
        if(item_on_row(current_count())!=ITEM_NONE)return 9;
    }
    if(fgets(text,sizeof(text),expected)||fclose(expected))return 10;
    if(catalog.system_count!=4U||rows_checked!=14000U)return 11;
    printf("PASS %u ordinary menu rows and path roundtrips, %u page starts, %u systems\n",
           rows_checked,pages,catalog.system_count);
    return 0;
}
