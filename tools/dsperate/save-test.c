#define R16(a) (*(volatile unsigned short*)(a))
#define R32(a) (*(volatile unsigned*)(a))
static unsigned char spi(unsigned char v,int hold){R16(0x40001A0)=0xA000|(hold?0x40:0);R16(0x40001A2)=v;while(R16(0x40001A0)&0x80);return R16(0x40001A2);}
__attribute__((section(".start"),naked)) void _start(void){asm("ldr sp,=0x02380000\n b main");}
int main(void){
  R16(0x4000204)&=~0x0800; /* cart to ARM9 */
  R32(0x4000304)=0x8203; R32(0x4000000)=0x10000; R32(0x4001000)=0x10000;
  unsigned f=0;
  for(;;){ while(R16(0x4000006)>=192); while(R16(0x4000006)<192);
    f++; R16(0x5000000)=f&0x7fff; R16(0x5000400)=(~f)&0x7fff;
    if(f%150==30){ spi(6,0); spi(2,1); spi(0,1); spi(0x20,1); spi(f/150+1,0); }
  }}
