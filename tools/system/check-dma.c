/* Run the patched sun6i_get_chan_size against an engine that never stands still
 * (h700-dma-position.patch). Every register read takes one step of its time. At the
 * end of a block the count is the next block's a moment before the address is. */
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

typedef uint32_t u32;
typedef uint64_t dma_addr_t;
#define LLI_LAST_ITEM 0xfffff800
#define DMA_CHAN_LLI_ADDR 0x08
#define DMA_CHAN_CUR_CNT 0x18
enum { BLOCKS = 8, LENGTH = 64, STEP = 4, BLOCK_READS = LENGTH / STEP };

struct sun6i_dma_lli { size_t len; dma_addr_t p_lli_next; struct sun6i_dma_lli *v_lli_next; };
struct sun6i_desc { struct sun6i_dma_lli *v_lli; };
struct sun6i_pchan { char *base; struct sun6i_desc *desc; };

static unsigned now, lag;	/* in reads, since the first block began */
static char registers[32];

static u32 readl(const char *address)
{
	unsigned block = now / BLOCK_READS, in = now % BLOCK_READS;

	now++;
	assert(now < 1000000);	/* it has to end */
	if (address - registers == DMA_CHAN_CUR_CNT)
		return LENGTH - in * STEP;
	assert(address - registers == DMA_CHAN_LLI_ADDR);
	if (block && in < lag)
		block--;
	return 0x1000 + (block + 1) % BLOCKS * 0x20;
}

#include "dma-position.inc"

int main(void)
{
	struct sun6i_dma_lli lli[BLOCKS];
	struct sun6i_desc desc = { lli };
	struct sun6i_pchan channel = { registers, &desc };
	unsigned start, wrong = 0, asked = 0;

	for (unsigned i = 0; i < BLOCKS; i++)
		lli[i] = (struct sun6i_dma_lli){ LENGTH, 0x1000 + (i + 1) % BLOCKS * 0x20,
						 i + 1 < BLOCKS ? &lli[i + 1] : NULL };
	/* On C the address followed the count within one read: 435 million answers over
	 * 5628 blocks, asked without a pause, were all right (docs/AUDIO_SESSION.md). */
	for (lag = 0; lag <= 1; lag++)
		for (start = 0; start < 3 * BLOCKS * BLOCK_READS; start++) {
			const unsigned size = BLOCKS * LENGTH;
			unsigned at, moved;

			now = start;
			at = size - sun6i_get_chan_size(&channel);
			/* where the engine was at some moment while it was asked */
			moved = (at + size - start * STEP % size) % size;
			wrong += moved > (now - start) * STEP;
			asked++;
		}
	if (wrong)
		printf("%u of %u positions are wrong\n", wrong, asked);
	return wrong != 0;
}
