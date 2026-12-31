/* Actual standalone Bluetooth display code, original in-memory rows only.
 * No BlueZ, bus, hardware, input, pairing or service is used. */
#define main bluetooth_program_main
#include "../../../tools/system/bird-bluetooth.c"
#undef main

static unsigned pixels[BIRD_DEVICE_FB_HEIGHT * FB_STRIDE];
static unsigned reference[BIRD_DEVICE_FB_HEIGHT * FB_STRIDE];

static int same(int x,int y,int w,int h) {
    for(int r=y;r<y+h;r++)
        if(memcmp(pixels+r*FB_STRIDE+x,reference+r*FB_STRIDE+x,w*sizeof(*pixels)))return 0;
    return 1;
}

int main(void) {
    int left=(BIRD_DEVICE_FB_WIDTH-544)/2;
    fb=pixels;
    struct bird_row toggle={.kind=BIRD_ROW_SWITCH};
    for(int on=0;on<2;on++){
        screen_on=on;
        memset(pixels,0,sizeof(pixels));memset(reference,0,sizeof(reference));
        draw_row(&toggle,116,true);
        bird_screen_fill(reference,FB_STRIDE,left,116,544,44,PAPER);
        bird_screen_draw(reference,FB_STRIDE,left+20,128,"BLUETOOTH",3,PANEL);
        if(!same(left,116,240,44))return 1;
        const char *value=on?"ON":"OFF";
        int x=left+514-(int)strlen(value)*18;
        bird_screen_draw(reference,FB_STRIDE,x,128,value,3,PANEL);
        if(!same(x,128,(int)strlen(value)*18,21))return 2;
    }
    struct bird_row device={.kind=BIRD_ROW_DEVICE,.device=0};
    strcpy(devices[0].address,"02:00:00:00:00:01");
    devices[0].paired=true;
    devices[0].connected=true;
    const char *names[]={"Original Pad","Original Controller"};
    const char *lines[]={"ORIGINAL PAD       CONNECTED","ORIGINAL CONTROLLE CONNECTED"};
    for(unsigned i=0;i<2;i++){
        strcpy(devices[0].name,names[i]);
        memset(pixels,0,sizeof(pixels));memset(reference,0,sizeof(reference));
        draw_row(&device,116,true);
        bird_screen_fill(reference,FB_STRIDE,left,116,544,44,PAPER);
        bird_screen_draw(reference,FB_STRIDE,left+20,128,lines[i],3,PANEL);
        if(!same(left,116,544,44))return 3;
    }
    /* Ordinary disconnected and highlighted/unhighlighted names retain all
     * their ink. Compare the whole row, not just its bounding rectangle. */
    devices[0].connected=false;
    strcpy(devices[0].name,"Original Pad");
    for(int chosen=0;chosen<2;chosen++) {
        unsigned ink=chosen?PANEL:PAPER, back=chosen?PAPER:PANEL;
        memset(pixels,0,sizeof(pixels));memset(reference,0,sizeof(reference));
        draw_row(&device,116,chosen);
        bird_screen_fill(reference,FB_STRIDE,left,116,544,44,back);
        bird_screen_draw(reference,FB_STRIDE,left+20,128,"ORIGINAL PAD",3,ink);
        if(!same(left,116,544,44))return 5;
    }
    /* Section labels and the ordinary pairing guidance are draw-only;
     * this never starts discovery or changes an actual controller. */
    static const enum bird_row_kind kinds[]={BIRD_ROW_KNOWN,BIRD_ROW_OTHER,BIRD_ROW_NOTE};
    static const char *const headings[]={"KNOWN DEVICES","OTHER DEVICES","PUT A CONTROLLER IN PAIRING MODE"};
    for(unsigned i=0;i<sizeof(kinds)/sizeof(*kinds);i++) {
        struct bird_row heading={.kind=kinds[i]};
        int h=bird_row_height(&heading);
        memset(pixels,0,sizeof(pixels));memset(reference,0,sizeof(reference));
        draw_row(&heading,116,false);
        bird_screen_fill(reference,FB_STRIDE,left,116,544,h,GROUND);
        bird_screen_draw(reference,FB_STRIDE,left+20,124,headings[i],2,MUTED);
        if(!same(left,116,544,h))return 6;
    }
    memset(pixels,0,sizeof(pixels));
    const char *labels[]={"A TURN BLUETOOTH ON","A TURN BLUETOOTH OFF","A CONNECT   X FORGET","A DISCONNECT   X FORGET","A PAIR"};
    for(unsigned i=0;i<sizeof(labels)/sizeof(*labels);i++){
        memset(pixels,0,sizeof(pixels));
        draw_hint(391,PAPER,PANEL,labels[i]);
        int lo=BIRD_DEVICE_FB_WIDTH,hi=-1;
        for(int y=380;y<430;y++)for(int x=0;x<BIRD_DEVICE_FB_WIDTH;x++)
            if(pixels[y*FB_STRIDE+x]){if(x<lo)lo=x;if(x>hi)hi=x;}
        if(lo<=0||hi>=BIRD_DEVICE_FB_WIDTH-1||hi<=lo||
            abs(lo+hi-(BIRD_DEVICE_FB_WIDTH-1))>8)return 4;
    }
    puts("PASS two switch rows, two connected and two disconnected controller rows, three headings and five complete centered hints; no bus");
    return 0;
}
