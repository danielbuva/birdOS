# Who may switch the radio on and off?

The Wi-Fi page, PortMaster, two handhelds that play together, a download behind the menu, Wi-Fi that was left on, and
sleep all do it ([WIFI](../../docs/WIFI.md)). `model.blood` describes them in any order, also while a start is still at
work, after a power cut, and when the program that keeps a download's radio is killed. 2,540 states.

It asks that Wi-Fi that was turned off stays off, that nobody loses the radio while using it, that NetworkManager keeps
out of the link of two handhelds, that the radio rests with the handheld, and that it is off when nobody needs it.

| Rule left out | What happens |
| --- | --- |
| A start looks at the switch again when it is done | Turned off while a download connects: it comes back on |
| Both files are asked, as a power cut can leave both | It comes back on after a restart |
| A job says that it is one, at its start and its stop | A finished download takes the radio from the Wi-Fi page |
| An app that ends leaves the radio to a job | PortMaster ends, and the download stops |
| Playing together looks what runs when it is its turn | NetworkManager takes the link's radio |
| Nothing else brings Wi-Fi up during a link | The same, a little later |
| A start that ends during sleep leaves the radio blocked | The radio is on in a closed handheld |
| Somebody watches a download's keeper | It is killed, and the radio stays on in the menu |
| The watcher looks and stops within one turn | The killed keeper's start brings the radio up after the watcher has gone, or a new download loses it |
| What wants the radio waits for the page before it | The Wi-Fi page was left while the radio came up, and its late stop takes the radio from two handhelds that just linked, or the other way round |

[replay.py](replay.py) runs the real `bird-network.sh` and `bird-link.sh` through fifteen such orders, with services and a
radio that only pretend, in about 10 seconds (`--tree CHECKOUT` for another checkout). On 2026-12-26 eight of them were
wrong. Since the repairs none is. The
twelfth, a new download that lost the radio, came with the watcher and was found when the model learned of it. The last
three are the one more try after the page is left, which `model.blood` does not describe.

The last rule came with the [pages of the menu](../../docs/MENU.md#pages-with-a-program-behind-them), whose programs stop
their radio after the menu has moved on. Each holds the lock of `/run/bird/page-radio` until it ends
([bird-page-radio.h](../../launcher/bird-page-radio.h)). [pages.py](pages.py) runs the two real programs over the real
scripts, one page left and the other opened at once. Without the lock 12 of 12 runs lost the radio, with it none.

Not described: the driver and its recovery, wrong passwords, Bluetooth.

Run the model in a copy of this folder: `blood test --show-output`.
