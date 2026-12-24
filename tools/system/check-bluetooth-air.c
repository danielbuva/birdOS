/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Two adapters of BlueZ's emulator that can hear and page each other: two
 * handhelds in one guest, for check-bluetooth.sh's "link" run. */
#include <stdio.h>

#include "emulator/btdev.h"
#include "emulator/vhci.h"
#include "src/shared/mainloop.h"

int main(void)
{
    mainloop_init();
    if (!vhci_open(BTDEV_TYPE_BREDR) || !vhci_open(BTDEV_TYPE_BREDR))
        return perror("/dev/vhci"), 1;
    return mainloop_run();
}
