/* Shows a press: both screens turn white from the VBlank after the buttons are read. DSperate's DS_PRESS counts the pictures between. */
#define R16(a) (*(volatile unsigned short*)(a))
#define R32(a) (*(volatile unsigned*)(a))
__attribute__((section(".start"),naked)) void _start(void){asm("ldr sp,=0x02380000\n b main");}
int main(void){
  R32(0x4000304)=0x8203; R32(0x4000000)=0x10000; R32(0x4001000)=0x10000;
  for(;;){ while(R16(0x4000006)>=192); while(R16(0x4000006)<192);
    unsigned short c=(R16(0x4000130)&1)?0x0010:0x7fff; R16(0x5000000)=c; R16(0x5000400)=c;
  }}
