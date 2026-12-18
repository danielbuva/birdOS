/* Run the patched codec clock request against a shared, changeable clock. */
#include <assert.h>

struct clk { unsigned long rate; };
struct sun4i_codec { struct clk *clk_module; unsigned long clk_request, clk_rate; };
static int searches, fail;

static unsigned long clk_get_rate(struct clk *clk) { return clk->rate; }
static int clk_set_rate(struct clk *clk, unsigned long rate)
{
	searches++;
	if (fail)
		return fail;
	clk->rate = rate - 7;	/* the hardware need not reach the exact rate */
	return 0;
}

static int request(struct sun4i_codec *scodec, unsigned long clk_freq)
{
	int ret;
#include "codec-rate.inc"
	return 0;
}

int main(void)
{
	struct clk clk = { 24000000 };
	struct sun4i_codec codec = { .clk_module = &clk };

	assert(!request(&codec, 24576000) && searches == 1);
	assert(!request(&codec, 24576000) && searches == 1);
	assert(!request(&codec, 22579200) && searches == 2);
	assert(!request(&codec, 24576000) && searches == 3);
	clk.rate = 22579200;	/* HDMI audio moved the shared PLL */
	assert(!request(&codec, 24576000) && searches == 4);
	assert(clk.rate == 24576000 - 7);
	fail = -22;
	assert(request(&codec, 22579200) == -22 && searches == 5);
	fail = 0;		/* a failed request must never be remembered */
	assert(!request(&codec, 24576000) && searches == 6);
	return 0;
}
