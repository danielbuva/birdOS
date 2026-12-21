TARGET = psmf-smoke
OBJS = smoke.o imports.o
CFLAGS = -O2 -Wall -Wextra -G0 $(SMOKE_EXTRA_CFLAGS)
ASFLAGS = -G0
PSP_FW_VERSION = 500
PSPSDK := $(shell psp-config --pspsdk-path)
include $(PSPSDK)/lib/build.mak
