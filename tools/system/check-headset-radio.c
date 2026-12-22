/* Two Bluetooth adapters in range of each other, from BlueZ's own emulator,
 * for the headset guest (tools/cloud/headset_guest.py). */
#include <stddef.h>
#include <stdio.h>
#include "emulator/btdev.h"
#include "emulator/vhci.h"
#include "src/shared/mainloop.h"

int main(void)
{
    mainloop_init();
    if (!vhci_open(BTDEV_TYPE_BREDR) || !vhci_open(BTDEV_TYPE_BREDR))
        return perror("vhci"), 1;
    return mainloop_run();
}
