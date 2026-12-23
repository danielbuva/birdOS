# SPDX-License-Identifier: GPL-2.0-or-later
"""spl:card-quick-spl against cards that need the waits it shortens.

A model only: it knows how long the linked code waits, not what a card needs.
"""
START = 3000    # us before CMD0 with every wait in full: power cycle, then idle
SETTLE = 2000   # us between CMD0 and the next command


def check(Boot, pkg, sd):
    sleepy = {"slow": 1, "again": 2, "never": 1}    # first setup that needs full waits

    class Card(Boot):
        def __init__(self, kind, **more):
            self.kind, self.awake, self.gaps = kind, False, []
            self.silent = kind == "never"    # so no mark for a card that is ready
            super().__init__(pkg, sd.BOTH, **more)

        def load(self):
            self.last = self.now    # RAM is up, the card comes next
            super().load()

        def command(self, cmd):
            index, gap = cmd & 63, self.now - self.last
            self.last = self.now
            if index == 0:
                self.gaps.append([gap, None])
                self.first = True
            elif self.first:
                self.first = False
                self.gaps[-1][1] = gap
                full = self.gaps[-1][0] >= START and gap >= SETTLE
                self.awake = self.kind != "never" and (full or len(self.gaps) < sleepy.get(self.kind, 9))
            if index and not self.awake:
                self.host[0x38] = 0x104    # done, no response
                return
            super().command(cmd)

    normal = Card("ready")
    normal.check()
    (before, after), = normal.gaps
    assert before < START and after < SETTLE, "the first setup is not short"

    slow = Card("slow")
    # The CMD0 between them belongs to the driver's question for an MMC chip.
    assert slow.pc == 0x40000000 and slow.gaps[-1][0] >= START and slow.transfers == slow.expected
    slow.check_images()

    never = Card("never")
    assert never.pc == pkg.sym["hang"] and not never.transfers

    again = None
    if "bird_des" in pkg.sym:
        # A failed controller read: the card is set up again, in full at once.
        again = Card("again", fault=(4, "crc"))
        again.check()
        assert len(again.gaps) == 2 and again.gaps[1][0] >= START
    print(f"PASS short card waits: {after + before} modelled us around CMD0 instead of at least {START + SETTLE}. "
          "A card that needs the full waits starts at the second attempt, a silent one ends in hang"
          + (", and a setup after a failed read waits in full." if again else "."))
