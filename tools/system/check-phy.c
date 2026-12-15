/* Exercise the selected Linux driver's clock/reset sequence in the build
 * container. Model the H700 (only pmu2_clk) and distinct optional clocks
 * to catch a mismatched release even when the other clock is absent. */
#include <assert.h>
#include <errno.h>
#include <stddef.h>

typedef unsigned int u32;
struct sun4i_usb_phy {
    int index, *clk, *clk2, *reset, *pmu;
};
struct config { int needs_phy2_siddq, hci_phy_ctl_clear; };
struct sun4i_usb_phy_data {
    struct sun4i_usb_phy phys[4];
    const struct config *cfg;
};
static int step, fail, bus_clock;
static int acquire(int *ref)
{
    if (++step == fail)
        return -EIO;
    if (ref)
        assert(++*ref == 1);
    return 0;
}
static void release(int *ref)
{
    if (ref)
        assert(--*ref == 0);
}

#define clk_prepare_enable acquire
#define clk_disable_unprepare release
#define reset_control_deassert acquire
#define reset_control_assert release
#define REG_HCI_PHY_CTL 0
#define readl(addr) (assert(bus_clock == 1), *(addr))
#define writel(v, addr) (assert(bus_clock == 1), *(addr) = (v))
#define sun4i_usb_phy_passby(phy, value) ((void)0)

static int start(struct sun4i_usb_phy_data *data, struct sun4i_usb_phy *phy)
{
    int ret;
    u32 val;
#include "phy-start.inc"
    return 0;
}

static int stop(struct sun4i_usb_phy_data *data, struct sun4i_usb_phy *phy)
{
#include "phy-stop.inc"
    return 0;
}

int main(void)
{
    const struct config cfg = {1, 1};
    for (int optional = 0; optional <= 1; optional++) {
        struct sun4i_usb_phy_data data = {.cfg = &cfg};
        int refs[4][3] = {0}, pmu = 0;
        for (int i = 0; i < 4; i++)
            data.phys[i] = (struct sun4i_usb_phy){
                i, &refs[i][0], i == 2 ? &bus_clock : optional ? &refs[i][1] : NULL,
                &refs[i][2], &pmu,
            };
        for (int i = 0; i < 4; i++) {
            int steps = i == 2 ? 3 : 6;
            for (fail = 0; fail <= steps; fail++) {
                step = 0;
                pmu = 1;
                int rc = start(&data, &data.phys[i]);
                if (fail) {
                    assert(step == fail && rc == -EIO);
                } else {
                    assert(!rc && step == steps && bus_clock == (i == 2));
                    if (i != 2)
                        assert(!pmu);
                    assert(!stop(&data, &data.phys[i]));
                }
                for (int j = 0; j < 4; j++)
                    assert(!refs[j][0] && !refs[j][1] && !refs[j][2]);
                assert(!bus_clock);
            }
        }
    }
}
