# SPDX-License-Identifier: GPL-2.0-or-later
OBJS = $(TARGET).o
CFLAGS = -O2 -Wall -D$(MODE)
LIBS = -lpspgum -lpspgu -lpspaudio -lm
ifneq ($(filter SAS VAG,$(MODE)),)
LIBS += -lpspsascore
endif
ifeq ($(MODE),ATRAC)
LIBS += -lpspatrac3
endif
PSPSDK = $(shell psp-config --pspsdk-path)
include $(PSPSDK)/lib/build.mak
