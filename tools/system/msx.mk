# Compile the pinned port with birdOS glue. No source substitutions.
include Makefile
libretro.o: /recipe/bird-msx.c ./libretro.c
	$(CC) -c -o $@ $< $(CFLAGS) $(INCDIRS)
LDFLAGS += -Wl,--wrap=StartMSX
