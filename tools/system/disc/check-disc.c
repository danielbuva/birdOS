/* check-disc IMAGE: the CRC32 of every block, or "refused". See check-disc.py. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <libchdr/chd.h>

int main(int count, char **args)
{
	chd_file *disc;
	uint32_t block, at;
	int error = count < 2 ? -1 : (int)chd_open(args[1], CHD_OPEN_READ, NULL, &disc);

	if (error)
		return fprintf(stderr, "cannot open the image: %d\n", error), 1;
	uint32_t size = chd_get_header(disc)->hunkbytes;
	uint8_t *data = malloc(size);
	for (block = 0; block < chd_get_header(disc)->totalhunks; block++)
	{
		uint32_t crc = ~0u;
		if (chd_read(disc, block, data))
		{
			puts("refused");
			continue;
		}
		for (at = 0; at < size; at++)
		{
			crc ^= data[at];
			for (int bit = 0; bit < 8; bit++)
				crc = crc >> 1 ^ (0xedb88320 & -(crc & 1));
		}
		printf("%08x\n", ~crc);
	}
	return 0;
}
