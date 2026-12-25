/* Shows a press: both screens are white while any of KEYINPUT's ten buttons is held, read once in each VBlank, as games do. */
#define R16(a) (*(volatile unsigned short*)(a))
#define R32(a) (*(volatile unsigned*)(a))
__attribute__((section(".start"),naked)) void _start(void){asm("ldr sp,=0x02380000\n b main");}
int main(void){
  R32(0x4000304)=0x8203; R32(0x4000000)=0x10000; R32(0x4001000)=0x10000;
  for(;;){ while(R16(0x4000006)>=192); while(R16(0x4000006)<192);
    unsigned short c=((R16(0x4000130)&0x3ff)==0x3ff)?0x0010:0x7fff; R16(0x5000000)=c; R16(0x5000400)=c;
  }}
