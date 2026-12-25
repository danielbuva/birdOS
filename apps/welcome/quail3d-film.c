#include "quail3d.h"
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
static struct kit_event w(int l,void*d){(void)l;(void)d;return (struct kit_event){0,0};}
static void typed(int y,int scale,uint32_t c,const char*t,int64_t since,bool*talk){
 int n=since<0?0:(int)(since/55),all=(int)strlen(t);char b[80];if(n<all&&since>=0)*talk=(n%4)<2;if(n>all)n=all;
 memcpy(b,t,n);b[n]=0;kit_text((720-kit_text_width(t,scale))/2,y,scale,c,b);}
int main(int argc,char**argv){(void)argc;kit_open_inside(w,0);bool bench=argc>2;
 static const struct{int at;enum quail_move m;int x,y;}act[]={{300,QUAIL_HOP_IN,360,226},{2850,QUAIL_TALK,0,0},{5100,QUAIL_GLAD,0,0},{6500,QUAIL_WALK,200,226},{7450,QUAIL_POINT,500,170},{10300,QUAIL_SURPRISED,0,0},{11900,QUAIL_GLAD,0,0},{13900,QUAIL_LEAVE,-110,226}};
 int next=0;double worst=0,sum=0;int many=0;
 for(int f=0;f<16*60;f++){int64_t t=f*1000/60,now=100000+t;bool talk=false;
  while(next<8&&t>=act[next].at){quail_do(act[next].m,act[next].x,act[next].y,now);next++;}
  kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);quail_forget();
  if(t<6400){typed(262,5,KIT_TEXT,"HELLO!",t-2950,&talk);typed(326,3,KIT_QUIET,"THIS IS YOUR HANDHELD.",t-3500,&talk);
   kit_help("A HELLO  START SKIP");}
  else if(t<13800){bool on=t>=10250&&t<10600;
   if(t>=6700&&t<11800){uint32_t c=on?KIT_ACTIVE:KIT_PANEL;int y=on?146:142;kit_fill(424,142,168,60,0x05070a);kit_fill(424,y,168,54,c);kit_text(424+(168-kit_text_width("MENU",3))/2,y+14,3,on?KIT_ACTIVE_TEXT:KIT_TEXT,"MENU");}
   if(t<11800)typed(284,4,KIT_TEXT,"TRY IT: PRESS MENU",t-8300,&talk);
   else{typed(272,3,KIT_TEXT,"THAT'S THE QUICK PANEL.",t-11900,&talk);if(t>13100)kit_text_center(312,2,KIT_QUIET,"SEARCH, RANDOM GAME, BRIGHTNESS, WI-FI, SLEEP");}
   kit_help("A NEXT  B BACK  START SKIP");}
  quail_beak(talk?70:0);
  struct timespec a,b;clock_gettime(CLOCK_MONOTONIC,&a);quail_draw(now);clock_gettime(CLOCK_MONOTONIC,&b);
  double us=(b.tv_sec-a.tv_sec)*1e6+(b.tv_nsec-a.tv_nsec)/1e3;sum+=us;many++;if(us>worst)worst=us;
  uint32_t*c=kit_canvas();
  if(!bench){kit_fill(0,0,250,26,0x1b2530);kit_text(8,4,2,0xffd24a,argv[1]);fwrite(c,4,KIT_W*KIT_H,stdout);kit_fill(0,0,250,26,KIT_BACK);}
 }
 fprintf(stderr,"mean %.0f us, worst %.0f us\n",sum/many,worst);return 0;}
