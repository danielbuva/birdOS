#define min(a,b) ((a)<(b)?(a):(b))
#define likely(x) __builtin_expect(!!(x),1)
#define unlikely(x) __builtin_expect(!!(x),0)
