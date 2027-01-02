"""Independent positive expected line masks for the two multiplexed halves."""
# name, held direction(s), left fire, keypad symbol, right fire, expected
# positive joystick mask, expected positive keypad line mask.
STATES=(
    ('neutral',(),False,None,False,0x00,0x00),
    ('up',('up',),False,None,False,0x01,0x00),
    ('right',('right',),False,None,False,0x02,0x00),
    ('down',('down',),False,None,False,0x04,0x00),
    ('left',('left',),False,None,False,0x08,0x00),
    ('up-right',('up','right'),False,None,False,0x03,0x00),
    ('down-right',('down','right'),False,None,False,0x06,0x00),
    ('down-left',('down','left'),False,None,False,0x0c,0x00),
    ('up-left',('up','left'),False,None,False,0x09,0x00),
    ('fire',(),True,None,False,0x40,0x00),
    ('arm',(),False,None,True,0x00,0x40),
    ('both-fire',(),True,None,True,0x40,0x40),
    ('0',(),False,'0',False,0,0x05),
    ('1',(),False,'1',False,0,0x02),
    ('2',(),False,'2',False,0,0x08),
    ('3',(),False,'3',False,0,0x03),
    ('4',(),False,'4',False,0,0x0d),
    ('5',(),False,'5',False,0,0x0c),
    ('6',(),False,'6',False,0,0x01),
    ('7',(),False,'7',False,0,0x0a),
    ('8',(),False,'8',False,0,0x0e),
    ('9',(),False,'9',False,0,0x04),
    ('star',(),False,'*',False,0,0x06),
    ('hash',(),False,'#',False,0,0x09),
    ('up-fire-key1-arm',('up',),True,'1',True,0x41,0x42),
    ('left-key9',('left',),False,'9',False,0x08,0x04),
)
def expected(a,b):
    j1,k1=a[-2:]
    j2,k2=b[-2:]
    return bytes((j1,j2,k2,k1,j2,j1,k1,k2))
