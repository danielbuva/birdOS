/* Actual flat original quail cards, no voice, actions, file settings or network. */
#define main welcome_program_main
#include "../../../apps/welcome/welcome.c"
#undef main
#include "screen-text-audit.h"
#include <assert.h>
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;
    return (struct kit_event){KIT_QUIT,0};
}
static void compact(char *out,const char *in) {
    while(*in) {
        if(!strncmp(in,"(M)",3)){*out++='M';in+=3;}
        else if(*in==' '||*in=='\n')in++;
        else *out++=*in++;
    }
    *out=0;
}
static void check_card(const struct state *st) {
    if(KIT_W>=720)return;
#if KIT_NARROW
    struct said now=words_of_turn(st->turn);
    const struct spot *at=&spots[stands[st->turn]];
    char words[256],line[6][192],expected[512],actual[512];
    snprintf(words,sizeof(words),kit_word(now.text),named(st->turn));
    compact(expected,words);compact(actual,speech);
    if(strcmp(expected,actual)){fprintf(stderr,"turn %d lost speech: %s != %s\n",st->turn,actual,expected);exit(4);}
    int scale,lines=card_lines(words,at,line,&scale);
    int top=at->middle?at->middle-lines*scale*11/2+2:272;
    int bird_left=at->x-QUAIL_SIZE/2,bird_top=at->y-QUAIL_SIZE;
    if(bird_left<0||bird_left+QUAIL_SIZE>KIT_W||bird_top<0)exit(5);
    for(int i=0;i<lines;i++){
        int width=kit_text_width(kit_word(line[i]),scale);
        int x=at->words-(width-scale)/2;
        int y=top+i*scale*11;
        if(x<0||x+width>KIT_W||y-scale<0||y+11*scale>426){
            fprintf(stderr,"turn %d text %d %d..%d\n",st->turn,x,y,y+11*scale);exit(6);
        }
        if(at->middle && y<at->y && y+11*scale>bird_top &&
           x<bird_left+QUAIL_SIZE && x+width>bird_left){
            fprintf(stderr,"turn %d speech and bird overlap\n",st->turn);exit(7);
        }
    }
    if(now.other){
        const char *replies[]={now.answer,now.other};
        for(int j=0;j<2;j++){
            int width=kit_text_width(kit_word(replies[j]),3);
            int x=at->two[j]-width/2;
            if(x-(j==st->pick?36:0)<0||x+width>KIT_W)exit(11);
            if(at->reply<at->y&&at->reply+33>bird_top&&
               x<bird_left+QUAIL_SIZE&&x+width>bird_left)exit(12);
        }
    }
    if(st->turn==STEPS){
        const char *steps_text[]={SAY_STEP_OUT,SAY_STEP_PUT,SAY_STEP_COPY,SAY_STEP_BACK,SAY_OR_WIFI,TRAIL_SHARING};
        for(int j=0;j<6;j++)if(78+kit_text_width(kit_word(steps_text[j]),2)>KIT_W)exit(13);
    }
    static uint32_t saved[KIT_W*KIT_H];
    memcpy(saved,kit_canvas(),sizeof(saved));
    kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
    draw_bird(now.move==QUAIL_GLAD,bird_left,bird_top);
    for(int i=0;i<KIT_W*KIT_H;i++)
        if(kit_canvas()[i]!=KIT_BACK && saved[i]!=kit_canvas()[i])exit(8);
    kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
    const char *hint=plain?"A OK":st->turn==HELLO?"A NEXT  SELECT + START SKIP INTRODUCTION":
      now.other?"A ANSWER  B BACK  SELECT + START SKIP INTRODUCTION":"A NEXT  B BACK  SELECT + START SKIP INTRODUCTION";
    if(kit_hint_width(hint)>KIT_W &&
       !kit_hint_two_lines_gap(0,KIT_W,KIT_H-49,27,KIT_BAR,KIT_BACK,hint))exit(9);
    if(kit_hint_width(hint)<=KIT_W)kit_hint_center(0,KIT_W,440,KIT_BAR,KIT_BACK,hint);
    if(memcmp(saved+426*KIT_W,kit_canvas()+426*KIT_W,(KIT_H-426)*KIT_W*4U)){
        fprintf(stderr,"turn %d footer differs\n",st->turn);exit(10);
    }
    memcpy(kit_canvas(),saved,sizeof(saved));
#endif
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    int audit_state=0;flat=true;shown=INT_MAX;fade=16;
    parts="wifi,sharing,scraper,books,store";
    for(int i=0;i<END;i++){
        struct state st={i,0};
        screen_text_frame("welcome card");draw(&st,false);screen_text_report("welcome",audit_state++);
        if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
        check_card(&st);
        if(i==WIFI||i==PICTURES){
            st.pick=1;screen_text_frame("welcome choice");draw(&st,false);screen_text_report("welcome",audit_state++);
            if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
        check_card(&st);
        }
    }
    holding=COUNT(languages);
    for(int i=0;i<holding;i++)held[i]=i;
    screen_text_frame("language");language_picture(9,36);screen_text_report("welcome",audit_state++);
    if(KIT_W<720){
        int y=(424-holding*36)/2+8+9*36;
        unsigned mark=0;
        for(int j=y;j<y+24;j++)for(int x=KIT_W/2-160;x<KIT_W/2-142;x++)
            mark+=kit_canvas()[j*KIT_W+x]==KIT_ACTIVE;
        if(!mark)return 14;
    }
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    for(int i=0;i<2;i++){
        screen_text_frame("again");again_picture(i);screen_text_report("welcome",audit_state++);
        if(KIT_W<720){
            const struct card_line *lines=i?new_lines:can_lines;
            int count=i?COUNT(new_lines):COUNT(can_lines);
            int y=130;
            for(int j=0;j<count;j++)if(has(lines[j].needs)){
                int scale=kit_text_width(lines[j].text,3)<=KIT_W-40?3:2;
                if(kit_text_width(lines[j].text,scale)>KIT_W-40||y+11*scale>426)return 15;
                y+=36;
            }
            if(i)for(int j=0;j<COUNT(foot_lines);j++)if(has(foot_lines[j].needs)){
                int scale=kit_text_width(foot_lines[j].text,3)<=KIT_W-40?3:2;
                if(kit_text_width(foot_lines[j].text,scale)>KIT_W-40||y+14+11*scale>426)return 16;
                y+=36;
            }
        }
        if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    }
    struct state st={TRY,0};screen_text_frame("panel");draw(&st,false);panel(0);screen_text_report("welcome",audit_state++);
    if(KIT_W<720 && kit_text_width(SAY_PANEL,2)>424)return 17;
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    assert(audit_state==24);
    assert(spots[CENTRE].y==236+BODY_Y && spots[CENTRE].middle==0);
    assert(spots[LEFT].y==240+BODY_Y && spots[LEFT].middle==230+BODY_Y);
    assert(spots[RIGHT].y==240+BODY_Y && spots[CORNER].y==216+BODY_Y);
    /* Positive animation destinations share the exact shifted flat perches.
     * No animation loop, voice or external action is started here. */
    flat=false;
    quail_landed(spots[CENTRE].x,spots[CENTRE].y,5000);
    static const enum turn path[]={TRY,HOME,STEPS,BYE};
    for(unsigned i=0;i<sizeof(path)/sizeof(*path);i++){
        struct state next={path[i],0};
        const struct spot *destination=&spots[stands[next.turn]];
        assert(move_bird(&next,6000+1000*i));
        assert(q.to_x==destination->x && q.to_y==destination->y);
        quail_arrive(6500+1000*i);
        assert(q.x==destination->x && q.y==destination->y);
    }
    return fclose(out)!=0;
}
