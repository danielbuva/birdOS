static long sc(long n,long a,long b,long c,long d){register long x0 __asm__("x0")=a;register long x1 __asm__("x1")=b;register long x2 __asm__("x2")=c;register long x3 __asm__("x3")=d;register long x8 __asm__("x8")=n;__asm__ volatile("svc 0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x8):"memory","cc");return x0;}
__attribute__((used,noreturn)) static void c(long*s){long fd=sc(56,-100,s[2],0,0);long r=fd<0?fd:sc(29,fd,0xC0045877,0,0);sc(93,-r,0,0,0);for(;;);}
__attribute__((naked,noreturn)) void _start(void){__asm__("mov x0,sp\nb c");}
