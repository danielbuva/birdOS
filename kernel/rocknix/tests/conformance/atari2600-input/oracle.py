# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent ordinary state sequence and digital-color raster witness."""
ORDER=('Up','Down','Left','Right','Fire')
STATES=((),('Up',),('Up',),(),('Down',),('Left',),('Right',),(),('Fire',),('Up','Left','Fire'),('Down','Right'),('Fire',),(),('Right','Fire'),('Right',),())


def expected(keys):
    # six full-width 32-row bands, fixed green reference band last.
    return bytes(3 if y>=160 else 1 if ORDER[y//32] in keys else 2 for y in range(192) for x in range(160))
