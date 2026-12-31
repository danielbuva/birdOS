/* Actual Profiles list drawing only, entirely original in-memory persons. */
#define main profiles_program_main
#include "../../../tools/system/bird-players.c"
#undef main
#include <assert.h>
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static void row_reference(void)
{
    /* Entirely original persons, no real profile or file operations. */
    const int actives[]={0,1,MOST};
    const int removed[]={0,1,34};
    const int pages[]={0,RESTORE_LIMIT,2*RESTORE_LIMIT};
    struct person saved[PEOPLE];
    for(unsigned a=0;a<sizeof(actives)/sizeof(*actives);a++)
        for(unsigned r=0;r<sizeof(removed)/sizeof(*removed);r++)
            for(int has_guest=0;has_guest<2;has_guest++) {
                int active=actives[a],retired=removed[r],guest_at=-1;
                memset(people,0,sizeof(people));people_count=0;
                for(int i=0;i<active+retired;i++) {
                    if(has_guest && i==active) {
                        guest_at=people_count++;
                        people[guest_at]=(struct person){.id=GUEST,.name="Original Guest",.kind=IS_GUEST};
                    }
                    struct person *p=&people[people_count++];
                    snprintf(p->id,sizeof(p->id),"%d",i+1);
                    snprintf(p->name,sizeof(p->name),"Original %d",i+1);
                    p->kind=i<active?(i%2?KID:PLAYER):REMOVED;
                }
                if(has_guest && guest_at<0) {
                    guest_at=people_count++;
                    people[guest_at]=(struct person){.id=GUEST,.name="Original Guest",.kind=IS_GUEST};
                }
                memcpy(saved,people,sizeof(saved));
                for(unsigned page=0;page<sizeof(pages)/sizeof(*pages);page++) {
                    restore_first=pages[page];
                    fill_rows();
                    int first=retired?pages[page]<retired?pages[page]:(retired-1)/RESTORE_LIMIT*RESTORE_LIMIT:0;
                    int visible=retired-first<RESTORE_LIMIT?retired-first:RESTORE_LIMIT;
                    assert(row_count==active+1 && restore_total==retired &&
                           restore_first==first && restore_count==visible);
                    for(int i=0;i<active;i++)assert(rows[i]==&people[i]);
                    assert(rows[active]==(has_guest?&people[guest_at]:&nobody_yet));
                    for(int i=0;i<visible;i++)
                        assert(restore_rows[i]==&people[people_count-1-first-i]);
                    assert(item_count()==active+2+visible+(first>0)+(first+visible<retired));
                    assert(!memcmp(saved,people,sizeof(saved)));
                }
            }
    restore_first=0;
}
int main(int argc,char **argv){
    if(argc!=2)return 2;
    row_reference();
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    people[0]=(struct person){.id="1",.name="Original Player",.kind=PLAYER};
    people[1]=(struct person){.id="2",.name="Original Child",.kind=KID};
    people[2]=(struct person){.id="3",.name="我的原创角色我的原创角色我的原创",.kind=REMOVED};
    people_count=3;
    strcpy(now,"1");
    fill_rows();
    for(int i=0;i<item_count();i++){
        struct kit_list list = profile_list();
        list.selected = i;
        profile_picture(&list);
        if(KIT_W<720){
            static uint32_t saved[KIT_W*KIT_H];
            memcpy(saved,kit_canvas(),sizeof(saved));
            char v[64];snprintf(v,sizeof(v),"%s",value(NULL,i)?value(NULL,i):"");
            const char *name=label(NULL,i);
            if(kit_text_width(name,2)+(*v?kit_text_width(v,2)+12:0)>KIT_W-48) return 5;
            kit_fill(0,0,KIT_W,KIT_H,KIT_ACTIVE);
            int y=80+i*32;
            kit_text(24,y+7,2,KIT_ACTIVE_TEXT,name);
            if(*v)kit_text_right(KIT_W-24,y+7,2,KIT_ACTIVE_TEXT,v);
            for(int r=y;r<y+28;r++)
                if(memcmp(saved+r*KIT_W+12,kit_canvas()+r*KIT_W+12,(KIT_W-24)*4U))return 6;
            memcpy(kit_canvas(),saved,sizeof(saved));
        }
        if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    }
    return fclose(out)!=0;
}
