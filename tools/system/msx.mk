# Compile the adapter, CPU and mixer with the pinned port. Keep the
# scanline hook inline and private mixer counters local to that unit.
include Makefile
OBJECTS := $(filter-out $(EMULIB)/Sound.o $(LIBZ80)/Z80.o,$(OBJECTS))
libretro.o: /recipe/bird-msx.c ./libretro.c $(EMULIB)/Sound.c $(LIBZ80)/Z80.c
	$(CC) -c -o $@ $< $(CFLAGS) $(INCDIRS)
LDFLAGS += -Wl,--wrap=StartMSX,--wrap=RunZ80,--wrap=PutImage
LDFLAGS += -Wl,--wrap=SaveState,--wrap=LoadState
