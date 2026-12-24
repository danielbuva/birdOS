// Lab only. Starts game-real with probe3.so added after whatever is preloaded already.
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
int main(int c, char **v) { (void)c; char b[600]; const char *o = getenv("LD_PRELOAD"); snprintf(b, sizeof b, "%s%s/run/bird-lab/probe3.so", o ? o : "", o && *o ? ":" : ""); setenv("LD_PRELOAD", b, 1); execv("/run/bird-lab/game-real", v); return 126; }
