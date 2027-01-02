"""Independent explicit positive direction and button masks; CC0."""
# label, direction switches, right/legacy button, left button, expected mask
COMMON=(
    ('neutral',(),False,False,0x00),
    ('up',('up',),False,False,0x01),
    ('down',('down',),False,False,0x02),
    ('left',('left',),False,False,0x04),
    ('right',('right',),False,False,0x08),
    ('up-left',('up','left'),False,False,0x05),
    ('up-right',('up','right'),False,False,0x09),
    ('down-left',('down','left'),False,False,0x06),
    ('down-right',('down','right'),False,False,0x0a),
    ('fire',(),True,False,0x10),
    ('down-right-fire',('down','right'),True,False,0x1a),
)
STATES={
    'single':COMMON,
    'proline':COMMON+(
        ('left-fire',(),False,True,0x20),
        ('both-fire',(),True,True,0x30),
        ('up-left-both',('up','left'),True,True,0x35),
        ('right-left-fire',('right',),False,True,0x28),
    ),
}
