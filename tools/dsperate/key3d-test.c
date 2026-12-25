// SPDX-License-Identifier: GPL-2.0-or-later
/* Shows a press in the 3D picture alone: a quad over the whole top screen is white while any of KEYINPUT's ten buttons
   is held, read once in each VBlank, as games do. Everything drawn in 2D stays dark. */
#define R16(a) (*(volatile unsigned short*)(a))
#define R32(a) (*(volatile unsigned*)(a))
__attribute__((section(".start"),naked)) void _start(void){asm("ldr sp,=0x02380000\n b main");}
static void corner(unsigned xy){ R32(0x400048c)=xy; R32(0x400048c)=0; }
int main(void){
  R32(0x4000304)=0x820f; R32(0x4000000)=0x10108; R32(0x4001000)=0x10000;
  R16(0x5000000)=0x0010; R16(0x5000400)=0x0010;
  R32(0x4000600)=0; R16(0x4000060)=0; R32(0x4000350)=0x001f0010; R16(0x4000354)=0x7fff;
  R32(0x4000580)=0xbfff0000;
  for(int m=0;m<3;m++){ R32(0x4000440)=m; R32(0x4000454)=0; }
  for(;;){ while(R16(0x4000006)>=192); while(R16(0x4000006)<192);
    int up=(R16(0x4000130)&0x3ff)==0x3ff;
#ifdef BLINK
    static int n; up=(n++&16)!=0;
#endif
    R32(0x40004a4)=0x001f00c0; R32(0x4000480)=up?0x0010:0x7fff; R32(0x4000500)=1;
    corner(0x1000f000); corner(0xf000f000); corner(0xf0001000); corner(0x10001000);
    R32(0x4000504)=0; R32(0x4000540)=0;
  }}
