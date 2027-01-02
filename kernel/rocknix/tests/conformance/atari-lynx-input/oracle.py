"""Independent documented raw Suzy masks for two selected orientations."""
# name, held controls, normal raw, reversed raw, pause level
STATES=(
    ('neutral',(),0,0,0),
    ('up',('up',),0x80,0x40,0),
    ('down',('down',),0x40,0x80,0),
    ('left',('left',),0x20,0x10,0),
    ('right',('right',),0x10,0x20,0),
    ('up-left',('up','left'),0xa0,0x50,0),
    ('up-right',('up','right'),0x90,0x60,0),
    ('down-left',('down','left'),0x60,0x90,0),
    ('down-right',('down','right'),0x50,0xa0,0),
    ('option1',('option1',),8,8,0),
    ('option2',('option2',),4,4,0),
    ('inside',('inside',),2,2,0),
    ('outside',('outside',),1,1,0),
    ('both-fire',('inside','outside'),3,3,0),
    ('both-options',('option1','option2'),12,12,0),
    ('pause',('pause',),0,0,1),
    ('up-fire',('up','inside'),0x82,0x42,0),
    ('down-fire',('down','outside'),0x41,0x81,0),
    ('left-option1',('left','option1'),0x28,0x18,0),
    ('right-option2',('right','option2'),0x14,0x24,0),
    ('up-left-both-fire',('up','left','inside','outside'),0xa3,0x53,0),
    ('down-right-option1',('down','right','option1'),0x58,0xa8,0),
    ('pause-fire',('pause','inside'),2,2,1),
)
def expected(orientation,state):
    raw=state[2 if orientation=='normal' else 3]
    pause=state[4]
    # neutral → press → hold → release, fixed logical known-answer edges.
    return bytes((0,0,0,0,raw,pause,raw,0,raw,pause,0,0,0,0,0,raw))
